#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""迷你频谱 sparkline：读取 256 点频谱概要（bytes 或已解码数组）。

结果表 delegate 使用 model 侧缓存的数组 + paint_sparkline()，不重复解码；
独立控件 Sparkline 可直接接收 bytes 或数组。
"""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QLinearGradient, QPainter, QPen,
                         QPolygonF)
from PyQt6.QtWidgets import QSizePolicy, QWidget

from core.analyzer import decode_spectrum_summary
from widgets.theme import color as token_color

_DB_MIN, _DB_MAX = -100.0, 0.0


def normalize_points(data):
    """bytes → 解码后的 float 数组；数组原样返回；非法输入返回 None。"""
    if data is None:
        return None
    if isinstance(data, (bytes, bytearray, memoryview)):
        if not data:
            return None
        try:
            return decode_spectrum_summary(bytes(data))
        except Exception:
            return None
    try:
        if len(data) == 0:
            return None
    except TypeError:
        return None
    return data


def paint_sparkline(painter: QPainter, rect, points, line_color=None,
                    fill_color=None, placeholder_color=None) -> None:
    """在 rect 内画频谱折线 + 轻填充；无数据时画一条弱占位线。"""
    rect = QRectF(rect)
    if rect.width() <= 2 or rect.height() <= 2:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    line = line_color if line_color is not None \
        else token_color("spectrum_curve")
    fill = fill_color if fill_color is not None \
        else QColor(line.red(), line.green(), line.blue(), 38)
    placeholder = placeholder_color if placeholder_color is not None \
        else token_color("text_muted")

    valid = None
    if points is not None and len(points) >= 2:
        try:
            valid = [float(v) for v in points]
        except (TypeError, ValueError):
            valid = None
    if not valid:
        pen = QPen(QColor(placeholder.red(), placeholder.green(),
                          placeholder.blue(), 90), 1)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        y = rect.center().y()
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        painter.restore()
        return

    n = len(valid)
    step = rect.width() / max(n - 1, 1)
    poly = QPolygonF()
    started = False
    for i, db in enumerate(valid):
        if not math.isfinite(db) or db < _DB_MIN:
            continue
        t = (min(max(db, _DB_MIN), _DB_MAX) - _DB_MIN) \
            / (_DB_MAX - _DB_MIN)
        x = rect.left() + i * step
        y = rect.bottom() - t * rect.height()
        poly.append(QPointF(x, y))
        started = True
    if not started or poly.size() < 2:
        painter.restore()
        return

    area = QPolygonF(poly)
    area.append(QPointF(rect.right(), rect.bottom()))
    area.append(QPointF(rect.left(), rect.bottom()))
    grad = QLinearGradient(0, rect.top(), 0, rect.bottom())
    grad.setColorAt(0.0, fill)
    grad.setColorAt(1.0, QColor(fill.red(), fill.green(), fill.blue(), 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(grad)
    painter.drawPolygon(area)

    pen = QPen(line, 1.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(poly)
    painter.restore()


class Sparkline(QWidget):
    """独立频谱缩略图；set_spectrum(bytes|array|None)。"""

    def __init__(self, spectrum=None, tone: str = "accent", parent=None):
        super().__init__(parent)
        self._points = None
        self._tone = tone
        self.setMinimumHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)
        if spectrum is not None:
            self.set_spectrum(spectrum)

    def set_spectrum(self, spectrum) -> None:
        if isinstance(spectrum, (bytes, bytearray, memoryview)):
            self._points = normalize_points(spectrum)
        elif spectrum is None:
            self._points = None
        else:
            self._points = spectrum
        self.update()

    def clear(self) -> None:
        self._points = None
        self.update()

    @property
    def has_data(self) -> bool:
        return self._points is not None and len(self._points) > 0

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        tone = self._tone
        if tone == "accent":
            line = token_color("spectrum_curve")
            fill = QColor(token_color("spectrum_curve").red(),
                          token_color("spectrum_curve").green(),
                          token_color("spectrum_curve").blue(), 42)
        elif tone in ("ok", "warn", "bad", "info", "neutral"):
            from .score_bar import tone_color
            line = tone_color(tone)
            fill = QColor(line.red(), line.green(), line.blue(), 42)
        else:
            line = token_color("spectrum_curve")
            fill = QColor(line.red(), line.green(), line.blue(), 42)
        paint_sparkline(painter, self.rect().adjusted(1, 2, -1, -2),
                        self._points, line, fill)