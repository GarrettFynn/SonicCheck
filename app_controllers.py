#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口业务控制器（V20-2，从 main_window 纯搬移，逻辑零改动）

ScanController：扫描启停、worker 回调、进度与汇总（原 MainWindow 的
on_start_scan…_refresh_summary 一段）。
FileOpsController：导出/重命名/去重/还原/歌单/设置/解锁等文件操作
（原 on_export_csv…on_playlist 一段）。

控制器持窗口引用（mw），经 mw 访问 UI 控件与 QSettings——搬移是字面
级的，方法体除 self→mw 外不改动。MainWindow 中的同名方法变成一行
转发（保持对外形状与旧测试兼容）。
"""

import json
import os
import sqlite3
import stat
import threading
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import (QObject, QRunnable, QThreadPool, Qt, QTimer,
                          pyqtSignal, pyqtSlot)
from PyQt6.QtWidgets import (QCheckBox, QFileDialog, QInputDialog,
                             QLineEdit, QMessageBox, QProgressDialog)

from core.ai_advisor import (build_brief_messages, build_duplicate_messages,
                             build_multimodal_verdict_messages,
                             build_naming_messages, build_query_messages,
                             build_verdict_messages, library_stats,
                             naming_cache_key, parse_brief_reply,
                             parse_duplicate_reply, parse_naming_reply,
                             parse_query_reply, parse_verdict_reply,
                             split_grey, verdict_cache_key, brief_cache_key,
                             dupkeep_cache_key, query_cache_key,
                             apply_natural_query)
from core.ai_budget import (ESTIMATE_REPLY_PER_ITEM, describe_payload_text,
                            plan_messages_budget, plan_text_budget,
                            plan_verdict_budget)
from core.ai_client import AIError, chat
from core.ai_config import (AIConfig, DEFAULT_BASE_URL, DEFAULT_MODEL,
                            OLLAMA_BASE_URL, OLLAMA_DEFAULT_MODEL,
                            PROVIDER_OLLAMA, PROVIDER_OPENAI,
                            key_status as ai_key_status,
                            load as load_ai, normalize_provider,
                            save as save_ai)
from core.ai_providers import (profile_from_config as ai_profile_from_config,
                               is_ready as ai_is_ready,
                               supports_vision as ai_supports_vision)
from core import portable_vault as vault_ops
from core.analyzer import ENGINE_VERSION
from core.change_report import BATCH_KIND_LABELS, export_batch_report
from core import receipts as receipt_ops
from core.cockpit import (collect_cockpit, inspect_library,
                          list_query_targets,
                          query_across_libraries,
                          query_across_libraries_filtered)
from core.csv_exporter import (CSV_VERDICT_MODE_LABELS,
                               CSV_VERDICT_MODE_LEGACY,
                               default_csv_name, export_csv)
from core.drm import channel_hint, inspect_drm
from core.deduper import (CLEAR_DIR_NAME, MoveOp,
                          build_quarantine_plan, build_restore_plan,
                          execute_move_plan, find_duplicate_groups,
                          prune_restore_map, record_restore_map)
from core.dupkeep_decisions import (adopt_suggestion, apply_overrides,
                                    build_review_rows, build_suggestion,
                                    ignore_suggestion, undo_suggestion,
                                    validate_suggestion)
from core.decisions import apply_mark_decisions_batch
from core.verdicts import (VERDICT_GROUP_LABELS,
                           VERDICT_KEY_FILTER_LABELS,
                           verdict_matches_filter)
from core.ffmpeg_locator import find_ffmpeg, find_ffprobe
from core.fingerprint import (FINGERPRINT_VERSION, fingerprint_file,
                              fingerprint_matches)
from core.html_report import export_html_report
from core.incremental import (DECISION_REUSE, MTIME_TOL, cache_kwargs, decide,
                              item_from_cache)
from core.cross_dupes import (find_cross_duplicates,
                              is_high_confidence_evidence)
from core.journal import (ACTION_COPY, ACTION_MOVE, ACTION_ORGANIZE,
                          ACTION_RENAME, ACTION_RESTORE, ACTION_TAG_RENAME,
                          ACTION_TAG_WRITE, ACTION_UNDO, ACTION_UNLOCK,
                          build_undo_plan, execute_undo, record_one,
                          record_ops)
from core.fsutil import unique_path
from core.library_db import LibraryDB, to_abs, to_rel
from core.library_registry import (register_library, touch_library,
                                   unregister_library)
from core.manifest import (ManifestError, load_snapshot, manifest_summary,
                         read_manifest, write_manifest, write_manifest_csv)
from core.verifier import format_report, format_summary
from core.marks import (DEFAULT_LOW_SCORE, STATUS_IGNORED, STATUS_KEEP,
                        build_marks, dismiss_marks_of, enrich,
                        group_key_of, pending_marks, prune_stale_file_marks,
                        sync_marks)
from core.organizer import (DEFAULT_TEMPLATE, build_organize_plan,
                            execute_organize_plan, export_m3u8,
                            validate_template)
from core.playlist import copy_matched
from core.scanner import find_audio_files
from core.sentinel import run_sentinel
from core.tag_writer import (FIELD_LABELS, build_write_plan,
                             default_backup_root, execute_write_plan)
from core.quality_marks import POS_SUFFIX
from core.spectrum_png import render_spectrum_png
from core.renamer import (KIND_AUDIO, build_rename_plan, execute_copy_plan,
                          execute_plan)
from core.tag_renamer import (FMT_ARTIST_TITLE, FMT_TITLE_ARTIST,
                              build_tag_rename_plan)
from core.user_paths import (normalize_root, portable_config_dir,
                             portable_root)
from core import write_ops
from core.wlock import LockBusy, LockUnavailable, library_write_lock
from models.result_item import (STATUS_ANALYZING, STATUS_DONE, STATUS_DRM,
                                STATUS_ERROR, ResultItem)
from threads.scan_manager import ScanManager
from widgets.compare_dialog import MODE_COMPARE, MODE_DEDUPE, CompareDialog
from widgets.cockpit_dialog import CockpitDialog
from widgets.cross_dup_dialog import CrossDupDialog
from widgets.detail_dialog import DetailDialog
from widgets.marks_dialog import MarksDialog
from widgets.organize_dialog import OrganizePreviewDialog
from widgets.player_open import open_local_track
from widgets.rename_dialog import RenameDialog
from widgets.settings_dialog import SettingsDialog
from widgets.suggestion_review_dialog import SuggestionReviewDialog
from widgets.result_style import verdict_for
from widgets.tag_write_dialog import TagWriteDialog, TagWritePreviewDialog
from widgets.unlock_dialog import UnlockDialog

# 日志里的操作名 → journal 动作（改名两条流程共用 _run_rename_plan）
_JOURNAL_BY_NAME = {"重命名": ACTION_RENAME, "标签改名": ACTION_TAG_RENAME}


class _GuiWriteLock:
    """GUI 写入口的曲库写锁包装（v3.2.0 Step 5 / BL-003）。

    与 CLI ``apply`` / ``undo`` 共用 ``core.wlock.library_write_lock``，
    同一曲库同一时刻只允许一个写者：

    - 拿不到锁（别的写者占用）→ 日志 + 弹窗提示，``__enter__`` 返回 False，
      调用方**零写入**退出；
    - 锁机制不可用（非 Windows / 锁目录建不了）→ 同样拒绝，**绝不静默降级
      成无锁写**；
    - 曲库根为空 → 拒绝（没有可锁的根）。

    用法::

        with self._write_lock(root, "重命名") as locked:
            if not locked:
                return
            ...  # 写文件 + 记账

    注意：同进程内第二个句柄也会 ``EACCES``，**不要嵌套取锁**（确认对话框
    一律放在锁外，避免用户思考期间挡住别的写者）。
    """

    def __init__(self, owner, root, action: str):
        self._owner = owner
        self._root = str(root or "")
        self._action = str(action or "写操作")
        self._cm = None

    def __enter__(self) -> bool:
        if not self._root:
            self._refuse("曲库文件夹为空，无法加写锁，已取消本次操作")
            return False
        try:
            cm = library_write_lock(self._root,
                                    command=f"GUI {self._action}")
            cm.__enter__()
        except LockBusy as exc:
            holder = dict(getattr(exc, "holder", {}) or {})
            who = ""
            if holder.get("command"):
                who = f"（{holder.get('command')}，pid={holder.get('pid')}）"
            self._refuse(f"曲库正在被另一个写操作占用{who}，"
                         f"本次{self._action}已取消，未改动任何文件")
            return False
        except LockUnavailable as exc:
            self._refuse(f"曲库写锁不可用（{exc}），"
                         f"本次{self._action}已取消，未改动任何文件")
            return False
        except Exception as exc:  # noqa: BLE001 —— 锁层异常一律拒绝，不降级
            self._refuse(f"曲库写锁异常（{exc}），"
                         f"本次{self._action}已取消，未改动任何文件")
            return False
        self._cm = cm
        return True

    def __exit__(self, exc_type, exc, tb) -> bool:
        cm, self._cm = self._cm, None
        if cm is not None:
            cm.__exit__(exc_type, exc, tb)
        return False

    def _refuse(self, message: str) -> None:
        mw = self._owner.mw
        mw.log_panel.log_error(message)
        QMessageBox.warning(mw, f"{self._action}未执行", message)


class _FpSignals(QObject):
    progress = pyqtSignal(int, int)
    done = pyqtSignal(dict, dict)   # fps, fresh（本次新采集的，主线程写回库）


class _FingerprintWorker(QRunnable):
    """后台批量计算 chromaprint 指纹（V14-2b）

    批 1c：优先复用曲库状态库里的指纹缓存（size+mtime+版本一致即命中，
    零 ffmpeg）；新采集的指纹不在后台写库，交给主线程落盘——避免两个
    连接在后台线程抢写。
    """

    def __init__(self, paths: list, cancel: threading.Event,
                 db_path: str = None, root: str = None):
        super().__init__()
        self.paths = paths
        self.cancel = cancel
        self.db_path = db_path
        self.root = root
        self.signals = _FpSignals()

    def _open_cache(self):
        if not self.db_path:
            return None
        try:
            conn = sqlite3.connect(self.db_path, timeout=30)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error:
            return None

    def _cached(self, conn, path: str, size: int, mtime: float):
        """库里的指纹能否复用（须与被采集时的文件版本一致）"""
        if conn is None or not self.root or not size:
            return None
        rel = to_rel(self.root, path)
        if not rel:
            return None
        try:
            row = conn.execute(
                "SELECT fingerprint, fp_size, fp_mtime, fp_version"
                " FROM tracks WHERE rel_path=?", (rel,)).fetchone()
        except sqlite3.Error:
            return None
        if (row is None or not row["fingerprint"]
                or int(row["fp_size"]) != size
                or abs(float(row["fp_mtime"]) - mtime) > 1e-6
                or int(row["fp_version"]) != FINGERPRINT_VERSION):
            return None
        return bytes(row["fingerprint"])

    def run(self) -> None:
        fps: dict = {}
        fresh: dict = {}          # path -> (fp, size, mtime)
        total = len(self.paths)
        conn = self._open_cache()
        try:
            for i, p in enumerate(self.paths):
                if self.cancel.is_set():
                    break
                try:
                    st = os.stat(p)
                    size, mtime = int(st.st_size), round(float(st.st_mtime), 6)
                except OSError:
                    size, mtime = 0, 0.0
                cached = self._cached(conn, p, size, mtime)
                if cached is not None:
                    fps[p] = cached
                else:
                    fp = fingerprint_file(p, cancel_check=self.cancel.is_set)
                    fps[p] = fp
                    if fp and size:
                        fresh[p] = (fp, size, mtime)
                self.signals.progress.emit(i + 1, total)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
        self.signals.done.emit(fps, fresh)


class _MatchSignals(QObject):
    progress = pyqtSignal(int, int)
    done = pyqtSignal(dict)


class _MatchWorker(QRunnable):
    """后台声纹比对（批 1c）：候选生成 + 滑移精算。

    比对是万首库卡死 UI 的元凶（v2.0.2 遗留缺陷）——主线程只拿结果分组。
    """

    def __init__(self, fingerprints: dict, durations: dict,
                 cancel: threading.Event):
        super().__init__()
        self.fingerprints = fingerprints
        self.durations = durations
        self.cancel = cancel
        self.signals = _MatchSignals()

    def run(self) -> None:
        matches = fingerprint_matches(
            self.fingerprints, self.durations,
            progress_cb=lambda k, total: self.signals.progress.emit(k, total),
            cancel_check=self.cancel.is_set)
        self.signals.done.emit(matches)


class _EnumSignals(QObject):
    # files, skipped_dirs, cancelled, error_message
    done = pyqtSignal(list, int, bool, str)


class _AISignals(QObject):
    progress = pyqtSignal(int, int)
    done = pyqtSignal(list)        # [(ok, content_or_error, usage)]


class _AIWorker(QRunnable):
    """后台批量调用 AI（批 2）：网络请求绝不在主线程。

    单批失败不影响其他批次，失败原因随结果返回；调用方负责降级——
    AI 不可用时工具必须照常能用。
    """

    def __init__(self, cfg, batches: list, cancel: threading.Event):
        super().__init__()
        self.cfg = cfg
        self.batches = batches      # [messages, ...]
        self.cancel = cancel
        self.signals = _AISignals()

    def run(self) -> None:
        out: list = []
        for i, msgs in enumerate(self.batches):
            if self.cancel.is_set():
                break
            try:
                resp = chat(self.cfg, msgs)
                out.append((True, resp["content"], resp.get("usage") or {}))
            except AIError as exc:
                out.append((False, str(exc), {}))
            except Exception as exc:
                out.append((False, f"AI 调用异常: {exc}", {}))
            self.signals.progress.emit(i + 1, len(self.batches))
        self.signals.done.emit(out)


class _ProgressRelay(QObject):
    """把后台 worker 的进度信号排队回到主线程回调（v3.0-5）。"""

    def __init__(self, callback, parent=None):
        super().__init__(parent)
        self._callback = callback

    @pyqtSlot(int, int, str)
    def on_progress(self, done: int, total: int, stage: str) -> None:
        try:
            self._callback(int(done), int(total), str(stage or ""))
        except Exception:
            pass


class _CrossQuerySignals(QObject):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(dict)


class _CrossQueryWorker(QRunnable):
    """跨库本地只读筛选（v2.5.0）：独立线程 + 只读 SQLite 连接。

    过滤逻辑在 core.cockpit.query_across_libraries_filtered 内，只读各库
    library.db；结果经信号回主线程后才由对话框填表。取消用 Event。
    """

    def __init__(self, filters: dict, extra_roots=None,
                 cancel: threading.Event = None, registry_path=None):
        super().__init__()
        self.filters = dict(filters) if isinstance(filters, dict) else {}
        self.extra_roots = list(extra_roots or [])
        self.cancel = cancel or threading.Event()
        self.registry_path = registry_path
        self.signals = _CrossQuerySignals()

    def run(self) -> None:
        try:
            res = query_across_libraries_filtered(
                self.filters,
                registry_path=self.registry_path,
                extra_roots=self.extra_roots,
                cancel_check=self.cancel.is_set,
                progress_cb=lambda k, n: self.signals.progress.emit(
                    k, n, "read"))
        except Exception as exc:
            res = {
                "error": str(exc),
                "filters": self.filters,
                "results": [], "searched": [], "offline": [],
                "unscanned": [], "errors": [], "truncated": False,
                "total_tracks": 0, "skipped_bad_json": 0,
                "cancelled": self.cancel.is_set(),
                "partial": False, "limit_notes": [], "limit": 100,
            }
        self.signals.done.emit(res)


class _CrossDupSignals(QObject):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(list, dict)     # groups, meta


class _CrossDupWorker(QRunnable):
    """跨库重复候选发现（v2.5.0）：后台只读各在线曲库状态库缓存。

    结果（groups, meta）经信号回主线程后由 CrossDupDialog 展示；取消用
    threading.Event。不写库、不移动文件、不计算全量 hash/声纹。
    """

    def __init__(self, extra_roots=None, cancel: threading.Event = None,
                 registry_path=None):
        super().__init__()
        self.extra_roots = list(extra_roots or [])
        self.cancel = cancel or threading.Event()
        self.registry_path = registry_path
        self.signals = _CrossDupSignals()

    def run(self) -> None:
        try:
            groups, meta = find_cross_duplicates(
                registry_path=self.registry_path,
                extra_roots=self.extra_roots,
                cancel_check=self.cancel.is_set,
                progress_cb=lambda stage, k, n: self.signals.progress.emit(
                    k, n, stage))
        except Exception as exc:
            groups, meta = [], {
                "error": str(exc), "cancelled": self.cancel.is_set()}
        self.signals.done.emit(list(groups or []), dict(meta or {}))


class _EnumWorker(QRunnable):
    """后台递归枚举音频文件（审查修复⑨：万级曲库 rglob 曾在 UI 线程假死）"""

    def __init__(self, root: str):
        super().__init__()
        self.root = root
        self.signals = _EnumSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        if self._cancel.is_set():
            self.signals.done.emit([], 0, True, "")
            return
        try:
            files, skipped = find_audio_files(self.root)
        except Exception as exc:  # noqa: BLE001 - 枚举失败必须回主线程复位 UI
            cancelled = self._cancel.is_set()
            self.signals.done.emit(
                [], 0, cancelled, "" if cancelled else str(exc) or "未知错误")
            return
        cancelled = self._cancel.is_set()
        self.signals.done.emit(
            [] if cancelled else files, skipped, cancelled, "")


class _ManifestSignals(QObject):
    progress = pyqtSignal(int, int)
    done = pyqtSignal(dict, dict)   # manifest, fresh（hash 缓存，主线程回写）


class _ManifestWorker(QRunnable):
    """后台计算全文件 hash（批 3）

    100GB 曲库顺序读约 200s——绝不能在主线程算。后台线程只做纯计算，
    hash 缓存由主线程回写（写库只在主线程，与批 1c 声纹同一套路）。
    """

    def __init__(self, snapshot: dict, root: str, cancel: threading.Event):
        super().__init__()
        self.snapshot = snapshot
        self.root = root
        self.cancel = cancel
        self.signals = _ManifestSignals()

    def run(self) -> None:
        from core.manifest import collect_manifest
        manifest, fresh = collect_manifest(
            self.snapshot, self.root,
            progress_cb=lambda k, n: self.signals.progress.emit(k, n),
            cancel_check=self.cancel.is_set)
        self.signals.done.emit(manifest, fresh)


class _VerifySignals(QObject):
    progress = pyqtSignal(int, int)
    done = pyqtSignal(dict)


class _VerifyWorker(QRunnable):
    """后台校验目标介质（批 3；只读，绝不碰目标目录里的文件）"""

    def __init__(self, manifest: dict, target: str, cancel: threading.Event):
        super().__init__()
        self.manifest = manifest
        self.target = target
        self.cancel = cancel
        self.signals = _VerifySignals()

    def run(self) -> None:
        from core.verifier import verify
        result = verify(
            self.manifest, self.target,
            progress_cb=lambda k, n: self.signals.progress.emit(k, n),
            cancel_check=self.cancel.is_set)
        self.signals.done.emit(result)


class ScanController(QObject):
    """扫描启停与回调（原 MainWindow.on_start_scan 一段，字面搬移）"""

    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self._enumerating = False
        self._enum_worker = None
        self._enum_gen = 0
        self._scan_batch_id = 0   # 本次扫描的批次号（曲库状态库）

    # ---- 属性转发（窗口代码习惯 mw.scan.xxx） ----
    @property
    def manager(self) -> ScanManager:
        return self.mw._scan_manager

    def on_select_folder(self) -> None:
        mw = self.mw
        folder = QFileDialog.getExistingDirectory(
            mw, "选择音乐文件夹", mw._current_folder or "")
        if folder:
            mw.set_folder(folder)

    def on_start_scan(self) -> None:
        mw = self.mw
        if not mw._current_folder:
            mw.log_panel.log("尚未选择文件夹，无法开始扫描")
            return
        if mw._scan_manager.is_running or self._enumerating:
            return  # 扫描/枚举中重复点击（左栏已锁定，双保险）
        if not find_ffmpeg() or not find_ffprobe():
            # M4 前置防护：宁可拒绝扫描，也不让整批文件全进 error 行
            mw.log_panel.log_error(
                "未找到 ffmpeg/ffprobe，无法扫描：请确认 resources/ffmpeg/ "
                "内置或系统 PATH 可用后重启程序")
            return

        # 审查修复⑨：目录枚举移入后台（万级曲库在 UI 线程 rglob 会假死）
        self._enumerating = True
        mw.left_panel.set_scanning(True)
        mw.progress.reset()
        mw.progress.set_current_file("正在清点文件…")
        self._enum_gen += 1
        gen = self._enum_gen
        self._enum_worker = _EnumWorker(mw._current_folder)
        self._enum_worker.signals.done.connect(
            lambda files, skipped, cancelled, err, g=gen:
            self._on_files_enumerated(files, skipped, cancelled, g, err))
        QThreadPool.globalInstance().start(self._enum_worker)

    def _on_files_enumerated(self, files: list, skipped_dirs: int,
                             cancelled: bool = False, gen=None,
                             error: str = "") -> None:
        mw = self.mw
        if cancelled or (gen is not None and gen != self._enum_gen):
            return
        self._enumerating = False
        self._enum_worker = None
        if error:
            mw.left_panel.set_scanning(False)
            # R3 P2-A：重扫异常时也先清空上一轮旧行/结果与动作，避免旧数据留在
            # 错误覆盖层下面仍可被导出/重命名。
            mw.result_table.clear_rows()
            mw._results.clear()
            mw.progress.reset()
            mw.summary_bar.reset()
            mw._last_scan_stopped = False
            mw.result_table.set_actions_enabled(False)
            mw.result_table.set_restore_enabled(False)
            mw.log_panel.log_error(f"清点文件夹失败: {error}")
            mw.result_table.set_view_state(
                "error", title="无法读取文件夹",
                hint=f"清点文件失败：{error}",
                icon_name="alert", action_text="重新选择文件夹",
                action="choose_folder")
            return
        if skipped_dirs > 0:
            mw.log_panel.log_error(
                f"有 {skipped_dirs} 个子文件夹无法访问（权限不足或已损坏），已跳过")
        # ⑦-8：重复开始 = 清空重扫；空目录也必须先清掉旧结果，
        # 否则移空文件夹后重扫仍残留上次的行与汇总。
        mw.result_table.clear_rows()
        mw._results.clear()
        mw.progress.reset()
        mw.summary_bar.reset()
        mw._last_scan_stopped = False
        mw.result_table.set_actions_enabled(False)
        if not files:
            mw.left_panel.set_scanning(False)
            mw.progress.set_current_file("—")
            mw.log_panel.log("该文件夹（含子文件夹）中没有找到音频文件")
            mw.result_table.set_view_state(
                "empty", title="没有找到音频文件",
                hint="该文件夹（含子文件夹）中没有可扫描的音频，请选择其他文件夹。",
                icon_name="search", action_text="重新选择文件夹",
                action="choose_folder")
            return

        # v2.2.0 D：先识别 DRM 文件（只读鉴定，不进入 analyzer 判定）
        drm_map = {}
        analyze_files = []
        for fp in files:
            info = inspect_drm(fp)
            if info.is_drm:
                drm_map[fp] = info
            else:
                analyze_files.append(fp)

        for fp in files:
            p = Path(fp)
            if fp in drm_map:
                info = drm_map[fp]
                item = ResultItem(
                    filename=p.name, stem=p.stem, filepath=fp,
                    status=STATUS_DRM, error_message=info.reason,
                    detail={'drm_reason': info.reason,
                            'drm_hint': channel_hint(),
                            'meta': {'filename': p.name,
                                     'format': (info.ext or p.suffix)
                                     .lstrip('.').upper()}})
                mw._results[fp] = item
                mw.result_table.add_row(item)
            else:
                mw.result_table.add_row(ResultItem(
                    filename=p.name, stem=p.stem, filepath=fp))
        if drm_map:
            mw.log_panel.log(
                f"DRM 保护：发现 {len(drm_map)} 个受保护文件，需官方 App 播放，"
                "不参与真伪判定与评分")
            for fp in drm_map:
                mw.log_panel.log(
                    f"  DRM: {Path(fp).name} ← {drm_map[fp].reason}")

        # v2.1 批 0：曲库状态库——命中缓存的文件零 ffmpeg（增量扫描）
        cache = self._lookup_cache(analyze_files)

        mw.left_panel.set_scanning(True)
        mw.result_table.set_restore_enabled(False)
        if not analyze_files:
            mw.progress.set_current_file("—")
            mw.log_panel.log("没有可分析的普通音频（均为 DRM 保护文件）")
            self.on_scan_finished(False)
            return
        mw.progress.set_progress(0, len(analyze_files))
        mw._scan_manager.start(analyze_files,
                               mw.left_panel.thread_count,
                               mw.left_panel.analyze_seconds,
                               cache)

    # ---------------- 曲库状态库（v2.1 批 0） ----------------
    def _lookup_cache(self, files: list) -> dict:
        """查 tracks 表，返回 {filepath: 行}——命中项的 worker 不跑 ffmpeg。

        库不可用时返回空 dict：退化为 v2.0 的全量扫描，绝不阻塞主流程。
        """
        mw = self.mw
        db = mw._open_library()
        self._scan_batch_id = 0
        if db is None:
            return {}
        try:
            self._scan_batch_id = db.begin_batch("scan")
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"曲库状态库不可用（本次不写缓存）: {exc}")
            return {}

        seconds = mw.left_panel.analyze_seconds
        cache: dict = {}
        for fp in files:
            rel = to_rel(db.root, fp)
            if not rel:
                continue
            try:
                row = db.get_track(rel)
                decision, _why, patch = decide(fp, row, ENGINE_VERSION, seconds)
                if decision != DECISION_REUSE:
                    continue
                cache[fp] = row
                if patch.get("mtime") is not None:
                    db.touch_track(rel, patch["mtime"])
            except sqlite3.Error:
                continue
        return cache

    def _save_to_library(self, item: ResultItem) -> None:
        """新分析结果写入 tracks（缓存命中项不写，省一次无谓 IO）"""
        mw = self.mw
        db = mw._library
        if db is None or item.file_size <= 0:
            return
        rel = to_rel(db.root, item.filepath)
        if not rel:
            return
        try:
            db.upsert_track(
                rel_path=rel, size=item.file_size, mtime=item.file_mtime,
                quick_hash=item.quick_hash, engine_version=ENGINE_VERSION,
                analyze_seconds=mw.left_panel.analyze_seconds,
                **cache_kwargs(item.detail))
        except (sqlite3.Error, OSError) as exc:
            mw.log_panel.log_error(f"写入曲库状态库失败: {exc}")

    def on_stop_scan(self) -> None:
        mw = self.mw
        if self._enumerating:
            # 清点阶段尚未进入 ScanManager：取消本轮枚举并立即恢复 UI，
            # 稍后返回的枚举结果按代次丢弃。
            self._enum_gen += 1
            worker = self._enum_worker
            if worker is not None:
                worker.cancel()
            self._enum_worker = None
            self._enumerating = False
            mw.left_panel.set_scanning(False)
            mw.progress.reset()
            mw.log_panel.log("已取消扫描（清点文件阶段）")
            return
        mw._scan_manager.stop()

    def on_file_started(self, filepath: str) -> None:
        mw = self.mw
        mw.progress.set_current_file(Path(filepath).name)
        mw.result_table.update_row_by_path(filepath, ResultItem(
            filename=Path(filepath).name, stem=Path(filepath).stem,
            filepath=filepath, status=STATUS_ANALYZING))

    def on_file_done(self, item: ResultItem) -> None:
        mw = self.mw
        mw._results[item.filepath] = item
        mw.result_table.update_row_by_path(item.filepath, item)
        if item.status == STATUS_DONE:
            if not item.from_cache:
                self._save_to_library(item)
            kind = verdict_for(item)[0]
            mw.log_panel.log(f"{item.filename} → {kind}，评分 {item.score}")
        else:
            mw.log_panel.log(f"❌ {item.filename} 分析失败: {item.error_message}")
        mw._refresh_summary()

    def on_progress(self, done: int, total: int) -> None:
        self.mw.progress.set_progress(done, total)

    def on_scan_finished(self, stopped: bool) -> None:
        mw = self.mw
        mw.left_panel.set_scanning(False)
        mw.progress.set_current_file("—")
        # B1：退出批量模式（v2.0 已是空实现，保留调用点）
        mw.result_table.end_update()
        # 审查修复⑤：新灌入的行按当前表头指示器重排——否则箭头与实际
        # 顺序不一致，用户按"最差在最前"读表会读错
        mw.result_table.apply_current_sort()
        # 停止时把「等待/分析中…」的行统一标记为已取消，不再悬挂
        cancelled_rows = mw.result_table.mark_unfinished_cancelled() \
            if stopped else 0
        done_items = [i for i in mw._results.values()
                      if i.status == STATUS_DONE]
        drm_cnt = sum(1 for i in mw._results.values()
                      if i.status == STATUS_DRM)
        err_cnt = sum(1 for i in mw._results.values()
                      if i.status == STATUS_ERROR)
        mw._last_scan_stopped = bool(stopped)
        if stopped:
            processed = len(done_items) + err_cnt
            mw.progress.set_stopped(processed,
                                    processed + cancelled_rows)
        mw._refresh_summary()
        mw._refresh_restore_enabled()
        # M3：有分析成功的结果才可用导出/重命名
        mw.result_table.set_actions_enabled(len(done_items) > 0)
        # M4：结束汇总日志（自然完成与停止都给出明细）
        counts: dict[str, int] = {}
        for i in done_items:
            label = verdict_for(i)[0]
            counts[label] = counts.get(label, 0) + 1
        parts = [f"真无损 {counts.get('真无损', 0)} 首"]
        for label in ("疑似升频", "假无损", "有损转码"):
            if counts.get(label):
                parts.append(f"{label} {counts[label]} 首")
        detail = ("，".join(parts)
                  + (f"，DRM 保护 {drm_cnt} 首" if drm_cnt else "")
                  + f"，失败 {err_cnt} 首")
        if stopped:
            suffix = f"，{cancelled_rows} 首已取消" if cancelled_rows else ""
            mw.log_panel.log(f"扫描已停止，已出结果 {len(done_items)} 首"
                             f"（{detail}{suffix}），结果保留在表格中")
        else:
            mw.log_panel.log(f"扫描完成：共 {len(done_items)} 首（{detail}）")

        # v2.1 批 0：收尾批次 + 增量统计
        db = mw._library
        if db is not None and self._scan_batch_id:
            cached = sum(1 for i in mw._results.values() if i.from_cache)
            try:
                db.end_batch(
                    self._scan_batch_id,
                    f"共 {len(mw._results)} 首，缓存命中 {cached} 首")
            except sqlite3.Error:
                pass
            if cached:
                mw.log_panel.log(
                    f"曲库状态库：{cached} 首命中缓存（未重跑分析），"
                    f"{len(done_items) - cached} 首为本次新分析并已入库")
            elif done_items:
                mw.log_panel.log(f"曲库状态库：{len(done_items)} 首已入库")

        # v2.3.0 C：扫描过（库已打开）就自动登记进多盘注册表，失败静默
        if db is not None and mw._current_folder:
            try:
                register_library(mw._current_folder)
            except Exception:
                pass

        # 批 1：扫描后刷新文件级标记（假无损/疑似升频/低分，O(n)）。
        # 重复组不在这里算——那要 O(n²) 签名比对，留到用户主动打开
        # 「待处理队列」时按需计算，不拖慢每次扫描。
        if db is not None:
            try:
                stats = self.refresh_marks(db, with_groups=False)
                pending = db.count_marks("pending")
                stale_note = (f"，清理失效 {stats['stale_removed']} 条"
                              if stats.get("stale_removed") else "")
                mw.log_panel.log(
                    f"标记：新增 {stats['new']} 条{stale_note}，当前待处理 {pending} 条"
                    + ("（可点「待处理队列」处置）" if pending else ""))
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"标记生成失败: {exc}")

    # ---------------- 标记（批 1） ----------------
    def refresh_marks(self, db, with_groups: bool = False) -> dict:
        """把当前扫描结果同步成标记，并刷新表格标记列。

        with_groups=True 时顺带算重复组（不带声纹，纯内存）——只在用户
        主动打开待处理队列时做。已人工决定的标记不会被覆盖（决策记忆）。
        """
        mw = self.mw
        items = list(mw._results.values())
        groups = find_duplicate_groups(items) if with_groups else None
        if groups:
            # v2.4：把已采用的保留项决策套回当前组再生成标记
            try:
                apply_overrides(db, groups)
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取保留项决策失败: {exc}")
        threshold = float(mw._settings.value(
            "settings/low_score_threshold", DEFAULT_LOW_SCORE))
        marks = build_marks(items, db.root, groups=groups,
                            low_score_threshold=threshold)
        stats = sync_marks(db, marks)
        stats["stale_removed"] = prune_stale_file_marks(db, items, marks)
        db.prune_marks()   # 清掉已不在曲库里的孤儿标记
        mw.result_table.set_marks(enrich(db, db.list_marks()))
        return stats



class FileOpsController(QObject):
    """文件操作（原 MainWindow.on_export_csv 一段，字面搬移）"""

    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self._fp_cancel = threading.Event()
        self._fp_dlg = None
        self._match_cancel = threading.Event()   # 批 1c：后台比对
        self._match_dlg = None
        self._ai_cancel = threading.Event()      # 批 2：后台 AI 请求
        self._manifest_cancel = threading.Event()  # 批 3：后台算 hash
        self._manifest_dlg = None
        self._verify_cancel = threading.Event()    # 批 3：后台校验
        self._verify_dlg = None
        # v2.2.0 B：新歌哨兵定时轮询（默认关闭，整理菜单手动开关）
        self._sentinel_timer = QTimer(self)
        self._sentinel_timer.setInterval(5 * 60 * 1000)
        self._sentinel_timer.timeout.connect(self._sentinel_tick)
        # v3.0.2（批 10 v3.0-2）：非模态工作台窗口与后台任务状态
        self._workbench = None
        self._workbench_alive = {"open": True}
        self._workbench_ai_state = {"workers": [], "cancel": None}
        self._workbench_dup_state = {
            "workers": [], "cancel": None, "running": False, "alive": True}
        # v3.0.3（批 10 v3.0-3）：凭据保险箱只在本会话内存持有口令/key
        self._vault_password = None
        self._vault_key = None
        if hasattr(mw, "folder_changed"):
            mw.folder_changed.connect(self._on_workbench_folder_changed)

    # ---------------- 变更记账（v2.1 批 0） ----------------
    def _begin(self, db, kind: str) -> int:
        """开一个批次；库不可用返回 0（后续记账全部跳过，不阻塞操作）"""
        if db is None:
            return 0
        try:
            return db.begin_batch(kind)
        except sqlite3.Error as exc:
            self.mw.log_panel.log_error(f"曲库状态库不可用（本次操作不记账）: {exc}")
            return 0

    def _record(self, db, batch_id: int, action: str, results: list) -> None:
        if db is None or not batch_id:
            return
        try:
            record_ops(db, batch_id, action, results)
        except sqlite3.Error as exc:
            self.mw.log_panel.log_error(f"变更记账失败: {exc}")

    def _end(self, db, batch_id: int, summary: str) -> None:
        if db is None or not batch_id:
            return
        try:
            db.end_batch(batch_id, summary)
        except sqlite3.Error:
            pass

    # ---------------- 曲库写锁（v3.2.0 Step 5 / BL-003） ----------------
    def _write_root(self) -> str:
        """写锁与计划 root 的口径：当前曲库文件夹（与状态库同根）。"""
        return str(self.mw._current_folder or "")

    def _write_lock(self, root: str, action: str) -> _GuiWriteLock:
        """GUI 写入口统一加锁（详见 ``_GuiWriteLock``）。"""
        return _GuiWriteLock(self, root, action)

    def _write_settings(self) -> dict:
        """给服务层 ``plan_*`` 的设置快照（取本进程现行口径，不读注册表）。

        GUI 的安全模式已由各入口先按 ``mw.safe_mode_on`` 判定并拒绝；标记配置
        取 ``core.quality_marks.get_config()``（即 GUI 当前生效值）。带上它可以
        避免 offscreen / 隔离 QSettings 的测试环境去读真实注册表。
        """
        from core.quality_marks import get_config
        cfg = dict(get_config() or {})
        return {
            "safe": bool(self.mw.safe_mode_on),
            "marks": {"true": str(cfg.get("mark_true") or ""),
                      "fake": str(cfg.get("mark_fake") or ""),
                      "position": str(cfg.get("position") or "")},
            "source": "gui", "path": "", "error": "",
            "safe_present": False, "marks_present": False,
        }

    # ---------------- 操作范围选择（M4.6；BL-008 Step 2 / M-1） ----------------
    def _pick_scope(self, title: str, allow_fake_filter: bool = False,
                    allow_true_filter: bool = False):
        mw = self.mw
        sel_paths = mw.result_table.selected_paths()
        sel_items = [mw._results[p] for p in sel_paths
                     if p in mw._results]
        if not sel_items and not allow_fake_filter and not allow_true_filter:
            return list(mw._results.values())

        box = QMessageBox(mw)
        box.setWindowTitle(title)
        box.setText("本次操作作用于哪些文件？")
        btn_all = box.addButton("全部文件",
                                QMessageBox.ButtonRole.AcceptRole)
        btn_sel = box.addButton(f"仅选中行（{len(sel_items)}）",
                                QMessageBox.ButtonRole.AcceptRole) \
            if sel_items else None
        # BL-008 Step 2：导出范围与表格同源谓词（两侧聚合 + 四个六态精确项），
        # 一律按 verdict_key(item) 判定；旧「仅真无损」的 not is_fake 已废弃
        # （它会混入 DRM / error / 未完成行，见 M-1）。
        scope_buttons = []
        if allow_true_filter or allow_fake_filter:
            if allow_true_filter:
                scope_buttons.append(
                    (VERDICT_GROUP_LABELS["true_side"], "true_side"))
            if allow_fake_filter:
                scope_buttons.append(
                    (VERDICT_GROUP_LABELS["fake_side"], "fake_side"))
            for key, label in VERDICT_KEY_FILTER_LABELS:
                if key in ("true_lossless", "suspected_upscale") \
                        and not allow_true_filter:
                    continue
                if key in ("fake_lossless", "lossy_transcode") \
                        and not allow_fake_filter:
                    continue
                scope_buttons.append((label, key))
        btn_specs = []
        for label, spec in scope_buttons:
            btn = box.addButton(label, QMessageBox.ButtonRole.AcceptRole)
            btn_specs.append((btn, spec))
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_all:
            return list(mw._results.values())
        if btn_sel is not None and clicked is btn_sel:
            return sel_items
        for btn, spec in btn_specs:
            if clicked is btn:
                return [i for i in mw._results.values()
                        if verdict_matches_filter(i, spec)]
        return None

    # ---------------- 导出 ----------------
    def on_export_csv(self) -> None:
        mw = self.mw
        items = self._pick_scope("导出 CSV", allow_fake_filter=True,
                                 allow_true_filter=True)
        if not items:
            if items is not None:
                mw.log_panel.log("所选范围没有文件")
            return
        if not any(i.status == STATUS_DONE for i in items):
            mw.log_panel.log("所选范围没有可导出的分析结果")
            return
        # BL-008 Step 3（M-6）：导出模式二选一，默认旧版兼容（旧列＋旧行集合）。
        mode_labels = [label for _mode, label in CSV_VERDICT_MODE_LABELS]
        mode_choice, mode_ok = QInputDialog.getItem(
            mw, "导出 CSV", "导出模式：", mode_labels, 0, False)
        if not mode_ok:
            return
        verdict_csv = CSV_VERDICT_MODE_LEGACY
        for mode_value, mode_label in CSV_VERDICT_MODE_LABELS:
            if mode_choice == mode_label:
                verdict_csv = mode_value
                break
        default = str(Path(mw._current_folder or str(Path.home()))
                      / default_csv_name())
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出 CSV", default, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            rows = export_csv(items, path, verdict_csv=verdict_csv)
        except OSError as exc:
            mw.log_panel.log_error(f"CSV 导出失败: {exc}")
            return
        mw.log_panel.log(f"CSV 已导出（{rows} 行）: {path}")

    def on_report(self) -> None:
        """V13-5：导出 HTML 报告（决策点②：默认仅假无损出证据卡）"""
        mw = self.mw
        items = self._pick_scope("导出报告", allow_fake_filter=True,
                                 allow_true_filter=True)
        if not items:
            if items is not None:
                mw.log_panel.log("所选范围没有文件")
            return
        if not any(i.status == STATUS_DONE for i in items):
            mw.log_panel.log("所选范围没有可导出的分析结果")
            return
        default = str(Path(mw._current_folder or str(Path.home()))
                      / f"SonicCheck报告_{datetime.now():%Y%m%d_%H%M}.html")
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出 HTML 报告", default, "HTML 文件 (*.html)")
        if not path:
            return
        try:
            rows = export_html_report(items, mw._current_folder, path)
        except OSError as exc:
            mw.log_panel.log_error(f"HTML 报告导出失败: {exc}")
            return
        mw.log_panel.log(f"HTML 报告已导出（{rows} 行）: {path}")

    # ---------------- 设置 / 指南 / 解锁 ----------------
    def lock_ai_vault(self) -> None:
        """清空本会话内存中的保险箱口令/API Key（退出或关闭保险箱时）。"""
        self._vault_password = None
        self._vault_key = None

    def _load_ai_cfg(self):
        """读 AI 配置；若本会话已解锁保险箱且配置无 key，则叠加内存 key。"""
        cfg = load_ai()
        if not getattr(cfg, "api_key", "") and self._vault_key:
            cfg.api_key = self._vault_key
        return cfg

    def _test_ai_connection(self, fields: dict) -> tuple:
        """设置面板「测试连接」：用当前表单值发一条最小请求（不保存设置）。

        不记录请求头/API Key；返回 (ok, 用户可读消息)，绝不把 key 拼进消息。
        """
        base_cfg = self._load_ai_cfg()
        f = fields if isinstance(fields, dict) else {}
        provider = normalize_provider(
            f.get("provider_type", getattr(base_cfg, "provider_type", "")))
        default_url = (OLLAMA_BASE_URL if provider == PROVIDER_OLLAMA
                       else DEFAULT_BASE_URL)
        default_model = (OLLAMA_DEFAULT_MODEL if provider == PROVIDER_OLLAMA
                         else DEFAULT_MODEL)
        base_url = str(f.get("base_url") or "").strip() or default_url
        model = str(f.get("model") or "").strip() or default_model
        api_key = str(f.get("api_key") or "")
        if not api_key:
            api_key = str(getattr(base_cfg, "api_key", "") or "")
        try:
            timeout = int(getattr(base_cfg, "timeout", 60) or 60)
        except (TypeError, ValueError):
            timeout = 60
        cfg = AIConfig(
            base_url=base_url, model=model, api_key=api_key,
            timeout=max(1, min(timeout, 15)),
            provider_type=provider, enabled=True,
            capabilities={"vision": bool(f.get("vision", True))})
        if not ai_is_ready(cfg):
            if provider == PROVIDER_OLLAMA:
                return False, "请先填写接口地址"
            return False, "请先填写 API Key"
        profile = ai_profile_from_config(cfg)
        try:
            chat(cfg, [{"role": "user", "content": "ping"}],
                 max_tokens=8, temperature=0.0)
        except AIError as exc:
            return False, f"连接失败：{exc}"
        except Exception as exc:
            return False, f"连接失败：{exc}"
        return True, f"连接成功（{profile.get('label', '')} / {cfg.model}）"

    def _prompt_vault_password(self, title: str, label: str):
        """口令输入小对话框；取消返回 None（绝不写日志/落盘）。"""
        text, ok = QInputDialog.getText(
            self.mw, title, label, QLineEdit.EchoMode.Password)
        if not ok:
            return None
        return text or ""

    def on_unlock_ai_vault(self) -> bool:
        """非阻塞提示条「解锁」入口：口令最多重试 3 次，成功后仅内存持有。"""
        mw = self.mw
        if self._vault_key:
            mw.log_panel.log("AI 凭据保险箱已解锁（本次会话有效）")
            if hasattr(mw, "hide_vault_locked_bar"):
                mw.hide_vault_locked_bar()
            return True
        if not vault_ops.crypto_available():
            mw.log_panel.log_error(
                "凭据保险箱不可用：未安装加密组件，改用换机重填")
            return False
        stat = vault_ops.vault_status()
        if stat == "missing":
            mw.log_panel.log("未找到凭据保险箱文件 credential_vault.json")
            return False
        if stat != "ok":
            mw.log_panel.log_error("凭据保险箱文件损坏或不可用，无法解锁")
            return False
        for i in range(3):
            pw = self._prompt_vault_password(
                "解锁 AI 凭据", "输入凭据保险箱口令：")
            if not pw:
                mw.log_panel.log("已取消解锁 AI 凭据（本次按未配置 AI 降级）")
                return False
            try:
                key = vault_ops.decrypt_key(pw)
            except vault_ops.VaultAuthError:
                left = 2 - i
                if left > 0:
                    mw.log_panel.log(f"保险箱口令错误（还可重试 {left} 次）")
                else:
                    mw.log_panel.log_error(
                        "保险箱口令错误次数过多，本次按未配置 AI 降级")
                continue
            except vault_ops.VaultError as exc:
                mw.log_panel.log_error(f"解锁 AI 凭据失败：{exc}")
                return False
            self._vault_password = pw
            self._vault_key = key
            mw.log_panel.log(
                "AI 凭据保险箱已解锁（本次会话有效，退出后自动锁定）")
            if hasattr(mw, "hide_vault_locked_bar"):
                mw.hide_vault_locked_bar()
            return True
        return False

    def _prompt_vault_for_update(self, verify_existing: bool):
        """保存新 key 时取得会话口令；没有则重新输入并校验（最多 3 次）。"""
        mw = self.mw
        if self._vault_password:
            return self._vault_password
        for i in range(3):
            pw = self._prompt_vault_password(
                "更新凭据保险箱", "输入凭据保险箱口令（用于重新加密）：")
            if not pw:
                return None
            if not verify_existing:
                return pw
            try:
                key = vault_ops.decrypt_key(pw)
            except vault_ops.VaultAuthError:
                left = 2 - i
                if left > 0:
                    mw.log_panel.log(f"保险箱口令错误（还可重试 {left} 次）")
                else:
                    mw.log_panel.log_error("保险箱口令错误次数过多")
                continue
            except vault_ops.VaultError as exc:
                mw.log_panel.log_error(f"校验凭据保险箱失败：{exc}")
                return None
            self._vault_password = pw
            self._vault_key = key
            return pw
        return None

    def _confirm_close_vault(self) -> bool:
        ans = QMessageBox.question(
            self.mw, "关闭凭据保险箱",
            "无法用口令更新凭据保险箱。关闭保险箱并删除旧的 "
            "credential_vault.json 吗？\n"
            "关闭后不会留下过期密文；可改用本机 DPAPI 或重新填写 API Key。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return ans == QMessageBox.StandardButton.Yes

    def _remove_vault_file(self) -> bool:
        p = vault_ops.vault_path()
        try:
            p.unlink(missing_ok=True)
        except OSError as exc:
            self.mw.log_panel.log_error(f"关闭凭据保险箱失败：{exc}")
            return False
        self.lock_ai_vault()
        return True

    def _handle_vault_settings(self, ai_cfg, v: dict) -> bool:
        """按设置对话框的保险箱选项同步 vault；返回是否继续保存 AI 配置。"""
        mw = self.mw
        new_key = str(v.get("ai_api_key") or "")
        want_vault = bool(v.get("ai_vault_enabled", False))
        new_pw = str(v.get("ai_vault_password") or "")
        vault_stat = vault_ops.vault_status()
        vault_valid = vault_stat == "ok"
        vault_file_present = vault_ops.vault_path().is_file()

        if want_vault:
            if not portable_root():
                mw.log_panel.log_error(
                    "凭据保险箱仅便携模式可用；未启用保险箱")
                return False
            if not vault_ops.crypto_available():
                mw.log_panel.log_error(
                    "凭据保险箱不可用：未安装加密组件，改用换机重填；"
                    "未写入保险箱，未保存新的 API Key")
                return False
            if not vault_valid and not new_pw:
                mw.log_panel.log_error(
                    "启用凭据保险箱需设置口令（输入两次）")
                return False
            target_pw = self._vault_password
            if new_pw:
                if vault_valid:
                    old_pw = self._vault_password or \
                        self._prompt_vault_password(
                            "修改保险箱口令", "输入当前保险箱口令：")
                    if not old_pw:
                        mw.log_panel.log("已取消修改保险箱口令")
                        return False
                    try:
                        old_key = vault_ops.decrypt_key(old_pw)
                    except vault_ops.VaultAuthError:
                        mw.log_panel.log_error(
                            "当前保险箱口令错误，未保存设置")
                        return False
                    except vault_ops.VaultError as exc:
                        mw.log_panel.log_error(
                            f"校验凭据保险箱失败：{exc}")
                        return False
                    self._vault_password = old_pw
                    self._vault_key = old_key
                    if not ai_cfg.api_key:
                        ai_cfg.api_key = old_key
                target_pw = new_pw
            need_write = bool(new_key) or not vault_valid or bool(new_pw)
            if need_write:
                if not target_pw:
                    target_pw = self._prompt_vault_for_update(vault_valid)
                if not target_pw:
                    if self._confirm_close_vault():
                        if not self._remove_vault_file():
                            return False
                        mw.log_panel.log(
                            "已关闭凭据保险箱（旧凭据文件已删除）")
                        return True
                    mw.log_panel.log(
                        "未保存 AI 设置：已取消更新凭据保险箱")
                    return False
                key_to_store = ai_cfg.api_key
                if not key_to_store:
                    mw.log_panel.log_error(
                        "启用或更新凭据保险箱需要 API Key")
                    return False
                ok, note = vault_ops.encrypt_key(key_to_store, target_pw)
                if not ok:
                    mw.log_panel.log_error(f"凭据保险箱更新失败：{note}")
                    return False
                self._vault_password = target_pw
                self._vault_key = key_to_store
                mw.log_panel.log("凭据保险箱已更新（口令保护）")
            return True

        # 不启用保险箱：若已有 vault 文件，必须明确确认才删除（防陈旧密文）
        if vault_file_present:
            ans = QMessageBox.question(
                mw, "关闭凭据保险箱",
                "关闭凭据保险箱将删除口令保护的凭据文件 "
                "credential_vault.json。\n"
                "本机 DPAPI 保存的 key 不受影响；确定关闭吗？",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                mw.log_panel.log("未关闭凭据保险箱；未保存 AI 设置")
                return False
            if not self._remove_vault_file():
                return False
            mw.log_panel.log("已关闭凭据保险箱（旧凭据文件已删除）")
        return True

    def on_settings(self) -> None:
        mw = self.mw
        ai_cfg = self._load_ai_cfg()
        vault_stat = vault_ops.vault_status()
        vault_valid = vault_stat == "ok"
        remember_default = bool(load_ai().api_key) or not vault_valid
        current = {
            "threads": mw.left_panel.spin_threads.value(),
            "seconds": mw.left_panel.spin_seconds.value(),
            "safe": mw.left_panel.chk_safe.isChecked(),
            "mark_true": mw._settings.value(
                "settings/marks/true", "_真无损"),
            "mark_fake": mw._settings.value(
                "settings/marks/fake", "_假无损"),
            "position": mw._settings.value(
                "settings/marks/position", POS_SUFFIX),
            "check_updates": mw._settings.value(
                "settings/check_updates", True, type=bool),
            # 批 2：AI 配置走 core.ai_config（key 经 DPAPI 加密，不进注册表）
            "ai_enabled": ai_cfg.enabled,
            "ai_provider_type": ai_cfg.provider_type,
            "ai_base_url": ai_cfg.base_url,
            "ai_model": ai_cfg.model,
            "ai_api_key": "",
            "ai_vision": ai_supports_vision(ai_cfg),
            "ai_remember_local": remember_default,
            "ai_max_tokens": ai_cfg.max_tokens,
            "ai_batch_size": ai_cfg.batch_size,
            "ai_vault_enabled": vault_valid,
            "vault_portable": bool(portable_root()),
            "vault_crypto_ok": vault_ops.crypto_available(),
        }
        dialog = SettingsDialog(current, mw)
        if hasattr(dialog, "set_test_connection"):
            dialog.set_test_connection(self._test_ai_connection)
        if dialog.exec() != SettingsDialog.DialogCode.Accepted:
            return
        v = dialog.values()
        new_pw = str(v.get("ai_vault_password") or "")
        new_pw2 = str(v.get("ai_vault_password2") or "")
        if (new_pw or new_pw2) and new_pw != new_pw2:
            QMessageBox.warning(
                mw, "凭据保险箱",
                "两次输入的保险箱口令不一致，未保存设置")
            return
        mw.left_panel.spin_threads.setValue(v["threads"])
        mw.left_panel.spin_seconds.setValue(v["seconds"])
        mw.left_panel.chk_safe.setChecked(v["safe"])
        from core.quality_marks import set_config as set_mark_config
        set_mark_config(v["mark_true"], v["mark_fake"], v["position"])
        mw._settings.setValue("settings/marks/true", v["mark_true"])
        mw._settings.setValue("settings/marks/fake", v["mark_fake"])
        mw._settings.setValue("settings/marks/position", v["position"])
        mw._settings.setValue("settings/check_updates",
                              v["check_updates"])
        pos_text = "后缀" if v["position"] == "suffix" else "前缀"
        mw.log_panel.log(
            f"设置已更新: 线程 {v['threads']}，分析 {v['seconds']} 秒，"
            f"标记 真={v['mark_true']} 假={v['mark_fake']}（{pos_text}）")

        # AI 配置落 core.ai_config（key 加密；留空表示不修改已保存的 key）
        ai_cfg.enabled = bool(v["ai_enabled"])
        ai_cfg.provider_type = normalize_provider(
            v.get("ai_provider_type", ai_cfg.provider_type))
        if ai_cfg.provider_type == PROVIDER_OLLAMA:
            ai_cfg.base_url = v["ai_base_url"] or OLLAMA_BASE_URL
            ai_cfg.model = v["ai_model"] or OLLAMA_DEFAULT_MODEL
        else:
            ai_cfg.base_url = v["ai_base_url"] or DEFAULT_BASE_URL
            ai_cfg.model = v["ai_model"] or DEFAULT_MODEL
        ai_cfg.capabilities = {
            "vision": bool(v.get("ai_vision",
                                 ai_supports_vision(ai_cfg)))}
        if v["ai_api_key"]:
            ai_cfg.api_key = v["ai_api_key"]
        ai_cfg.max_tokens = int(v["ai_max_tokens"])
        ai_cfg.batch_size = int(v["ai_batch_size"])
        remember_local = bool(v.get("ai_remember_local", True))
        if not self._handle_vault_settings(ai_cfg, v):
            return
        ok, note = save_ai(ai_cfg, remember_local=remember_local)
        if not ok:
            mw.log_panel.log_error(note)
            return
        if ai_cfg.api_key:
            self._vault_key = ai_cfg.api_key   # 本次会话内存可用（退出清空）
        if note:
            mw.log_panel.log_error(note)
        else:
            if ai_is_ready(ai_cfg):
                state = "已启用"
            elif ai_cfg.provider_type == PROVIDER_OLLAMA:
                state = "未启用（缺接口地址或未勾选）"
            else:
                state = "未启用（缺 key 或未勾选）"
            profile = ai_profile_from_config(ai_cfg)
            vision_note = "支持视觉" if ai_supports_vision(ai_cfg) else "未启用视觉能力"
            mw.log_panel.log(
                f"AI 设置已保存：{state}，Provider {profile.get('label', '')}，"
                f"模型 {ai_cfg.model}，{vision_note}，"
                f"预算上限 {ai_cfg.max_tokens} token，每批 {ai_cfg.batch_size} 条")
            if not remember_local:
                mw.log_panel.log(
                    "未勾选「在本机记住」：未写入/刷新 DPAPI 密文字段")
        if hasattr(mw, "refresh_ai_menu_state"):
            mw.refresh_ai_menu_state()

    # ---------------- 介质驾驶舱（v2.3.0 C） ----------------
    def on_cockpit(self) -> None:
        """打开多曲库驾驶舱：健康卡 + 跨库查歌 + 便携模式开关"""
        mw = self.mw
        dlg = CockpitDialog(mw)
        cur = mw._current_folder or ""

        def rows_now():
            return collect_cockpit(
                extra_roots=[cur] if cur else [], current_root=cur)

        def refresh_rows():
            dlg.update_state(rows=rows_now(), portable_root=portable_root(),
                             current_root=cur)

        refresh_rows()

        def on_register():
            if not cur:
                QMessageBox.information(
                    mw, "登记曲库", "请先在主窗口选择曲库文件夹")
                return
            ok, note = register_library(cur)
            if ok:
                mw.log_panel.log(note)
            else:
                mw.log_panel.log_error(f"登记曲库失败：{note}")
            refresh_rows()

        def on_remove(root):
            if not root:
                return
            ans = QMessageBox.question(
                mw, "移除曲库",
                f"从驾驶舱移除登记？\n{root}\n\n"
                "仅移除登记，不会删除任何音频或状态库文件。",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
            if unregister_library(root):
                mw.log_panel.log(f"已从驾驶舱移除登记：{root}")
            refresh_rows()

        def on_open(root):
            # v2.4-2：模态内只记请求并关闭；切库/校验/提示统一在 exec() 后做
            if not root:
                return
            pending.update({"kind": "open_root", "root": root})
            dlg.accept()

        def on_open_pending(root):
            if not root:
                return
            pending.update({"kind": "open_pending", "root": root})
            dlg.accept()

        def on_open_track(root, rel_path):
            if not root or not rel_path:
                return
            pending.update({"kind": "open_track", "root": root,
                            "rel_path": rel_path})
            dlg.accept()

        def on_play_track(path):
            self.on_play_track(path, parent=dlg)

        def on_cross_dup():
            # v2.5.0：驾驶舱模态关闭后再打开独立 CrossDupDialog，避免嵌套模态
            pending.update({"kind": "cross_dup"})
            dlg.accept()

        def on_portable(checked):
            if checked:
                if not cur:
                    QMessageBox.warning(
                        mw, "便携模式",
                        "请先在主窗口选择曲库文件夹，再开启便携模式")
                    dlg.update_state(portable_root=portable_root(),
                                     current_root=cur)
                    return
                ok = mw.apply_portable_mode(cur, True)
            else:
                ok = mw.apply_portable_mode(portable_root() or cur, False)
            if not ok:
                QMessageBox.warning(
                    mw, "便携模式", "便携模式切换失败，详见日志")
            refresh_rows()

        def on_search(query):
            self._execute_cross_search(dlg, query, cur)

        pending = {}
        alive = {"open": True}
        ai_state = {"workers": [], "cancel": None}

        def cancel_workers():
            alive["open"] = False
            ev = ai_state.get("cancel")
            if ev is not None:
                ev.set()

        dlg.refresh_requested.connect(refresh_rows)
        dlg.register_requested.connect(on_register)
        dlg.remove_requested.connect(on_remove)
        dlg.open_requested.connect(on_open)
        dlg.open_pending_requested.connect(on_open_pending)
        dlg.open_track_requested.connect(on_open_track)
        dlg.play_track_requested.connect(on_play_track)
        dlg.cross_dup_requested.connect(on_cross_dup)
        dlg.portable_toggled.connect(on_portable)
        dlg.search_requested.connect(on_search)
        dlg.ai_query_requested.connect(
            lambda q: self._cockpit_ai_query(dlg, q, cur, alive, ai_state))
        dlg.finished.connect(lambda _r: cancel_workers())
        dlg.exec()
        cancel_workers()
        if pending:
            self._apply_cockpit_request(dict(pending))

    # ---------------- 非模态工作台（v3.0.0 批 10 v3.0-2） ----------------
    def _execute_cross_search(self, target, query: str, cur: str) -> None:
        """跨库查歌（Ctrl 共享：驾驶舱 / 工作台都走同一只读查询）。"""
        mw = self.mw
        q = str(query or "").strip()
        if not q:
            target.set_search_results({})
            return
        try:
            res = query_across_libraries(
                q, extra_roots=[cur] if cur else [])
        except Exception as exc:
            mw.log_panel.log_error(f"跨库查歌失败：{exc}")
            target.set_search_results({})
            return
        target.set_search_results(res)
        mw.log_panel.log(
            f"跨库查歌「{q}」：命中 {len(res.get('results', []))} 首")

    def on_workbench(self) -> None:
        """打开/激活非模态工作台（已打开则复用并刷新，不重复创建）。"""
        from widgets.workbench_window import WorkbenchWindow
        mw = self.mw
        wb = self._workbench
        if wb is None:
            wb = WorkbenchWindow(mw)
            self._workbench = wb
            wb.refresh_requested.connect(self._workbench_refresh)
            wb.open_root_requested.connect(self._workbench_open_root)
            wb.open_pending_requested.connect(self._workbench_open_pending)
            wb.open_track_requested.connect(self._workbench_open_track)
            wb.play_track_requested.connect(self._workbench_play_track)
            wb.register_requested.connect(self._workbench_register)
            wb.remove_requested.connect(self._workbench_remove)
            wb.search_requested.connect(self._workbench_search)
            wb.ai_query_requested.connect(self._workbench_ai_query)
            wb.cross_dup_scan_requested.connect(
                self._workbench_cross_dup_scan)
            wb.cross_dup_cancel_requested.connect(
                self._workbench_cross_dup_cancel)
            wb.cross_dup_open_library_requested.connect(
                self._workbench_open_root)
            wb.cross_dup_quarantine_requested.connect(
                self._workbench_quarantine)
            wb.receipts_undo_requested.connect(
                self._workbench_receipts_undo)
            wb.receipts_export_requested.connect(
                self._workbench_receipts_export)
            wb.receipts_refresh_requested.connect(
                self._workbench_refresh_receipts)
            wb.pending_queue_requested.connect(self._workbench_open_marks)
            wb.ai_suggestions_requested.connect(
                self._workbench_open_ai_suggestions)
            wb.portable_toggled.connect(self._workbench_portable_toggled)
            wb.closed.connect(self._workbench_on_closed)
        self._workbench_alive["open"] = True
        wb.show()
        wb.raise_()
        wb.activateWindow()
        self._workbench_refresh()

    def _workbench_refresh(self) -> None:
        """重读工作台只读面板与右侧摘要；不改文件、不主动建状态库。"""
        wb = self._workbench
        if wb is None:
            return
        mw = self.mw
        cur = str(mw._current_folder or "")
        try:
            rows = collect_cockpit(
                extra_roots=[cur] if cur else [], current_root=cur)
        except Exception as exc:
            mw.log_panel.log_error(f"工作台读取曲库健康卡失败：{exc}")
            rows = []
        wb.set_health_rows(rows)
        wb.set_current_library(cur)
        pr = portable_root()
        wb.set_portable_state(bool(pr), pr)
        db = self._cross_query_cache_db(cur)
        pending_count = None
        ai_count = None
        ai_ready = bool(getattr(self._load_ai_cfg(), "ready", False))
        if db is not None:
            try:
                pending_count = db.count_marks("pending")
            except sqlite3.Error:
                pending_count = None
            try:
                ai_count = db.count_ai_cache("dupkeep")
            except sqlite3.Error:
                ai_count = None
        wb.set_summary(
            wb.health_panel.summary_label.text(),
            pending_count, ai_count, ai_ready)
        wb.set_receipts_context(Path(cur).name if cur else "", cur)
        self._workbench_refresh_receipts(silent=True)

    def _workbench_refresh_receipts(self, silent: bool = False) -> None:
        """刷新整理记录面板（只读现有健康状态库；不新建库）。"""
        wb = self._workbench
        if wb is None:
            return
        mw = self.mw
        cur = str(mw._current_folder or "")
        wb.set_receipts_context(Path(cur).name if cur else "", cur)
        db = self._cross_query_cache_db(cur)
        if db is None:
            wb.set_receipts([])
            return
        try:
            batches = receipt_ops.list_receipt_batches(db, limit=200)
        except Exception as exc:
            if not silent:
                mw.log_panel.log_error(f"读取整理记录失败: {exc}")
            batches = []
        wb.set_receipts(batches)

    def _on_workbench_folder_changed(self, _root: str) -> None:
        """主窗口切库后刷新工作台（工作台隐藏时也同步，避免旧数据）。"""
        if self._workbench is not None:
            self._workbench_refresh()

    def _workbench_open_root(self, root: str) -> None:
        if not root:
            return
        self._apply_cockpit_request({"kind": "open_root", "root": str(root)})
        if self._workbench is not None:
            self._workbench_refresh()

    def _workbench_open_pending(self, root: str) -> None:
        if not root:
            return
        self._apply_cockpit_request(
            {"kind": "open_pending", "root": str(root)})
        if self._workbench is not None:
            self._workbench_refresh()

    def _workbench_open_track(self, root: str, rel_path: str) -> None:
        if not root or not rel_path:
            return
        self._apply_cockpit_request(
            {"kind": "open_track", "root": str(root),
             "rel_path": str(rel_path)})

    def _workbench_play_track(self, path: str) -> None:
        self.on_play_track(path, parent=self._workbench)

    def _workbench_portable_toggled(self, checked: bool) -> None:
        """工作台「便携模式」开关（v3.1.1 BL-026）：二次确认后立即生效。

        开关只发信号；启用 / 关闭仍走 `MainWindow.apply_portable_mode`，
        不在这里重写配置迁移。取消、失败或未选曲库时刷新面板，把勾选态复位。
        """
        mw = self.mw
        parent = self._workbench or mw
        cur = str(mw._current_folder or "")
        pr = portable_root()
        if checked:
            if not cur:
                QMessageBox.warning(
                    parent, "便携模式",
                    "请先在主窗口选择曲库文件夹，再开启便携模式")
                self._workbench_refresh()
                return
            tip = (f"把设置、AI 配置、多曲库注册表与凭据保险箱复制到：\n"
                   f"{portable_config_dir(cur)}\n\n"
                   "U 盘上已有的同名配置不会被覆盖；不会改动任何音频文件。\n"
                   "开启后本机只留一个指针文件，U 盘拔出时自动退回本机配置。")
            if pr and normalize_root(cur) != pr:
                tip += f"\n\n注意：便携模式当前绑定在 {pr}，确认后改为当前曲库。"
            ans = QMessageBox.question(
                parent, "开启便携模式", tip,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                self._workbench_refresh()
                return
            ok = mw.apply_portable_mode(cur, True)
        else:
            tip = ("关闭后配置回到本机。\n\n"
                   f"当前绑定：{pr or '（指针失效或未绑定）'}\n"
                   "U 盘里的配置文件原样保留，可随时重新开启。")
            ans = QMessageBox.question(
                parent, "关闭便携模式", tip,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                self._workbench_refresh()
                return
            ok = mw.apply_portable_mode(pr or cur, False)
        if not ok:
            QMessageBox.warning(parent, "便携模式", "便携模式切换失败，详见日志")
        self._workbench_refresh()

    def _workbench_register(self) -> None:
        mw = self.mw
        cur = str(mw._current_folder or "")
        if not cur:
            QMessageBox.information(
                self._workbench or mw, "登记曲库",
                "请先在主窗口选择曲库文件夹")
            return
        ok, note = register_library(cur)
        if ok:
            mw.log_panel.log(note)
        else:
            mw.log_panel.log_error(f"登记曲库失败：{note}")
        self._workbench_refresh()

    def _workbench_remove(self, root: str) -> None:
        if not root:
            return
        mw = self.mw
        ans = QMessageBox.question(
            self._workbench or mw, "移除曲库",
            f"从工作台移除登记？\n{root}\n\n"
            "仅移除登记，不会删除任何音频或状态库文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ans != QMessageBox.StandardButton.Yes:
            return
        if unregister_library(root):
            mw.log_panel.log(f"已从工作台移除登记：{root}")
        self._workbench_refresh()

    def _workbench_search(self, query: str) -> None:
        wb = self._workbench
        if wb is None:
            return
        self._execute_cross_search(
            wb, query, str(self.mw._current_folder or ""))

    def _workbench_ai_query(self, query: str) -> None:
        wb = self._workbench
        if wb is None:
            return
        self._cockpit_ai_query(
            wb, query, str(self.mw._current_folder or ""),
            self._workbench_alive, self._workbench_ai_state)

    def _workbench_cross_dup_scan(self) -> None:
        wb = self._workbench
        if wb is None:
            return
        self._begin_cross_dup_scan(
            str(self.mw._current_folder or ""), self._workbench_dup_state,
            wb.set_cross_dup_scanning, wb.set_cross_dup_notice,
            wb.set_cross_dup_results, wb.set_cross_dup_progress)

    def _workbench_cross_dup_cancel(self) -> None:
        self._cancel_cross_dup_scan(self._workbench_dup_state)

    def _workbench_quarantine(self, members: list) -> None:
        if self._workbench is None:
            return
        self._apply_cross_dup_quarantine(list(members or []))
        if self._workbench is not None:
            self._workbench_refresh()

    def _workbench_receipts_export(self, batch_id: int, path: str) -> None:
        wb = self._workbench
        if wb is None:
            return
        db = self._cross_query_cache_db(
            str(self.mw._current_folder or ""))
        if db is None:
            self.mw.log_panel.log("曲库状态库不可用，无法导出回执")
            return
        self._export_receipt_to(wb, db, batch_id, path)

    def _workbench_receipts_undo(self, batch_id: int,
                                 entry_ids: list) -> None:
        wb = self._workbench
        if wb is None:
            return
        mw = self.mw
        db = self._cross_query_cache_db(
            str(mw._current_folder or ""))
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法撤销整理记录")
            return

        def refresh_marks() -> None:
            try:
                mw.result_table.set_marks(enrich(db, db.list_marks()))
            except Exception:
                pass
            mw._refresh_restore_enabled()

        self._apply_receipt_undo(
            wb, db, batch_id, list(entry_ids or []),
            self._workbench_refresh, refresh_marks)

    def _workbench_open_marks(self) -> None:
        self.on_marks()
        if self._workbench is not None:
            self._workbench_refresh()

    def _workbench_open_ai_suggestions(self) -> None:
        self.on_ai("dupkeep")
        if self._workbench is not None:
            self._workbench_refresh()

    def _cancel_workbench_workers(self) -> None:
        self._workbench_alive["open"] = False
        ev = self._workbench_ai_state.get("cancel")
        if ev is not None:
            ev.set()
        ev2 = self._workbench_dup_state.get("cancel")
        if self._workbench_dup_state.get("running") and ev2 is not None:
            ev2.set()

    def _workbench_on_closed(self) -> None:
        """工作台窗口被关闭（隐藏）时取消在途只读任务；主窗口不受影响。"""
        self._cancel_workbench_workers()

    def close_workbench(self) -> None:
        """主窗口退出时关闭工作台并取消后台任务。"""
        wb = self._workbench
        if wb is None:
            return
        self._cancel_workbench_workers()
        wb.close()

    def _begin_cross_dup_scan(self, cur: str, state: dict,
                              set_scanning, set_notice, set_results,
                              set_progress=None) -> None:
        """跨库查重后台只读扫描（驾驶舱/工作台共享，不写库不改文件）。"""
        mw = self.mw
        if state.get("running"):
            return
        if (getattr(mw._scan_manager, "is_running", False)
                or getattr(mw.scan, "_enumerating", False)):
            set_notice("扫描进行中，请稍后再试（只读，未改动任何文件）")
            mw.log_panel.log("扫描中，已拒绝跨库查重")
            return
        cancel = threading.Event()
        state["cancel"] = cancel
        state["running"] = True
        set_scanning(True)
        worker = _CrossDupWorker(
            extra_roots=[cur] if cur else [], cancel=cancel)

        def on_progress(k: int, n: int, stage: str) -> None:
            if set_progress is None:
                return
            if stage == "fp":
                set_progress(f"正在比对声纹缓存 {k}/{n} 对（只读）…")
            else:
                set_progress(f"正在读取在线曲库缓存 {k}/{n}（只读）…")

        relay = _ProgressRelay(on_progress, mw)
        state.setdefault("relays", []).append(relay)
        worker.signals.progress.connect(relay.on_progress)

        def done(groups, meta) -> None:
            if not state.get("alive"):
                return
            state["running"] = False
            set_scanning(False)
            if not isinstance(meta, dict):
                set_notice("跨库查重失败：返回结果无效")
                return
            if meta.get("error"):
                msg = f"跨库查重失败：{meta['error']}"
                set_notice(msg + "（未改动任何文件）")
                mw.log_panel.log_error(msg)
                return
            if meta.get("cancelled"):
                set_notice("扫描已取消（未改动任何文件）")
                mw.log_panel.log("跨库查重扫描已取消")
                return
            set_results(groups, meta)
            gl = list(groups or [])
            high = sum(1 for g in gl if not getattr(g, "weak", False))
            weak = len(gl) - high
            notes = [str(x) for x in (meta.get("limit_notes") or []) if x]
            extra = ("；部分结果：" + "；".join(notes)) if notes else ""
            mw.log_panel.log(
                f"跨库查重：高置信 {high} 组、弱同名 {weak} 组"
                f"（默认隐藏）；已扫描 {len(meta.get('online') or [])} "
                f"个在线库 / {int(meta.get('tracks') or 0)} 首；"
                f"离线 {len(meta.get('offline') or [])}；未扫描 "
                f"{len(meta.get('unscanned') or [])}；读取失败 "
                f"{len(meta.get('errors') or [])}{extra}；"
                "证据基于上次扫描缓存，只读未改动任何文件")

        worker.signals.done.connect(done)
        state["workers"].append(worker)
        QThreadPool.globalInstance().start(worker)

    def _cancel_cross_dup_scan(self, state: dict) -> None:
        ev = state.get("cancel")
        if state.get("running") and ev is not None:
            ev.set()
            self.mw.log_panel.log("正在取消跨库查重扫描…")

    def _cross_query_cache_db(self, cur: str):
        """跨库查询的 AI 翻译缓存库：仅复用当前已存在且健康的状态库。

        当前目录没有状态库时返回 None（绝不为了缓存新建库/目录）。
        """
        mw = self.mw
        if not cur:
            return None
        db_file = Path(cur) / ".soniccheck" / "library.db"
        if not db_file.is_file():
            return None
        try:
            info = inspect_library(cur)
        except Exception:
            return None
        if not (info.get("has_db") and info.get("ok")):
            return None
        try:
            db = mw._open_library()
        except Exception:
            return None
        if db is None:
            return None
        try:
            same = (os.path.normcase(str(Path(db.root).resolve()))
                    == os.path.normcase(str(Path(cur).resolve())))
        except OSError:
            same = False
        return db if same else None

    def _cockpit_ai_query(self, dlg, query: str, cur: str,
                          alive: dict, state: dict) -> None:
        """驾驶舱「AI 语义筛选…」：配置/范围 → 缓存 → 预算 → 确认 →
        AI 翻译（只发查询句+字段说明）→ 主线程写缓存 → 后台只读跨库过滤。
        """
        mw = self.mw
        q = str(query or "").strip()
        if not q:
            dlg.set_search_notice("请输入自然语言查询句")
            return
        cfg = self._load_ai_cfg()
        if not ai_is_ready(cfg):
            if ai_key_status() == "vault_locked":
                msg = ("AI 凭据已锁定，解锁后可用（点击顶部提示条「解锁」"
                       "输入保险箱口令）；未执行跨库查询")
                if hasattr(mw, "_check_portable_vault_locked"):
                    mw._check_portable_vault_locked()
            elif normalize_provider(getattr(cfg, "provider_type", "")) \
                    == PROVIDER_OLLAMA:
                msg = ("AI 未配置或未启用（Ollama 预设需在「AI 设置」"
                       "填写接口地址与模型并勾选启用，Key 可留空）；"
                       "未执行跨库查询")
            else:
                msg = ("AI 未配置或未启用（请在「AI 设置」填写地址/模型/Key "
                       "并勾选启用）；未执行跨库查询")
            dlg.set_search_notice(msg)
            mw.log_panel.log(msg)
            return
        try:
            online, offline, unscanned, errors = list_query_targets(
                extra_roots=[cur] if cur else [])
        except Exception as exc:
            msg = f"无法读取曲库范围：{exc}"
            dlg.set_search_notice(msg)
            mw.log_panel.log_error(msg)
            return
        if not online:
            msg = (f"没有可查询的在线已扫描曲库（离线 {len(offline)}；"
                   f"未扫描 {len(unscanned)}；读取失败 {len(errors)}）；"
                   "未调用 AI")
            dlg.set_search_notice(msg)
            mw.log_panel.log(msg)
            return
        online_tracks = sum(int(x.get("tracks") or 0) for x in online)
        db = self._cross_query_cache_db(cur)
        key = query_cache_key(q)
        payload = None
        if db is not None:
            try:
                hit = db.get_ai_cache(key)
                payload = hit.get("payload") if hit else None
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取 AI 查询缓存失败: {exc}")
                payload = None
        if isinstance(payload, dict) and isinstance(payload.get("filters"), dict):
            mw.log_panel.log(
                "跨库 AI 语义筛选命中翻译缓存（查询句未变），未重新请求")
            self._start_cockpit_cross_filter(
                dlg, q, payload["filters"],
                str(payload.get("explain") or ""), cur, alive, state)
            return

        messages = build_query_messages(q)
        plan = plan_messages_budget(
            [messages], cfg.max_tokens, reply_tokens=200)
        if not plan.within_limit:
            msg = (f"预算超限已拒绝：{plan.describe()}；"
                   "可在 AI 设置里调高上限")
            dlg.set_search_notice(msg)
            mw.log_panel.log_error(msg)
            return
        info = (plan.describe()
                + f"\n作用范围：{len(online)} 个在线已扫描曲库"
                  f"（共 {online_tracks} 首）；离线 {len(offline)}、"
                  f"未扫描 {len(unscanned)}、读取失败 {len(errors)} "
                  "不参与查询。\n"
                  "只发送查询句与字段说明，不发送曲目数据；"
                  "随后仅在本地只读过滤并展示，不改动任何文件。"
                + "\n\n" + describe_payload_text(
                    messages,
                    summary="查询句 1 条 + 字段说明（不含曲目数据）"))
        if not self._confirm_ai("AI 跨库语义筛选", f"查询：{q}", info):
            mw.log_panel.log("AI 跨库语义筛选已取消")
            return

        cancel = threading.Event()
        state["cancel"] = cancel
        worker = _AIWorker(cfg, [messages], cancel)

        def ai_done(results: list) -> None:
            if not alive.get("open"):
                return
            if not results or not results[0][0]:
                reason = results[0][1] if results else "无结果"
                msg = f"AI 请求失败：{reason}；未执行本地跨库查询"
                dlg.set_search_notice(msg)
                mw.log_panel.log_error(msg)
                return
            try:
                parsed = parse_query_reply(results[0][1])
            except AIError as exc:
                msg = f"AI 回复无法解析：{exc}；未执行本地跨库查询"
                dlg.set_search_notice(msg)
                mw.log_panel.log_error(msg)
                return
            filters = parsed["filters"]
            explain = parsed["explain"]
            if db is not None:
                try:
                    db.set_ai_cache(
                        key, "query", cfg.model,
                        {"filters": filters, "explain": explain,
                         "query": q})
                except sqlite3.Error as exc:
                    mw.log_panel.log_error(f"AI 查询缓存写入失败: {exc}")
            mw.log_panel.log(
                f"AI 跨库语义筛选已翻译查询「{q}」"
                + (f"：{explain}" if explain else ""))
            self._start_cockpit_cross_filter(
                dlg, q, filters, explain, cur, alive, state)

        worker.signals.progress.connect(
            lambda k, n: mw.log_panel.log(f"AI 请求 {k}/{n}…"))
        worker.signals.done.connect(ai_done)
        state["workers"].append(worker)
        QThreadPool.globalInstance().start(worker)

    def _start_cockpit_cross_filter(self, dlg, query: str, filters: dict,
                                    explain: str, cur: str,
                                    alive: dict, state: dict) -> None:
        """后台只读跨库过滤；结果回主线程后才填表。"""
        mw = self.mw
        if not alive.get("open"):
            return
        cancel = threading.Event()
        state["cancel"] = cancel
        dlg.set_search_notice("正在跨库本地筛选（只读）…")
        worker = _CrossQueryWorker(
            filters, extra_roots=[cur] if cur else [], cancel=cancel)

        def done(res: dict) -> None:
            if not alive.get("open"):
                return
            if not isinstance(res, dict):
                dlg.set_search_notice("跨库筛选失败：返回结果无效")
                return
            if res.get("error"):
                msg = f"跨库筛选失败：{res['error']}"
                dlg.set_search_notice(msg)
                mw.log_panel.log_error(msg)
                return
            if res.get("cancelled"):
                dlg.set_search_notice("跨库筛选已取消（只读，未改动任何文件）")
                mw.log_panel.log("跨库筛选已取消")
                return
            out = dict(res)
            out["query"] = query
            out["explain"] = explain
            out["ai_query"] = True
            dlg.set_search_results(out)
            extra = ""
            if out.get("partial"):
                notes = [str(x) for x in (out.get("limit_notes") or []) if x]
                extra = "；部分结果：" + ("；".join(notes) if notes
                                          else "达到扫描上限")
            mw.log_panel.log(
                f"AI 跨库语义筛选「{query}」：命中 "
                f"{len(out.get('results') or [])} 首（已搜索 "
                f"{len(out.get('searched') or [])} 个在线库 / "
                f"{int(out.get('total_tracks') or 0)} 首；离线 "
                f"{len(out.get('offline') or [])}；未扫描 "
                f"{len(out.get('unscanned') or [])}；读取失败 "
                f"{len(out.get('errors') or [])}{extra}；只读，未改动任何文件）")

        def on_progress(k: int, n: int, _stage: str) -> None:
            dlg.set_search_notice(
                f"正在跨库本地筛选（只读）… {k}/{n} 个曲库")
            mw.log_panel.log(f"跨库筛选 {k}/{n} 个曲库…")

        relay = _ProgressRelay(on_progress, mw)
        state.setdefault("relays", []).append(relay)
        worker.signals.progress.connect(relay.on_progress)
        worker.signals.done.connect(done)
        state["workers"].append(worker)
        QThreadPool.globalInstance().start(worker)

    def _apply_cockpit_request(self, req: dict) -> None:
        """驾驶舱关闭后执行下钻请求（v2.4-2，只读校验后切库/定位/详情）。"""
        mw = self.mw
        kind = str(req.get("kind") or "")
        if kind == "cross_dup":
            # v2.5.0：驾驶舱关闭后才打开独立跨库查重对话框
            self._open_cross_dup_dialog()
            return
        root = str(req.get("root") or "")
        if not root:
            return
        if (getattr(mw._scan_manager, "is_running", False)
                or getattr(mw.scan, "_enumerating", False)):
            mw.log_panel.log("扫描中，已拒绝驾驶舱下钻请求")
            QMessageBox.information(mw, "驾驶舱", "扫描中，请稍后再试")
            return
        info = inspect_library(root)
        if info.get("status") != "在线":
            status = str(info.get("status") or "不可用")
            msg = f"曲库当前不可用（{status}）：{root}"
            err = str(info.get("error") or "")
            if err:
                msg += f"\n{err}"
            mw.log_panel.log_error(msg)
            QMessageBox.warning(mw, "驾驶舱", msg)
            return
        try:
            touch_library(root)
        except Exception:
            pass
        mw.set_folder(root)
        if kind == "open_root":
            mw.log_panel.log(f"已切换曲库：{root}")
            return
        if kind == "open_pending":
            self.on_marks()
            mw.log_panel.log("已切换并打开待处理队列")
            return
        if kind == "open_track":
            rel_path = str(req.get("rel_path") or "")
            abs_path = to_abs(root, rel_path)
            try:
                target = os.path.normcase(str(Path(abs_path).resolve()))
            except OSError:
                target = os.path.normcase(os.path.normpath(abs_path))
            matched = ""
            for key in mw._results:
                try:
                    k = os.path.normcase(str(Path(key).resolve()))
                except OSError:
                    k = os.path.normcase(os.path.normpath(str(key)))
                if k == target:
                    matched = key
                    break
            if matched:
                mw.result_table.select_path(matched)
                mw.log_panel.log(f"已定位曲目：{rel_path}")
                return
            if not Path(abs_path).is_file():
                mw.log_panel.log_error(
                    f"曲目已不在该库或记录缺失：{rel_path}")
                QMessageBox.warning(mw, "驾驶舱",
                                    "曲目已不在该库或记录缺失")
                return
            try:
                row = LibraryDB.read_track(root, rel_path)
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取曲目记录失败: {exc}")
                QMessageBox.warning(mw, "驾驶舱",
                                    "曲目已不在该库或记录缺失")
                return
            if row is None:
                mw.log_panel.log_error(
                    f"曲目已不在该库或记录缺失：{rel_path}")
                QMessageBox.warning(mw, "驾驶舱",
                                    "曲目已不在该库或记录缺失")
                return
            item = item_from_cache(str(Path(abs_path).resolve()), row)
            mw.inspector.show_detail(item)
            mw.log_panel.log(f"已在 Inspector 打开只读曲目详情：{rel_path}")
            return

    # ---------------- 跨库查重（v2.5.0，D-07/D-08） ----------------
    def _open_cross_dup_dialog(self) -> None:
        """打开独立跨库查重对话框：只读扫描 + 关闭后逐库处置。"""
        mw = self.mw
        if (getattr(mw._scan_manager, "is_running", False)
                or getattr(mw.scan, "_enumerating", False)):
            msg = "扫描中，请稍后再进行跨库查重"
            mw.log_panel.log(msg)
            QMessageBox.information(mw, "跨库查重", msg)
            return
        cur = mw._current_folder or ""
        dlg = CrossDupDialog(mw)
        pending = {}
        state = {"workers": [], "cancel": None, "running": False,
                 "alive": True}

        def stop_workers():
            state["alive"] = False
            ev = state.get("cancel")
            if ev is not None:
                ev.set()

        def on_scan():
            self._begin_cross_dup_scan(
                cur, state, dlg.set_scanning, dlg.set_notice, dlg.set_results,
                dlg.set_progress)

        def on_cancel():
            self._cancel_cross_dup_scan(state)

        def on_open_library(root):
            if not root:
                return
            pending.update({"kind": "open_library", "root": str(root)})
            dlg.accept()

        def on_quarantine(members):
            members = list(members or [])
            if not members:
                return
            pending.update({"kind": "quarantine", "members": members})
            dlg.accept()

        dlg.scan_requested.connect(on_scan)
        dlg.cancel_scan_requested.connect(on_cancel)
        dlg.open_library_requested.connect(on_open_library)
        dlg.quarantine_requested.connect(on_quarantine)
        dlg.finished.connect(lambda _r: stop_workers())
        dlg.exec()
        stop_workers()
        if not pending:
            return
        if pending.get("kind") == "open_library":
            self._apply_cockpit_request(
                {"kind": "open_root", "root": pending.get("root", "")})
        elif pending.get("kind") == "quarantine":
            self._apply_cross_dup_quarantine(pending.get("members") or [])

    @staticmethod
    def _cross_dup_target_writable(root: str) -> tuple:
        """目标曲库可写探测：目录/状态库权限 + SQLite BEGIN IMMEDIATE 回滚。"""
        try:
            root_res = Path(root).resolve()
        except OSError as exc:
            return False, f"无法解析曲库路径: {exc}"
        if not root_res.is_dir():
            return False, "目标曲库目录不存在或离线"
        db_dir = root_res / ".soniccheck"
        db_file = db_dir / "library.db"
        if not db_file.is_file():
            return False, "目标曲库状态库不存在"
        for p in (root_res, db_dir, db_file):
            try:
                mode = os.stat(p).st_mode
            except OSError as exc:
                return False, f"无法检查写入权限（{p.name}）: {exc}"
            if not (mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)):
                return False, f"不可写：{p}"
            if not os.access(str(p), os.W_OK):
                return False, f"不可写：{p}"
        conn = None
        try:
            conn = sqlite3.connect(str(db_file), timeout=5,
                                   isolation_level=None)
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("ROLLBACK")
        except sqlite3.Error as exc:
            return False, f"状态库不可写（SQLite 探测失败）: {exc}"
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
        return True, ""

    def _apply_cross_dup_quarantine(self, members: list) -> None:
        """逐库隔离（D-07）：高置信/非 weak/非 stale/界内/在线可写才处置。

        逐库确认后才切库并复用 _run_quarantine；绝不跨库移动，其他曲库
        不受影响；每库独立 batch/restore map。任何成员校验失败则整批拒绝。
        """
        mw = self.mw
        members = list(members or [])
        if not members:
            return
        if mw.safe_mode_on:
            msg = "安全模式开启，跨库查重不执行移动"
            mw.log_panel.log(msg)
            QMessageBox.information(mw, "跨库查重", msg)
            return
        if (getattr(mw._scan_manager, "is_running", False)
                or getattr(mw.scan, "_enumerating", False)):
            msg = "扫描进行中，已拒绝跨库查重隔离处置"
            mw.log_panel.log_error(msg)
            QMessageBox.information(mw, "跨库查重", msg)
            return

        rejects = []
        grouped = {}
        for raw in members:
            if not isinstance(raw, dict):
                rejects.append("成员数据无效")
                continue
            root = str(raw.get("library_root") or "")
            rel = str(raw.get("rel_path") or "")
            label = str(raw.get("library") or "") or (
                Path(root).name if root else "")
            tag = f"{label}/{rel}" if rel else label or "未知成员"
            if not root or not rel:
                rejects.append(f"{tag}: 缺少曲库或相对路径")
                continue
            if raw.get("group_weak") or not is_high_confidence_evidence(
                    raw.get("evidence")):
                rejects.append(f"{tag}: 弱同名或非高置信证据，禁止处置")
                continue
            if raw.get("stale"):
                rejects.append(f"{tag}: 文件已变化，请重新扫描")
                continue
            try:
                root_res = Path(root).resolve()
            except OSError as exc:
                rejects.append(f"{tag}: 无法解析曲库路径: {exc}")
                continue
            info = inspect_library(str(root_res))
            if info.get("status") != "在线":
                rejects.append(
                    f"{root}: 目标曲库不可用（{info.get('status') or '离线'}）")
                continue
            rel_p = Path(rel)
            if rel_p.is_absolute() or getattr(rel_p, "drive", ""):
                rejects.append(f"{tag}: 路径越界，拒绝处置")
                continue
            raw_target = root_res / rel_p
            try:
                if raw_target.is_symlink():
                    rejects.append(f"{tag}: 路径为符号链接，拒绝处置")
                    continue
                target = raw_target.resolve()
                target.relative_to(root_res)
            except (OSError, ValueError):
                rejects.append(f"{tag}: 路径越界，拒绝处置")
                continue
            if target == root_res or not target.is_file():
                rejects.append(f"{tag}: 文件不存在或已变化，请重新扫描")
                continue
            try:
                row = LibraryDB.read_track(str(root_res), rel)
            except sqlite3.Error as exc:
                rejects.append(f"{tag}: 读取曲目记录失败: {exc}")
                continue
            if row is None:
                rejects.append(f"{tag}: 曲目记录不存在，请重新扫描")
                continue
            try:
                st = os.stat(target)
                db_size = int(row.get("size") or 0)
                db_mtime = float(row.get("mtime") or 0.0)
            except (OSError, TypeError, ValueError):
                rejects.append(f"{tag}: 文件已变化，请重新扫描")
                continue
            if st.st_size != db_size or abs(st.st_mtime - db_mtime) > MTIME_TOL:
                rejects.append(f"{tag}: 文件已变化，请重新扫描")
                continue
            key = os.path.normcase(str(root_res))
            if key not in grouped:
                grouped[key] = {
                    "root": str(root_res), "label": label or root_res.name,
                    "paths": [], "members": [],
                }
            grouped[key]["paths"].append(str(raw_target))
            grouped[key]["members"].append(raw)

        if rejects:
            msg = "跨库查重处置已拒绝：\n" + "\n".join(rejects)
            mw.log_panel.log_error(msg)
            QMessageBox.warning(mw, "跨库查重", msg)
            return

        # 先全量探测可写性：任一目标库不可写则整批拒绝，不动任何文件
        for g in grouped.values():
            ok, why = self._cross_dup_target_writable(g["root"])
            if not ok:
                msg = (f"目标曲库不可写，已拒绝：{g['label']}\n{why}\n"
                       "未移动任何文件")
                mw.log_panel.log_error(msg)
                QMessageBox.warning(mw, "跨库查重", msg)
                return

        moved_total = 0
        cancelled_any = False
        for g in grouped.values():
            root = g["root"]
            label = g["label"]
            files = list(g["paths"])
            rel_lines = "\n".join(
                f"  • {m.get('rel_path', '')}" for m in g["members"])
            text = (
                f"将把以下 {len(files)} 个文件移入 {label}/"
                f"{CLEAR_DIR_NAME}/；不删除，可在该库撤销；其他曲库不受影响。\n\n"
                f"{rel_lines}\n\n"
                "注意：确认后将切换到该曲库并清空当前界面结果；"
                "其他曲库的文件与状态库不会被改动。"
            )
            ans = QMessageBox.question(
                mw, "跨库查重 — 逐库确认", text,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                cancelled_any = True
                mw.log_panel.log(f"已取消跨库隔离（{label}）")
                continue

            mw.set_folder(root)
            try:
                same = (os.path.normcase(str(Path(mw._current_folder).resolve()))
                        == os.path.normcase(root))
            except (OSError, TypeError):
                same = False
            if not same:
                msg = f"切换目标曲库失败，已拒绝隔离：{root}"
                mw.log_panel.log_error(msg)
                QMessageBox.warning(mw, "跨库查重", msg)
                continue
            db = mw._open_library()
            info = inspect_library(root)
            if db is None or info.get("status") != "在线":
                msg = (f"目标曲库状态库不可用，已拒绝隔离：{label}\n"
                       "未移动任何文件")
                mw.log_panel.log_error(msg)
                QMessageBox.warning(mw, "跨库查重", msg)
                continue
            moved_total += int(self._run_quarantine(files) or 0)

        mw._refresh_restore_enabled()
        mw.log_panel.log(
            f"跨库查重逐库处置完成：确认移入隔离区 {moved_total} 个文件"
            + ("（部分取消）" if cancelled_any else "")
            + "；每库独立记账，可在各自曲库「还原清除」或「撤销上一批」")

    def on_guide(self) -> None:
        from widgets.guide_dialog import GuideDialog
        GuideDialog(self.mw).exec()

    def on_unlock(self) -> None:
        """格式解锁：ncm / mflac / qmc 等 → 标准音频（源文件只读）"""
        mw = self.mw
        default_out = (str(Path(mw._current_folder) / "已解锁")
                       if mw._current_folder else "")
        root = self._write_root()
        # 输出写入发生在对话框的后台 worker 里：注入锁工厂，由对话框在
        # 「开始解锁」时取锁、完成 / 取消 / 关闭时放锁（选择文件阶段不占锁）
        dialog = UnlockDialog(
            default_out, mw,
            lock_factory=lambda: self._write_lock(root, "格式解锁"))
        dialog.exec()
        if dialog.results:
            ok_cnt = sum(1 for r in dialog.results if r.ok)
            fail = [r for r in dialog.results if not r.ok]
            db = mw._open_library()
            batch_id = self._begin(db, "unlock")
            if db is not None and batch_id:
                # 解锁产出是副本（源文件只读）：记账但不可自动撤销
                try:
                    for r in dialog.results:
                        record_one(db, batch_id, ACTION_UNLOCK, r.src, r.dst,
                                   reason=r.message, ok=bool(r.ok),
                                   error="" if r.ok else r.message,
                                   reversible=False)
                except sqlite3.Error as exc:
                    mw.log_panel.log_error(f"变更记账失败: {exc}")
            self._end(db, batch_id,
                      f"成功 {ok_cnt} 个，失败 {len(fail)} 个")
            mw.log_panel.log(
                f"格式解锁完成：成功 {ok_cnt} 个，失败 {len(fail)} 个")
            for r in fail:
                mw.log_panel.log_error(
                    f"解锁失败: {Path(r.src).name} ← {r.message}")
            if ok_cnt:
                out_dirs = {str(Path(r.dst).parent)
                            for r in dialog.results if r.ok}
                mw.log_panel.log(
                    f"解锁输出目录: {'; '.join(sorted(out_dirs))}")

    # ---------------- 重命名 ----------------
    def on_rename(self) -> None:
        mw = self.mw
        items = self._pick_scope("一键重命名")
        if items is None:
            return
        plan, skipped = build_rename_plan(items)
        if not plan:
            mw.log_panel.log("没有需要重命名的文件（均已是目标名或被跳过）")
            for sk in skipped:
                if "目标已存在" in sk.why:
                    mw.log_panel.log_error(f"跳过: {sk.path} ← {sk.why}")
            return

        dialog = RenameDialog(
            plan, skipped, mw, safe_mode=mw.safe_mode_on,
            safe_root=str(mw._safe_root()) if mw.safe_mode_on else "")
        if dialog.exec() != RenameDialog.DialogCode.Accepted:
            mw.log_panel.log("重命名已取消，未执行任何操作")
            return
        self._run_rename_plan(plan, "重命名")

    def on_tag_rename(self) -> None:
        """功能 D：文件名规范化为 歌名-歌手 / 歌手-歌名"""
        mw = self.mw
        items = self._pick_scope("标签改名")
        if items is None:
            return
        choice, ok = QInputDialog.getItem(
            mw, "标签改名", "命名格式:",
            ["歌名-歌手", "歌手-歌名"], 0, False)
        if not ok:
            return
        fmt = FMT_TITLE_ARTIST if choice == "歌名-歌手" else FMT_ARTIST_TITLE

        plan, skipped = build_tag_rename_plan(items, fmt)
        if not plan:
            mw.log_panel.log("没有可按标签改名的文件（缺标签或已是目标名）")
            for sk in skipped:
                if "目标已存在" in sk.why:
                    mw.log_panel.log_error(f"跳过: {sk.path} ← {sk.why}")
            return

        dialog = RenameDialog(
            plan, skipped, mw, safe_mode=mw.safe_mode_on,
            safe_root=str(mw._safe_root()) if mw.safe_mode_on else "")
        if dialog.exec() != RenameDialog.DialogCode.Accepted:
            mw.log_panel.log("标签改名已取消，未执行任何操作")
            return
        self._run_rename_plan(plan, "标签改名")

    def _run_rename_plan(self, plan: list, action_name: str) -> None:
        """执行改名计划：安全模式重定向到安全输出目录复制，逐条日志
        并同步表格（一键重命名与标签改名两条流程共用）。

        v3.2.0 Step 5：执行与记账改调 ``core.write_ops.apply_plan``（与 CLI
        同一服务层）并加曲库写锁；计划构建、确认对话框、逐条日志与表格同步
        仍在 GUI 侧，行为保持不变。无状态库时保留旧降级路径（不记账直接执行）。

        v2.0.1 修复：V20-2 搬移控制器时此方法漏搬（窗口删除、控制器
        未定义），确认改名对话框后 AttributeError 闪退。逻辑自
        v1.4.0 main_window 逐字迁回，self→mw。"""
        mw = self.mw
        journal_action = _JOURNAL_BY_NAME.get(action_name, ACTION_RENAME)
        safe = bool(mw.safe_mode_on)
        root = self._write_root()
        with self._write_lock(root, action_name) as locked:
            if not locked:
                return
            db = mw._open_library()
            if db is None:
                self._run_rename_plan_untracked(plan, action_name, safe)
                return
            try:
                res = write_ops.apply_plan(
                    db,
                    {"kind": "rename", "root": root,
                     "items": write_ops.ops_to_items(plan)},
                    safe_mode=safe,
                    safe_root=str(mw._safe_root()) if safe else "",
                    journal_action=journal_action,
                    begin_note="",
                    end_summary=lambda ok, fail: (
                        f"{action_name}：成功 {ok} 个，失败 {fail} 个"),
                    with_results=True)
            except write_ops.WriteOpError as exc:
                mw.log_panel.log_error(f"{action_name}未执行: {exc}")
                QMessageBox.warning(mw, f"{action_name}未执行", str(exc))
                return
            rows = list(res.get("results") or [])
            if safe:
                mw.log_panel.log(
                    f"安全模式：原件未动，改名件复制到 {mw._safe_root()}")
            ok_cnt = 0
            for row in rows:
                old_name = Path(row["src"]).name
                if row["ok"]:
                    ok_cnt += 1
                    mw.log_panel.log(
                        f"{old_name} → {Path(row['dst']).name}")
                    if row["kind"] == KIND_AUDIO:
                        self._on_audio_renamed(row["src"], row["dst"])
                else:
                    mw.log_panel.log_error(
                        f"{action_name}失败: {old_name} ← {row['error']}")
            mw.log_panel.log(
                f"{action_name}完成: 成功 {ok_cnt} 个，"
                f"失败 {len(rows) - ok_cnt} 个")

    def _run_rename_plan_untracked(self, plan: list, action_name: str,
                                   safe: bool) -> None:
        """无状态库时的旧降级路径：不记账直接执行（v3.2.0 Step 5 保留）。

        状态库不可用时 GUI 退化为「无记忆模式」（v2.0 行为），不能因为
        记账失败挡住改名；此时仍持曲库写锁，只是没有 journal。
        """
        mw = self.mw
        if safe:
            for op in plan:  # 产出重定向：复制到安全输出目录，原文件不动
                op.new_path = mw._safe_map(op.new_path)
            results = execute_copy_plan(plan)
            mw.log_panel.log(
                f"安全模式：原件未动，改名件复制到 {mw._safe_root()}")
        else:
            results = execute_plan(plan)
        ok_cnt = 0
        for op, ok, err in results:
            old_name = Path(op.old_path).name
            if ok:
                ok_cnt += 1
                mw.log_panel.log(
                    f"{old_name} → {Path(op.new_path).name}")
                if op.kind == KIND_AUDIO:
                    self._on_audio_renamed(op.old_path, op.new_path)
            else:
                mw.log_panel.log_error(
                    f"{action_name}失败: {old_name} ← {err}")
        mw.log_panel.log(
            f"{action_name}完成: 成功 {ok_cnt} 个，"
            f"失败 {len(results) - ok_cnt} 个")

    def _on_audio_renamed(self, old_path: str, new_path: str) -> None:
        """音频改名后同步内存结果与表格行（歌词改名无需同步）"""
        mw = self.mw
        item = mw._results.pop(old_path, None)
        if item is None:
            return
        p = Path(new_path)
        item.filepath = str(p)
        item.filename = p.name
        item.stem = p.stem
        item.detail['filepath'] = str(p)
        item.detail['meta']['filename'] = p.name
        mw._results[item.filepath] = item
        # 审查修复④：item 已原地改成新路径，必须走 rename_row_path
        # （update_by_path(旧路径) 必然 False，映射表脏、右键筛选失效）
        mw.result_table.rename_row_path(old_path, new_path)

    # ---------------- 整理（v2.2.0 A3） ----------------
    def on_organize(self, action: str) -> None:
        """结果表「整理 ▾」菜单分发：写回标签 / 归整目录 / 导出 m3u8"""
        if action == "tag_write":
            self._organize_tag_write()
        elif action == "organize":
            self._organize_move()
        elif action == "m3u8":
            self._organize_m3u8()
        elif action == "sentinel":
            self._sentinel_check(manual=True)
        elif action == "sentinel_timer":
            self._sentinel_toggle_timer()
        else:
            self.mw.log_panel.log_error(f"未知整理动作: {action}")

    def _sentinel_tick(self) -> None:
        self._sentinel_check(manual=False)

    def _sentinel_toggle_timer(self) -> None:
        mw = self.mw
        if self._sentinel_timer.isActive():
            self._sentinel_timer.stop()
            mw.log_panel.log("新歌哨兵定时轮询已停止")
            return
        if not mw._current_folder:
            mw.log_panel.log("请先选择曲库文件夹，再开启新歌哨兵定时轮询")
            return
        self._sentinel_timer.start()
        mw.log_panel.log(
            "新歌哨兵定时轮询已开启（每 5 分钟检查当前曲库文件夹；"
            "只读音频，不改任何文件）")

    def _sentinel_check(self, manual: bool = True) -> None:
        """新歌哨兵：检查当前曲库的新增/变化音频，写入待处理队列"""
        mw = self.mw
        folder = mw._current_folder
        if not folder:
            if manual:
                mw.log_panel.log("请先选择曲库文件夹")
            return
        db = mw._open_library()
        if db is None:
            if manual:
                mw.log_panel.log("曲库状态库不可用，无法运行新歌哨兵")
            return
        try:
            report = run_sentinel([folder], folder, db=db, dry_run=False)
        except Exception as exc:
            mw.log_panel.log_error(f"新歌哨兵失败: {exc}")
            return
        if manual or report.new_songs:
            for line in report.summary().splitlines():
                mw.log_panel.log(line)
        if report.new_songs:
            try:
                mw.result_table.set_marks(enrich(db, db.list_marks()))
            except Exception:
                pass

    def _sync_result_meta(self, filepath: str, fields: dict) -> None:
        """写回标签后同步内存结果里的 meta 并刷新表格行（路径不变）"""
        mw = self.mw
        item = mw._results.get(filepath)
        if item is None:
            return
        meta = item.detail.setdefault('meta', {})
        for key in ('title', 'artist', 'album', 'track', 'year'):
            if key in (fields or {}):
                meta[key] = str(fields.get(key) or '')
        try:
            mw.result_table.update_row_by_path(filepath, item)
        except Exception:
            pass

    def _organize_tag_write(self) -> None:
        """写回标签：编辑对话框 → 计划预览 → 确认执行（自动备份/可撤销）"""
        mw = self.mw
        items = self._pick_scope("写回标签")
        if items is None:
            return
        if not items:
            mw.log_panel.log("所选范围没有文件")
            return
        if mw.safe_mode_on:
            mw.log_panel.log(
                "安全模式已开启：写回标签会修改原文件，已取消（请先关闭安全模式）")
            return
        dialog = TagWriteDialog(items, mw)
        if dialog.exec() != dialog.DialogCode.Accepted:
            mw.log_panel.log("写回标签已取消，未修改任何文件")
            return
        edits = dialog.edits()
        plan, skipped = build_write_plan(edits, mw._current_folder or "")
        for sk in skipped:
            if sk.path:
                mw.log_panel.log(f"跳过: {Path(sk.path).name} ← {sk.why}")
        if not plan:
            mw.log_panel.log("没有可写回的标签变更（格式不支持或内容无变化）")
            return
        preview = TagWritePreviewDialog(plan, skipped, mw)
        if preview.exec() != preview.DialogCode.Accepted:
            mw.log_panel.log("写回标签已取消，未修改任何文件")
            return

        # v3.2.1 Step 5（Q7）：执行与记账改调 core.write_ops（plan_tag_write
        # 重算 → apply_plan tag-write 专用分支）并加曲库写锁；编辑对话框、
        # 预览、逐条日志与表格同步留在 GUI 侧。
        preview_meta = {str(op.filepath): op for op in plan}
        root = self._write_root() or str(Path(plan[0].filepath).parent)
        with self._write_lock(root, "写回标签") as locked:
            if not locked:
                return
            db = mw._open_library()
            if db is None:
                # 无状态库：旧降级路径（不记账直接写回，仍持锁）
                backup_root = default_backup_root(root, 0)
                raw = execute_write_plan(plan, backup_root)
                rows = [{"src": str(op.filepath), "dst": str(op.filepath),
                         "ok": bool(ok), "error": str(err or ""),
                         "backup": str(op.backup_path or "")}
                        for op, ok, err in raw]
            else:
                try:
                    draft = write_ops.plan_tag_write(
                        root, edits,
                        settings=self._write_settings(),
                        safe_mode_override="off")
                    # 同上：草稿补 root，否则 plan_root 为空、备份 rel 退化
                    draft["root"] = root
                    res = write_ops.apply_plan(
                        db, draft, safe_mode=False,
                        journal_action=ACTION_TAG_WRITE,
                        begin_note="",
                        end_summary=lambda ok, fail: (
                            f"写回标签：成功 {ok} 个，失败 {fail} 个"),
                        with_results=True)
                except write_ops.WriteOpError as exc:
                    mw.log_panel.log_error(f"写回标签未执行: {exc}")
                    QMessageBox.warning(mw, "写回标签未执行", str(exc))
                    return
                rows = list(res.get("results") or [])
            ok_cnt = 0
            for row in rows:
                src = str(row.get("src") or "")
                name = Path(src).name
                if row.get("ok"):
                    ok_cnt += 1
                    op0 = preview_meta.get(src)
                    labels = "、".join(
                        FIELD_LABELS.get(k, k)
                        for k in (getattr(op0, "changed", []) or [])) or "标签"
                    backup = str(row.get("backup") or "")
                    mw.log_panel.log(
                        f"标签已写回: {name}（{labels}；备份: {backup}）")
                    self._sync_result_meta(
                        src, dict(getattr(op0, "new", {}) or {}))
                else:
                    mw.log_panel.log_error(
                        f"标签写回失败: {name} ← {row.get('error') or ''}")
            mw.log_panel.log(
                f"写回标签完成: 成功 {ok_cnt} 个，"
                f"失败 {len(rows) - ok_cnt} 个；可用「撤销上一批」恢复")

    def _organize_move(self) -> None:
        """按模板归整目录：模板输入 → 预览 → 确认执行（可撤销）"""
        mw = self.mw
        if not mw._current_folder:
            mw.log_panel.log("请先选择曲库文件夹")
            return
        items = self._pick_scope("归整目录")
        if items is None:
            return
        if not items:
            mw.log_panel.log("所选范围没有文件")
            return
        if mw.safe_mode_on:
            mw.log_panel.log(
                "安全模式已开启：归整目录会移动原文件，已取消（请先关闭安全模式）")
            return
        template, ok = QInputDialog.getText(
            mw, "归整目录",
            "目标模板（可用 {artist} {album} {title} {track2} {track} {year}）：",
            text=DEFAULT_TEMPLATE)
        if not ok:
            return
        template = (template or "").strip()
        err = validate_template(template)
        if err:
            mw.log_panel.log_error(f"目录归整模板非法: {err}")
            return
        try:
            plan, skipped = build_organize_plan(
                items, mw._current_folder, template)
        except ValueError as exc:
            mw.log_panel.log_error(f"目录归整计划生成失败: {exc}")
            return
        if not plan:
            mw.log_panel.log("没有需要归整的文件（缺歌手/已是目标路径/目标已存在）")
            for sk in skipped:
                if "目标已存在" in sk.why:
                    mw.log_panel.log_error(f"跳过: {sk.path} ← {sk.why}")
            return
        preview = OrganizePreviewDialog(
            plan, skipped, template, mw._current_folder, mw)
        if preview.exec() != preview.DialogCode.Accepted:
            mw.log_panel.log("目录归整已取消，未移动任何文件")
            return

        # v3.2.0 Step 5：执行与记账改调 core.write_ops.apply_plan（与 CLI 同一
        # 服务层）并加曲库写锁；模板校验、预览对话框、日志与表格同步留在 GUI 侧。
        root = self._write_root()
        with self._write_lock(root, "目录归整") as locked:
            if not locked:
                return
            db = mw._open_library()
            if db is None:
                # 无状态库：旧降级路径（不记账直接移动）
                results = execute_organize_plan(plan)
                rows = [{"src": str(op.old_path), "dst": str(op.new_path),
                         "kind": str(getattr(op, "kind", "") or ""),
                         "ok": bool(ok), "error": str(err or "")}
                        for op, ok, err in results]
            else:
                try:
                    res = write_ops.apply_plan(
                        db,
                        {"kind": "organize", "root": root,
                         "items": write_ops.ops_to_items(plan)},
                        safe_mode=False,
                        journal_action=ACTION_ORGANIZE,
                        begin_note="",
                        end_summary=lambda ok, fail: (
                            f"目录归整：成功 {ok} 个，失败 {fail} 个"),
                        with_results=True)
                except write_ops.WriteOpError as exc:
                    mw.log_panel.log_error(f"目录归整未执行: {exc}")
                    QMessageBox.warning(mw, "目录归整未执行", str(exc))
                    return
                rows = list(res.get("results") or [])
            ok_cnt = 0
            for row in rows:
                old_name = Path(row["src"]).name
                if row["ok"]:
                    ok_cnt += 1
                    try:
                        shown = str(Path(row["dst"]).relative_to(
                            mw._current_folder))
                    except ValueError:
                        shown = row["dst"]
                    mw.log_panel.log(f"{old_name} → {shown}")
                    if row["kind"] == KIND_AUDIO:
                        self._on_audio_renamed(row["src"], row["dst"])
                else:
                    mw.log_panel.log_error(
                        f"目录归整失败: {old_name} ← {row['error']}")
            mw.log_panel.log(
                f"目录归整完成: 成功 {ok_cnt} 个，"
                f"失败 {len(rows) - ok_cnt} 个；可用「撤销上一批」还原")

    def _organize_m3u8(self) -> None:
        """导出结果歌单为 m3u8（不覆盖已有文件）"""
        mw = self.mw
        items = self._pick_scope("导出歌单 m3u8")
        if items is None:
            return
        if not items:
            mw.log_panel.log("所选范围没有文件")
            return
        folder = mw._current_folder or str(Path.home())
        default = str(Path(folder)
                      / f"SonicCheck歌单_{datetime.now():%Y%m%d_%H%M}.m3u8")
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出歌单 m3u8", default, "M3U8 歌单 (*.m3u8)")
        if not path:
            return
        result = export_m3u8(items, path)
        if not result.out_path:
            mw.log_panel.log("没有可写入 m3u8 的有效音频")
            for p, why in result.skipped:
                if p:
                    mw.log_panel.log_error(
                        f"m3u8 跳过: {Path(p).name} ← {why}")
            return
        mw.log_panel.log(
            f"歌单 m3u8 已导出（{result.count} 首）: {result.out_path}")
        for p, why in result.skipped:
            mw.log_panel.log(
                f"m3u8 跳过: {Path(p).name if p else '(条目)'} ← {why}")

    # ---------------- 对比 / 去重 / 还原 ----------------
    def _show_readonly_result(self, title: str, text: str, details: str = "",
                              tone: str = "info", action_text: str = "",
                              action_callback=None) -> None:
        """只读结果展示：默认进右侧 Inspector；无 Inspector 的兼容环境退回弹窗。"""
        mw = self.mw
        inspector = getattr(mw, "inspector", None)
        if inspector is not None:
            inspector.show_result(title, text, details=details, tone=tone,
                                  action_text=action_text,
                                  action_callback=action_callback)
            return
        box = QMessageBox(mw)
        box.setWindowTitle(title)
        box.setText(text)
        if details:
            box.setDetailedText(details)
        btn = None
        if action_text and callable(action_callback):
            btn = box.addButton(action_text, QMessageBox.ButtonRole.ActionRole)
        box.exec()
        if btn is not None and box.clickedButton() is btn:
            action_callback()

    def on_play_track(self, filepath: str, parent=None) -> bool:
        """双击歌曲行：调用系统默认播放器打开本地文件（只读，不动文件/账本）。"""
        mw = self.mw
        ok, msg = open_local_track(str(filepath or ""))
        if ok:
            mw.log_panel.log(f"已调用本地播放器：{filepath}")
            return True
        mw.log_panel.log_error(f"无法打开本地播放器：{msg}（{filepath}）")
        if parent is None or parent is mw:
            mw._show_toast(msg, tone="warn")
        else:
            QMessageBox.warning(parent, "本地播放", msg)
        return False

    def on_show_detail(self, filepath: str) -> None:
        """功能 A：查看详情（默认在 Inspector 只读展示；双击已改为本地播放）"""
        mw = self.mw
        item = mw._results.get(filepath)
        if item and item.status == STATUS_DONE:
            mw.inspector.show_detail(item)
        elif item and item.status == STATUS_DRM:
            self._show_readonly_result(
                "DRM 保护",
                f"{item.filename}\n{item.error_message or '受 DRM 保护'}\n\n"
                f"{item.detail.get('drm_hint', channel_hint())}",
                tone="warn")

    def open_detail_legacy(self, filepath: str) -> None:
        """兼容入口：仍打开旧版 DetailDialog（默认已由 Inspector 接管）。"""
        mw = self.mw
        item = mw._results.get(filepath)
        if item and item.status == STATUS_DONE:
            DetailDialog(item, mw).exec()
        else:
            self.on_show_detail(filepath)

    def on_compare(self) -> None:
        """功能 B：同名/同内容文件对比（只读对比进 Inspector）"""
        mw = self.mw
        groups = find_duplicate_groups(list(mw._results.values()))
        if not groups:
            mw.log_panel.log("未发现同名或同内容的重复文件")
            return
        focus = getattr(mw.inspector, "current_item", None)
        mw.inspector.show_compare(groups, focus_item=focus)
        mw.log_panel.log(
            f"已在 Inspector 展示重复组对比：{len(groups)} 组（只读，未改动文件）")

    def open_compare_legacy(self, groups=None) -> None:
        """兼容入口：仍打开旧版 CompareDialog（MODE_COMPARE 只读对比）。"""
        mw = self.mw
        if groups is None:
            groups = find_duplicate_groups(list(mw._results.values()))
        if not groups:
            mw.log_panel.log("未发现同名或同内容的重复文件")
            return
        CompareDialog(groups, MODE_COMPARE, mw).exec()

    def on_dedupe(self) -> None:
        """功能 C：去重清除（V14-2b 可选声纹比对）"""
        mw = self.mw
        done_items = [i for i in mw._results.values()
                      if i.status == STATUS_DONE]
        if len(done_items) < 2:
            mw.log_panel.log("可分析的完整结果不足 2 个，无重复可查")
            return

        box = QMessageBox(mw)
        box.setWindowTitle("去重清除")
        box.setText("去重前可选：启用声纹指纹比对")
        box.setInformativeText(
            "对已扫描的文件计算声纹指纹后再分组，可发现改名、不同音质、\n"
            "live/录音室变体等「签名不同但同一演奏」的重复。计算较耗时"
            "（每首约 0.5~2 秒），可随时取消。")
        chk_fp = QCheckBox("启用声纹比对", box)
        box.setCheckBox(chk_fp)
        btn_dedupe = box.addButton("开始去重",
                                   QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not btn_dedupe:
            return
        if not chk_fp.isChecked():
            self._run_dedupe(None)
            return

        paths = [i.filepath for i in done_items]
        self._fp_cancel = threading.Event()
        self._fp_dlg = QProgressDialog(
            f"正在计算声纹指纹（0/{len(paths)}）…", "取消", 0, len(paths),
            mw)
        self._fp_dlg.setWindowModality(
            __import__('PyQt6.QtCore', fromlist=['Qt']).Qt
            .WindowModality.WindowModal)
        self._fp_dlg.setMinimumDuration(0)
        # 关掉 auto 行为：value 到 max 时 autoClose/autoReset 也会发
        # canceled，会把取消标志误置位（正常完成被当作用户取消）；
        # 完成收尾在 _on_fp_done 手动关窗
        self._fp_dlg.setAutoReset(False)
        self._fp_dlg.setAutoClose(False)
        self._fp_dlg.canceled.connect(self._fp_cancel.set)
        # 批 1c：指纹优先走曲库状态库缓存（命中零 ffmpeg）
        db = mw._open_library()
        worker = _FingerprintWorker(
            paths, self._fp_cancel,
            str(db.db_path) if db is not None else None,
            db.root if db is not None else None)
        worker.signals.progress.connect(self._on_fp_progress)
        # 必须绑 method：lambda 无接收者对象，auto connection 退化为
        # Direct（槽在 worker 线程执行），与主线程 progress 槽竞态
        worker.signals.done.connect(self._on_fp_done)
        QThreadPool.globalInstance().start(worker)

    def _on_fp_progress(self, done: int, total: int) -> None:
        # QProgressDialog.setValue() 内部会 processEvents（Qt 文档行为），
        # value 到 max 时 autoClose 并可能重入处理 done 事件（把 _fp_dlg
        # 置 None）——全程用局部引用，setValue 后必须复查
        dlg = self._fp_dlg
        if dlg is None:
            return
        dlg.setLabelText(f"正在计算声纹指纹（{done}/{total}）…")
        dlg.setValue(done)
        if self._fp_dlg is not dlg:
            return   # setValue 重入期间批次已收尾

    def _on_fp_done(self, fps: dict, fresh: dict) -> None:
        dlg, self._fp_dlg = self._fp_dlg, None
        if dlg is not None:
            # close() 会触发 canceled 信号（QDialog closeEvent→cancel
            # 链路），必须先断开，否则正常完成被误判为用户取消
            try:
                dlg.canceled.disconnect(self._fp_cancel.set)
            except TypeError:
                pass
            dlg.close()
        if self._fp_cancel.is_set():
            self.mw.log_panel.log("声纹比对已取消，未执行去重")
            return
        got = sum(1 for v in fps.values() if v)
        cached = len(fps) - len(fresh)
        self.mw.log_panel.log(
            f"指纹就绪：{got}/{len(fps)} 首"
            + (f"（缓存命中 {cached} 首）" if cached else "")
            + "，开始后台比对")

        # 新采集的指纹由主线程落盘（后台不写库，避免两个连接抢写）
        db = self.mw._library
        if db is not None and fresh:
            for p, (fp, size, mtime) in fresh.items():
                rel = to_rel(db.root, p)
                if not rel:
                    continue
                try:
                    db.set_fingerprint(rel, fp, size, mtime,
                                       FINGERPRINT_VERSION)
                except sqlite3.Error:
                    pass
        self._start_match(fps)

    # ---------------- 后台比对（批 1c） ----------------
    def _start_match(self, fps: dict) -> None:
        """比对放后台：万首库在主线程比对会卡死 UI（v2.0.2 遗留缺陷）"""
        mw = self.mw
        durations = {i.filepath: i.detail.get('meta', {}).get('duration', 0)
                     for i in mw._results.values()
                     if i.status == STATUS_DONE}
        self._match_cancel = threading.Event()
        dlg = QProgressDialog("正在比对声纹指纹…", "取消", 0, 0, mw)
        dlg.setWindowModality(
            __import__('PyQt6.QtCore', fromlist=['Qt']).Qt
            .WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoReset(False)
        dlg.setAutoClose(False)
        dlg.canceled.connect(self._match_cancel.set)
        self._match_dlg = dlg

        worker = _MatchWorker(fps, durations, self._match_cancel)
        worker.signals.progress.connect(self._on_match_progress)
        worker.signals.done.connect(self._on_match_done)
        QThreadPool.globalInstance().start(worker)

    def _on_match_progress(self, done: int, total: int) -> None:
        dlg = self._match_dlg
        if dlg is None:
            return
        dlg.setMaximum(max(1, total))
        dlg.setLabelText(f"正在比对声纹指纹（{done}/{total}）…")
        dlg.setValue(done)
        if self._match_dlg is not dlg:
            return   # setValue 重入期间批次已收尾

    def _on_match_done(self, matches: dict) -> None:
        dlg, self._match_dlg = self._match_dlg, None
        if dlg is not None:
            try:
                dlg.canceled.disconnect(self._match_cancel.set)
            except TypeError:
                pass
            dlg.close()
        if self._match_cancel.is_set():
            self.mw.log_panel.log("声纹比对已取消，未执行去重")
            return
        pairs = sum(len(v) for v in matches.values()) // 2
        self.mw.log_panel.log(f"声纹比对完成：命中 {pairs} 对")
        self._run_dedupe(None, fp_matches=matches)

    def _run_dedupe(self, fingerprints: dict, fp_matches: dict = None) -> None:
        """去重主流程（fingerprints / fp_matches 均可为 None）

        fp_matches（批 1c）：后台已算好的声纹比对结果，传入时不再重复比对。
        """
        mw = self.mw
        groups = find_duplicate_groups(list(mw._results.values()),
                                       fingerprints=fingerprints,
                                       fp_matches=fp_matches)
        if not groups:
            mw.log_panel.log(
                "未发现同名、同内容或声纹相似的重复文件")
            return
        dialog = CompareDialog(groups, MODE_DEDUPE, mw)
        if dialog.exec() != CompareDialog.DialogCode.Accepted:
            mw.log_panel.log("去重清除已取消，未移动任何文件")
            return

        if mw.safe_mode_on:
            # 安全模式：不碰任何文件，只把被清除项从结果列表移除
            cleared = [i for g in groups for i in g.clear]
            for i in cleared:
                mw._results.pop(i.filepath, None)
            mw.result_table.remove_rows_by_paths(
                [i.filepath for i in cleared])
            mw._refresh_summary()
            mw.log_panel.log(
                f"安全模式：{len(cleared)} 个被清除项已从结果列表移除"
                "（原文件未动）；保留项将在产出操作时复制到安全输出目录")
            return

        # v3.2.1 Step 5（Q7）：计划构建与执行记账改调 core.write_ops
        # （plan_dedupe → apply_plan dedupe 分支）并加曲库写锁；确认对话框、
        # 逐条日志与表格同步留在 GUI 侧。
        root = self._write_root()
        with self._write_lock(root, "去重清除") as locked:
            if not locked:
                return
            try:
                draft = write_ops.plan_dedupe(
                    root, groups, settings=self._write_settings(),
                    safe_mode_override="off")
                # plan_* 草稿不含 root（CLI 由 plan_store.create_plan 注入）；
                # 直接 apply_plan 前必须补上，否则还原清单会写错位置
                draft["root"] = root
            except write_ops.WriteOpError as exc:
                mw.log_panel.log_error(f"去重清除未执行: {exc}")
                QMessageBox.warning(mw, "去重清除未执行", str(exc))
                return
            db = mw._open_library()
            if db is None:
                # 无状态库：旧降级路径（不记账；还原清单照写，仍持锁）
                ops = [MoveOp(str(it.get("src") or ""),
                              str(it.get("dst") or ""),
                              str(it.get("kind") or ""),
                              str(it.get("reason") or ""))
                       for it in draft["items"]]
                raw = execute_move_plan(ops)
                moved = [(str(op.new_path), str(op.old_path))
                         for op, ok, _err in raw if ok]
                if moved:
                    record_restore_map(
                        str(Path(root) / CLEAR_DIR_NAME), moved)
                rows = [{"src": str(op.old_path), "dst": str(op.new_path),
                         "kind": str(op.kind or ""), "ok": bool(ok),
                         "error": str(err or ""),
                         "reason": str(op.group_label or "")}
                        for op, ok, err in raw]
            else:
                try:
                    res = write_ops.apply_plan(
                        db, draft, safe_mode=False,
                        journal_action=ACTION_MOVE,
                        batch_kind="dedupe",
                        begin_note="",
                        end_summary=lambda ok, fail: (
                            f"移入 {CLEAR_DIR_NAME}/ {ok} 个，失败 {fail} 个"),
                        with_results=True)
                except write_ops.WriteOpError as exc:
                    mw.log_panel.log_error(f"去重清除未执行: {exc}")
                    QMessageBox.warning(mw, "去重清除未执行", str(exc))
                    return
                rows = list(res.get("results") or [])
                reasons = {str(it.get("src") or ""): str(it.get("reason") or "")
                           for it in draft["items"]}
                for row in rows:
                    row["reason"] = reasons.get(str(row.get("src") or ""), "")
            ok_cnt = 0
            cleared_paths = []  # 已移走的音频路径：从结果表移除（与安全模式一致）
            for row in rows:
                src = str(row.get("src") or "")
                name = Path(src).name
                if row.get("ok"):
                    ok_cnt += 1
                    mw.log_panel.log(
                        f"已移入 {CLEAR_DIR_NAME}/: {name}"
                        f"（{row.get('reason') or ''}）")
                    if row.get("kind") == KIND_AUDIO:
                        cleared_paths.append(src)
                else:
                    mw.log_panel.log(
                        f"移动失败: {name} ← {row.get('error') or ''}")
            if cleared_paths:
                # 被清除项移出结果列表：避免后续重命名/改名误操作 _待清除 里的文件
                for p in cleared_paths:
                    mw._results.pop(p, None)
                mw.result_table.remove_rows_by_paths(cleared_paths)
                mw._refresh_summary()
            mw._refresh_restore_enabled()
            mw.log_panel.log(
                f"去重完成: 移入 {CLEAR_DIR_NAME}/ 共 {ok_cnt} 个，"
                f"失败 {len(rows) - ok_cnt} 个；可点「还原清除」移回，"
                f"确认无误后手动删除该目录")

    def on_restore(self) -> None:
        """功能 C+：把 _待清除/ 里的文件按记录移回原位"""
        mw = self.mw
        root = self._write_root()
        if not root:
            mw.log_panel.log("请先选择曲库文件夹")
            return
        clear_dir = str(Path(root) / CLEAR_DIR_NAME)
        # v3.2.2：确认前只读预览（prune=False 不改写 restore_map），
        # 确认后持写锁再重建计划 + 清理死条目 + 执行，锁占用时零写入。
        plan, skipped = build_restore_plan(clear_dir, prune=False)
        for path, why in skipped:
            mw.log_panel.log(f"还原跳过: {Path(path).name} ← {why}")
        if not plan:
            mw.log_panel.log("没有可还原的文件（_待清除 为空或已全部还原）")
            mw._refresh_restore_enabled()
            return

        box = QMessageBox(mw)
        box.setWindowTitle("还原清除")
        box.setText(f"将把 {len(plan)} 个文件从 {CLEAR_DIR_NAME}/ 移回原来的位置，继续？")
        box.addButton("还原", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton().text() != "还原":
            mw.log_panel.log("还原已取消")
            return

        with self._write_lock(root, "还原清除") as locked:
            if not locked:
                return
            # 锁内重建（默认 prune=True：清理 manifest 死条目，并防止
            # 确认期间文件状态变化导致计划过期）
            plan, _skipped2 = build_restore_plan(clear_dir)
            if not plan:
                mw.log_panel.log(
                    "没有可还原的文件（_待清除 为空或已全部还原）")
                mw._refresh_restore_enabled()
                return
            db = mw._open_library()
            batch_id = self._begin(db, "restore")
            results = execute_move_plan(plan)
            ok_cnt = 0
            restored = []
            for op, ok, err in results:
                name = Path(op.new_path).name
                if ok:
                    ok_cnt += 1
                    restored.append(op.old_path)
                    mw.log_panel.log(f"已还原: {name}")
                    if op.kind == 'audio':
                        self._on_audio_renamed(op.old_path, op.new_path)
                else:
                    mw.log_panel.log_error(f"还原失败: {name} ← {err}")
            if restored:
                prune_restore_map(clear_dir, restored)
            self._record(db, batch_id, ACTION_RESTORE, results)
            self._end(db, batch_id,
                      f"还原 {ok_cnt} 个，失败 {len(results) - ok_cnt} 个")
        mw._refresh_restore_enabled()
        mw.log_panel.log(
            f"还原完成: 成功 {ok_cnt} 个，失败 {len(results) - ok_cnt} 个")

    # ---------------- 歌单 ----------------
    def on_playlist(self) -> None:
        """功能 E：歌单匹配复制到新文件夹"""
        from PyQt6.QtWidgets import QApplication
        from widgets.playlist_dialog import PlaylistDialog
        mw = self.mw
        dialog = PlaylistDialog(list(mw._results.values()), mw)
        if dialog.exec() != PlaylistDialog.DialogCode.Accepted:
            return
        mr = dialog.match_result
        if mr is None or not mr.matched:
            mw.log_panel.log("歌单没有匹配到任何文件，未执行复制")
            return

        # v3.2.2：复制产出与未匹配清单都落盘，接受后全程持写锁；锁占用零写入
        root = self._write_root()
        with self._write_lock(root, "歌单复制") as locked:
            if not locked:
                return
            db = mw._open_library()
            batch_id = self._begin(db, "playlist")
            try:
                copied, failed, dest_dir = copy_matched(
                    mr.matched,
                    str(mw._safe_root()) if mw.safe_mode_on
                    else mw._current_folder,
                    dialog.playlist_name)
            except OSError as exc:
                # 歌单名净化后仍可能撞 Windows 保留名/目标被占用等
                mw.log_panel.log_error(f"歌单文件夹创建失败: {exc}")
                self._end(db, batch_id, "歌单文件夹创建失败")
                return
            audio_copied = len({c[1] for c in copied})
            if db is not None and batch_id:
                # 复制产出是副本：如实记账但不可自动撤销
                try:
                    for src, dst in copied:
                        record_one(db, batch_id, ACTION_COPY, src, dst,
                                   reason=dialog.playlist_name, reversible=False)
                    for src, err in failed:
                        record_one(db, batch_id, ACTION_COPY, src, "",
                                   reason=dialog.playlist_name, ok=False,
                                   error=err, reversible=False)
                except sqlite3.Error as exc:
                    mw.log_panel.log_error(f"变更记账失败: {exc}")
            self._end(db, batch_id,
                      f"歌单「{dialog.playlist_name}」复制 {audio_copied} 个文件")
            if mw.safe_mode_on:
                mw.log_panel.log(
                    f"安全模式：歌单文件夹建在安全输出目录 {dest_dir}")
            mw.log_panel.log(
                f"歌单「{dialog.playlist_name}」: 复制 {audio_copied} 个文件到 "
                f"{dest_dir}（未匹配 {len(mr.unmatched)} 首）")
            for src, err in failed:
                mw.log_panel.log_error(
                    f"复制失败: {Path(src).name} ← {err}")
            if mr.unmatched:
                miss_text = "\n".join(
                    f"{e.title} - {e.artist}" if e.artist else e.title
                    for e in mr.unmatched)
                try:
                    miss_path = Path(dest_dir) / "未匹配清单.txt"
                    miss_path.write_text(miss_text, encoding="utf-8")
                    mw.log_panel.log(f"未匹配清单已写入: {miss_path}")
                except OSError as exc:
                    mw.log_panel.log_error(f"未匹配清单写入失败: {exc}")
                # 未匹配清单同步到剪贴板，方便去别处置歌
                QApplication.clipboard().setText(miss_text)
                mw.log_panel.log("未匹配清单已复制到剪贴板")

    # ---------------- 变更历史（v2.1 批 0） ----------------
    def _finish_undo_side_effects(self, db, original_batch: dict,
                                  undo_batch_id: int,
                                  selected_journal_ids: list = None) -> None:
        """撤销副作用共享 helper（主窗口撤销上一批 & 回执中心共用）。

        - 原批次 kind=='restore'：只把本次实际成功撤销的条目补回还原清单；
          条目级撤销时 selected_journal_ids 限定只补选中且成功的条目；
        - 刷新「还原清除」按钮状态。
        """
        if original_batch.get("kind") == "restore":
            sel = (set(int(x) for x in selected_journal_ids)
                   if selected_journal_ids is not None else None)
            moved = []
            for e in db.journal_of_batch(undo_batch_id):
                if not e.get("ok"):
                    continue
                if e.get("action") != ACTION_UNDO:
                    continue
                if sel is not None and int(e.get("undo_of") or 0) not in sel:
                    continue
                src, dst = e.get("src"), e.get("dst")
                if src and dst:
                    # 撤销 restore 时 src=原位置、dst=_待清除/...；还原清单
                    # 要写 new(_待清除)→old(原位置)，故 (dst, src)
                    moved.append((dst, src))
            if moved:
                record_restore_map(
                    str(Path(self.mw._current_folder) / CLEAR_DIR_NAME), moved)
        elif original_batch.get("kind") in ("dedupe", "quarantine"):
            # v3.2.2：撤销去重 / 隔离区批次把文件移回原位后，同步清 restore_map 死条目
            write_ops.prune_dedupe_restore_map(
                db, undo_batch_id, selected_journal_ids)
        refresh = getattr(self.mw, "_refresh_restore_enabled", None)
        if callable(refresh):
            refresh()

    def on_undo_batch(self) -> None:
        """撤销最近一批仍可撤销的变更（journal 反向操作，不删任何记录）"""
        mw = self.mw
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法撤销")
            return
        try:
            batch = db.last_undoable_batch()
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取变更历史失败: {exc}")
            return
        if batch is None:
            mw.log_panel.log("没有可撤销的变更")
            return

        plan, skipped = build_undo_plan(db, batch["id"])
        for path, why in skipped:
            mw.log_panel.log(f"撤销跳过: {Path(path).name} ← {why}")
        if not plan:
            mw.log_panel.log(
                f"批次 #{batch['id']} 没有可自动撤销的条目（原因见上方）")
            return

        kind = BATCH_KIND_LABELS.get(batch["kind"], batch["kind"])
        box = QMessageBox(mw)
        box.setWindowTitle("撤销变更")
        box.setText(f"将撤销批次 #{batch['id']}（{kind}）的 "
                    f"{len(plan)} 项变更，继续？")
        box.setInformativeText(
            "撤销会把文件移回原位置；写回标签则从写前备份恢复原文件。"
            "原位置已被占用、文件已不在记录位置、或文件在写标签后又被修改的"
            "条目会自动跳过——绝不覆盖、绝不删除任何文件。\n"
            "撤销本身也会记入变更历史，可再次撤销（= 重做）。")
        btn_ok = box.addButton("撤销", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not btn_ok:
            mw.log_panel.log("撤销已取消，未移动任何文件")
            return

        # v3.2.0 Step 5：与 CLI undo 共用曲库写锁。预览与确认放在锁外（不占着
        # 锁等用户），写阶段加锁，锁失败零写入；execute_undo 逐条校验，绝不覆盖。
        with self._write_lock(self._write_root(), "撤销上一批") as locked:
            if not locked:
                return
            try:
                undo_batch_id = db.begin_batch("undo")
                ok_cnt, fail_cnt, _ = execute_undo(db, batch["id"],
                                                   undo_batch_id)
                db.end_batch(
                    undo_batch_id,
                    f"撤销批次 #{batch['id']}：成功 {ok_cnt} 个，"
                    f"失败 {fail_cnt} 个")
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"撤销过程中记账失败: {exc}")
                return

            self._finish_undo_side_effects(db, batch, undo_batch_id)
        mw.log_panel.log(
            f"已撤销批次 #{batch['id']}（{kind}）：成功 {ok_cnt} 个，"
            f"失败 {fail_cnt} 个；表格可能已过期，建议重新扫描")

    def on_change_report(self) -> None:
        """导出某一批的变更报告（.md / .csv / .html）"""
        mw = self.mw
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法导出变更报告")
            return
        try:
            batches = db.list_batches(50)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取变更历史失败: {exc}")
            return
        if not batches:
            mw.log_panel.log("还没有任何变更记录")
            return

        labels = [
            f"#{b['id']} {BATCH_KIND_LABELS.get(b['kind'], b['kind'])}"
            f" {b['started']}｜{b['summary'] or '—'}"
            for b in batches]
        choice, ok = QInputDialog.getItem(
            mw, "导出变更报告", "选择批次:", labels, 0, False)
        if not ok:
            return
        batch_id = batches[labels.index(choice)]["id"]

        default = str(Path(mw._current_folder or str(Path.home()))
                      / f"SonicCheck变更_批次{batch_id}_"
                        f"{datetime.now():%Y%m%d_%H%M}.md")
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出变更报告", default,
            "Markdown (*.md);;CSV (*.csv);;HTML (*.html)")
        if not path:
            return
        try:
            rows, real_path = export_batch_report(db, batch_id, path)
        except OSError as exc:
            mw.log_panel.log_error(f"变更报告导出失败: {exc}")
            return
        mw.log_panel.log(f"变更报告已导出（{rows} 条）: {real_path}")

    # ---------------- 整理记录 / 回执中心（v2.6.0） ----------------
    def _export_receipt_to(self, parent, db, batch_id: int,
                           path: str) -> None:
        """导出回执（回执中心对话框与工作台共享）。"""
        mw = self.mw
        try:
            real = receipt_ops.export_receipt(db, batch_id, path)
        except Exception as exc:
            mw.log_panel.log_error(f"回执导出失败: {exc}")
            QMessageBox.warning(parent, "导出失败",
                                f"回执导出失败：{exc}")
            return
        mw.log_panel.log(f"回执已导出: {real}")

    def _apply_receipt_undo(self, parent, db, batch_id: int,
                            entry_ids, refresh_cb, refresh_marks_cb) -> None:
        """撤销回执批次条目（对话框与工作台共享）。

        v3.2.0 Step 5：预览与执行改调 ``core.write_ops.preview_undo`` /
        ``undo_batch``（与 CLI ``undo`` 同一服务层），执行阶段加曲库写锁；
        确认弹窗、撤销副作用与日志文案留在 GUI 侧。
        """
        mw = self.mw
        selected = list(entry_ids or [])
        try:
            preview = write_ops.preview_undo(db, batch_id, selected or None)
        except Exception as exc:
            mw.log_panel.log_error(f"生成撤销计划失败: {exc}")
            QMessageBox.warning(parent, "撤销失败",
                                f"生成撤销计划失败：{exc}")
            return
        will_undo = list(preview.get("will_undo") or [])
        skipped = list(preview.get("skipped") or [])
        if not will_undo:
            reasons = []
            for s in skipped:
                r = str(s.get("reason") or "").strip()
                if r and r not in reasons:
                    reasons.append(r)
            text = f"批次 #{batch_id} 当前没有可自动撤销的条目"
            if reasons:
                text += "：" + "；".join(reasons[:3])
            mw.log_panel.log(text)
            QMessageBox.information(parent, "无可撤销条目", text)
            refresh_cb()
            return
        n_files = sum(1 for x in will_undo
                      if str(x.get("source")) == "journal")
        n_decisions = len(will_undo) - n_files
        total = len(will_undo)
        scope = (f"所选 {total} 项" if selected
                 else f"整批 {total} 项")
        lines = [
            f"将撤销批次 #{batch_id} 的{scope}"
            f"（文件 {n_files} 条、决定 {n_decisions} 条）。",
            "文件条目会把文件移回原位置；决定条目按当前状态校验后回退；",
            "原位置被占用、文件已变动或状态已改变等条目会自动跳过——"
            "绝不覆盖。",
            "撤销本身也会记入整理记录，可再次撤销（= 重做）。",
        ]
        if skipped:
            reasons = []
            for s in skipped:
                r = str(s.get("reason") or "").strip()
                if r and r not in reasons:
                    reasons.append(r)
            lines.append(f"另有 {len(skipped)} 项将被跳过："
                         + "；".join(reasons[:3]))
        ans = QMessageBox.question(
            parent, "确认撤销", "\n".join(lines),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ans != QMessageBox.StandardButton.Yes:
            return
        original = db.get_batch(batch_id) or {
            "id": batch_id, "kind": ""}
        # 确认弹窗在锁外；写阶段加锁，锁失败零写入。
        with self._write_lock(self._write_root(), "回执撤销") as locked:
            if not locked:
                refresh_cb()
                return
            try:
                res = write_ops.undo_batch(db, batch_id, selected or None)
            except Exception as exc:
                mw.log_panel.log_error(f"撤销失败: {exc}")
                QMessageBox.warning(parent, "撤销失败", f"撤销失败：{exc}")
                refresh_cb()
                return
            ok = int(res.get("ok") or 0)
            fail = int(res.get("failed") or 0)
            skipped2 = list(res.get("skipped") or [])
            undo_batch_id = int(res.get("undo_batch_id") or 0)
            selected_journal_ids = None
            if selected:
                selected_journal_ids = [
                    int(eid) for src, eid in selected
                    if str(src) == "journal"]
            if undo_batch_id:
                self._finish_undo_side_effects(
                    db, original, undo_batch_id, selected_journal_ids)
            refresh_marks_cb()
            for s in skipped2:
                target = s.get("target") or f"条目 #{s.get('entry_id')}"
                mw.log_panel.log(
                    f"撤销跳过: {target} ← {s.get('reason', '')}")
            mw.log_panel.log(
                f"回执撤销完成（批次 #{batch_id}）：成功 {ok}、"
                f"失败 {fail}、跳过 {len(skipped2)}")
        refresh_cb()

    def on_receipts(self) -> None:
        """打开回执中心：展示当前库批次/明细，支持条目级撤销与导出回执"""
        from widgets.receipt_center_dialog import ReceiptCenterDialog
        mw = self.mw
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法查看整理记录")
            return
        root = str(mw._current_folder or getattr(db, "root", "") or "")
        name = Path(root).name if root else ""
        dialog = ReceiptCenterDialog(name, root, mw)

        def refresh_tables() -> None:
            try:
                batches = receipt_ops.list_receipt_batches(db, limit=200)
            except Exception as exc:
                mw.log_panel.log_error(f"读取整理记录失败: {exc}")
                batches = []
            dialog.set_batches(batches)

        def refresh_result_marks() -> None:
            try:
                mw.result_table.set_marks(enrich(db, db.list_marks()))
            except Exception:
                pass

        def on_export(batch_id, path) -> None:
            self._export_receipt_to(dialog, db, batch_id, path)

        def on_undo(batch_id, entry_ids) -> None:
            self._apply_receipt_undo(
                dialog, db, batch_id, entry_ids,
                refresh_tables, refresh_result_marks)

        dialog.undo_requested.connect(on_undo)
        dialog.export_requested.connect(on_export)
        dialog.refresh_requested.connect(refresh_tables)
        refresh_tables()
        try:
            dialog.exec()
        finally:
            refresh_result_marks()
            mw._refresh_restore_enabled()

    # ---------------- 待处理队列（批 1） ----------------
    def on_marks(self) -> None:
        """打开待处理队列：先按当前结果刷新标记（含重复组），再让用户处置"""
        self._open_marks("")

    def open_marks_for_item(self, filepath: str = "") -> None:
        """Inspector 入口：打开待处理队列并预填当前曲目（若它有待处理标记）"""
        self._open_marks(str(filepath or ""))

    def _open_marks(self, focus_path: str = "") -> None:
        mw = self.mw
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法查看待处理队列")
            return
        try:
            mw.scan.refresh_marks(db, with_groups=True)
            rows = enrich(db, pending_marks(db))
            self._attach_ai_notes(db, rows)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取标记失败: {exc}")
            return
        if not rows:
            mw.log_panel.log("没有待处理的标记")
            return

        dialog = MarksDialog(rows, mw, focus_path=focus_path)
        if focus_path and not dialog.focus_selected:
            mw.log_panel.log(
                "当前曲目没有待处理标记（已打开完整待处理队列）")
        if dialog.exec() != MarksDialog.DialogCode.Accepted:
            return
        d = dialog.decision
        decided_pairs = ([(mid, STATUS_KEEP) for mid in d.keep]
                         + [(mid, STATUS_IGNORED) for mid in d.ignored])
        batch_id = None
        if decided_pairs:
            summary = (f"待处理队列：保留 {len(d.keep)} 条 / "
                       f"忽略 {len(d.ignored)} 条")
            try:
                batch_id = db.begin_batch("decide", summary, backup=False)
                apply_mark_decisions_batch(db, batch_id, decided_pairs)
                db.end_batch(batch_id, summary)
            except Exception as exc:
                if batch_id is not None:
                    try:
                        db.end_batch(batch_id, f"标记决定失败：{exc}")
                    except Exception:
                        pass
                mw.log_panel.log_error(f"标记决定落库失败: {exc}")
        if d.quarantine:
            self._run_quarantine(d.quarantine)
        try:
            mw.result_table.set_marks(enrich(db, db.list_marks()))
        except sqlite3.Error:
            pass
        mw.log_panel.log(
            f"待处理队列：保留 {len(d.keep)} 条，忽略 {len(d.ignored)} 条，"
            f"移入隔离区 {len(d.quarantine)} 个文件；"
            f"剩余待处理 {db.count_marks('pending')} 条")

    def _run_quarantine(self, paths: list) -> int:
        """把文件移入 _待清除/ 隔离区：journal 记账 + 还原清单 + 清标记。

        与去重清除同一套机制——同隔离区、同还原清单，因此「还原清除」
        与「撤销上一批」对两条来路一视同仁。返回成功移入的文件数
        （安全模式 / 锁被占用 / 服务层拒绝 / 无计划 → 0）。

        v3.2.1 Step 5（Q7）：改走 core.write_ops（move_ops_to_items 组 dedupe
        执行草稿 → apply_plan）并加曲库写锁；批次类别保持 GUI 历史口径
        ``quarantine``，journal 条目动作仍是 ``move``。
        """
        mw = self.mw
        if mw.safe_mode_on:
            # 安全模式：不碰文件，只从结果列表移除；标记保留，仍可再处理
            for p in paths:
                mw._results.pop(p, None)
            mw.result_table.remove_rows_by_paths(paths)
            mw._refresh_summary()
            mw.log_panel.log(
                f"安全模式：{len(paths)} 个文件未移动，仅从结果列表移除"
                "（标记保留，仍可再次处理）")
            return 0

        root = self._write_root()
        plan, _ = build_quarantine_plan(paths, root, "待处理队列人工处置")
        if not plan:
            mw.log_panel.log("没有可隔离的文件")
            return 0
        with self._write_lock(root, "隔离区处置") as locked:
            if not locked:
                return 0
            db = mw._open_library()
            if db is None:
                # 无状态库：旧降级路径（不记账；还原清单照写，仍持锁）
                raw = execute_move_plan(plan)
                moved = [(str(op.new_path), str(op.old_path))
                         for op, ok, _err in raw if ok]
                if moved:
                    record_restore_map(
                        str(Path(root) / CLEAR_DIR_NAME), moved)
                rows = [{"src": str(op.old_path), "dst": str(op.new_path),
                         "kind": str(op.kind or ""), "ok": bool(ok),
                         "error": str(err or "")}
                        for op, ok, err in raw]
            else:
                draft = {
                    "kind": "dedupe", "root": root,
                    "params": {"keep_strategy": "manual"},
                    "items": write_ops.move_ops_to_items(plan),
                }
                try:
                    res = write_ops.apply_plan(
                        db, draft, safe_mode=False,
                        journal_action=ACTION_MOVE,
                        batch_kind="quarantine",
                        begin_note="",
                        end_summary=lambda ok, fail: (
                            f"移入隔离区 {ok} 个，失败 {fail} 个"),
                        with_results=True)
                except write_ops.WriteOpError as exc:
                    mw.log_panel.log_error(f"隔离区处置未执行: {exc}")
                    QMessageBox.warning(mw, "隔离区处置未执行", str(exc))
                    return 0
                rows = list(res.get("results") or [])
            ok_cnt = 0
            cleared = []        # 已移走的音频路径
            for row in rows:
                src = str(row.get("src") or "")
                name = Path(src).name
                if row.get("ok"):
                    ok_cnt += 1
                    if row.get("kind") == KIND_AUDIO:
                        cleared.append(src)
                    mw.log_panel.log(f"已移入 {CLEAR_DIR_NAME}/: {name}")
                else:
                    mw.log_panel.log_error(
                        f"移动失败: {name} ← {row.get('error') or ''}")
            if cleared:
                for p in cleared:
                    mw._results.pop(p, None)
                mw.result_table.remove_rows_by_paths(cleared)
                if db is not None:
                    try:
                        dismiss_marks_of(db, cleared)
                    except sqlite3.Error:
                        pass
                mw._refresh_summary()
            mw._refresh_restore_enabled()
            mw.log_panel.log(
                f"隔离区处置完成：移入 {ok_cnt} 个，"
                f"失败 {len(rows) - ok_cnt} 个；可「还原清除」移回，"
                f"或「撤销上一批」回滚")
            return ok_cnt

    # ---------------- AI 辅助（批 2） ----------------
    def _attach_ai_notes(self, db, rows: list) -> None:
        """给队列行附加已缓存的 AI 结论；没有结论的行保持空"""
        for r in rows:
            try:
                st = os.stat(r["abs_path"])
            except OSError:
                continue
            key = verdict_cache_key(r["rel_path"], st.st_size, st.st_mtime)
            try:
                hit = db.get_ai_cache(key)
            except sqlite3.Error:
                continue
            if hit and hit["payload"]:
                r["ai_note"] = hit["payload"]

    def on_ai(self, action: str) -> None:
        """AI 助手分派：verdict / verdict_image / naming / brief / dupkeep / query / settings"""
        mw = self.mw
        if action == "settings":
            self.on_settings()
            return
        cfg = self._load_ai_cfg()
        if not ai_is_ready(cfg):
            if ai_key_status() == "vault_locked":
                if hasattr(mw, "_check_portable_vault_locked"):
                    mw._check_portable_vault_locked()
                mw.log_panel.log(
                    "AI 凭据已锁定，解锁后可用：点击顶部提示条「解锁」"
                    "输入保险箱口令（仅本次会话有效）")
            elif normalize_provider(getattr(cfg, "provider_type", "")) \
                    == PROVIDER_OLLAMA:
                mw.log_panel.log(
                    "AI 未配置或未启用：先在「AI 助手 ▾ → AI 设置…」里"
                    "选择 Ollama 预设并填接口地址与模型（Key 可留空）")
            else:
                mw.log_panel.log(
                    "AI 未配置或未启用：先在「AI 助手 ▾ → AI 设置…」里"
                    "填接口地址、模型与 API Key")
            return
        if action == "verdict_image" and not ai_supports_vision(cfg):
            mw.log_panel.log_error(
                "当前 AI Provider 未声明视觉能力（视觉能力未勾选），"
                "多模态灰区裁决已禁用；请在「AI 设置」勾选"
                "「模型支持图片输入」或切换支持视觉的模型")
            return
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，AI 结论无处缓存，已跳过")
            return
        if action == "verdict":
            self._ai_verdict(cfg, db)
        elif action == "verdict_image":
            self._ai_multimodal(cfg, db)
        elif action == "naming":
            self._ai_naming(cfg, db)
        elif action == "brief":
            self._ai_brief(cfg, db)
        elif action == "dupkeep":
            self._ai_dupkeep(cfg, db)
        elif action == "query":
            self._ai_query(cfg, db)

    def _confirm_ai(self, title: str, text: str, info: str) -> bool:
        """AI 任务执行前的预览→确认：预算透明，先算后花"""
        mw = self.mw
        box = QMessageBox(mw)
        box.setWindowTitle(title)
        box.setText(text)
        box.setInformativeText(info)
        btn = box.addButton("开始", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is btn

    def _start_ai(self, cfg, batches: list, on_done) -> None:
        mw = self.mw
        self._ai_cancel = threading.Event()
        worker = _AIWorker(cfg, batches, self._ai_cancel)
        worker.signals.progress.connect(
            lambda k, n: mw.log_panel.log(f"AI 请求 {k}/{n}…"))
        worker.signals.done.connect(on_done)
        QThreadPool.globalInstance().start(worker)

    # ---- 能力一：灰区音质裁决 ----
    def _ai_verdict(self, cfg, db) -> None:
        """本地预筛 → 缓存过滤 → 预算确认 → 后台批量 → 写缓存"""
        mw = self.mw
        items = [i for i in mw._results.values() if i.status == STATUS_DONE]
        grey, reasons = split_grey(items)
        if not grey:
            mw.log_panel.log(
                "没有灰区样本：本地规则结论明确，无需 AI（省 token）")
            return

        todo: list = []      # [(item, 灰区原因, 缓存键)]
        cached = 0
        for item, why in reasons:
            rel = to_rel(db.root, item.filepath)
            if not rel:
                continue
            try:
                st = os.stat(item.filepath)
            except OSError:
                continue
            key = verdict_cache_key(rel, st.st_size, st.st_mtime)
            if db.get_ai_cache(key) is not None:
                cached += 1
                continue
            todo.append((item, why, key))
        if not todo:
            mw.log_panel.log(
                f"灰区 {len(grey)} 条全部命中缓存，无需请求（省 token）")
            return

        plan = plan_verdict_budget(len(todo), cfg.batch_size, cfg.max_tokens)
        batches, meta = [], []
        for start in range(0, len(todo), max(1, cfg.batch_size)):
            chunk = todo[start:start + max(1, cfg.batch_size)]
            batches.append(build_verdict_messages(
                [c[0] for c in chunk], [(c[0], c[1]) for c in chunk]))
            meta.append(chunk)
        preview = describe_payload_text(
            [m for batch in batches for m in batch],
            summary=f"指标行 {len(todo)} 条"
                    "（含文件名、歌名/歌手标签与声学指标）")
        if not self._confirm_ai(
                "AI 灰区裁决",
                f"灰区样本 {len(todo)} 条"
                + (f"（另有 {cached} 条已命中缓存）" if cached else ""),
                plan.describe()
                + "\n\n每首只送一行指标；结论只作建议，不改判定口径。"
                + "\n\n" + preview):
            return
        if not plan.within_limit:
            mw.log_panel.log_error(
                f"预算超限已拒绝：{plan.describe()}；"
                f"可在 AI 设置里调高上限，或先处理掉一部分样本")
            return
        self._start_ai(cfg, batches, self._on_ai_verdict_done(cfg, db, meta))

    def _on_ai_verdict_done(self, cfg, db, meta: list):
        mw = self.mw

        def _done(results: list) -> None:
            ok_n = fail_n = 0
            for (ok, content, _usage), chunk in zip(results, meta):
                if not ok:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 请求失败: {content}")
                    continue
                try:
                    parsed = parse_verdict_reply(content)
                except AIError as exc:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 回复无法解析: {exc}")
                    continue
                for idx, v in parsed.items():
                    if not (0 <= idx < len(chunk)):
                        continue
                    _item, why, key = chunk[idx]
                    try:
                        db.set_ai_cache(key, "verdict", cfg.model,
                                        {**v, "grey_reason": why})
                        ok_n += 1
                    except sqlite3.Error as exc:
                        mw.log_panel.log_error(f"AI 结论缓存失败: {exc}")
            mw.log_panel.log(
                f"AI 灰区裁决完成：{ok_n} 条建议已缓存，失败 {fail_n} 批；"
                f"打开「待处理队列」可看到 AI 建议列")
        return _done

    # ---- 能力二：文件名规范化建议 ----
    def _ai_naming(self, cfg, db) -> None:
        """请求建议 → 生成改名计划 → 预览 → 确认后走统一改名执行链"""
        mw = self.mw
        items = self._pick_scope("AI 命名建议")
        if not items:
            if items is not None:
                mw.log_panel.log("所选范围没有文件")
            return

        todo: list = []          # [(item, 缓存键)]
        suggestions: dict = {}   # filepath -> 建议主干（含缓存命中的）
        for item in items:
            if item.status != STATUS_DONE:
                continue
            rel = to_rel(db.root, item.filepath)
            if not rel:
                continue
            key = naming_cache_key(rel, item.stem)
            hit = db.get_ai_cache(key)
            if hit and hit["payload"].get("name"):
                suggestions[item.filepath] = hit["payload"]["name"]
                continue
            todo.append((item, key))

        if todo:
            batches, meta = [], []
            for start in range(0, len(todo), max(1, cfg.batch_size)):
                chunk = todo[start:start + max(1, cfg.batch_size)]
                batches.append(build_naming_messages([c[0] for c in chunk]))
                meta.append(chunk)
            plan = plan_messages_budget(
                batches, cfg.max_tokens, reply_tokens=80 * len(todo))
            preview = describe_payload_text(
                [m for batch in batches for m in batch],
                summary=f"曲目 {len(todo)} 条"
                        "（含文件名、歌名/歌手标签；不含音频内容）")
            if not self._confirm_ai(
                    "AI 命名建议",
                    f"待规范化 {len(todo)} 个文件"
                    + (f"（另有 {len(suggestions)} 个已命中缓存）"
                       if suggestions else ""),
                    plan.describe()
                    + "\n\n建议会先做成改名计划供你预览，确认后才执行。"
                    + "\n\n" + preview):
                return
            if not plan.within_limit:
                mw.log_panel.log_error(f"预算超限已拒绝：{plan.describe()}")
                return
            self._start_ai(cfg, batches,
                           self._on_ai_naming_done(cfg, db, meta, suggestions,
                                                   items))
            return
        self._apply_naming_suggestions(items, suggestions)

    def _on_ai_naming_done(self, cfg, db, meta: list, suggestions: dict,
                           items: list):
        mw = self.mw

        def _done(results: list) -> None:
            fail_n = 0
            for (ok, content, _usage), chunk in zip(results, meta):
                if not ok:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 请求失败: {content}")
                    continue
                try:
                    parsed = parse_naming_reply(content)
                except AIError as exc:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 回复无法解析: {exc}")
                    continue
                for idx, v in parsed.items():
                    if not (0 <= idx < len(chunk)):
                        continue
                    item, key = chunk[idx]
                    suggestions[item.filepath] = v["name"]
                    try:
                        db.set_ai_cache(key, "naming", cfg.model, v)
                    except sqlite3.Error:
                        pass
            if fail_n:
                mw.log_panel.log_error(f"有 {fail_n} 批 AI 命名请求失败")
            self._apply_naming_suggestions(items, suggestions)
        return _done

    def _apply_naming_suggestions(self, items: list, suggestions: dict) -> None:
        """把建议做成改名计划 → 预览 → 确认 → 走统一执行链（journal 记账）"""
        mw = self.mw
        if not suggestions:
            mw.log_panel.log("没有可用的命名建议")
            return
        from core.quality_marks import apply_mark
        from core.tag_renamer import sanitize_filename

        def _stem_fn(item) -> str:
            name = suggestions.get(item.filepath, "")
            if not name:
                return ""
            clean = sanitize_filename(name)     # AI 给的名字可能含非法字符
            return apply_mark(clean, item.is_fake) if clean else ""

        plan, skipped = build_rename_plan(items, stem_fn=_stem_fn)
        for sk in skipped:
            if "目标已存在" in sk.why:
                mw.log_panel.log_error(f"跳过: {Path(sk.path).name} ← {sk.why}")
        if not plan:
            mw.log_panel.log("没有需要改名的文件（均已是目标名或被跳过）")
            return
        dialog = RenameDialog(
            plan, skipped, mw, safe_mode=mw.safe_mode_on,
            safe_root=str(mw._safe_root()) if mw.safe_mode_on else "")
        if dialog.exec() != RenameDialog.DialogCode.Accepted:
            mw.log_panel.log("AI 命名建议已取消，未执行任何操作")
            return
        self._run_rename_plan(plan, "AI 命名建议")

    # ---- 能力三：整库整理顾问 ----
    def _ai_brief(self, cfg, db) -> None:
        mw = self.mw
        stats = library_stats(list(mw._results.values()))
        if not stats.get("total"):
            mw.log_panel.log("没有可统计的分析结果，先扫描一次")
            return
        key = brief_cache_key(stats)
        hit = db.get_ai_cache(key)
        if hit and hit["payload"].get("actions"):
            mw.log_panel.log("整库顾问命中缓存（统计未变），未重新请求")
            self._show_brief(hit["payload"]["actions"])
            return

        text = json.dumps(stats, ensure_ascii=False)
        plan = plan_text_budget(text, cfg.max_tokens)
        messages = build_brief_messages(stats)
        preview = describe_payload_text(
            messages, summary="整库统计摘要 1 份（仅汇总计数，不含逐首曲目数据）")
        if not self._confirm_ai(
                "整库整理顾问", f"曲库 {stats['total']} 首",
                plan.describe() + "\n\n只送统计摘要，不送逐首数据。"
                + "\n\n" + preview):
            return
        if not plan.within_limit:
            mw.log_panel.log_error(f"预算超限已拒绝：{plan.describe()}")
            return
        self._start_ai(cfg, [messages],
                       self._on_ai_brief_done(cfg, db, key))

    def _on_ai_brief_done(self, cfg, db, key: str):
        mw = self.mw

        def _done(results: list) -> None:
            if not results or not results[0][0]:
                reason = results[0][1] if results else "无结果"
                mw.log_panel.log_error(f"整库顾问请求失败: {reason}")
                return
            try:
                actions = parse_brief_reply(results[0][1])
            except AIError as exc:
                mw.log_panel.log_error(f"整库顾问回复无法解析: {exc}")
                return
            try:
                db.set_ai_cache(key, "brief", cfg.model, {"actions": actions})
            except sqlite3.Error:
                pass
            self._show_brief(actions)
        return _done

    def _show_brief(self, actions: list) -> None:
        mw = self.mw
        order = {"high": 0, "medium": 1, "low": 2}
        tags = {"high": "【优先】", "medium": "【建议】", "low": "【可选】"}
        lines = []
        for a in sorted(actions, key=lambda x: order.get(x.get("priority"), 1)):
            lines.append(f"{tags.get(a.get('priority'), '')}"
                         f"{a.get('title', '')}\n    {a.get('detail', '')}")
        self._show_readonly_result(
            "整库整理顾问", f"AI 建议（{len(actions)} 条行动）：",
            details="\n\n".join(lines), tone="info")
        mw.log_panel.log(
            f"整库顾问已展示：{len(actions)} 条行动（只读，未改动任何文件）")

    # ---- 能力四：重复组保留建议（v2.3.0 E；v2.4 复核/决策闭环） ----
    def _dupkeep_groups(self, db) -> list:
        """从当前已完成结果重算重复组，并套用已采用保留项决策"""
        mw = self.mw
        items = [i for i in mw._results.values() if i.status == STATUS_DONE]
        groups = find_duplicate_groups(items)
        if groups:
            apply_overrides(db, groups)
        return groups

    @staticmethod
    def _dupkeep_group_key(db, group) -> str:
        rels = [to_rel(db.root, getattr(i, "filepath", ""))
                for i in (getattr(group, "items", None) or [])]
        return group_key_of(rels)

    @staticmethod
    def _dupkeep_group_key_for_path(db, groups: list,
                                    filepath: str) -> str:
        """当前曲目所属重复组的 group_key；不在任何组中返回空串。"""
        target = str(filepath or "").strip()
        if not target:
            return ""
        try:
            norm_target = os.path.normcase(os.path.normpath(target))
        except (OSError, ValueError):
            norm_target = target
        for g in groups or []:
            for it in (getattr(g, "items", None) or []):
                fp = str(getattr(it, "filepath", "") or "").strip()
                if not fp:
                    continue
                try:
                    norm_fp = os.path.normcase(os.path.normpath(fp))
                except (OSError, ValueError):
                    norm_fp = fp
                if norm_fp == norm_target:
                    return FileOpsController._dupkeep_group_key(db, g)
        return ""

    def _ai_dupkeep(self, cfg, db) -> None:
        """重复组 → 缓存 v2 校验/旧缓存重算 → 预算确认 → 后台请求 → 复核

        只发送组名+成员技术行；建议进入复核对话框，采用前二次确认；
        不改任何文件、不自动改动保留项。
        """
        mw = self.mw
        items = [i for i in mw._results.values() if i.status == STATUS_DONE]
        groups = find_duplicate_groups(items)
        if not groups:
            mw.log_panel.log("没有发现重复组，无需 AI 保留建议")
            return
        try:
            apply_overrides(db, groups)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取保留项决策失败: {exc}")
            return

        cached_suggestions: list = []
        todo: list = []   # [(group, cache_key)]
        stale_cache = False
        for group in groups:
            key = dupkeep_cache_key(group)
            try:
                hit = db.get_ai_cache(key)
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取 AI 建议缓存失败: {exc}")
                return
            if hit is not None and hit.get("kind") == "dupkeep":
                norm, _err = validate_suggestion(hit.get("payload"),
                                                  group, db.root)
                if norm is not None:
                    norm["cache_key"] = str(hit.get("key") or key)
                    norm["model"] = str(hit.get("model")
                                        or norm.get("model") or "")
                    cached_suggestions.append(norm)
                    continue
                stale_cache = True
            elif hit is not None:
                stale_cache = True
            todo.append((group, key))
        if not todo:
            mw.log_panel.log(
                f"重复组 {len(groups)} 组全部命中缓存，无需请求（省 token）")
            self._show_dupkeep_suggestions(db, cached_suggestions)
            return

        batch_size = max(1, int(cfg.batch_size or 1))
        batches, meta = [], []
        for start in range(0, len(todo), batch_size):
            chunk = todo[start:start + batch_size]
            batches.append(build_duplicate_messages([c[0] for c in chunk]))
            meta.append(chunk)
        plan = plan_messages_budget(batches, cfg.max_tokens,
                                    reply_tokens=80 * len(todo))
        if not plan.within_limit:
            mw.log_panel.log_error(
                f"预算超限已拒绝：{plan.describe()}；可在 AI 设置里调高上限")
            return
        member_count = sum(
            len(getattr(c[0], "items", None) or []) for c in todo)
        preview = describe_payload_text(
            [m for batch in batches for m in batch],
            summary=f"重复组 {len(todo)} 组 + 成员技术行 {member_count} 条"
                    "（含文件名与声学指标）")
        if not self._confirm_ai(
                "AI 重复组保留建议",
                f"待建议重复组 {len(todo)} 组"
                + (f"（另有 {len(cached_suggestions)} 组已命中缓存）"
                   if cached_suggestions else ""),
                plan.describe()
                + "\n\n仅发送组名+成员技术行；回复进入建议复核，采用前二次确认；"
                  "不改任何文件、不自动改动保留项。"
                + "\n\n" + preview):
            if stale_cache:
                mw.log_panel.log_error(
                    "检测到旧版/失效建议缓存，需重新运行建议")
            return
        self._start_ai(
            cfg, batches,
            self._on_ai_dupkeep_done(cfg, db, meta, cached_suggestions))

    def _on_ai_dupkeep_done(self, cfg, db, meta: list,
                            cached_suggestions: list):
        mw = self.mw

        def _done(results: list) -> None:
            if (getattr(mw, "_library", None) is not db
                    or getattr(mw, "_current_folder", None) != db.root):
                mw.log_panel.log("曲库已切换，丢弃过期 AI 建议")
                return
            suggestions = list(cached_suggestions)
            ok_n = fail_n = 0
            for (ok, content, _usage), chunk in zip(results, meta):
                if not ok:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 请求失败: {content}")
                    continue
                try:
                    parsed = parse_duplicate_reply(content)
                except AIError as exc:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 回复无法解析: {exc}")
                    continue
                for idx, v in parsed.items():
                    if not (0 <= idx < len(chunk)):
                        continue
                    group, key = chunk[idx]
                    keep = v["keep"]
                    payload, perr = build_suggestion(
                        group, db.root, keep, v["confidence"], v["reason"],
                        cache_key=key, model=cfg.model)
                    if payload is None:
                        mw.log_panel.log_error(
                            f"AI 保留建议无效（{perr}，已忽略）：{keep}")
                        continue
                    try:
                        db.set_ai_cache(key, "dupkeep", cfg.model, payload)
                        ok_n += 1
                    except sqlite3.Error as exc:
                        mw.log_panel.log_error(f"AI 结论缓存失败: {exc}")
                        continue
                    suggestions.append(payload)
            mw.log_panel.log(
                f"AI 重复组保留建议完成：新增 {ok_n} 组、缓存命中 "
                f"{len(cached_suggestions)} 组、失败 {fail_n} 批"
                "（进入建议复核，未改动任何文件）")
            self._show_dupkeep_suggestions(db, suggestions)
        return _done

    def open_suggestion_review_for_item(self, filepath: str = "") -> None:
        """Inspector 入口：打开已缓存的 AI 保留建议复核并预填当前曲目所在组。

        不自动发 AI 请求、不改任何文件；没有缓存时只给只读提示。
        """
        mw = self.mw
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法打开 AI 建议复核")
            return
        try:
            groups = self._dupkeep_groups(db)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取重复组失败: {exc}")
            return
        if not groups:
            mw.log_panel.log("没有发现重复组，无可复核的 AI 保留建议")
            return
        cached = []
        for group in groups:
            key = dupkeep_cache_key(group)
            try:
                hit = db.get_ai_cache(key)
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取 AI 建议缓存失败: {exc}")
                return
            if hit is not None and hit.get("kind") == "dupkeep":
                norm, _err = validate_suggestion(hit.get("payload"),
                                                  group, db.root)
                if norm is not None:
                    norm["cache_key"] = str(hit.get("key") or key)
                    norm["model"] = str(hit.get("model")
                                        or norm.get("model") or "")
                    cached.append(norm)
        if not cached:
            mw.log_panel.log(
                "没有可复核的 AI 保留建议缓存；请先在 AI 助手生成建议")
            self._show_readonly_result(
                "AI 建议复核",
                "当前没有可复核的 AI 重复组保留建议缓存。\n"
                "请先在「AI 助手 → 重复组保留建议」生成建议"
                "（需要联网与确认，不会自动发起请求）。",
                tone="info")
            return
        self._show_dupkeep_suggestions(db, cached, focus_path=filepath)

    def _show_dupkeep_suggestions(self, db, suggestions: list,
                                  focus_path: str = "") -> None:
        """建议复核对话框：采用/忽略/撤销后原位刷新；关闭后只读状态库刷新表。"""
        mw = self.mw
        suggestions = [dict(s) for s in (suggestions or [])
                       if isinstance(s, dict)]
        if not suggestions:
            mw.log_panel.log("没有可展示的重复组保留建议")
            return
        try:
            groups = self._dupkeep_groups(db)
            rows = build_review_rows(db, suggestions, groups, db.root)
            focus_key = (self._dupkeep_group_key_for_path(db, groups,
                                                          focus_path)
                         if focus_path else "")
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取保留建议状态失败: {exc}")
            return
        if not rows:
            mw.log_panel.log("没有可展示的重复组保留建议")
            return

        sug_by_key = {}
        for s in suggestions:
            gk = str(s.get("group_key") or "")
            if gk and gk not in sug_by_key:
                sug_by_key[gk] = s
        counts = {"adopt": 0, "ignore": 0, "undo": 0}
        dialog = SuggestionReviewDialog(rows, mw, focus_group_key=focus_key)
        if focus_path and not dialog.focus_selected:
            mw.log_panel.log(
                "当前曲目不在可复核的 AI 重复组建议中（已打开完整建议列表）")

        def _warn(msg: str) -> None:
            QMessageBox.warning(mw, "AI 重复组保留建议", msg)

        def _current_groups():
            return self._dupkeep_groups(db)

        def _find_group(groups_now, gk):
            for g in groups_now or []:
                if self._dupkeep_group_key(db, g) == gk:
                    return g
            return None

        def _refresh() -> None:
            try:
                groups_now = _current_groups()
                rows_now = build_review_rows(db, suggestions, groups_now,
                                             db.root)
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"刷新复核行失败: {exc}")
                return
            dialog.set_rows(rows_now)

        def _on_adopt(row: dict) -> None:
            gk = str(row.get("group_key") or "")
            sug = sug_by_key.get(gk)
            try:
                groups_now = _current_groups()
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取重复组失败: {exc}")
                return
            group = _find_group(groups_now, gk)
            if group is None or sug is None:
                _warn("重复组已变化，请重新运行建议")
                _refresh()
                return
            text = (
                f"重复组「{row.get('label') or group.label}」\n"
                f"AI 建议保留：{row.get('keep_display') or ''}\n\n"
                "只改保留项与待处理标记，不会移动、删除或改名任何文件。\n"
                "确定采用该建议？")
            ans = QMessageBox.question(
                mw, "采用 AI 保留建议", text,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if not (ans == QMessageBox.StandardButton.Yes or ans is True
                    or ans == 16384):
                return
            try:
                ok, msg = adopt_suggestion(db, group, sug, db.root)
            except Exception as exc:
                ok, msg = False, f"采用失败：{exc}"
            if ok:
                counts["adopt"] += 1
                mw.log_panel.log(msg)
            else:
                mw.log_panel.log_error(msg)
                _warn(msg)
            _refresh()

        def _on_ignore(row: dict) -> None:
            gk = str(row.get("group_key") or "")
            sug = sug_by_key.get(gk)
            try:
                groups_now = _current_groups()
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"读取重复组失败: {exc}")
                return
            group = _find_group(groups_now, gk)
            if group is None:
                _warn("重复组已变化，请重新运行建议")
                _refresh()
                return
            try:
                ok, msg = ignore_suggestion(db, gk, sug)
            except Exception as exc:
                ok, msg = False, f"忽略失败：{exc}"
            if ok:
                counts["ignore"] += 1
                mw.log_panel.log(msg)
            else:
                mw.log_panel.log_error(msg)
                _warn(msg)
            _refresh()

        def _on_undo(gk: str) -> None:
            try:
                ok, msg = undo_suggestion(db, gk)
            except Exception as exc:
                ok, msg = False, f"撤销失败：{exc}"
            if ok:
                counts["undo"] += 1
                mw.log_panel.log(msg)
            else:
                mw.log_panel.log_error(msg)
                QMessageBox.warning(mw, "撤销失败", msg)
            _refresh()

        dialog.adopt_requested.connect(_on_adopt)
        dialog.ignore_requested.connect(_on_ignore)
        dialog.undo_requested.connect(_on_undo)
        try:
            dialog.exec()
        finally:
            # 关闭后从状态库重读标记刷新主表（不调 refresh_marks，
            # 避免按当前结果重算覆盖刚恢复的 marks_snapshot）
            try:
                mw.result_table.set_marks(enrich(db, db.list_marks()))
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"刷新标记显示失败: {exc}")
            mw.log_panel.log(
                f"重复组建议复核结束：采用 {counts['adopt']}、"
                f"忽略 {counts['ignore']}、撤销 {counts['undo']}"
                "（已按状态库刷新标记显示，未改动任何文件）")

    # ---- 能力五：多模态灰区裁决（频谱 PNG，v2.3.0 E） ----
    def _ai_multimodal(self, cfg, db) -> None:
        """灰区且带频谱数据的样本 → 缓存过滤 → 渲染 PNG → 预算确认 → 后台请求"""
        mw = self.mw
        if not ai_supports_vision(cfg):
            mw.log_panel.log_error(
                "当前 AI Provider 未声明视觉能力（视觉能力未勾选），"
                "多模态灰区裁决已禁用；请在「AI 设置」勾选"
                "「模型支持图片输入」或切换支持视觉的模型")
            return
        items = [i for i in mw._results.values() if i.status == STATUS_DONE]
        grey, reasons = split_grey(items)
        if not grey:
            mw.log_panel.log(
                "没有灰区样本：本地规则结论明确，无需 AI（省 token）")
            return

        todo: list = []   # [(item, 灰区原因, 缓存键, detail)]
        cached = no_spec = 0
        for item, why in reasons:
            d = getattr(item, "detail", None) or {}
            if not d.get("spectrum"):
                no_spec += 1
                continue
            rel = to_rel(db.root, item.filepath)
            if not rel:
                continue
            try:
                st = os.stat(item.filepath)
            except OSError:
                continue
            key = verdict_cache_key(rel, st.st_size, st.st_mtime)
            if db.get_ai_cache(key) is not None:
                cached += 1
                continue
            todo.append((item, why, key, d))
        if no_spec:
            mw.log_panel.log(
                f"多模态裁决跳过 {no_spec} 条缺少频谱数据的灰区样本")
        if not todo:
            mw.log_panel.log(
                f"灰区 {len(grey)} 条没有待请求样本（缓存 {cached} 条）")
            return

        batches, meta = [], []
        for item, why, key, d in todo:
            cutoff = float((d.get("cutoffs") or {}).get("-60dB", 0) or 0)
            cliff = float(d.get("cliff_freq", 0) or 0)
            png = render_spectrum_png(d.get("spectrum") or b"", cliff, cutoff)
            batches.append(build_multimodal_verdict_messages(item, why, png))
            meta.append((item, why, key))
        plan = plan_messages_budget(
            batches, cfg.max_tokens,
            reply_tokens=ESTIMATE_REPLY_PER_ITEM * len(todo))
        if not plan.within_limit:
            mw.log_panel.log_error(
                f"预算超限已拒绝：{plan.describe()}；可在 AI 设置里调高上限")
            return
        preview = describe_payload_text(
            [m for batch in batches for m in batch],
            summary=f"指标行 {len(todo)} 条"
                    "（含文件名、歌名/歌手标签与声学指标）"
                    f" + 频谱 PNG {len(todo)} 张")
        if not self._confirm_ai(
                "AI 多模态灰区裁决",
                f"灰区样本 {len(todo)} 条（附频谱 PNG）"
                + (f"（另有 {cached} 条已命中缓存）" if cached else ""),
                plan.describe()
                + "\n\n将发送频谱概要图，需要模型支持图片输入"
                  "（如 gpt-4o / gemini 等）；结论只作建议，不改判定口径。"
                + "\n\n" + preview):
            return
        self._start_ai(cfg, batches,
                       self._on_ai_multimodal_done(cfg, db, meta))

    def _on_ai_multimodal_done(self, cfg, db, meta: list):
        mw = self.mw

        def _done(results: list) -> None:
            ok_n = fail_n = 0
            for (ok, content, _usage), (item, why, key) in zip(results, meta):
                if not ok:
                    fail_n += 1
                    mw.log_panel.log_error(
                        f"AI 多模态请求失败（可能模型不支持图片输入）: {content}")
                    continue
                try:
                    parsed = parse_verdict_reply(content)
                except AIError as exc:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 回复无法解析: {exc}")
                    continue
                v = parsed.get(0)
                if v is None and parsed:
                    v = next(iter(parsed.values()))
                if v is None:
                    fail_n += 1
                    continue
                try:
                    db.set_ai_cache(
                        key, "verdict", cfg.model,
                        {**v, "grey_reason": why, "multimodal": True})
                    ok_n += 1
                except sqlite3.Error as exc:
                    fail_n += 1
                    mw.log_panel.log_error(f"AI 结论缓存失败: {exc}")
            mw.log_panel.log(
                f"AI 多模态灰区裁决完成：{ok_n} 条建议已缓存，失败 {fail_n} 批；"
                "打开「待处理队列」可看到 AI 建议列")
        return _done

    # ---- 能力六：自然语言查询（v2.3.0 E） ----
    def _ai_query(self, cfg, db) -> None:
        """输入查询 → 缓存检查 → 只送查询句翻译筛选条件 → 本地过滤展示"""
        mw = self.mw
        q, ok = QInputDialog.getText(
            mw, "自然语言查询",
            "输入筛选描述（作用范围：当前扫描结果，仅已分析成功的曲目；"
            "例如：周杰伦的假无损，评分 80 以上）：")
        q = str(q or "").strip()
        if not ok or not q:
            mw.log_panel.log("自然语言查询已取消")
            return
        key = query_cache_key(q)
        hit = db.get_ai_cache(key)
        payload = hit.get("payload") if hit else None
        if isinstance(payload, dict) and isinstance(payload.get("filters"), dict):
            mw.log_panel.log("自然语言查询命中缓存（查询句未变），未重新请求")
            self._show_query_results(
                q, payload["filters"], payload.get("explain", ""))
            return

        messages = build_query_messages(q)
        plan = plan_messages_budget(
            [messages], cfg.max_tokens, reply_tokens=200)
        if not plan.within_limit:
            mw.log_panel.log_error(
                f"预算超限已拒绝：{plan.describe()}；可在 AI 设置里调高上限")
            return
        if not self._confirm_ai(
                "AI 自然语言查询", f"查询：{q}",
                plan.describe()
                + "\n\n作用范围：当前扫描结果（仅已分析成功的曲目）；"
                  "只发送查询句与字段说明，不发送逐首曲目数据；"
                  "结果只展示，不改动任何文件。"
                + "\n\n" + describe_payload_text(
                    messages,
                    summary="查询句 1 条 + 字段说明（不含曲目数据）")):
            return
        self._start_ai(
            cfg, [messages],
            self._on_ai_query_done(cfg, db, q, key))

    def _on_ai_query_done(self, cfg, db, query: str, key: str):
        mw = self.mw

        def _done(results: list) -> None:
            if not results or not results[0][0]:
                reason = results[0][1] if results else "无结果"
                mw.log_panel.log_error(f"自然语言查询请求失败: {reason}")
                return
            try:
                parsed = parse_query_reply(results[0][1])
            except AIError as exc:
                mw.log_panel.log_error(f"自然语言查询回复无法解析: {exc}")
                return
            filters = parsed["filters"]
            explain = parsed["explain"]
            try:
                db.set_ai_cache(key, "query", cfg.model,
                                {"filters": filters, "explain": explain,
                                 "query": query})
            except sqlite3.Error as exc:
                mw.log_panel.log_error(f"AI 结论缓存失败: {exc}")
            self._show_query_results(query, filters, explain)
        return _done

    def _show_query_results(self, query: str, filters: dict,
                            explain: str = "", items: list = None) -> None:
        mw = self.mw
        if items is None:
            items = list(mw._results.values())
        hits = apply_natural_query(items, filters)
        lines = []
        for idx, item in enumerate(hits[:100], 1):
            d = getattr(item, "detail", None) or {}
            m = d.get("meta") or {}
            name = m.get("title") or item.stem or item.filename
            artist = m.get("artist") or "未知歌手"
            verdict = verdict_for(item)[0]
            lines.append(
                f"{idx}. {item.filename} | {artist} - {name}"
                f" | 评分 {float(getattr(item, 'score', 0) or 0):.1f}"
                f" | {verdict}")
        text = (f"「{query}」在当前扫描结果命中 {len(hits)} 首"
                "（仅已分析成功的曲目）")
        if not hits:
            text += "\n当前没有命中；可先扫描更多曲库，再试。"
        if explain:
            text += f"\nAI 理解：{explain}"
        self._show_readonly_result(
            "自然语言查询结果", text,
            details=("（前 100 条）\n" + "\n".join(lines)) if lines else "",
            tone="info")
        mw.log_panel.log(
            f"自然语言查询「{query}」在当前扫描结果命中 {len(hits)} 首"
            "（仅已分析成功的曲目；仅展示，未改动任何文件）")

    # ---------------- 传输清单与介质校验（批 3） ----------------
    def on_manifest(self, action: str) -> None:
        """「传输清单 ▾」分派：export / verify"""
        if action == "export":
            self.on_export_manifest()
        elif action == "verify":
            self.on_verify()

    def _pick_manifest_scope(self, db) -> tuple:
        """导出范围：全部 / 仅无待处理标记 / 仅选中行。

        返回 (rel_path 列表, 总字节)；列表为空 = 没有可导出的文件，
        返回 None = 用户取消。
        """
        mw = self.mw
        rows = db.list_tracks_detail()
        if not rows:
            mw.log_panel.log("曲库里还没有分析结果，先扫描一次")
            return [], 0
        all_rels = [r["rel_path"] for r in rows]
        size_of = {r["rel_path"]: int(r.get("size") or 0) for r in rows}
        pending = {m["rel_path"] for m in pending_marks(db)}
        clean = [rel for rel in all_rels if rel not in pending]
        sel = [to_rel(db.root, p) for p in mw.result_table.selected_paths()
               if p in mw._results]
        sel = [rel for rel in sel if rel in size_of]

        box = QMessageBox(mw)
        box.setWindowTitle("导出传输清单")
        box.setText("本次导出哪些文件？")
        btn_all = box.addButton(f"全部文件（{len(all_rels)}）",
                                QMessageBox.ButtonRole.AcceptRole)
        btn_clean = box.addButton(f"仅无待处理标记（{len(clean)}）",
                                  QMessageBox.ButtonRole.AcceptRole)
        btn_sel = box.addButton(f"仅选中行（{len(sel)}）",
                                QMessageBox.ButtonRole.AcceptRole) \
            if sel else None
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_all:
            chosen = all_rels
        elif clicked is btn_clean:
            chosen = clean
        elif btn_sel is not None and clicked is btn_sel:
            chosen = sel
        else:
            return None, 0
        return chosen, sum(size_of.get(r, 0) for r in chosen)

    def on_export_manifest(self) -> None:
        """导出传输清单：范围 → 耗时提示 → 后台算 hash → 写文件"""
        mw = self.mw
        if not mw._current_folder:
            mw.log_panel.log("先选择音乐文件夹")
            return
        db = mw._open_library()
        if db is None:
            mw.log_panel.log("曲库状态库不可用，无法导出传输清单")
            return
        try:
            rels, total_bytes = self._pick_manifest_scope(db)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取曲库失败: {exc}")
            return
        if rels is None:
            return
        if not rels:
            mw.log_panel.log("没有可导出的文件")
            return
        # 耗时估算：SSD 顺序读约 500MB/s（任务书口径）
        est = max(1, int(total_bytes / (500 * 1024 * 1024)) + 1)
        box = QMessageBox(mw)
        box.setWindowTitle("导出传输清单")
        box.setText(f"将计算 {len(rels)} 个文件的完整 hash")
        box.setInformativeText(
            f"预计约 {est} 秒（按 500MB/s 顺序读估算）。\n\n"
            "hash 覆盖文件全部字节——校验靠它发现传输损坏；"
            "已算过的文件走缓存，不重复读盘。")
        btn = box.addButton("开始", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not btn:
            mw.log_panel.log("已取消导出传输清单")
            return

        try:
            snapshot = load_snapshot(db, mw._current_folder, rels)
        except sqlite3.Error as exc:
            mw.log_panel.log_error(f"读取曲库失败: {exc}")
            return
        self._manifest_cancel = threading.Event()
        dlg = QProgressDialog("正在计算文件 hash（0/0）…", "取消", 0, 0, mw)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        # 关掉 auto 行为：value 到 max 时 autoClose/autoReset 也会发
        # canceled，把取消标志误置位（正常完成被当作用户取消）
        dlg.setAutoReset(False)
        dlg.setAutoClose(False)
        dlg.canceled.connect(self._manifest_cancel.set)
        self._manifest_dlg = dlg

        worker = _ManifestWorker(snapshot, mw._current_folder,
                                 self._manifest_cancel)
        worker.signals.progress.connect(self._on_manifest_progress)
        worker.signals.done.connect(self._on_manifest_done)
        QThreadPool.globalInstance().start(worker)

    def _on_manifest_progress(self, done: int, total: int) -> None:
        dlg = self._manifest_dlg
        if dlg is None:
            return
        dlg.setMaximum(max(1, total))
        dlg.setLabelText(f"正在计算文件 hash（{done}/{total}）…")
        dlg.setValue(done)
        if self._manifest_dlg is not dlg:
            return   # setValue 重入期间批次已收尾

    def _on_manifest_done(self, manifest: dict, fresh: dict) -> None:
        mw = self.mw
        dlg, self._manifest_dlg = self._manifest_dlg, None
        if dlg is not None:
            # close() 会触发 canceled 信号，必须先断开，否则正常完成
            # 被误判为用户取消
            try:
                dlg.canceled.disconnect(self._manifest_cancel.set)
            except TypeError:
                pass
            dlg.close()
        if self._manifest_cancel.is_set():
            mw.log_panel.log("传输清单导出已取消，未写出任何文件")
            return
        # hash 缓存回写：主线程写库（后台线程不碰库）
        db = mw._library
        if db is not None:
            for rel, (h, size, mtime, algo) in fresh.items():
                try:
                    db.set_content_hash(rel, h, size, mtime, algo)
                except sqlite3.Error:
                    pass
        default = str(Path(mw._current_folder) / ".soniccheck"
                      / "manifest.json")
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出传输清单", default, "JSON 文件 (*.json)")
        if not path:
            mw.log_panel.log("未选择保存位置，传输清单未写出")
            return
        try:
            real = write_manifest(manifest, path)
            csv_real = write_manifest_csv(
                manifest, str(Path(real).with_suffix(".csv")))
        except OSError as exc:
            mw.log_panel.log_error(f"传输清单导出失败: {exc}")
            return
        mw.log_panel.log(
            f"传输清单已导出：{manifest_summary(manifest)} → {real}"
            f"（CSV 副本：{csv_real}）")

    def on_verify(self) -> None:
        """校验目标介质：选清单 → 选目标目录 → 后台比对 → 报告（只读）"""
        mw = self.mw
        path, _ = QFileDialog.getOpenFileName(
            mw, "选择传输清单", "", "JSON 文件 (*.json)")
        if not path:
            return
        try:
            manifest = read_manifest(path)
        except ManifestError as exc:
            mw.log_panel.log_error(str(exc))
            return
        target = QFileDialog.getExistingDirectory(mw, "选择目标介质目录")
        if not target:
            return
        self._verify_cancel = threading.Event()
        dlg = QProgressDialog("正在校验目标介质（0/0）…", "取消", 0, 0, mw)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoReset(False)
        dlg.setAutoClose(False)
        dlg.canceled.connect(self._verify_cancel.set)
        self._verify_dlg = dlg

        worker = _VerifyWorker(manifest, target, self._verify_cancel)
        worker.signals.progress.connect(self._on_verify_progress)
        worker.signals.done.connect(self._on_verify_done)
        QThreadPool.globalInstance().start(worker)

    def _on_verify_progress(self, done: int, total: int) -> None:
        dlg = self._verify_dlg
        if dlg is None:
            return
        dlg.setMaximum(max(1, total))
        dlg.setLabelText(f"正在校验目标介质（{done}/{total}）…")
        dlg.setValue(done)
        if self._verify_dlg is not dlg:
            return

    def _on_verify_done(self, result: dict) -> None:
        mw = self.mw
        dlg, self._verify_dlg = self._verify_dlg, None
        if dlg is not None:
            try:
                dlg.canceled.disconnect(self._verify_cancel.set)
            except TypeError:
                pass
            dlg.close()
        if self._verify_cancel.is_set():
            mw.log_panel.log("传输校验已取消")
            return
        report = format_report(result)
        self._show_readonly_result(
            "传输校验结果", format_summary(result), details=report,
            tone="ok" if result.get("ok") else "warn",
            action_text="导出报告",
            action_callback=lambda: self._export_verify_report(report))
        if result.get("ok"):
            mw.log_panel.log("传输校验：全部一致")
        else:
            mw.log_panel.log_error(
                f"传输校验：存在不一致（缺失 {len(result['missing'])}，"
                f"大小不符 {len(result['size_mismatch'])}，"
                f"hash 不符 {len(result['hash_mismatch'])}）")

    def _export_verify_report(self, report: str) -> None:
        """导出校验报告文本（输出绝不覆盖已有文件）"""
        mw = self.mw
        default = str(Path(mw._current_folder or str(Path.home()))
                      / f"传输校验_{datetime.now():%Y%m%d_%H%M%S}.txt")
        path, _ = QFileDialog.getSaveFileName(
            mw, "导出校验报告", default, "文本文件 (*.txt)")
        if not path:
            return
        try:
            real = unique_path(Path(path))
            real.write_text(report, encoding="utf-8")
        except OSError as exc:
            mw.log_panel.log_error(f"校验报告导出失败: {exc}")
            return
        mw.log_panel.log(f"校验报告已导出: {real}")
