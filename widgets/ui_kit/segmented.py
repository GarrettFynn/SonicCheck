#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分段控件：互斥按钮组，替代少量固定选项的下拉。"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QPushButton,
                             QSizePolicy)

from widgets.theme import SPACE_SM


class SegmentedControl(QFrame):
    currentChanged = pyqtSignal(int)

    def __init__(self, items=None, current: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.setProperty("class", "Segmented")
        self.setSizePolicy(QSizePolicy.Policy.Maximum,
                           QSizePolicy.Policy.Fixed)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(3, 3, 3, 3)
        self._lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: list[QPushButton] = []
        self._current = 0
        self._group.idClicked.connect(self._on_clicked)
        self.set_items(items or [], current)

    def set_items(self, items, current: int = 0) -> None:
        for btn in self._buttons:
            self._group.removeButton(btn)
            self._lay.removeWidget(btn)
            btn.deleteLater()
        self._buttons = []
        for idx, text in enumerate(items or []):
            btn = QPushButton(str(text), self)
            btn.setCheckable(True)
            btn.setProperty("segment", "true")
            btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._group.addButton(btn, idx)
            self._lay.addWidget(btn)
            self._buttons.append(btn)
        if self._buttons:
            idx = max(0, min(int(current), len(self._buttons) - 1))
            self._buttons[idx].setChecked(True)
            self._current = idx
        else:
            self._current = -1

    def _on_clicked(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._buttons):
            return
        changed = idx != self._current
        self._current = idx
        if changed:
            self.currentChanged.emit(idx)

    @property
    def buttons(self) -> list:
        return list(self._buttons)

    def currentIndex(self) -> int:
        return self._current

    def currentText(self) -> str:
        if 0 <= self._current < len(self._buttons):
            return self._buttons[self._current].text()
        return ""

    def setCurrentIndex(self, idx: int) -> None:
        if not (0 <= idx < len(self._buttons)):
            return
        changed = idx != self._current
        self._buttons[idx].setChecked(True)
        self._current = idx
        if changed:
            self.currentChanged.emit(idx)

    def setCurrentText(self, text: str) -> None:
        for idx, btn in enumerate(self._buttons):
            if btn.text() == str(text):
                self.setCurrentIndex(idx)
                return