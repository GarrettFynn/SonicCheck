#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轻量浮层提示：贴在父窗口底部居中，定时自动隐藏，不阻塞交互。"""

from PyQt6.QtCore import QEvent, QTimer, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel

from widgets.theme import SPACE_MD, SPACE_SM

_TOAST_TONES = ("info", "ok", "warn", "bad")


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setProperty("class", "Toast")
        self.setProperty("tone", "info")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                         False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_SM)
        lay.setSpacing(SPACE_SM)
        self.label = QLabel("", self)
        self.label.setProperty("class", "ToastText")
        lay.addWidget(self.label)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()
        if parent is not None:
            parent.installEventFilter(self)

    @property
    def tone(self) -> str:
        return str(self.property("tone") or "info")

    def show_message(self, text: str, tone: str = "info",
                     duration_ms: int = 2200) -> None:
        self.setProperty("tone", tone if tone in _TOAST_TONES else "info")
        self.label.setText(str(text))
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._timer.start(max(200, int(duration_ms)))

    def dismiss(self) -> None:
        self._timer.stop()
        self.hide()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = max(0, (parent.width() - self.width()) // 2)
        y = max(0, parent.height() - self.height() - 28)
        self.move(x, y)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self._reposition()
        return super().eventFilter(obj, event)