#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空态 / 占位组件：图标 + 标题 + 说明，居中排版。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from widgets.theme import SPACE_LG, SPACE_SM, icon


class EmptyState(QWidget):
    def __init__(self, title: str = "暂无内容", hint: str = "",
                 icon_name: str = "wave", parent=None):
        super().__init__(parent)
        self.setObjectName("EmptyState")
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_label = QLabel(self)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.icon_label)
        self.title_label = QLabel(str(title), self)
        self.title_label.setProperty("class", "EmptyTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        lay.addWidget(self.title_label)
        self.hint_label = QLabel(str(hint), self)
        self.hint_label.setProperty("class", "EmptyHint")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)
        lay.addWidget(self.hint_label)
        self._set_icon(icon_name)

    def _set_icon(self, icon_name: str) -> None:
        if not icon_name:
            self.icon_label.clear()
            return
        try:
            ic = icon(icon_name, "text_muted", 32)
        except KeyError:
            self.icon_label.clear()
            return
        self.icon_label.setPixmap(ic.pixmap(32, 32))

    def set_state(self, title: str, hint: str = "",
                  icon_name: str | None = None) -> None:
        self.title_label.setText(str(title))
        self.hint_label.setText(str(hint))
        if icon_name is not None:
            self._set_icon(icon_name)