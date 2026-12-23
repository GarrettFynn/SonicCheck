#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P3 轻量动效：120–180ms 淡入，自动尊重系统「减少动态效果」。

离屏测试/截图默认关闭（确定性）；也可用环境变量
``SONICCHECK_REDUCE_MOTION=1`` 强制关闭、``=0`` 强制开启。
"""

import ctypes
import os
import sys

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
from PyQt6.QtWidgets import QApplication, QGraphicsOpacityEffect

from widgets.theme.tokens import MOTION_FAST, MOTION_NORMAL

MOTION_FAST_MS = int(MOTION_FAST.rstrip("ms") or 120)
MOTION_NORMAL_MS = int(MOTION_NORMAL.rstrip("ms") or 180)
_SPI_GETCLIENTAREAANIMATION = 0x1042
_TRUE = ("1", "true", "yes", "on")
_FALSE = ("0", "false", "no", "off")


def windows_animations_enabled() -> bool:
    """Windows「显示动画」/「减少动态效果」开关（SPI_GETCLIENTAREAANIMATION）。"""
    if sys.platform != "win32":
        return True
    try:
        animations = ctypes.c_int(0)
        ok = ctypes.windll.user32.SystemParametersInfoW(
            _SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(animations), 0)
        return bool(ok) and bool(animations.value)
    except Exception:
        return True


def animations_enabled() -> bool:
    """系统允许 + 当前环境未禁用动效时返回 True。"""
    override = os.environ.get("SONICCHECK_REDUCE_MOTION", "").strip().lower()
    if override in _TRUE:
        return False
    if override in _FALSE:
        return True
    app = QApplication.instance()
    if app is not None and app.platformName() == "offscreen":
        return False
    return windows_animations_enabled()


def _clear_effect(widget, effect) -> None:
    try:
        if widget is not None and widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)
    except RuntimeError:
        pass


def fade_in(widget, duration_ms: int | None = None):
    """对浮层/状态切换做一次淡入；禁用动效时立即显示并返回 None。"""
    if widget is None:
        return None
    duration = int(duration_ms or MOTION_NORMAL_MS)
    if not animations_enabled() or duration <= 0:
        widget.show()
        return None
    old = getattr(widget, "_motion_anim", None)
    if old is not None:
        try:
            old.stop()
        except RuntimeError:
            pass
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    widget.show()
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.finished.connect(lambda: _clear_effect(widget, effect))
    widget._motion_anim = anim
    widget._motion_effect = effect
    anim.start()
    return anim