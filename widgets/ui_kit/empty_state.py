#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空态 / 加载态 / 错误态统一占位：图标 + 标题 + 说明 + 可选操作入口。"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                             QVBoxLayout, QWidget)

from widgets.theme import SPACE_LG, SPACE_SM, icon


class EmptyState(QWidget):
    action_clicked = pyqtSignal()

    def __init__(self, title: str = "暂无内容", hint: str = "",
                 icon_name: str = "wave", parent=None,
                 action_text: str = "", action_callback=None):
        super().__init__(parent)
        self.setObjectName("EmptyState")
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self._action_callback = action_callback
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)
        # 不用布局级 AlignCenter：那会让 QLabel 只拿到单行 sizeHint，
        # 窄面板里折行文字会溢出相邻行。改为上下弹簧 + 标签占满宽度。
        lay.addStretch(1)

        self.icon_label = QLabel(self)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title_label = QLabel(str(title), self)
        self.title_label.setProperty("class", "EmptyTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        self.title_label.setMinimumWidth(0)
        self.title_label.setSizePolicy(QSizePolicy.Policy.Expanding,
                                       QSizePolicy.Policy.Preferred)
        lay.addWidget(self.title_label)
        self.hint_label = QLabel(str(hint), self)
        self.hint_label.setProperty("class", "EmptyHint")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)
        self.hint_label.setMinimumWidth(0)
        self.hint_label.setSizePolicy(QSizePolicy.Policy.Expanding,
                                      QSizePolicy.Policy.Preferred)
        lay.addWidget(self.hint_label)
        self.action_row = QHBoxLayout()
        self.action_row.setContentsMargins(0, 0, 0, 0)
        self.action_row.setSpacing(SPACE_SM)
        self.action_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.action_btn = QPushButton(str(action_text), self)
        self.action_btn.setObjectName("EmptyAction")
        self.action_btn.setProperty("class", "emptyAction")
        self.action_btn.clicked.connect(self._on_action)
        self.action_row.addWidget(self.action_btn)
        lay.addLayout(self.action_row)
        lay.addStretch(1)
        self.set_action(action_text, action_callback)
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

    def _on_action(self) -> None:
        self.action_clicked.emit()
        if callable(self._action_callback):
            self._action_callback()

    def set_action(self, text: str = "", callback=None) -> None:
        self._action_callback = callback
        self.action_btn.setText(str(text))
        self.action_btn.setVisible(bool(str(text).strip()))

    def set_state(self, title: str, hint: str = "",
                  icon_name: str | None = None,
                  action_text: str | None = None,
                  action_callback=None) -> None:
        self.title_label.setText(str(title))
        self.hint_label.setText(str(hint))
        if icon_name is not None:
            self._set_icon(icon_name)
        if action_text is not None or action_callback is not None:
            self.set_action(action_text or "", action_callback)