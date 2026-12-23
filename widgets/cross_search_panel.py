#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库查歌只读面板（v3.0.0 批 10，v3.0-1 自 CockpitDialog 抽离）

纯视图：关键词查歌与 AI 语义筛选 / 本地播放 / 曲库定位入口、摘要与结果表；
只发信号，自身不访问文件系统、不写状态库。
"""

from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout)

SEARCH_HEADERS = ["曲库", "歌名", "歌手", "专辑", "格式", "判定", "路径"]
ABS_PATH_ROLE = Qt.ItemDataRole.UserRole + 1


class CrossSearchPanel(QGroupBox):
    """跨库查歌（按歌名 / 歌手 / 专辑 / 文件名）只读面板"""

    search_requested = pyqtSignal(str)       # 跨库查歌关键词
    ai_query_requested = pyqtSignal(str)     # 跨库自然语言查询句
    open_track_requested = pyqtSignal(str, str)   # 在曲库中定位：曲库根, rel_path
    play_track_requested = pyqtSignal(str)   # 双击/回车播放：绝对路径

    def __init__(self, parent=None):
        super().__init__("跨库查歌（按歌名 / 歌手 / 专辑 / 文件名）", parent)
        self._build_ui()

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        slay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.edit_search = QLineEdit(self)
        self.edit_search.setPlaceholderText(
            "输入关键词，回车或点「查歌」；也可输入自然语言后点「AI 语义筛选…」")
        self.btn_search = QPushButton("查歌", self)
        self.btn_ai_query = QPushButton("AI 语义筛选…", self)
        self.btn_ai_query.setToolTip(
            "用自然语言描述筛选条件（如：两库里所有假无损且评分低于 60 的 FLAC）。"
            "只把查询句与字段说明发送给 AI，不发送曲目数据；\n"
            "随后在在线已扫描曲库中本地只读过滤并展示；未扫描/离线/读取失败单独计数。")
        self.btn_locate = QPushButton("在曲库中定位", self)
        self.btn_locate.setToolTip(
            "在曲库中打开并选中当前查歌结果（只读定位，不播放）")
        row.addWidget(self.edit_search, 1)
        row.addWidget(self.btn_search)
        row.addWidget(self.btn_ai_query)
        row.addWidget(self.btn_locate)
        slay.addLayout(row)

        self.search_summary = QLabel("", self)
        self.search_summary.setWordWrap(True)
        slay.addWidget(self.search_summary)

        self.search_table = QTableWidget(0, len(SEARCH_HEADERS), self)
        self.search_table.setHorizontalHeaderLabels(SEARCH_HEADERS)
        self.search_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers)
        self.search_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.search_table.setToolTip(
            "双击歌曲行用本地默认播放器播放；回车同效。定位曲库用「在曲库中定位」。")
        self.search_table.verticalHeader().setVisible(False)
        shdr = self.search_table.horizontalHeader()
        shdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 3, 4, 5):
            shdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.search_table.installEventFilter(self)
        slay.addWidget(self.search_table)

        self.btn_search.clicked.connect(self._emit_search)
        self.btn_ai_query.clicked.connect(self._emit_ai_query)
        self.edit_search.returnPressed.connect(self._emit_search)
        self.btn_locate.clicked.connect(
            lambda: self._emit_open_track(self.search_table.currentRow()))
        self.search_table.cellDoubleClicked.connect(self._on_search_activated)

    def eventFilter(self, obj, event) -> bool:
        """查歌表回车激活：与双击一致，用本地默认播放器播放"""
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if obj is self.search_table:
                self._emit_play_track(self.search_table.currentRow())
                return True
        return super().eventFilter(obj, event)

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
        partial = False
        limit_notes = []
        limit_n = 0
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
                partial = bool(result.get("partial"))
                limit_notes = [str(x) for x in (result.get("limit_notes") or [])
                               if x]
                try:
                    limit_n = int(result.get("limit") or 0)
                except (TypeError, ValueError):
                    limit_n = 0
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
                    cap = f"上限 {limit_n} 首，" if limit_n else ""
                    summary += f"（结果已达{cap}已截断，仅显示前 {len(hits)} 首）"
                if partial:
                    if limit_notes:
                        summary += "（部分结果：" + "；".join(limit_notes) + "）"
                    else:
                        summary += "（部分结果：达到扫描上限）"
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
            for note in limit_notes:
                tips.append(f"部分结果：{note}")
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
                    item.setData(ABS_PATH_ROLE, str(h.get("path") or ""))
                    item.setToolTip(str(h.get("path") or ""))
                self.search_table.setItem(row, col, item)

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

    def _selected_track_path(self, row: int = -1) -> str:
        """查歌行的绝对路径；优先结果自带 path，缺失时由库根+相对路径拼出。"""
        if row is None or row < 0:
            row = self.search_table.currentRow()
        if row < 0:
            return ""
        it6 = self.search_table.item(row, 6)
        if it6 is None:
            return ""
        abs_path = str(it6.data(ABS_PATH_ROLE) or "").strip()
        if abs_path:
            return abs_path
        it0 = self.search_table.item(row, 0)
        root = str(it0.data(Qt.ItemDataRole.UserRole) or "").strip() \
            if it0 else ""
        rel = str(it6.data(Qt.ItemDataRole.UserRole) or "").strip()
        if root and rel:
            try:
                return str(Path(root) / Path(rel))
            except (TypeError, ValueError):
                return ""
        return ""

    def _emit_play_track(self, row: int = -1) -> None:
        path = self._selected_track_path(row)
        if path:
            self.play_track_requested.emit(path)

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
        self._emit_play_track(row)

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