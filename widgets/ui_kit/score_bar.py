#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分条：QPainter 手绘（可独立使用，也供结果表 delegate 复用 paint_score_bar）。"""

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QSizePolicy, QWidget

from widgets.theme import color as token_color

_TONE_TOKEN = {
    "ok": "sem_ok",
    "warn": "sem_warn",
    "bad": "sem_bad",
    "info": "sem_info",
    "neutral": "text_muted",
    "accent": "accent_start",
}


def tone_color(tone: str) -> QColor:
    return token_color(_TONE_TOKEN.get(str(tone or ""), "text_muted"))


def tone_for_score(value: float, unavailable: bool = False) -> str:
    if unavailable:
        return "neutral"
    if value >= 80:
        return "ok"
    if value >= 55:
        return "warn"
    return "bad"


def paint_score_bar(painter: QPainter, rect, value, color,
                    track_color=None, radius: float | None = None) -> None:
    """在 rect 内绘制 0..100 的圆角进度条；不创建控件、不做业务判断。"""
    rect = QRectF(rect)
    if rect.width() <= 0 or rect.height() <= 0:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    radius = rect.height() / 2.0 if radius is None else float(radius)
    track = track_color if track_color is not None \
        else token_color("bg_inset")
    painter.setBrush(track)
    painter.drawRoundedRect(rect, radius, radius)
    try:
        pct = max(0.0, min(1.0, float(value or 0) / 100.0))
    except (TypeError, ValueError):
        pct = 0.0
    if pct > 0:
        fill = QRectF(rect.left(), rect.top(),
                      max(rect.height(), rect.width() * pct), rect.height())
        if fill.right() > rect.right():
            fill.setRight(rect.right())
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(fill, radius, radius)
    painter.restore()


class ScoreBar(QWidget):
    """水平评分条，value 0–100；tone 为空时按分数阈值取语义色。"""

    def __init__(self, value: float = 0.0, tone: str | None = None,
                 parent=None):
        super().__init__(parent)
        self._value = float(value or 0.0)
        self._tone = tone or ""
        self.setFixedHeight(6)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)

    @property
    def value(self) -> float:
        return self._value

    @property
    def tone(self) -> str:
        return self._tone or tone_for_score(self._value)

    def set_value(self, value: float, tone: str | None = None) -> None:
        try:
            self._value = max(0.0, min(100.0, float(value or 0.0)))
        except (TypeError, ValueError):
            self._value = 0.0
        self._tone = tone or ""
        self.update()

    def set_tone(self, tone: str | None) -> None:
        self._tone = tone or ""
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        paint_score_bar(painter, self.rect(), self._value,
                        tone_color(self.tone))