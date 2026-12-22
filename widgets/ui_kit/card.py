#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基础卡片容器：统一表面、边框、圆角与头部（标题 / 副标题 / 图标）。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy,
                             QVBoxLayout)

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS, icon


class Card(QFrame):
    """Modern Dark 卡片：QSS 归口（[class="Card"]），不写内联样式。"""

    def __init__(self, parent=None, title: str = "", subtitle: str = "",
                 icon_name: str = "", margins: int = SPACE_MD,
                 spacing: int = SPACE_SM):
        super().__init__(parent)
        self.setProperty("class", "Card")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(margins, margins, margins, margins)
        self._root.setSpacing(spacing)

        self.title_label = None
        self.subtitle_label = None
        if title or subtitle:
            header = QHBoxLayout()
            header.setContentsMargins(0, 0, 0, 0)
            header.setSpacing(SPACE_SM)
            if icon_name:
                try:
                    ic = icon(icon_name, "text_muted", 16)
                except KeyError:
                    ic = None
                if ic is not None:
                    icon_label = QLabel(self)
                    icon_label.setPixmap(ic.pixmap(16, 16))
                    icon_label.setFixedSize(16, 16)
                    icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    header.addWidget(icon_label,
                                     alignment=Qt.AlignmentFlag.AlignTop)
            copy = QVBoxLayout()
            copy.setContentsMargins(0, 0, 0, 0)
            copy.setSpacing(2)
            self.title_label = QLabel(title, self)
            self.title_label.setProperty("class", "CardTitle")
            copy.addWidget(self.title_label)
            if subtitle:
                self.subtitle_label = QLabel(subtitle, self)
                self.subtitle_label.setProperty("class", "CardSubtitle")
                self.subtitle_label.setWordWrap(True)
                copy.addWidget(self.subtitle_label)
            header.addLayout(copy, 1)
            self._root.addLayout(header)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(spacing)
        self._root.addLayout(self.body, 1)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

    def add_widget(self, widget, stretch: int = 0):
        self.body.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout, stretch: int = 0):
        self.body.addLayout(layout, stretch)
        return layout

    def add_spacing(self, px: int = SPACE_XS):
        self.body.addSpacing(px)

    def add_stretch(self, stretch: int = 1):
        self.body.addStretch(stretch)