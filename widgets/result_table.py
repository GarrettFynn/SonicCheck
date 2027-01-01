#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果表格：工具栏（筛选/搜索/导出CSV/报告/一键重命名）+ 五列结果表

v2.0 起内部为 Model/View（widgets/result_model.py），对外 API 与
QTableWidget 时代完全一致——调用方（main_window）零改动：
add_row / update_row_by_path / clear_rows / selected_paths /
remove_rows_by_paths / mark_unfinished_cancelled / begin_update /
end_update / apply_filter / save-restore_header_state。
begin_update/end_update 保留为空操作（model 原生高效），v2.1 删除。
"""

import os
from pathlib import Path

from PyQt6.QtCore import QEvent, QItemSelectionModel, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QMenu,
                             QPushButton, QSplitter, QTableView, QToolButton,
                             QVBoxLayout, QWidget)

from core.verdicts import VERDICT_GROUP_LABELS, VERDICT_KEY_FILTER_LABELS
from models.result_item import ResultItem
from widgets.result_delegate import ResultItemDelegate
from widgets.result_model import (COLUMNS, KIND_ROLE, PATH_ROLE, RESULT_ITEM_ROLE,
                                  ResultProxyModel, ResultTableModel, StatusKind)
from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS, icon
from widgets.ui_kit.empty_state import EmptyState

FILTER_ALL = "全部"
# BL-008 Step 2：旧聚合入口保留，改名消歧；新增 4 个六态精确项。
FILTER_TRUE = VERDICT_GROUP_LABELS["true_side"]
FILTER_FAKE = VERDICT_GROUP_LABELS["fake_side"]
FILTER_TRUE_LOSSLESS = VERDICT_KEY_FILTER_LABELS[0][1]
FILTER_UPSCALE = VERDICT_KEY_FILTER_LABELS[1][1]
FILTER_FAKE_LOSSLESS = VERDICT_KEY_FILTER_LABELS[2][1]
FILTER_LOSSY = VERDICT_KEY_FILTER_LABELS[3][1]
FILTER_PENDING = "只看待处理"   # 批 1：只看待处理标记

_KIND_BY_FILTER = {FILTER_TRUE: StatusKind.TRUE, FILTER_FAKE: StatusKind.FAKE}
_VERDICT_BY_FILTER = {label: key
                      for key, label in VERDICT_KEY_FILTER_LABELS}
FILTER_ITEMS = (
    FILTER_ALL, FILTER_TRUE, FILTER_FAKE,
    FILTER_TRUE_LOSSLESS, FILTER_UPSCALE, FILTER_FAKE_LOSSLESS, FILTER_LOSSY,
    FILTER_PENDING,
)


class ResultTable(QWidget):
    export_clicked = pyqtSignal()
    report_clicked = pyqtSignal()       # V13-5：HTML 报告
    rename_clicked = pyqtSignal()
    compare_clicked = pyqtSignal()      # B：同名对比
    dedupe_clicked = pyqtSignal()       # C：去重清除
    restore_clicked = pyqtSignal()      # C+：去重还原（_待清除 → 移回原位）
    tag_rename_clicked = pyqtSignal()   # D：标签改名
    playlist_clicked = pyqtSignal()     # E：歌单导入
    detail_requested = pyqtSignal(str)  # A：查看详情（兼容入口，旧版详情窗口用）
    play_requested = pyqtSignal(str)    # 双击行：本地默认播放器播放（filepath）
    undo_batch_clicked = pyqtSignal()     # v2.1 批 0：撤销上一批变更
    change_report_clicked = pyqtSignal()  # v2.1 批 0：导出变更报告
    marks_clicked = pyqtSignal()          # 批 1：待处理队列
    receipts_clicked = pyqtSignal()       # v2.6.0：整理记录（回执中心）
    ai_clicked = pyqtSignal(str)          # 批 2：AI 动作（verdict/naming/brief/settings）
    manifest_clicked = pyqtSignal(str)    # 批 3：传输清单（export/verify）
    organize_clicked = pyqtSignal(str)    # v2.2.0：整理（tag_write/organize/m3u8）
    state_action_clicked = pyqtSignal(str)  # P3：空/加载/错误态操作入口

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_SM)

        # ---- 工具栏（P2a：查询 + 主操作 + 更多菜单，单排收敛） ----
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_SM)
        lbl_filter = QLabel("筛选", self)
        lbl_filter.setProperty("class", "FieldLabel")
        bar.addWidget(lbl_filter)
        self.combo_filter = QComboBox(self)
        self.combo_filter.setObjectName("FilterCombo")
        self.combo_filter.addItems(list(FILTER_ITEMS))
        # 六态文案更长：收紧工具栏里收起状态的宽度，保证 1280 档按钮不截断；
        # 下拉列表仍按最长项展开，完整文案进 tooltip。
        self.combo_filter.setMaximumWidth(154)
        self.combo_filter.view().setMinimumWidth(210)
        self.combo_filter.setToolTip(f"当前筛选：{FILTER_ALL}")
        self.combo_filter.currentTextChanged.connect(
            lambda t: self.combo_filter.setToolTip(f"当前筛选：{t}"))
        bar.addWidget(self.combo_filter)
        # V13-3：文本搜索（文件名/歌名/歌手标签子串，与真假筛选叠加）
        self.edit_search = QLineEdit(self)
        self.edit_search.setObjectName("SearchEdit")
        self.edit_search.setPlaceholderText("搜索文件名/歌名/歌手…")
        self.edit_search.setClearButtonEnabled(True)
        self.edit_search.setMinimumWidth(120)
        self.edit_search.setMaximumWidth(260)
        self.edit_search.addAction(icon("search", "text_muted", 14),
                                   QLineEdit.ActionPosition.LeadingPosition)
        bar.addWidget(self.edit_search, 1)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)  # 防抖：连续击键不逐次 invalidate
        self._search_timer.timeout.connect(
            lambda: self.apply_filter(self.combo_filter.currentText()))
        self.edit_search.textChanged.connect(
            lambda: self._search_timer.start())
        bar.addStretch(1)

        # 主操作：在工具栏保持可见；其余批处理动作收进「更多 ▾」
        self.btn_export = QPushButton("导出CSV", self)
        self.btn_export.setEnabled(False)   # M3 启用
        self.btn_report = QPushButton("导出报告", self)
        self.btn_report.setEnabled(False)   # V13-5：有结果后启用
        self.btn_report.setProperty("class", "toolbarPrimary")
        self.btn_report.setIcon(icon("download", "accent_text", 14))
        self.btn_report.setToolTip(
            "生成单文件 HTML 报告（汇总+明细+假无损证据卡），可直接发送")
        self.btn_rename = QPushButton("一键重命名", self)
        self.btn_rename.setEnabled(False)   # M3 启用

        # 第二组动作：保留按钮对象与既有信号，默认收纳到「更多」菜单
        self.btn_compare = QPushButton("同名对比", self)
        self.btn_dedupe = QPushButton("去重清除", self)
        self.btn_restore = QPushButton("还原清除", self)
        self.btn_restore.setToolTip("把 _待清除/ 里的文件移回原来的位置")
        self.btn_tag_rename = QPushButton("标签改名", self)
        self.btn_playlist = QPushButton("歌单导入", self)
        for b in (self.btn_compare, self.btn_dedupe, self.btn_restore,
                  self.btn_tag_rename, self.btn_playlist):
            b.setEnabled(False)  # 有扫描结果后启用
        # v2.1 批 0：变更历史入口（与扫描结果无关，有曲库即可用；
        # 无记录时由控制器在日志里说明，不做误禁用）
        # 批 1：待处理队列（标记 ≠ 删除，处置由人工确认）
        self.btn_marks = QPushButton("待处理队列", self)
        self.btn_marks.setToolTip(
            "集中查看重复/假无损/疑似升频/评分偏低的标记，逐条或批量处置")
        self.btn_undo_batch = QPushButton("撤销上一批", self)
        self.btn_undo_batch.setToolTip(
            "把最近一批可撤销的变更移回原位置（撤销本身也记入变更历史）")
        self.btn_change_report = QPushButton("变更报告", self)
        self.btn_change_report.setToolTip(
            "导出某一批的变更记录（.md / .csv / .html）")
        self.btn_receipts = QPushButton("整理记录…", self)
        self.btn_receipts.setToolTip(
            "查看整理回执中心：批次/条目明细、条目级撤销、导出回执")
        # 批 2：AI 助手收进下拉菜单（避免第二排按钮溢出）
        self.btn_ai = QPushButton("AI 助手 ▾", self)
        self.btn_ai.setToolTip(
            "灰区音质裁决 / 多模态频谱裁决 / 命名建议 / 整库整理顾问 / "
            "重复组保留建议 / 自然语言查询（AI 只给建议，不改判定）")
        self.btn_ai.setMenu(self._build_ai_menu())
        # 批 3：传输清单收进下拉菜单（第二排控件已够多，不再堆按钮）
        self.btn_manifest = QPushButton("传输清单 ▾", self)
        self.btn_manifest.setToolTip(
            "导出传输清单（路径/大小/hash/判定/评分/标记）"
            "，或校验目标介质（只读，不改任何文件）")
        self.btn_manifest.setMenu(self._build_manifest_menu())
        # v2.2.0：整理闭环（写回标签 / 按模板归整目录 / 导出 m3u8）
        self.btn_organize = QPushButton("整理 ▾", self)
        self.btn_organize.setToolTip(
            "写回标签（歌名/歌手/专辑/音轨/年份/封面）、按模板归整目录、"
            "导出歌单 m3u8")
        self.btn_organize.setMenu(self._build_organize_menu())
        self.btn_organize.setEnabled(False)  # 有扫描结果后启用

        # 「更多 ▾」菜单：动作仍转发现有按钮的 click()，信号/控制器零改动
        self.btn_more = QToolButton(self)
        self.btn_more.setObjectName("MoreActionsButton")
        self.btn_more.setProperty("class", "toolbar")
        self.btn_more.setText("更多 ▾")
        self.btn_more.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.btn_more.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_more.setToolTip("更多批处理与整理动作")
        self.more_menu = QMenu(self.btn_more)
        self._more_action_buttons = []
        more_groups = (
            # P2d：整理记录（ReceiptCenterDialog）旧入口退役，不再进菜单；
            # btn_receipts 对象与信号保留供兼容调用/旧测试复用
            (self.btn_export, self.btn_rename),
            (self.btn_compare, self.btn_dedupe, self.btn_restore,
             self.btn_tag_rename, self.btn_playlist),
            (self.btn_undo_batch, self.btn_change_report),
        )
        for gi, group in enumerate(more_groups):
            if gi:
                self.more_menu.addSeparator()
            for btn in group:
                act = self.more_menu.addAction(btn.text())
                act.triggered.connect(btn.click)
                self._more_action_buttons.append((btn, act))
        self.more_menu.aboutToShow.connect(self._sync_more_actions)
        self.btn_more.setMenu(self.more_menu)

        # 这些按钮只通过「更多」菜单触达，必须显式隐藏，避免无布局子控件
        # 在窗口左上角露出；对象、文本与 click() 行为保持原样供测试/信号复用
        for b in (self.btn_export, self.btn_rename, self.btn_compare,
                  self.btn_dedupe, self.btn_restore, self.btn_tag_rename,
                  self.btn_playlist, self.btn_undo_batch,
                  self.btn_change_report, self.btn_receipts):
            b.hide()

        for w in (self.btn_report, self.btn_marks, self.btn_organize,
                  self.btn_manifest, self.btn_ai, self.btn_more):
            bar.addWidget(w)
        lay.addLayout(bar)
        # 按钮 → 对外信号（M1 遗留修复：占位期未接，M3 启用后必须接）
        self.btn_export.clicked.connect(self.export_clicked)
        self.btn_report.clicked.connect(self.report_clicked)
        self.btn_rename.clicked.connect(self.rename_clicked)
        # 工具栏按钮走高密度紧凑样式（1280×800 下不截断）
        for b in self.findChildren(QPushButton):
            if b.property("class") != "toolbarPrimary":
                b.setProperty("class", "toolbar")
        self._sync_more_actions()
        for b in (self.btn_report, self.btn_marks, self.btn_organize,
                  self.btn_manifest, self.btn_ai, self.btn_more):
            b.ensurePolished()
            b.setMinimumWidth(b.sizeHint().width())

        self.btn_compare.clicked.connect(self.compare_clicked)
        self.btn_dedupe.clicked.connect(self.dedupe_clicked)
        self.btn_restore.clicked.connect(self.restore_clicked)
        self.btn_tag_rename.clicked.connect(self.tag_rename_clicked)
        self.btn_playlist.clicked.connect(self.playlist_clicked)
        self.btn_undo_batch.clicked.connect(self.undo_batch_clicked)
        self.btn_change_report.clicked.connect(self.change_report_clicked)
        self.btn_marks.clicked.connect(self.marks_clicked)
        self.btn_receipts.clicked.connect(self.receipts_clicked)

        # ---- 表格（v2.0：Model/View） ----
        self.model = ResultTableModel(self)
        self.proxy = ResultProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.table = QTableView(self)
        self.table.setObjectName("ResultTableView")
        self.table.setProperty("class", "resultTable")
        self.table.setModel(self.proxy)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(
            ResultItemDelegate.ROW_HEIGHT)
        self.table.verticalHeader().setMinimumSectionSize(
            ResultItemDelegate.ROW_HEIGHT)
        self.table.horizontalHeader().setFixedHeight(36)
        self.table.setMouseTracking(True)
        self.table.viewport().setMouseTracking(True)
        self.delegate = ResultItemDelegate(self.table)
        self.table.setItemDelegate(self.delegate)
        hdr = self.table.horizontalHeader()
        hdr.setStretchLastSection(False)
        for col in range(len(COLUMNS)):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        self.table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._apply_column_widths()
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.setToolTip("双击歌曲行用本地默认播放器播放")
        self.table.setSortingEnabled(True)  # P1：表头排序（v2.0 起扫描中可用）
        # V20-1 性能：排序转 model 物理排序（proxy 逐对 lessThan 对 2 万行
        # 要 ~28 万次跨 Python data()，实测 0.65s；model list.sort ~0.05s）。
        # proxy.sortRole 置无效值，动态排序不再触发；顺序由指示器驱动。
        self.table.horizontalHeader().setSortIndicator(
            0, Qt.SortOrder.AscendingOrder)
        self.table.horizontalHeader().sortIndicatorChanged.connect(
            self._on_sort_indicator)
        self.proxy.setSortRole(-1)   # 不触发 proxy 动态排序（无效 role）
        # 右键菜单：打开所在文件夹 / 复制完整路径 / 快速筛选
        self.table.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)
        self.table.viewport().installEventFilter(self)

        # P1：表格 + 右侧 Inspector 用可拖分栏，工具栏仍占满整行
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setObjectName("ResultSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.table)
        self.splitter.setStretchFactor(0, 1)
        self._side_panel = None
        lay.addWidget(self.splitter, 1)

        # 空态 / 无匹配覆盖层（不占行、不创建 per-row widget）
        self._view_mode = "auto"
        self._view_payload = {}
        self._state_action = ""
        self.empty_state = EmptyState(
            "还没有曲目",
            "选择或拖入一个音乐文件夹，扫描结果会显示在这里。",
            "wave", self.table.viewport())
        self.empty_state.action_clicked.connect(self._on_empty_action)
        self.empty_state.hide()

        self.combo_filter.currentTextChanged.connect(self.apply_filter)
        self.table.doubleClicked.connect(self._on_double_clicked)
        # 空态只关心「有无行」的翻转：不逐行挂 rowsInserted/rowsRemoved，
        # 否则 2 万行插入会触发 2 万次 Python 回调拖慢基准。
        self.model.modelReset.connect(self._sync_empty_overlay)
        self._sync_empty_overlay()

    # ---------------- 右侧 Inspector（P1 只读） ----------------
    FILE_COL_MIN = 220

    def _apply_column_widths(self) -> None:
        """按可用宽度分配列宽：文件名列保底 220px，不足时横向滚动。"""
        hdr = self.table.horizontalHeader()
        if hdr.count() < len(COLUMNS):
            return
        fixed = [ResultItemDelegate.COL_WIDTHS.get(c, 96)
                 for c in range(1, len(COLUMNS))]
        viewport_w = max(1, self.table.viewport().width())
        file_w = max(self.FILE_COL_MIN, viewport_w - sum(fixed))
        self.table.setColumnWidth(0, file_w)
        for col, width in enumerate(fixed, start=1):
            self.table.setColumnWidth(col, width)

    def set_side_panel(self, widget, width: int = 260) -> None:
        """把只读 Inspector 放在结果表右侧；不改变表格 API 与信号。"""
        if widget is None:
            return
        self._side_panel = widget
        self.splitter.addWidget(widget)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        total = max(self.width(), 720)
        side = int(width)
        self.splitter.setSizes([max(360, total - side), side])

    def eventFilter(self, obj, event) -> bool:
        """结果表行 hover 状态 + 空态覆盖层几何（不触碰业务状态）"""
        if obj is self.table.viewport():
            et = event.type()
            if et == QEvent.Type.MouseMove:
                try:
                    pos = event.position().toPoint()
                except AttributeError:  # pragma: no cover - 旧 Qt 兜底
                    pos = event.pos()
                idx = self.table.indexAt(pos)
                self.delegate.set_hover_row(idx.row() if idx.isValid() else -1)
            elif et == QEvent.Type.Leave:
                self.delegate.set_hover_row(-1)
            elif et == QEvent.Type.Resize:
                self._apply_column_widths()
                self._sync_empty_overlay()
        return super().eventFilter(obj, event)

    def set_view_state(self, mode: str = "auto", title: str = "",
                       hint: str = "", icon_name: str = "wave",
                       action_text: str = "", action: str = "") -> None:
        """P3：统一空 / 加载 / 错误态文案、图标与操作入口。

        mode="auto" 时按当前是否筛选自动切「空态 / 无匹配」；
        mode="loading" / "error" 使用传入文案，直到下一次 set_view_state。
        """
        mode = mode if mode in ("auto", "empty", "loading", "error") else "auto"
        self._view_mode = mode
        self._view_payload = {
            "title": title, "hint": hint, "icon_name": icon_name,
            "action_text": action_text, "action": action,
        }
        self._sync_empty_overlay()

    def _on_empty_action(self) -> None:
        action = self._state_action
        if action == "clear_filter":
            self.edit_search.blockSignals(True)
            self.edit_search.clear()
            self.edit_search.blockSignals(False)
            self.combo_filter.blockSignals(True)
            self.combo_filter.setCurrentText(FILTER_ALL)
            self.combo_filter.blockSignals(False)
            self.apply_filter(FILTER_ALL)
            return
        if action:
            self.state_action_clicked.emit(action)

    def _sync_empty_overlay(self, *_args) -> None:
        if not hasattr(self, "empty_state"):
            return
        # 有行时不做几何/文案更新：插入 2 万行会逐行触发 rowsInserted，
        # 避免在热路径上反复 setGeometry/show 拖慢结果表刷新。
        if self.proxy.rowCount() > 0:
            if self.empty_state.isVisible():
                self.empty_state.hide()
            return
        viewport = self.table.viewport()
        self.empty_state.setGeometry(viewport.rect())
        filtered = (self.combo_filter.currentText() != "全部"
                    or bool(self.edit_search.text().strip()))
        if self._view_mode == "loading":
            p = self._view_payload
            self._state_action = p.get("action", "")
            self.empty_state.set_state(
                p.get("title", ""), p.get("hint", ""),
                p.get("icon_name", "wave"),
                action_text=p.get("action_text", ""))
        elif filtered:
            # 筛选无匹配优先于过期错误态；真实加载态仍优先展示
            self._state_action = "clear_filter"
            self.empty_state.set_state(
                "没有匹配的曲目", "调整筛选条件或搜索关键词后再试。", "search",
                action_text="清除筛选")
        elif self._view_mode == "error":
            p = self._view_payload
            self._state_action = p.get("action", "")
            self.empty_state.set_state(
                p.get("title", ""), p.get("hint", ""),
                p.get("icon_name", "wave"),
                action_text=p.get("action_text", ""))
        elif self._view_mode == "empty":
            p = self._view_payload
            self._state_action = p.get("action", "choose_folder")
            self.empty_state.set_state(
                p.get("title", "还没有曲目"), p.get("hint", ""),
                p.get("icon_name", "wave"), action_text=p.get("action_text", "选择文件夹…"))
        else:
            self._state_action = "choose_folder"
            self.empty_state.set_state(
                "还没有曲目",
                "选择或拖入一个音乐文件夹，扫描结果会显示在这里。", "wave",
                action_text="选择文件夹…")
        if not self.empty_state.isVisible():
            self.empty_state.show()
        self.empty_state.raise_()

    def _build_ai_menu(self):
        """AI 助手下拉菜单（批 2 + v2.3.0 E 三项加餐 + v3.0-4 视觉能力）"""
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        self._ai_actions = {}
        items = (("verdict", "灰区音质裁决"),
                 ("verdict_image", "多模态灰区裁决（频谱图）"),
                 ("naming", "文件名规范化建议"),
                 ("brief", "整库整理顾问"),
                 None,
                 ("dupkeep", "重复组保留建议"),
                 ("query", "自然语言查询…"),
                 None,
                 ("settings", "AI 设置…"))
        for entry in items:
            if entry is None:
                menu.addSeparator()
                continue
            key, text = entry
            act = menu.addAction(text)
            self._ai_actions[key] = act
            # 默认参数捕获 key，避免闭包全部指向最后一项
            act.triggered.connect(
                lambda _checked=False, k=key: self.ai_clicked.emit(k))
        self._ai_menu = menu
        return menu

    def set_ai_vision_enabled(self, enabled: bool) -> None:
        """v3.0-4：按 Provider capabilities.vision 启用/置灰多模态入口。"""
        actions = getattr(self, "_ai_actions", {}) or {}
        act = actions.get("verdict_image")
        if act is None:
            return
        ok = bool(enabled)
        act.setEnabled(ok)
        act.setToolTip(
            "发送指标行与频谱 PNG 给支持图片输入的模型（需 Provider 视觉能力）"
            if ok else
            "当前 Provider 未声明视觉能力（视觉能力未勾选）；"
            "请在「AI 设置」勾选「模型支持图片输入」或切换支持视觉的模型")
        self.btn_ai.setToolTip(
            "灰区音质裁决 / 多模态频谱裁决 / 命名建议 / 整库整理顾问 / "
            "重复组保留建议 / 自然语言查询（AI 只给建议，不改判定）"
            + ("" if ok else "；多模态入口已按当前 Provider 能力置灰"))

    def _build_manifest_menu(self):
        """传输清单下拉菜单（批 3）"""
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        for key, text in (("export", "导出传输清单…"),
                          ("verify", "校验传输结果…")):
            act = menu.addAction(text)
            # 默认参数捕获 key，避免闭包全部指向最后一项
            act.triggered.connect(
                lambda _checked=False, k=key: self.manifest_clicked.emit(k))
        return menu

    def _build_organize_menu(self):
        """整理下拉菜单（v2.2.0 A：写回标签 / 归整目录 / 歌单 m3u8）"""
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        for key, text in (("tag_write", "写回标签…"),
                          ("organize", "归整目录…"),
                          ("m3u8", "导出歌单 m3u8…")):
            act = menu.addAction(text)
            act.triggered.connect(
                lambda _checked=False, k=key: self.organize_clicked.emit(k))
        menu.addSeparator()
        for key, text in (("sentinel", "新歌哨兵：立即检查"),
                          ("sentinel_timer", "新歌哨兵：定时轮询开关（5 分钟）")):
            act = menu.addAction(text)
            act.triggered.connect(
                lambda _checked=False, k=key: self.organize_clicked.emit(k))
        return menu

    def _on_double_clicked(self, proxy_index) -> None:
        path = proxy_index.siblingAtColumn(0).data(PATH_ROLE)
        if path:
            self.play_requested.emit(path)

    def _on_sort_indicator(self, col: int, order) -> None:
        """表头点击 → model 物理排序（proxy 保持 source 顺序直通）"""
        self.model.sort_by_column(col, order)

    def apply_current_sort(self) -> None:
        """按当前表头指示器重排（审查修复⑤）：重扫灌入的行是路径序，
        不重排的话指示器箭头与实际顺序不一致（用户按箭头读表会读错）"""
        hdr = self.table.horizontalHeader()
        if hdr.sortIndicatorSection() >= 0:
            self.model.sort_by_column(hdr.sortIndicatorSection(),
                                      hdr.sortIndicatorOrder())

    # ---------------- 数据（对外 API，内部转 model 调用） ----------------
    def add_row(self, item: ResultItem) -> None:
        """新增一行（M2 起由扫描结果驱动）"""
        self.model.append_row(item)
        if self.model.rowCount() == 1:
            self._sync_empty_overlay()

    def update_row_by_path(self, filepath: str, item: ResultItem) -> bool:
        """按完整路径定位并整行更新（M2 扫描回填用）"""
        return self.model.update_by_path(filepath, item)

    def rename_row_path(self, old_path: str, new_path: str) -> bool:
        """改名行同步（审查修复④）：item 已被调用方原地改写后调用"""
        return self.model.rename_path(old_path, new_path)

    def clear_rows(self) -> None:
        self.model.reset_rows([])

    def mark_unfinished_cancelled(self) -> int:
        """扫描停止后，把「等待 / 分析中…」行标记为「已取消」（数据层状态）"""
        return self.model.mark_cancelled()

    def begin_update(self) -> None:
        """兼容空实现（v2.0 model 原生高效，B1 批量模式不再需要）"""
        # 保留签名：main_window 扫描开始仍会调用；v2.1 删除

    def end_update(self) -> None:
        """兼容空实现（同上）"""

    # ---------------- 列宽/排序状态记忆（V13-3） ----------------
    def save_header_state(self) -> bytes:
        return self.table.horizontalHeader().saveState()

    def restore_header_state(self, state: bytes) -> bool:
        if not state:
            return False
        return self.table.horizontalHeader().restoreState(state)

    # ---------------- 选中行 / 右键菜单（M4.6） ----------------
    def selected_paths(self) -> list:
        """当前选中行的完整路径（去重，保序）"""
        paths: list = []
        for idx in self.table.selectionModel().selectedRows():
            p = idx.siblingAtColumn(0).data(PATH_ROLE)
            if p and p not in paths:
                paths.append(p)
        return paths

    def remove_rows_by_paths(self, paths: list) -> None:
        """按路径删除行（安全模式去重=索引清除时用）"""
        self.model.remove_by_paths(paths)
        self._sync_empty_overlay()

    def _item_of(self, path: str) -> ResultItem | None:
        """按路径取 ResultItem（右键菜单读取标签用）"""
        row = self.model.row_of_path(path)
        if row >= 0:
            return self.model.rows[row]
        return None

    def _on_context_menu(self, pos) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        act_play = menu.addAction("用本地播放器播放")
        act_open = menu.addAction("打开所在文件夹")
        act_copy = menu.addAction(
            f"复制完整路径（{len(paths)} 条）" if len(paths) > 1
            else "复制完整路径")
        # V13-3：按右键首行的标签/扩展名快速筛选
        act_artist = act_fmt = None
        first_path = paths[0]
        item = self._item_of(first_path)
        meta = item.detail.get('meta', {}) if item else {}
        artist = (meta.get('artist') or '').strip()
        if artist:
            act_artist = menu.addAction(f"只看此歌手: {artist[:16]}")
        ext = Path(first_path).suffix.lower().lstrip('.')
        if ext:
            act_fmt = menu.addAction(f"只看此格式: {ext.upper()}")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is act_play:
            self.play_requested.emit(paths[0])
        elif chosen is act_open:
            import os
            os.startfile(str(Path(paths[0]).parent))  # noqa: 仅 Windows 产品形态
        elif chosen is act_copy:
            from PyQt6.QtWidgets import QApplication
            QApplication.clipboard().setText("\n".join(paths))
        elif chosen is act_artist and artist:
            self.edit_search.setText(artist)
        elif chosen is act_fmt and ext:
            self.edit_search.setText(f".{ext}")

    # ---------------- 筛选（P1；V13-3 扩展；v2.0 下沉 proxy） ----------------
    def apply_filter(self, text: str) -> None:
        self.proxy.set_kind_filter(_KIND_BY_FILTER.get(text))
        self.proxy.set_verdict_filter(_VERDICT_BY_FILTER.get(text, ""))
        self.proxy.set_only_pending(text == FILTER_PENDING)
        self.proxy.set_search_text(self.edit_search.text())
        self._sync_empty_overlay()

    def select_path(self, abs_path: str) -> bool:
        """按绝对路径选中并滚动到对应行（v2.4-2 驾驶舱查歌定位）。

        被筛选或搜索隐藏时先清空搜索并切回「全部」再映射；不改模型数据。
        路径比较统一 normcase(resolve)，兼容 Windows 大小写/短路径。
        """
        if not abs_path:
            return False
        try:
            target = os.path.normcase(str(Path(abs_path).resolve()))
        except OSError:
            target = os.path.normcase(os.path.normpath(str(abs_path)))
        src_row = -1
        for i, r in enumerate(self.model.rows):
            try:
                key = os.path.normcase(str(Path(r.filepath).resolve()))
            except OSError:
                key = os.path.normcase(os.path.normpath(str(r.filepath)))
            if key == target:
                src_row = i
                break
        if src_row < 0:
            return False
        src_idx = self.model.index(src_row, 0)
        proxy_idx = self.proxy.mapFromSource(src_idx)
        if not proxy_idx.isValid():
            self.edit_search.blockSignals(True)
            self.edit_search.clear()
            self.edit_search.blockSignals(False)
            self.combo_filter.blockSignals(True)
            self.combo_filter.setCurrentText(FILTER_ALL)
            self.combo_filter.blockSignals(False)
            self.apply_filter(FILTER_ALL)
            proxy_idx = self.proxy.mapFromSource(src_idx)
        if not proxy_idx.isValid():
            return False
        sel = self.table.selectionModel()
        sel.select(proxy_idx,
                   QItemSelectionModel.SelectionFlag.ClearAndSelect
                   | QItemSelectionModel.SelectionFlag.Rows)
        self.table.scrollTo(proxy_idx,
                            QAbstractItemView.ScrollHint.PositionAtCenter)
        return True

    # ---------------- 标记（批 1） ----------------
    def set_marks(self, rows: list) -> None:
        """刷新标记列（rows 为 core.marks.enrich() 的结果）"""
        self.model.set_marks(rows)

    def _sync_more_actions(self) -> None:
        """「更多」菜单项启用态跟随原按钮，避免菜单项可点但按钮禁用。"""
        for btn, act in getattr(self, "_more_action_buttons", []):
            act.setEnabled(btn.isEnabled())

    def set_actions_enabled(self, enabled: bool) -> None:
        self.btn_export.setEnabled(enabled)
        self.btn_report.setEnabled(enabled)
        self.btn_rename.setEnabled(enabled)
        self.btn_compare.setEnabled(enabled)
        self.btn_dedupe.setEnabled(enabled)
        self.btn_tag_rename.setEnabled(enabled)
        self.btn_playlist.setEnabled(enabled)
        self.btn_organize.setEnabled(enabled)
        self._sync_more_actions()

    def set_restore_enabled(self, enabled: bool) -> None:
        """还原按钮单独控制：当前文件夹存在可还原的清除记录时才可用"""
        self.btn_restore.setEnabled(enabled)
        self._sync_more_actions()
