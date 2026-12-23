#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱对话框（v2.3.0 C2；v3.0-1 改为只读面板薄包装）

多曲库健康卡 + 跨库查歌 + 便携模式开关。只读展示；打开/移除/登记/刷新/
查歌/便携切换全部通过信号交回控制器，对话框自身不碰文件系统。
v3.0.1 起健康卡与跨库查歌抽离为 HealthPanel / CrossSearchPanel，
本对话框保留为兼容入口（属性与信号保持兼容）。
"""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QPushButton,
                             QVBoxLayout)

from widgets.cross_search_panel import CrossSearchPanel, SEARCH_HEADERS
from widgets.health_panel import HEALTH_HEADERS, HealthPanel
from widgets.theme import SPACE_MD, SPACE_SM


class CockpitDialog(QDialog):
    """介质驾驶舱：健康卡表 / 跨库查歌 / 便携开关（薄包装）"""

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
    open_track_requested = pyqtSignal(str, str)     # 在曲库中定位：曲库根, rel_path
    play_track_requested = pyqtSignal(str)          # 双击/回车播放：绝对路径

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("介质驾驶舱 — 多曲库 / 跨库查歌 / 便携模式")
        self.resize(980, 640)
        self._portable_root = ""
        self._current_root = ""
        self._build_ui()
        self._connect_panel_signals()

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        self.health_panel = HealthPanel(self)
        self.search_panel = CrossSearchPanel(self)
        lay.addWidget(self.health_panel, 3)
        lay.addWidget(self.search_panel, 2)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.chk_portable = QCheckBox("便携模式（配置随当前曲库走）", self)
        self.chk_portable.setToolTip(
            "开启后把设置 / AI 配置 / 多曲库注册表放到当前曲库的 "
            ".soniccheck/config/，本机只留指针；U 盘拔出自动退回本机配置")
        footer.addWidget(self.chk_portable)
        self.btn_close = QPushButton("关闭", self)
        footer.addWidget(self.btn_close)
        lay.addLayout(footer)

        # 兼容旧属性：直接指向面板内同一控件（不复制状态）
        hp, sp = self.health_panel, self.search_panel
        self.summary_label = hp.summary_label
        self.table = hp.table
        self.btn_open = hp.btn_open
        self.btn_open_pending = hp.btn_open_pending
        self.btn_register = hp.btn_register
        self.btn_remove = hp.btn_remove
        self.btn_refresh = hp.btn_refresh
        self.btn_cross_dup = hp.btn_cross_dup
        self.edit_search = sp.edit_search
        self.btn_search = sp.btn_search
        self.btn_ai_query = sp.btn_ai_query
        self.btn_locate = sp.btn_locate
        self.search_summary = sp.search_summary
        self.search_table = sp.search_table

        self.chk_portable.toggled.connect(self.portable_toggled.emit)
        self.btn_close.clicked.connect(self.reject)

    def _connect_panel_signals(self) -> None:
        hp, sp = self.health_panel, self.search_panel
        hp.open_requested.connect(self.open_requested.emit)
        hp.remove_requested.connect(self.remove_requested.emit)
        hp.refresh_requested.connect(self.refresh_requested.emit)
        hp.register_requested.connect(self.register_requested.emit)
        hp.cross_dup_requested.connect(self.cross_dup_requested.emit)
        hp.open_pending_requested.connect(self.open_pending_requested.emit)
        sp.search_requested.connect(self.search_requested.emit)
        sp.ai_query_requested.connect(self.ai_query_requested.emit)
        sp.open_track_requested.connect(self.open_track_requested.emit)
        sp.play_track_requested.connect(self.play_track_requested.emit)

    # ---------------- 外部状态更新（兼容接口） ----------------
    @staticmethod
    def _is_countable(r: dict) -> bool:
        return HealthPanel._is_countable(r)

    def set_rows(self, rows) -> None:
        self.health_panel.set_rows(rows)

    def update_state(self, rows=None, portable_root: str = "",
                     current_root: str = "") -> None:
        """同步表格 / 便携开关 / 当前曲库（不改发信号，避免回环）"""
        if rows is not None:
            self.health_panel.set_rows(rows)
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
        self.search_panel.set_search_notice(text)

    def set_search_results(self, result) -> None:
        self.search_panel.set_search_results(result)

    # ---------------- 查询接口（兼容转发） ----------------
    def selected_root(self) -> str:
        return self.health_panel.selected_root()

    def selected_row(self) -> dict:
        return self.health_panel.selected_row()

    def selected_search_target(self) -> tuple:
        return self.search_panel.selected_search_target()

    def _root_of_row(self, row: int) -> str:
        return self.health_panel._root_of_row(row)

    def _emit_open(self) -> None:
        self.health_panel._emit_open()

    def _emit_open_pending(self, row: int = -1) -> None:
        self.health_panel._emit_open_pending(row)

    def _on_health_activated(self, row: int, _col: int = 0) -> None:
        self.health_panel._on_health_activated(row, _col)

    def _emit_open_track(self, row: int = -1) -> None:
        self.search_panel._emit_open_track(row)

    def _on_search_activated(self, row: int, _col: int = 0) -> None:
        self.search_panel._on_search_activated(row, _col)

    def _emit_remove(self) -> None:
        self.health_panel._emit_remove()

    def _emit_search(self) -> None:
        self.search_panel._emit_search()

    def _emit_ai_query(self) -> None:
        self.search_panel._emit_ai_query()