#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图标按钮：线性 SVG 图标 + 固定方形点击区，样式走 QSS。"""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QToolButton

from widgets.theme import icon


class IconButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str = "", size: int = 28,
                 icon_size: int = 16, checkable: bool = False, parent=None):
        super().__init__(parent)
        self.setProperty("class", "IconButton")
        self.setIcon(icon(icon_name, "text_secondary", icon_size))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFixedSize(size, size)
        self.setToolTip(str(tooltip))
        self.setCheckable(bool(checkable))
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)