#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库重复候选对话框（v2.5.0，D-07/D-08；v3.0-1 改为只读面板薄包装）

纯视图：只展示 core.cross_dupes 的结果并发信号，自身不访问文件系统、
不写任何状态库。v3.0.1 起界面主体抽离为 CrossDupPanel，本对话框保留为
兼容入口（属性与信号保持兼容）。逐库处置由控制器在对话框关闭后执行。
"""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QDialog, QVBoxLayout

from widgets.cross_dup_panel import (DUP_HEADERS, EVIDENCE_LABELS,
                                     STALE_NOTE, CrossDupPanel, _fmt_duration,
                                     _group_view, _member_view, evidence_label)
from widgets.theme import SPACE_MD


class CrossDupDialog(QDialog):
    """跨库重复候选：高置信默认展示；弱同名默认隐藏且禁止处置。"""

    scan_requested = pyqtSignal()
    cancel_scan_requested = pyqtSignal()
    open_library_requested = pyqtSignal(str)
    quarantine_requested = pyqtSignal(list)   # [member dict]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("跨库查重 — 重复候选与逐库处置（只读扫描）")
        self.resize(1120, 700)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(0)
        self.panel = CrossDupPanel(self, with_close=True)
        lay.addWidget(self.panel)

        # 兼容旧属性：直接指向面板内同一控件（不复制状态）
        for attr in ("summary_label", "cache_note_label", "tree", "btn_scan",
                     "btn_cancel", "btn_open_lib", "btn_detail",
                     "btn_quarantine", "chk_weak", "btn_close"):
            setattr(self, attr, getattr(self.panel, attr))

        self.panel.scan_requested.connect(self.scan_requested.emit)
        self.panel.cancel_scan_requested.connect(
            self.cancel_scan_requested.emit)
        self.panel.open_library_requested.connect(
            self.open_library_requested.emit)
        self.panel.quarantine_requested.connect(
            self.quarantine_requested.emit)
        self.panel.close_requested.connect(self.reject)

    def __getattr__(self, name):
        # 兼容旧测试/调用读取内部状态（如 _scanning/_groups/_meta）
        panel = self.__dict__.get("panel")
        if panel is not None and hasattr(panel, name):
            return getattr(panel, name)
        raise AttributeError(name)

    # ---------------- 外部状态（兼容转发） ----------------
    def set_scanning(self, scanning: bool) -> None:
        self.panel.set_scanning(scanning)

    def set_notice(self, text: str) -> None:
        self.panel.set_notice(text)

    def set_progress(self, text: str) -> None:
        self.panel.set_progress(text)

    def set_results(self, groups, meta=None) -> None:
        self.panel.set_results(groups, meta)

    def selected_member(self):
        return self.panel.selected_member()

    @staticmethod
    def is_actionable(member) -> bool:
        return CrossDupPanel.is_actionable(member)