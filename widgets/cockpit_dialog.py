#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱对话框（v2.3.0 C2）

多曲库健康卡 + 跨库查歌 + 便携模式开关。只读展示；打开/移除/登记/刷新/
查歌/便携切换全部通过信号交回控制器，对话框自身不碰文件系统。
"""

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QGroupBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout)

HEALTH_HEADERS = ["名称", "路径", "状态", "曲目", "假无损", "待处理", "上次校验"]
SEARCH_HEADERS = ["曲库", "歌名", "歌手", "专辑", "格式", "判定", "路径"]


class CockpitDialog(QDialog):
    """介质驾驶舱：健康卡表 / 跨库查歌 / 便携开关（纯视图）"""

    open_requested = pyqtSignal(str)       # 打开所选曲库
    remove_requested = pyqtSignal(str)     # 移除所选登记
    refresh_requested = pyqtSignal()       # 刷新健康卡
    register_requested = pyqtSignal()      # 登记当前曲库
    portable_toggled = pyqtSignal(bool)    # 便携模式开关
    search_requested = pyqtSignal(str)     # 跨库查歌关键词
    # v2.5.0：跨库自然语言查询（查询句 → AI 翻译 filters → 本地只读过滤）
    ai_query_requested = pyqtSignal(str)
    # v2.5.0：跨库查重（关闭驾驶舱后由控制器打开独立 CrossDupDialog）
    cross_dup_requested = pyqtSignal()
    # v2.4-2：驾驶舱下钻（只发信号，切库/打开由控制器在对话框关闭后做）
    open_pending_requested = pyqtSignal(str)        # 曲库根
    open_track_requested = pyqtSignal(str, str)     # 曲库根, rel_path

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("介质驾驶舱 — 多曲库 / 跨库查歌 / 便携模式")
        self.resize(980, 640)
        self._portable_root = ""
        self._current_root = ""
        self._build_ui()

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        self.summary_label = QLabel("曲库健康卡", self)
        lay.addWidget(self.summary_label)

        self.table = QTableWidget(0, len(HEALTH_HEADERS), self)
        self.table.setHorizontalHeaderLabels(HEALTH_HEADERS)
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (0, 2, 3, 4, 5, 6):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.installEventFilter(self)
        lay.addWidget(self.table, 3)

        btns = QHBoxLayout()
        self.btn_open = QPushButton("打开所选", self)
        self.btn_open.setToolTip("切换主窗口到所选曲库文件夹")
        self.btn_open_pending = QPushButton("打开待处理队列", self)
        self.btn_open_pending.setToolTip(
            "切到所选曲库并打开待处理队列（不重新扫描）")
        self.btn_register = QPushButton("登记当前曲库", self)
        self.btn_register.setToolTip("把主窗口当前文件夹登记进多盘注册表")
        self.btn_remove = QPushButton("移除所选", self)
        self.btn_remove.setToolTip("仅移除登记，不删除音频或状态库文件")
        self.btn_refresh = QPushButton("刷新", self)
        self.btn_cross_dup = QPushButton("跨库查重…", self)
        self.btn_cross_dup.setToolTip(
            "跨库查重：只读扫描在线曲库状态库缓存，按 hash / 内容签名 / 声纹 / "
            "弱同名分层展示跨库重复候选；\n高置信候选可按所属曲库逐一确认"
            "移入该库隔离区（不删除、可撤销），不跨库移动")
        for b in (self.btn_open, self.btn_open_pending, self.btn_register,
                  self.btn_remove, self.btn_refresh, self.btn_cross_dup):
            btns.addWidget(b)
        btns.addStretch(1)
        self.chk_portable = QCheckBox("便携模式（配置随当前曲库走）", self)
        self.chk_portable.setToolTip(
            "开启后把设置 / AI 配置 / 多曲库注册表放到当前曲库的 "
            ".soniccheck/config/，本机只留指针；U 盘拔出自动退回本机配置")
        btns.addWidget(self.chk_portable)
        self.btn_close = QPushButton("关闭", self)
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)

        box = QGroupBox("跨库查歌（按歌名 / 歌手 / 专辑 / 文件名）", self)
        slay = QVBoxLayout(box)
        row = QHBoxLayout()
        self.edit_search = QLineEdit(box)
        self.edit_search.setPlaceholderText("输入关键词，回车或点「查歌」；也可输入自然语言后点「AI 语义筛选…」")
        self.btn_search = QPushButton("查歌", box)
        self.btn_ai_query = QPushButton("AI 语义筛选…", box)
        self.btn_ai_query.setToolTip(
            "用自然语言描述筛选条件（如：两库里所有假无损且评分低于 60 的 FLAC）。"
            "只把查询句与字段说明发送给 AI，不发送曲目数据；\n"
            "随后在在线已扫描曲库中本地只读过滤并展示；未扫描/离线/读取失败单独计数。")
        row.addWidget(self.edit_search, 1)
        row.addWidget(self.btn_search)
        row.addWidget(self.btn_ai_query)
        slay.addLayout(row)

        self.search_summary = QLabel("", box)
        self.search_summary.setWordWrap(True)
        slay.addWidget(self.search_summary)

        self.search_table = QTableWidget(0, len(SEARCH_HEADERS), box)
        self.search_table.setHorizontalHeaderLabels(SEARCH_HEADERS)
        self.search_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers)
        self.search_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.search_table.verticalHeader().setVisible(False)
        shdr = self.search_table.horizontalHeader()
        shdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 3, 4, 5):
            shdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.search_table.installEventFilter(self)
        slay.addWidget(self.search_table)
        lay.addWidget(box, 2)

        # 信号：按钮/输入 → 对外信号
        self.btn_open.clicked.connect(self._emit_open)
        self.btn_open_pending.clicked.connect(
            lambda _checked=False: self._emit_open_pending())
        self.btn_remove.clicked.connect(self._emit_remove)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        self.btn_register.clicked.connect(self.register_requested.emit)
        self.btn_cross_dup.clicked.connect(self.cross_dup_requested.emit)
        self.chk_portable.toggled.connect(self.portable_toggled.emit)
        self.btn_search.clicked.connect(self._emit_search)
        self.btn_ai_query.clicked.connect(self._emit_ai_query)
        self.edit_search.returnPressed.connect(self._emit_search)
        self.btn_close.clicked.connect(self.reject)
        self.table.cellDoubleClicked.connect(self._on_health_activated)
        self.search_table.cellDoubleClicked.connect(self._on_search_activated)

    def eventFilter(self, obj, event) -> bool:
        """健康表/查歌表回车激活（v2.4-2）"""
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if obj is self.table:
                self._emit_open_pending(self.table.currentRow())
                return True
            if obj is self.search_table:
                self._emit_open_track(self.search_table.currentRow())
                return True
        return super().eventFilter(obj, event)

    # ---------------- 外部状态更新 ----------------
    @staticmethod
    def _is_countable(r: dict) -> bool:
        """健康卡是否可统计：在线 + 有库 + 读取成功（缺一即显示 —）"""
        return (r.get("status") == "在线" and bool(r.get("has_db"))
                and bool(r.get("ok")))

    def set_rows(self, rows) -> None:
        """填充健康卡表（rows 来自 core.cockpit.collect_cockpit）"""
        prev = self.selected_root()
        rows = list(rows or [])
        self.table.setRowCount(0)
        for r in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name = str(r.get("name") or "")
            if r.get("current"):
                name = f"{name}（当前）" if name else "当前曲库"
            if not r.get("registered", True):
                name = f"{name}（未登记）" if name else "未登记曲库"
            countable = self._is_countable(r)
            if countable:
                counts = [str(int(r.get(k) or 0))
                          for k in ("tracks", "fake", "pending")]
            else:
                counts = ["—", "—", "—"]
            vals = [
                name,
                str(r.get("root") or ""),
                str(r.get("status") or ""),
                *counts,
                str(r.get("last_checked") or "—"),
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole,
                                 str(r.get("root") or ""))
                if col == 2:
                    err = str(r.get("error") or "")
                    item.setToolTip(err or str(r.get("root") or ""))
                if col == 1:
                    item.setToolTip(str(r.get("root") or ""))
                self.table.setItem(row, col, item)
        online = sum(1 for r in rows if r.get("status") == "在线")
        countable_n = sum(1 for r in rows if self._is_countable(r))
        total_tracks = sum(int(r.get("tracks") or 0)
                           for r in rows if self._is_countable(r))
        self.summary_label.setText(
            f"曲库健康卡：共 {len(rows)} 个曲库（在线 {online} 个，"
            f"可统计 {countable_n} 个；曲目合计 {total_tracks} 首）")
        if prev:
            for i in range(self.table.rowCount()):
                it = self.table.item(i, 0)
                if it is not None and it.data(Qt.ItemDataRole.UserRole) == prev:
                    self.table.selectRow(i)
                    return
        if rows:
            self.table.selectRow(0)

    def update_state(self, rows=None, portable_root: str = "",
                     current_root: str = "") -> None:
        """同步表格 / 便携开关 / 当前曲库（不改发信号，避免回环）"""
        if rows is not None:
            self.set_rows(rows)
        self._portable_root = str(portable_root or "")
        self._current_root = str(current_root or "")
        checked = bool(self._portable_root)
        self.chk_portable.blockSignals(True)
        self.chk_portable.setChecked(checked)
        self.chk_portable.blockSignals(False)
        if checked:
            tip = (f"便携模式已开启：{self._portable_root} 的 "
                   ".soniccheck/config/")
        elif self._current_root:
            tip = (f"当前曲库：{self._current_root}\n开启后配置随该曲库"
                   "放在 U 盘 / 移动硬盘")
        else:
            tip = "请先在主窗口选择曲库文件夹，再开启便携模式"
        self.chk_portable.setToolTip(tip)

    def set_search_notice(self, text: str) -> None:
        """在查歌摘要区显示可读提示并清空结果表（AI 未配置/失败/取消等）"""
        self.search_table.setRowCount(0)
        self.search_summary.setText(str(text or ""))
        self.search_summary.setToolTip("")

    def set_search_results(self, result) -> None:
        """展示跨库查歌结果（dict 来自 query_across_libraries / _filtered）"""
        self.search_table.setRowCount(0)
        if not result:
            self.search_summary.setText("")
            return
        filtered = False
        explain = ""
        unscanned = []
        truncated = False
        total_tracks = 0
        if isinstance(result, dict):
            hits = list(result.get("results") or [])
            query = str(result.get("query") or "")
            searched = list(result.get("searched") or [])
            offline = list(result.get("offline") or [])
            errors = list(result.get("errors") or [])
            filtered = ("filters" in result or "truncated" in result
                        or "explain" in result or result.get("ai_query") is True)
            if filtered:
                explain = str(result.get("explain") or "")
                unscanned = list(result.get("unscanned") or [])
                truncated = bool(result.get("truncated"))
                total_tracks = int(result.get("total_tracks") or 0)
                if not total_tracks:
                    total_tracks = sum(
                        int(s.get("tracks") or 0) for s in searched)
                head = f"「{query}」"
                if explain:
                    head += f" → AI 理解：{explain}"
                parts = [f"{head} 命中 {len(hits)} 首"]
                summary = (
                    f"{parts[0]}（已搜索 {len(searched)} 个在线库 / "
                    f"{total_tracks} 首；离线 {len(offline)}；"
                    f"未扫描 {len(unscanned)}；读取失败 {len(errors)}）")
                if truncated:
                    summary += f"（已截断，仅显示前 {len(hits)} 首）"
            else:
                parts = [f"「{query}」命中 {len(hits)} 首"]
                if searched or offline or errors:
                    parts.append(f"已搜索 {len(searched)} 个库")
                if offline:
                    parts.append(f"{len(offline)} 个离线")
                if errors:
                    parts.append(f"{len(errors)} 个读取失败")
                summary = "（" + "，".join(parts) + "）" if len(parts) > 1 \
                    else parts[0]
        else:
            hits = list(result)
            summary = f"命中 {len(hits)} 首"
            offline, errors = [], []
        self.search_summary.setText(summary)
        tips = []
        if isinstance(result, dict):
            for o in offline:
                tips.append(f"离线：{o.get('name', '')}（{o.get('root', '')}）")
            for u in unscanned:
                tips.append(f"未扫描（不参与）：{u.get('name', '')}"
                            f"（{u.get('root', '')}）")
            for e in errors:
                tips.append(f"读取失败：{e.get('name', '')}："
                            f"{e.get('error', '')}")
        self.search_summary.setToolTip("\n".join(tips))
        for h in hits:
            row = self.search_table.rowCount()
            self.search_table.insertRow(row)
            verdict = "假无损" if h.get("is_fake") else "真无损"
            vals = [
                str(h.get("library") or ""),
                str(h.get("title") or ""),
                str(h.get("artist") or ""),
                str(h.get("album") or ""),
                str(h.get("format") or ""),
                verdict,
                str(h.get("rel_path") or h.get("path") or ""),
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole,
                                 str(h.get("library_root") or ""))
                    item.setToolTip(str(h.get("library_root") or ""))
                if col == 6:
                    item.setData(Qt.ItemDataRole.UserRole,
                                 str(h.get("rel_path") or ""))
                    item.setToolTip(str(h.get("path") or ""))
                self.search_table.setItem(row, col, item)

    # ---------------- 查询接口 ----------------
    def selected_root(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        it = self.table.item(row, 0)
        if it is None:
            return ""
        return str(it.data(Qt.ItemDataRole.UserRole) or "")

    def selected_row(self) -> dict:
        """当前选中曲库的展示信息（便于测试与调试）"""
        row = self.table.currentRow()
        if row < 0:
            return {}
        status = (self.table.item(row, 2).text()
                  if self.table.item(row, 2) else "")
        tracks = (self.table.item(row, 3).text()
                  if self.table.item(row, 3) else "")
        if status != "在线":
            tracks = "—"
        return {
            "root": self.selected_root(),
            "status": status,
            "tracks": tracks,
        }

    def selected_search_target(self) -> tuple:
        """当前选中查歌行的 (library_root, rel_path)；无行返回空串对"""
        row = self.search_table.currentRow()
        if row < 0:
            return "", ""
        it0 = self.search_table.item(row, 0)
        it6 = self.search_table.item(row, 6)
        root = str(it0.data(Qt.ItemDataRole.UserRole) or "") if it0 else ""
        rel = str(it6.data(Qt.ItemDataRole.UserRole) or "") if it6 else ""
        return root, rel

    def _root_of_row(self, row: int) -> str:
        if row < 0:
            return ""
        it = self.table.item(row, 0)
        if it is None:
            return ""
        return str(it.data(Qt.ItemDataRole.UserRole) or "")

    def _emit_open(self) -> None:
        root = self.selected_root()
        if root:
            self.open_requested.emit(root)

    def _emit_open_pending(self, row: int = -1) -> None:
        if row is None or row < 0:
            root = self.selected_root()
        else:
            root = self._root_of_row(row)
        if root:
            self.open_pending_requested.emit(root)

    def _on_health_activated(self, row: int, _col: int = 0) -> None:
        self._emit_open_pending(row)

    def _emit_open_track(self, row: int = -1) -> None:
        if row is None or row < 0:
            root, rel = self.selected_search_target()
        else:
            it0 = self.search_table.item(row, 0)
            it6 = self.search_table.item(row, 6)
            root = str(it0.data(Qt.ItemDataRole.UserRole) or "") \
                if it0 else ""
            rel = str(it6.data(Qt.ItemDataRole.UserRole) or "") \
                if it6 else ""
        if root and rel:
            self.open_track_requested.emit(root, rel)

    def _on_search_activated(self, row: int, _col: int = 0) -> None:
        self._emit_open_track(row)

    def _emit_remove(self) -> None:
        root = self.selected_root()
        if root:
            self.remove_requested.emit(root)

    def _emit_search(self) -> None:
        q = self.edit_search.text().strip()
        if q:
            self.search_requested.emit(q)
        else:
            self.set_search_results({})

    def _emit_ai_query(self) -> None:
        q = self.edit_search.text().strip()
        if q:
            self.ai_query_requested.emit(q)
        else:
            self.set_search_notice(
                "请先输入自然语言查询句，例如：两库里所有假无损且评分低于 60 的 FLAC")