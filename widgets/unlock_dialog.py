#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""格式解锁对话框：网易云 .ncm / QQ音乐 QMC 系（.mflac .mgg .qmc* 等）

流程：添加文件/文件夹 → 选输出目录与目标格式 → 后台线程逐个解密。
源文件全程只读；输出格式「自动」保留内层原始格式（推荐），
强制 FLAC/WAV 时对无损内层是无损重封装，对有损内层只是换容器。
"""

import logging
import os
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMessageBox,
                             QProgressBar, QPushButton, QVBoxLayout, QWidget)

from core.qqmusic_key import EkeyStore, ensure_ekeys
from core.unlock import (ENCRYPTED_EXTS, UnlockCancelled,
                         detect_encrypted_type, find_encrypted_files,
                         reset_tag_breaker, sweep_unlock_temp_dir,
                         tag_breaker_tripped, unlock_file)
from widgets.qqmusic_guide_dialog import QQMusicGuideDialog
from widgets.theme import SPACE_LG, SPACE_SM

_FMT_TAG = {'ncm': 'NCM', 'qmc': 'QMC'}

logger = logging.getLogger(__name__)


class _WorkerSignals(QObject):
    progress = pyqtSignal(int, int, str)   # 已处理, 总数, 当前文件名
    file_progress = pyqtSignal(int, int, int)  # 行号, 已解字节, 总字节
    file_done = pyqtSignal(int, object)    # 列表行号, UnlockResult
    finished = pyqtSignal(bool)            # True = 被取消
    key_import_done = pyqtSignal(object)   # ensure_ekeys 统计 dict
    scan_progress = pyqtSignal(int)        # 文件夹扫描：已检查候选数
    scan_done = pyqtSignal(object)         # {'files': [], 'corrupt': n}


class _ScanWorker(QRunnable):
    """后台递归扫描文件夹内的加密音频（大曲库 rglob 不再冻结 UI）"""

    def __init__(self, folder: str, cancel: threading.Event):
        super().__init__()
        self.folder = folder
        self.cancel = cancel
        self.signals = _WorkerSignals()

    def run(self) -> None:
        try:
            files, corrupt = find_encrypted_files(
                self.folder,
                progress_cb=lambda n: self.signals.scan_progress.emit(n),
                cancel_check=self.cancel.is_set)
            self.signals.scan_done.emit({'files': files, 'corrupt': corrupt})
        except Exception as exc:  # 保底：扫描异常也走正常收尾
            logger.exception("文件夹扫描异常: %s", self.folder)
            self.signals.scan_done.emit({'files': [], 'corrupt': 0,
                                         'error': str(exc)})


class _UnlockWorker(QRunnable):
    def __init__(self, files: list, out_dir: str, target: str,
                 cancel: threading.Event, fetch_tags: bool = True):
        super().__init__()
        self.files = files
        self.out_dir = out_dir
        self.target = target
        self.cancel = cancel
        self.fetch_tags = fetch_tags
        self.signals = _WorkerSignals()

    def run(self) -> None:
        total = len(self.files)
        for idx, fp in enumerate(self.files):
            if self.cancel.is_set():
                self.signals.finished.emit(True)
                return
            self.signals.progress.emit(idx, total, Path(fp).name)
            try:
                result = unlock_file(
                    fp, self.out_dir, self.target,
                    fetch_tags=self.fetch_tags,
                    progress_cb=lambda d, t, i=idx:
                        self.signals.file_progress.emit(i, d, t),
                    cancel_check=self.cancel.is_set)
            except UnlockCancelled:
                # 用户取消：当前文件半截产物已由 unlock_file 清理，整批收尾
                self.signals.finished.emit(True)
                return
            except Exception as exc:  # 单文件异常不中断整批
                logger.exception("解锁失败: %s", fp)  # C4：留 traceback 供排障
                from core.unlock import UnlockResult
                result = UnlockResult(ok=False, src=fp, message=str(exc))
            self.signals.file_done.emit(idx, result)
        self.signals.finished.emit(False)


class _KeyImportWorker(QRunnable):
    """后台为列表中的 musicex 文件补齐 QQ 音乐密钥"""

    def __init__(self, files: list, cancel: threading.Event):
        super().__init__()
        self.files = files
        self.cancel = cancel
        self.signals = _WorkerSignals()

    def run(self) -> None:
        try:
            result = ensure_ekeys(
                self.files,
                progress=lambda i, t, n: self.signals.progress.emit(i, t, n),
                cancel_check=self.cancel.is_set)
        except Exception as exc:  # 保底：任何异常都转成用户可读结果
            logger.exception("密钥导入异常")
            result = {'total': 0, 'cached': 0, 'fetched': 0,
                      'failed': [(f, str(exc)) for f in self.files],
                      'auth_ok': False, 'cancelled': False}
        self.signals.key_import_done.emit(result)


class UnlockDialog(QDialog):
    """构造后可读 self.results（UnlockResult 列表）"""

    def __init__(self, default_out: str = "", parent: QWidget = None,
                 lock_factory=None):
        super().__init__(parent)
        self.setWindowTitle("格式解锁（ncm / mflac / qmc… → flac / wav）")
        self.resize(640, 560)
        self.results: list = []
        # v3.2.2：可选写锁工厂（返回上下文管理器，__enter__ -> bool）。
        # 只在「开始解锁」到 worker 完成期间持有；None 时保持旧行为（不加锁）。
        self._lock_factory = lock_factory
        self._lock_cm = None
        self._files: list = []
        self._cancel = threading.Event()
        self._cancel_import = threading.Event()
        self._running = False
        self._pool = QThreadPool(self)
        # B2：并行解锁（单文件 RC4 解密是纯 Python CPU 密集，批量吞吐
        # 靠多文件并行提升）；并发安全已由 EkeyStore 合并落盘与
        # unlock._unique_path 预留集合保证
        self._pool.setMaxThreadCount(min(4, os.cpu_count() or 2))
        self._row_of: dict = {}
        self._fmt_tags: dict = {}  # path → 'NCM'/'QMC'（完成后行内保留前缀）

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)

        # ── 文件列表 ──
        bar = QHBoxLayout()
        self.btn_add_files = QPushButton("添加文件…", self)
        self.btn_add_folder = QPushButton("添加文件夹…", self)
        self.btn_clear = QPushButton("清空", self)
        bar.addWidget(self.btn_add_files)
        bar.addWidget(self.btn_add_folder)
        bar.addWidget(self.btn_clear)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.list = QListWidget(self)
        lay.addWidget(self.list, 1)

        # ── 输出设置 ──
        row_out = QHBoxLayout()
        row_out.addWidget(QLabel("输出目录:", self))
        self.edit_out = QLineEdit(default_out, self)
        self.edit_out.setPlaceholderText("默认：首个文件的同级目录\\已解锁")
        btn_browse = QPushButton("浏览…", self)
        btn_browse.clicked.connect(self._on_browse)
        row_out.addWidget(self.edit_out, 1)
        row_out.addWidget(btn_browse)
        lay.addLayout(row_out)

        row_fmt = QHBoxLayout()
        row_fmt.addWidget(QLabel("输出格式:", self))
        self.combo_fmt = QComboBox(self)
        self.combo_fmt.addItems(["自动（保留内层格式，推荐）",
                                 "强制 FLAC", "强制 WAV"])
        row_fmt.addWidget(self.combo_fmt)
        self.check_tags = QCheckBox("联网补齐 QQ 音乐标签（歌名/歌手/专辑/封面）",
                                    self)
        self.check_tags.setChecked(True)
        self.check_tags.setToolTip(
            "解锁 QQ 音乐新版加密文件后，自动联网取回歌曲标签与封面并写入；\n"
            "需要已导入过密钥（登录态缓存于本机）。取消勾选则完全离线解锁。")
        row_fmt.addWidget(self.check_tags)
        row_fmt.addStretch(1)
        lay.addLayout(row_fmt)

        hint = QLabel(
            "提示：内层为 mp3/ogg/m4a 等有损格式时，转 FLAC/WAV 只是换容器，"
            "不会提升音质。请仅转换你合法获得（已购买/已下载）的文件。",
            self)
        hint.setWordWrap(True)
        hint.setObjectName("FolderLabel")
        lay.addWidget(hint)

        # ── QQ 音乐密钥（musicex 新版加密专用）──
        row_key = QHBoxLayout()
        self.key_status = QLabel(self)
        self.key_status.setObjectName("FolderLabel")
        self.check_auto_unlock = QCheckBox("导入后自动开始解锁", self)
        self.check_auto_unlock.setChecked(True)
        self.btn_import_keys = QPushButton("导入 QQ 音乐密钥", self)
        self.btn_import_keys.setToolTip(
            "为列表中的新版 .mflac/.mgg（musicex）文件获取解密密钥。\n"
            "需要 QQ 音乐客户端已打开并登录下载过这些歌的账号。")
        self.btn_qq_guide = QPushButton("教程", self)
        self.btn_qq_guide.setToolTip("QQ 音乐新版加密文件的解锁图文教程")
        row_key.addWidget(self.key_status, 1)
        row_key.addWidget(self.check_auto_unlock)
        row_key.addWidget(self.btn_import_keys)
        row_key.addWidget(self.btn_qq_guide)
        lay.addLayout(row_key)
        self._importing = False
        self._scanning = False
        self._scan_cancel = threading.Event()
        self._refresh_key_status()

        # ── 进度 ──
        self.progress = QProgressBar(self)
        self.progress.setVisible(False)
        lay.addWidget(self.progress)
        self.status_label = QLabel("", self)
        lay.addWidget(self.status_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close,
                                   self)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(self.reject)
        self.btn_start = QPushButton("开始解锁", self)
        self.btn_start.setEnabled(False)
        buttons.addButton(self.btn_start,
                          QDialogButtonBox.ButtonRole.AcceptRole)
        lay.addWidget(buttons)

        self.btn_add_files.clicked.connect(self._on_add_files)
        self.btn_add_folder.clicked.connect(self._on_add_folder)
        self.btn_clear.clicked.connect(self._on_clear)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_import_keys.clicked.connect(self._on_import_keys)
        self.btn_qq_guide.clicked.connect(self._on_qq_guide)

    # ---------------- QQ 音乐密钥导入 ----------------
    def _refresh_key_status(self) -> None:
        try:
            n = EkeyStore().count()
        except Exception:
            n = 0
        self.key_status.setText(
            f"QQ 音乐密钥库：已缓存 {n} 首"
            + ("（musicex 文件需先导入密钥）" if n == 0 else ""))

    def _on_qq_guide(self) -> None:
        QQMusicGuideDialog(self).exec()

    def _on_import_keys(self) -> None:
        if self._running or self._importing:
            return
        if not self._files:
            self.status_label.setText(
                "请先把新版 .mflac / .mgg 文件加入列表，再导入密钥")
            return
        self._importing = True
        self._cancel_import.clear()
        self.btn_import_keys.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, len(self._files))
        self.progress.setValue(0)
        self.status_label.setText("正在读取 QQ 音乐客户端登录态…")

        worker = _KeyImportWorker(list(self._files), self._cancel_import)
        worker.signals.progress.connect(self._on_import_progress)
        worker.signals.key_import_done.connect(self._on_import_done)
        self._pool.start(worker)

    def _on_import_progress(self, idx: int, total: int, name: str) -> None:
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(idx)
        self.status_label.setText(f"正在换取密钥 ({idx + 1}/{total}): {name}")

    def _on_import_done(self, result: dict) -> None:
        self._importing = False
        self.btn_import_keys.setEnabled(True)
        self.btn_start.setEnabled(bool(self._files) and not self._running)
        self.progress.setValue(self.progress.maximum())
        self._refresh_key_status()

        cached, fetched = result.get('cached', 0), result.get('fetched', 0)
        failed = result.get('failed', [])
        # B3：保存异常不再静默——登录态无法加密（仅本次有效）/ 写盘失败
        if result.get('cookie_dropped'):
            QMessageBox.warning(
                self, "登录态未能加密保存",
                "本机 DPAPI 不可用，QQ 音乐登录态未写入本机密钥库"
                "（解密密钥本身已正常保存）。\n\n本次解锁不受影响；"
                "重启程序后若需再次导入密钥，重新打开 QQ 音乐客户端即可。")
        if result.get('save_error'):
            QMessageBox.warning(self, "密钥库写入失败",
                                result['save_error'])
        if result.get('cancelled'):
            self.status_label.setText(
                f"密钥导入已取消：已获取 {fetched} 首（已落盘），"
                f"已有缓存 {cached} 首")
            return  # 取消后不自动续跑
        if not failed:
            self.status_label.setText(
                f"密钥已就绪：新获取 {fetched} 首，已有缓存 {cached} 首，"
                f"可以开始解锁")
        else:
            self.status_label.setText(
                f"密钥导入完成：成功 {fetched + cached} 首，失败 {len(failed)} 首")
            detail = '\n'.join(f"· {Path(p).name}：{why}"
                               for p, why in failed[:8])
            if len(failed) > 8:
                detail += f"\n… 等共 {len(failed)} 首"
            QMessageBox.warning(
                self, "部分密钥获取失败",
                "以下文件未能获取密钥（可点「教程」查看排查方法）：\n\n"
                + detail)
        # 一键续跑：拿到至少一个密钥后自动开始解锁
        if (self.check_auto_unlock.isChecked()
                and fetched + cached > 0 and self._files
                and not self._running):
            self._on_start()

    # ---------------- 文件收集 ----------------
    def _add(self, paths: list) -> None:
        added = 0
        for p in paths:
            if p in self._files:
                continue
            tag = detect_encrypted_type(p)
            if not tag:
                continue
            self._files.append(p)
            self._row_of[p] = self.list.count()
            self._fmt_tags[p] = tag
            item = QListWidgetItem(f"[{_FMT_TAG[tag]}] {Path(p).name}")
            item.setToolTip(p)
            self.list.addItem(item)
            added += 1
        if added:
            self.status_label.setText(f"共 {len(self._files)} 个待解锁文件")
        self.btn_start.setEnabled(bool(self._files) and not self._running)

    def _on_add_files(self) -> None:
        exts = ' '.join(f'*{e}' for e in sorted(ENCRYPTED_EXTS))
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择加密音频文件", "", f"加密音频 ({exts});;所有文件 (*)")
        if paths:
            self._add(paths)

    def _on_add_folder(self) -> None:
        if self._running or self._importing or self._scanning:
            return
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if not folder:
            return
        # B5：rglob + 逐文件读头移入后台（万级曲库曾在 UI 线程冻结数十秒）
        self._scanning = True
        self._scan_cancel.clear()
        self.btn_add_files.setEnabled(False)
        self.btn_add_folder.setText("扫描中…")
        self.btn_add_folder.setEnabled(False)
        self.btn_clear.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.status_label.setText("正在扫描文件夹…")
        worker = _ScanWorker(folder, self._scan_cancel)
        worker.signals.scan_progress.connect(self._on_scan_progress)
        worker.signals.scan_done.connect(self._on_scan_done)
        self._pool.start(worker)

    def _on_scan_progress(self, n: int) -> None:
        self.status_label.setText(
            f"正在扫描文件夹（已检查 {n} 个候选文件）…")

    def _on_scan_done(self, payload: dict) -> None:
        self._scanning = False
        self.btn_add_files.setEnabled(True)
        self.btn_add_folder.setText("添加文件夹…")
        self.btn_add_folder.setEnabled(True)
        self.btn_clear.setEnabled(True)
        found = payload.get('files') or []
        corrupt = payload.get('corrupt', 0)
        if payload.get('error'):
            self.status_label.setText(f"扫描失败: {payload['error']}")
            return
        if not found:
            self.status_label.setText(
                "该文件夹内没有可识别的加密音频"
                + (f"（另有 {corrupt} 个 .ncm 文件头损坏，已忽略）"
                   if corrupt else ""))
        else:
            self._add(found)
            if corrupt:
                self.status_label.setText(
                    f"共 {len(self._files)} 个待解锁文件"
                    f"（另有 {corrupt} 个 .ncm 文件头损坏，已忽略）")

    def _on_clear(self) -> None:
        if self._running or self._importing or self._scanning:
            return
        self._files.clear()
        self._row_of.clear()
        self._fmt_tags.clear()
        self.list.clear()
        self.status_label.setText("")
        self.btn_start.setEnabled(False)

    def _on_browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if folder:
            self.edit_out.setText(folder)

    def _out_dir(self) -> str:
        out = self.edit_out.text().strip()
        if out:
            return out
        if self._files:
            return str(Path(self._files[0]).parent / "已解锁")
        return ""

    # ---------------- 曲库写锁（v3.2.2） ----------------
    def _acquire_write_lock(self) -> bool:
        """开始写输出前取锁；锁被占 / 不可用 → False（调用方零写入中止）。"""
        if self._lock_factory is None:
            return True
        cm = self._lock_factory()
        if not cm.__enter__():
            return False
        self._lock_cm = cm
        return True

    def _release_write_lock(self) -> None:
        """幂等放锁：完成、取消、关闭 / reject 路径都调用。"""
        cm, self._lock_cm = self._lock_cm, None
        if cm is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:  # noqa: BLE001 —— 放锁异常不能盖住收尾
                logger.exception("释放格式解锁写锁失败")

    # ---------------- 执行 ----------------
    def _on_start(self) -> None:
        # 审查修复③：运行中按钮文字是"取消"，但接线仍指向本函数且被
        # _running 守卫吞掉——点取消毫无反应、后台继续写文件。
        # 现把运行中的点击路由到取消（与 reject() 的取消逻辑一致）。
        if self._running:
            self._cancel.set()
            self.status_label.setText("正在取消…")
            self.btn_start.setEnabled(False)
            return
        if self._importing or self._scanning or not self._files:
            return
        out_dir = self._out_dir()
        if not out_dir:
            return
        if not self._acquire_write_lock():
            self.status_label.setText(
                "曲库写锁被占用或不可用，未开始解锁（未写入任何文件）")
            return
        try:
            # 批 4 D1：开跑前清掉上次崩溃残留的解锁临时文件（只按 unlock_ 前缀）
            removed = sweep_unlock_temp_dir(out_dir)
            if removed:
                logger.info("已清理 %d 个历史临时文件（%s）", removed, out_dir)
                self.status_label.setText(f"已清理 {removed} 个历史临时文件")
            target = {0: 'auto', 1: 'flac', 2: 'wav'}[
                self.combo_fmt.currentIndex()]
            self._running = True
            self._cancel.clear()
            self.results = []
            reset_tag_breaker()   # B6：熔断器按批次重置
            self._fetch_tags_wanted = self.check_tags.isChecked()
            self._breaker_notified = False
            self.progress.setVisible(True)
            self.progress.setRange(0, len(self._files))
            self.progress.setValue(0)
            self.btn_start.setText("取消")
            self.btn_add_files.setEnabled(False)
            self.btn_add_folder.setEnabled(False)
            self.btn_clear.setEnabled(False)

            worker = _UnlockWorker(list(self._files), out_dir, target,
                                   self._cancel,
                                   fetch_tags=self.check_tags.isChecked())
            worker.signals.progress.connect(self._on_progress)
            worker.signals.file_progress.connect(self._on_file_progress)
            worker.signals.file_done.connect(self._on_file_done)
            worker.signals.finished.connect(self._on_finished)
            self._pool.start(worker)
        except Exception:
            # 启动失败：回滚运行态并放锁，绝不带着锁或假运行态卡住
            self._running = False
            self._release_write_lock()
            raise

    def _on_progress(self, idx: int, total: int, name: str) -> None:
        self.progress.setValue(idx)
        self.status_label.setText(f"正在解锁 ({idx + 1}/{total}): {name}")

    def _on_file_progress(self, idx: int, done: int, total: int) -> None:
        if total <= 0 or idx >= len(self._files):
            return
        pct = done * 100 // total
        name = Path(self._files[idx]).name
        self.status_label.setText(
            f"正在解锁 ({idx + 1}/{len(self._files)}): {name} — {pct}%")

    def _on_file_done(self, idx: int, result) -> None:
        self.results.append(result)
        # B6：熔断一次性提示（追加为列表尾部的说明行，不占文件索引）
        if (self._fetch_tags_wanted and not self._breaker_notified
                and tag_breaker_tripped()):
            self._breaker_notified = True
            self.list.addItem(
                "⚠ 联网补标签已暂停：连续失败达阈值，本批剩余文件不再联网"
                "补标签（解锁不受影响；网络恢复后可重新解锁补齐）")
        item = self.list.item(idx)
        tag = _FMT_TAG.get(self._fmt_tags.get(result.src, ''), '')
        prefix = f"[{tag}] " if tag else ''
        name = Path(result.src).name
        if result.ok:
            suffix = f"✓ → {Path(result.dst).name}"
            if result.message:  # 有损转无损容器提示
                suffix += f"（{result.message}）"
            item.setText(f"{prefix}{name}  {suffix}")
        else:
            item.setText(f"{prefix}{name}  ✗ {result.message}")

    def _on_finished(self, cancelled: bool) -> None:
        self._running = False
        self._release_write_lock()
        self.progress.setValue(self.progress.maximum())
        ok_cnt = sum(1 for r in self.results if r.ok)
        fail_cnt = len(self.results) - ok_cnt
        state = "已取消，" if cancelled else ""
        self.status_label.setText(
            f"{state}完成：成功 {ok_cnt} 个，失败 {fail_cnt} 个")
        self.btn_start.setText("开始解锁")
        self.btn_start.setEnabled(bool(self._files))
        self.btn_add_files.setEnabled(True)
        self.btn_add_folder.setEnabled(True)
        self.btn_clear.setEnabled(True)

    def reject(self) -> None:
        if self._scanning:
            self._scan_cancel.set()
        if self._running:
            self._cancel.set()
            self.status_label.setText("正在取消…")
        if self._importing:
            self._cancel_import.set()
            self.status_label.setText("正在取消密钥导入…")
        if self._running or self._importing or self._scanning:
            # 必须等线程池排空：池销毁时仍有运行中的 QRunnable 会崩溃
            self._pool.waitForDone(-1)
        # 运行中关闭：排空后立即放锁（幂等；_on_finished 晚到也不会重复放）
        self._release_write_lock()
        super().reject()
