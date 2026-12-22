#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计卡：标题 + 大数字 + 说明 + 右上角图标，用于 SummaryBar 等摘要区。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy,
                             QVBoxLayout)

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS, icon


class StatCard(QFrame):
    def __init__(self, title: str = "", value: str = "—",
                 subtitle: str = "", icon_name: str = "",
                 accent: bool = False, parent=None):
        super().__init__(parent)
        self.setProperty("class", "StatCard")
        self.setProperty("accent", "true" if accent else "false")
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Preferred)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_SM)
        lay.setSpacing(SPACE_XS)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(SPACE_SM)
        self.title_label = QLabel(str(title), self)
        self.title_label.setProperty("class", "StatTitle")
        top.addWidget(self.title_label)
        top.addStretch(1)
        self.icon_label = QLabel(self)
        self.icon_label.setProperty("class", "StatIcon")
        self.icon_label.setFixedSize(24, 24)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if icon_name:
            try:
                ic = icon(icon_name, "text_secondary", 14)
            except KeyError:
                ic = None
            if ic is not None:
                self.icon_label.setPixmap(ic.pixmap(14, 14))
        top.addWidget(self.icon_label)
        lay.addLayout(top)

        self.value_label = QLabel(str(value), self)
        self.value_label.setProperty("class", "StatValue")
        lay.addWidget(self.value_label)
        self.sub_label = QLabel(str(subtitle), self)
        self.sub_label.setProperty("class", "StatSub")
        self.sub_label.setWordWrap(False)
        lay.addWidget(self.sub_label)

    @property
    def accent(self) -> bool:
        return self.property("accent") == "true"

    def set_accent(self, accent: bool) -> None:
        self.setProperty("accent", "true" if accent else "false")
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.update()

    def set_value(self, value, subtitle: str | None = None) -> None:
        self.value_label.setText(str(value))
        if subtitle is not None:
            self.sub_label.setText(str(subtitle))

    def set_title(self, title: str) -> None:
        self.title_label.setText(str(title))

    def set_subtitle(self, subtitle: str) -> None:
        self.sub_label.setText(str(subtitle))