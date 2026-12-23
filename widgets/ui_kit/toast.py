#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轻量浮层提示：贴在父窗口底部居中，定时自动隐藏，不阻塞交互。

P3：支持可选操作入口（如「撤销」），并由调用方注入底部避让高度
（主窗口用来避开折叠日志条）；显示淡入复用 motion.animations_enabled。
"""

from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from widgets.theme import SPACE_MD, SPACE_SM
from widgets.ui_kit.motion import MOTION_FAST_MS, fade_in

_TOAST_TONES = ("info", "ok", "warn", "bad")


class Toast(QFrame):
    action_clicked = pyqtSignal()

    def __init__(self, parent, bottom_inset_provider=None,
                 reposition_widgets=None):
        super().__init__(parent)
        self.setProperty("class", "Toast")
        self.setProperty("tone", "info")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                         True)
        self._bottom_inset_provider = bottom_inset_provider
        self._watch = []
        for widget in (reposition_widgets or ()):
            if widget is not None and widget is not parent:
                widget.installEventFilter(self)
                self._watch.append(widget)
        self._action_callback = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_SM)
        lay.setSpacing(SPACE_SM)
        self.label = QLabel("", self)
        self.label.setProperty("class", "ToastText")
        lay.addWidget(self.label)
        self.action_btn = QPushButton("", self)
        self.action_btn.setProperty("class", "toastAction")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.hide()
        self.action_btn.clicked.connect(self._on_action_clicked)
        lay.addWidget(self.action_btn)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()
        if parent is not None:
            parent.installEventFilter(self)

    @property
    def tone(self) -> str:
        return str(self.property("tone") or "info")

    @property
    def action_text(self) -> str:
        return self.action_btn.text() if self.action_btn.isVisible() else ""

    def show_message(self, text: str, tone: str = "info",
                     duration_ms: int = 2200, action_text: str = "",
                     action_callback=None) -> None:
        self.setProperty("tone", tone if tone in _TOAST_TONES else "info")
        self.label.setText(str(text))
        self._action_callback = action_callback
        has_action = bool(str(action_text).strip()) and callable(action_callback)
        # 无操作入口的纯提示不拦截鼠标；带「撤销」等按钮时才接收点击
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                         not has_action)
        self.action_btn.setText(str(action_text) if has_action else "")
        self.action_btn.setVisible(has_action)
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.adjustSize()
        self._reposition()
        fade_in(self, min(MOTION_FAST_MS, max(60, int(duration_ms))))
        self.raise_()
        total_ms = max(200, int(duration_ms))
        if has_action:
            total_ms = max(total_ms, 5000)
        self._timer.start(total_ms)

    def _on_action_clicked(self) -> None:
        callback = self._action_callback
        self._action_callback = None
        self.dismiss()
        self.action_clicked.emit()
        if callable(callback):
            callback()

    def dismiss(self) -> None:
        self._timer.stop()
        self.hide()

    def _bottom_inset(self) -> int:
        if callable(self._bottom_inset_provider):
            try:
                return max(0, int(self._bottom_inset_provider()))
            except Exception:
                pass
        return 28

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = max(0, (parent.width() - self.width()) // 2)
        y = max(0, parent.height() - self.height() - self._bottom_inset())
        self.move(x, y)

    def eventFilter(self, obj, event) -> bool:
        watched = (obj is self.parentWidget() or obj in self._watch)
        if watched and event.type() in (
                QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide,
                QEvent.Type.Move, QEvent.Type.LayoutRequest):
            if self.isVisible():
                self._reposition()
        return super().eventFilter(obj, event)