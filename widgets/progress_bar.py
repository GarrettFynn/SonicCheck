#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进度区：细进度条 + 当前分析文件名 + 百分比（P2a 降噪版）"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QProgressBar, QVBoxLayout,
                             QWidget)

from widgets.theme import SPACE_SM, SPACE_XS


class ProgressWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ProgressWidget")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_XS)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACE_SM)
        self.current_label = QLabel("当前: —", self)
        self.current_label.setObjectName("CurrentFileLabel")
        row.addWidget(self.current_label, 1)
        self.percent_label = QLabel("待命", self)
        self.percent_label.setObjectName("ProgressPercent")
        row.addWidget(self.percent_label)
        lay.addLayout(row)

        self.bar = QProgressBar(self)
        self.bar.setObjectName("ProgressBar")
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setProperty("state", "idle")
        lay.addWidget(self.bar)

    def _set_bar_state(self, state: str) -> None:
        if self.bar.property("state") == state:
            return
        self.bar.setProperty("state", state)
        style = self.bar.style()
        if style is not None:
            style.unpolish(self.bar)
            style.polish(self.bar)
        self.bar.update()

    def set_progress(self, current: int, total: int) -> None:
        if total <= 0:
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.percent_label.setText("待命")
            self._set_bar_state("idle")
            return
        self.bar.setRange(0, total)
        self.bar.setValue(current)
        pct = max(0, min(100, int(round(current * 100.0 / total))))
        self.percent_label.setText(f"{pct}% ({current}/{total})")
        self._set_bar_state("done" if current >= total else "active")

    def set_stopped(self, analyzed: int, total: int) -> None:
        """扫描被用户停止后的诚实终态：显示已出结果数，不伪装 100%。"""
        if total <= 0:
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.percent_label.setText("已停止")
            self._set_bar_state("idle")
            return
        analyzed = max(0, min(int(analyzed), int(total)))
        self.bar.setRange(0, total)
        self.bar.setValue(analyzed)
        self.percent_label.setText(f"已停止 ({analyzed}/{total})")
        self._set_bar_state("idle")

    def set_current_file(self, name: str) -> None:
        fm = self.current_label.fontMetrics()
        text = fm.elidedText(f"当前: {name}", Qt.TextElideMode.ElideMiddle,
                             self.current_label.width() or 600)
        self.current_label.setText(text)
        self.current_label.setToolTip(name)

    def reset(self) -> None:
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.percent_label.setText("待命")
        self.current_label.setText("当前: —")
        self.current_label.setToolTip("")
        self._set_bar_state("idle")