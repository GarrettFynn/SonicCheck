#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主壳左侧导航栏（P2b-2）：扫描鉴定与工作台四页切换。

只发出页面键，不直接创建页面、不触碰控制器；当前项由 MainWindow 与
WorkbenchWindow 标签页变化同步。
"""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from widgets.theme import SPACE_MD, SPACE_SM, icon

NAV_ITEMS = (
    ("scan", "扫描鉴定", "wave"),
    ("overview", "总览", "grid"),
    ("search", "跨库查歌", "search"),
    ("dupes", "跨库查重", "stack"),
    ("receipts", "整理记录", "note"),
)
NAV_WIDTH = 148


class NavRail(QFrame):
    """单壳左导航：图标 + 文案 + 选中态，宽度固定不挤压主区。"""

    navigate_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("NavRail")
        self.setFixedWidth(NAV_WIDTH)
        self._active = ""
        self._icon_names = {}
        self.buttons = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        section = QLabel("工作区", self)
        section.setProperty("class", "NavSection")
        lay.addWidget(section)

        for key, label, icon_name in NAV_ITEMS:
            btn = QPushButton(label, self)
            btn.setObjectName(f"Nav_{key}_Button")
            btn.setProperty("class", "navItem")
            btn.setCheckable(True)
            btn.setIcon(icon(icon_name, "text_secondary", 14))
            btn.setToolTip(f"切换到「{label}」")
            btn.clicked.connect(
                lambda _checked=False, k=key: self.navigate_requested.emit(k))
            lay.addWidget(btn)
            self.buttons[key] = btn
            self._icon_names[key] = icon_name

        lay.addStretch(1)
        footnote = QLabel("Ctrl+K 搜索命令", self)
        footnote.setProperty("class", "NavFootnote")
        lay.addWidget(footnote)
        self.set_active("scan")

    def set_active(self, key: str) -> None:
        if key not in self.buttons:
            return
        self._active = key
        for k, btn in self.buttons.items():
            active = k == key
            btn.setChecked(active)
            btn.setIcon(icon(self._icon_names[k],
                             "accent_text" if active else "text_secondary",
                             14))

    def active_key(self) -> str:
        return self._active