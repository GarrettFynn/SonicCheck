#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""状态徽章：圆角药丸 + 语义 tone（ok / warn / bad / info / neutral / accent）。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QSizePolicy

BADGE_TONES = ("ok", "warn", "bad", "info", "neutral", "accent")


class Badge(QLabel):
    """轻量状态徽章；样式由 QSS 的 QLabel[badge="true"][tone=...] 提供。"""

    def __init__(self, text: str = "", tone: str = "neutral", parent=None):
        super().__init__(str(text), parent)
        self.setProperty("badge", "true")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum,
                           QSizePolicy.Policy.Fixed)
        self.set_tone(tone)

    @property
    def tone(self) -> str:
        return self._tone

    def set_tone(self, tone: str) -> None:
        self._tone = tone if tone in BADGE_TONES else "neutral"
        self.setProperty("tone", self._tone)
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.update()

    def set_text(self, text: str, tone: str | None = None) -> None:
        self.setText(str(text))
        if tone is not None:
            self.set_tone(tone)