#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SonicCheck 工作台（v3.0.0 批 10，v3.0-2；P2b-2 起可嵌入主壳）

非模态只读页面，只承载只读面板与快捷入口：
- 左侧 HealthPanel：曲库健康卡 / 下钻动作（复用 v3.0-1 面板；v3.1.1 起
  另带「便携模式」开关，作用对象为主窗口当前曲库）；
- 中间 QTabWidget：总览 / 跨库查歌 / 跨库查重 / 整理记录；
- 右侧可折叠快捷入口：待处理队列 / AI 建议复核（仍由控制器打开既有
  MarksDialog / SuggestionReviewDialog，本页面不重写其交互）。

P2b-2 单壳：父窗口提供 `mount_workbench` 时自动嵌入主壳工作台页；
无此父对象时仍可作为独立顶层 QWidget 使用（兼容旧测试与截图脚本）。
本页面不访问文件系统、不写状态库；所有动作通过信号交回控制器。
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                             QSplitter, QTabWidget, QVBoxLayout, QWidget)

from widgets.cross_dup_panel import CrossDupPanel
from widgets.cross_search_panel import CrossSearchPanel
from widgets.health_panel import HealthPanel
from widgets.receipt_panel import ReceiptPanel
from widgets.theme import SPACE_MD, SPACE_SM, icon


class WorkbenchWindow(QWidget):
    """跨库工作台：四个只读面板 + 待处理/AI 建议快捷入口（可嵌入主壳）。"""

    refresh_requested = pyqtSignal()
    open_root_requested = pyqtSignal(str)
    open_pending_requested = pyqtSignal(str)
    register_requested = pyqtSignal()
    remove_requested = pyqtSignal(str)
    search_requested = pyqtSignal(str)
    ai_query_requested = pyqtSignal(str)
    open_track_requested = pyqtSignal(str, str)
    play_track_requested = pyqtSignal(str)
    cross_dup_scan_requested = pyqtSignal()
    cross_dup_cancel_requested = pyqtSignal()
    cross_dup_open_library_requested = pyqtSignal(str)
    cross_dup_quarantine_requested = pyqtSignal(list)
    receipts_undo_requested = pyqtSignal(int, list)
    receipts_export_requested = pyqtSignal(int, str)
    receipts_refresh_requested = pyqtSignal()
    pending_queue_requested = pyqtSignal()
    ai_suggestions_requested = pyqtSignal()
    portable_toggled = pyqtSignal(bool)   # v3.1.1 BL-026：便携模式开关
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("WorkbenchWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("SonicCheck 工作台 — 跨库总览 / 查歌 / 查重 / 整理记录")
        self._current_root = ""
        self._right_collapsed = False
        self._embedded = False
        self._shell_host = None
        self._build_ui()
        self._connect_signals()
        mount = getattr(parent, "mount_workbench", None)
        if callable(mount):
            self._shell_host = parent
            self._embedded = True
            # 嵌入单壳后由左导航承担一级标签切换，隐藏内层重复 tabBar
            self.tabs.tabBar().setVisible(False)
            mount(self)
        else:
            self.resize(1320, 820)
            self.setMinimumSize(1040, 640)

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        root.setSpacing(SPACE_SM)

        # 顶部条：当前曲库 + 刷新 + 侧栏开关
        header = QFrame(self)
        hlay = QHBoxLayout(header)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(SPACE_SM)
        title = QLabel("工作台", header)
        title.setObjectName("PageTitle")
        self.lbl_current = QLabel("当前曲库：未选择", header)
        self.lbl_current.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_refresh = QPushButton("刷新", header)
        self.btn_refresh.setIcon(icon("refresh"))
        self.btn_refresh.setToolTip("重新读取曲库健康卡、整理记录与右侧摘要（只读）")
        self.btn_toggle_right = QPushButton("收起侧栏", header)
        self.btn_toggle_right.setToolTip("折叠/展开右侧待处理与 AI 建议快捷入口")
        hlay.addWidget(title)
        hlay.addWidget(self.lbl_current, 1)
        hlay.addWidget(self.btn_refresh)
        hlay.addWidget(self.btn_toggle_right)
        root.addWidget(header)

        # 三栏：左健康卡 / 中标签页 / 右快捷入口
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setChildrenCollapsible(False)

        left = QWidget(self.splitter)
        llay = QVBoxLayout(left)
        llay.setContentsMargins(0, 0, 0, 0)
        llay.setSpacing(0)
        self.health_panel = HealthPanel(left, show_portable=True)
        llay.addWidget(self.health_panel)
        self.splitter.addWidget(left)

        self.tabs = QTabWidget(self.splitter)
        self.overview_tab = self._build_overview_tab()
        self.search_panel = CrossSearchPanel(self.tabs)
        self.cross_dup_panel = CrossDupPanel(self.tabs)
        self.receipt_panel = ReceiptPanel("", "", self.tabs)
        self.tabs.addTab(self.overview_tab, "总览")
        self.tabs.addTab(self.search_panel, "跨库查歌")
        self.tabs.addTab(self.cross_dup_panel, "跨库查重")
        self.tabs.addTab(self.receipt_panel, "整理记录")
        self.splitter.addWidget(self.tabs)

        right = QFrame(self.splitter)
        right.setObjectName("WorkbenchSidePanel")
        right.setMinimumWidth(210)
        right.setMaximumWidth(280)
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(SPACE_SM, SPACE_SM, SPACE_SM, SPACE_SM)
        rlay.setSpacing(SPACE_SM)
        right_title = QLabel("快捷入口", right)
        right_title.setObjectName("SubHeading")
        rlay.addWidget(right_title)
        self.lbl_pending_summary = QLabel("待处理队列：—", right)
        self.lbl_pending_summary.setWordWrap(True)
        rlay.addWidget(self.lbl_pending_summary)
        self.btn_pending = QPushButton("打开待处理队列", right)
        self.btn_pending.setToolTip(
            "复用既有待处理队列对话框（MarksDialog）：查看并决定当前曲库的"
            "待处理标记；保留/忽略会记入整理记录，移入隔离区可撤销")
        rlay.addWidget(self.btn_pending)
        rlay.addSpacing(SPACE_SM)
        self.lbl_ai_summary = QLabel("AI 建议：—", right)
        self.lbl_ai_summary.setWordWrap(True)
        rlay.addWidget(self.lbl_ai_summary)
        self.btn_ai_suggestions = QPushButton("打开 AI 建议复核", right)
        self.btn_ai_suggestions.setToolTip(
            "复用既有重复组保留建议流程：已缓存建议直接进入复核对话框；"
            "无缓存或需要生成时按既有 AI 确认/预算流程执行（不执行文件动作）")
        rlay.addWidget(self.btn_ai_suggestions)
        rlay.addStretch(1)
        note = QLabel("快捷入口复用既有对话框，只读面板不直接写库/改文件。", right)
        note.setWordWrap(True)
        note.setObjectName("MutedHint")
        rlay.addWidget(note)
        self.right_panel = right
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([560, 620, 230])
        root.addWidget(self.splitter, 1)

    def _build_overview_tab(self) -> QWidget:
        tab = QWidget(self)
        tab.setProperty("class", "CardPanel")
        tab.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)
        heading = QLabel("当前曲库总览", tab)
        heading.setObjectName("SubHeading")
        lay.addWidget(heading)
        self.lbl_overview_library = QLabel("当前曲库：未选择", tab)
        self.lbl_overview_library.setWordWrap(True)
        self.lbl_overview_library.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl_overview_library)
        self.lbl_overview_health = QLabel("曲库健康卡：—", tab)
        self.lbl_overview_health.setWordWrap(True)
        lay.addWidget(self.lbl_overview_health)
        self.lbl_overview_pending = QLabel("待处理标记：—", tab)
        self.lbl_overview_pending.setWordWrap(True)
        lay.addWidget(self.lbl_overview_pending)
        self.lbl_overview_ai = QLabel("AI 保留建议缓存：—", tab)
        self.lbl_overview_ai.setWordWrap(True)
        lay.addWidget(self.lbl_overview_ai)
        hint = QLabel(
            "本页与左侧健康卡均为只读摘要；切库仍由主窗口「选择文件夹 / "
            "左侧打开所选」控制。\n跨库查歌 / 跨库查重 / 整理记录在标签页中"
            "操作；待处理队列与 AI 建议走右侧既有对话框入口。", tab)
        hint.setWordWrap(True)
        hint.setObjectName("MutedHint")
        lay.addWidget(hint)
        lay.addStretch(1)
        return tab

    def _connect_signals(self) -> None:
        hp, sp = self.health_panel, self.search_panel
        dp, rp = self.cross_dup_panel, self.receipt_panel
        hp.open_requested.connect(self.open_root_requested.emit)
        hp.open_pending_requested.connect(self.open_pending_requested.emit)
        hp.register_requested.connect(self.register_requested.emit)
        hp.remove_requested.connect(self.remove_requested.emit)
        hp.refresh_requested.connect(self.refresh_requested.emit)
        hp.cross_dup_requested.connect(self._show_cross_dup_tab)
        hp.portable_toggled.connect(self.portable_toggled.emit)
        sp.search_requested.connect(self.search_requested.emit)
        sp.ai_query_requested.connect(self.ai_query_requested.emit)
        sp.open_track_requested.connect(self.open_track_requested.emit)
        sp.play_track_requested.connect(self.play_track_requested.emit)
        dp.scan_requested.connect(self.cross_dup_scan_requested.emit)
        dp.cancel_scan_requested.connect(self.cross_dup_cancel_requested.emit)
        dp.open_library_requested.connect(
            self.cross_dup_open_library_requested.emit)
        dp.quarantine_requested.connect(
            self.cross_dup_quarantine_requested.emit)
        rp.undo_requested.connect(self.receipts_undo_requested.emit)
        rp.export_requested.connect(self.receipts_export_requested.emit)
        rp.refresh_requested.connect(self.receipts_refresh_requested.emit)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        self.btn_pending.clicked.connect(self.pending_queue_requested.emit)
        self.btn_ai_suggestions.clicked.connect(
            self.ai_suggestions_requested.emit)
        self.btn_toggle_right.clicked.connect(self._toggle_right)

    # ---------------- 侧栏折叠 ----------------
    def _toggle_right(self) -> None:
        self.set_right_collapsed(not self._right_collapsed)

    def set_right_collapsed(self, collapsed: bool) -> None:
        self._right_collapsed = bool(collapsed)
        self.right_panel.setVisible(not self._right_collapsed)
        self.btn_toggle_right.setText(
            "展开侧栏" if self._right_collapsed else "收起侧栏")

    def is_right_collapsed(self) -> bool:
        return bool(self._right_collapsed)

    def _show_cross_dup_tab(self) -> None:
        self.tabs.setCurrentWidget(self.cross_dup_panel)

    # ---------------- 外部数据更新（控制器调用） ----------------
    def set_health_rows(self, rows) -> None:
        self.health_panel.set_rows(rows)

    def set_current_library(self, root: str) -> None:
        self._current_root = str(root or "")
        shown = self._current_root or "未选择"
        self.lbl_current.setText(f"当前曲库：{shown}")
        self.lbl_current.setToolTip(self._current_root)
        self.lbl_overview_library.setText(f"当前曲库：{shown}")
        self.lbl_overview_library.setToolTip(self._current_root)

    def set_portable_state(self, enabled: bool, bound_root: str = "") -> None:
        """v3.1.1 BL-026：同步健康卡里的便携开关（控制器调用）。"""
        self.health_panel.set_portable_state(enabled, bound_root)

    def set_summary(self, health_summary: str, pending_count,
                    ai_count, ai_ready: bool) -> None:
        """更新总览与右侧快捷入口的只读摘要（不计算业务口径）。"""
        health_summary = str(health_summary or "曲库健康卡：—")
        self.lbl_overview_health.setText(health_summary)
        pending_text = ("—" if pending_count is None
                        else f"{int(pending_count)} 项")
        ai_text = ("—" if ai_count is None else f"{int(ai_count)} 条")
        ai_state = "已启用" if ai_ready else "未启用"
        self.lbl_overview_pending.setText(f"待处理标记：{pending_text}")
        self.lbl_overview_ai.setText(
            f"AI 保留建议缓存：{ai_text}（AI {ai_state}）")
        self.lbl_pending_summary.setText(f"待处理队列：{pending_text}")
        self.lbl_ai_summary.setText(
            f"AI 建议：缓存 {ai_text}（AI {ai_state}）")
        self.btn_ai_suggestions.setToolTip(
            "复用既有重复组保留建议流程：已缓存建议直接进入复核对话框；"
            f"无缓存或需要生成时按既有 AI 确认/预算流程执行"
            f"（当前 AI {ai_state}；不执行文件动作）")

    # 面板兼容接口：控制器 AI 查询/查重/回执直接调用这些方法
    def set_search_notice(self, text: str) -> None:
        self.search_panel.set_search_notice(text)

    def set_search_results(self, result) -> None:
        self.search_panel.set_search_results(result)

    def set_cross_dup_scanning(self, scanning: bool) -> None:
        self.cross_dup_panel.set_scanning(scanning)

    def set_cross_dup_notice(self, text: str) -> None:
        self.cross_dup_panel.set_notice(text)

    def set_cross_dup_progress(self, text: str) -> None:
        self.cross_dup_panel.set_progress(text)

    def set_cross_dup_results(self, groups, meta=None) -> None:
        self.cross_dup_panel.set_results(groups, meta)

    def set_receipts_context(self, library_name: str, root_path: str) -> None:
        self.receipt_panel.set_context(library_name, root_path)

    def set_receipts(self, batches: list) -> None:
        self.receipt_panel.set_batches(batches)

    # ---------------- Qt 事件 ----------------
    def show(self) -> None:
        """控制器调用 show() 打开工作台时，先切换到主壳的工作台页。"""
        activator = getattr(self._shell_host, "activate_workbench_page", None)
        if callable(activator):
            activator()
        super().show()

    def showEvent(self, event) -> None:
        """显示时兜底刷新：即使错过 folder_changed 也重读面板数据。"""
        super().showEvent(event)
        self.refresh_requested.emit()

    def closeEvent(self, event) -> None:
        """关闭工作台只隐藏自己，不影响主窗口；通知控制器停止后台任务。"""
        super().closeEvent(event)
        self.closed.emit()