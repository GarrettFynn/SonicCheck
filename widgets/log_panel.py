#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可折叠日志面板（P1）"""

import html
from datetime import datetime

from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QTextEdit, QVBoxLayout, QWidget

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS
from widgets.theme.tokens import SEM_BAD


class LogPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, 0, SPACE_MD, SPACE_SM)
        lay.setSpacing(SPACE_XS)

        bar = QHBoxLayout()
        self.btn_toggle = QPushButton("▾ 日志", self)
        self.btn_toggle.setObjectName("LogToggle")
        self.btn_toggle.setFlat(True)
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setChecked(True)
        bar.addWidget(self.btn_toggle)
        bar.addStretch(1)
        self.btn_clear = QPushButton("清空", self)
        self.btn_clear.setObjectName("LogClear")
        self.btn_clear.setFlat(True)
        bar.addWidget(self.btn_clear)
        lay.addLayout(bar)

        self.view = QTextEdit(self)
        self.view.setObjectName("LogView")
        self.view.setReadOnly(True)
        self.view.setMaximumHeight(160)
        # M4：防超大曲库日志撑爆内存（maximumBlockCount 在 document 上）
        self.view.document().setMaximumBlockCount(5000)
        lay.addWidget(self.view)

        self.btn_toggle.toggled.connect(self._on_toggled)
        self.btn_clear.clicked.connect(self.view.clear)

    def _on_toggled(self, checked: bool) -> None:
        self.view.setVisible(checked)
        self.btn_toggle.setText("▾ 日志" if checked else "▸ 日志")

    def log(self, message: str) -> None:
        # QTextEdit.append 按 HTML 富文本解释内容，ffmpeg stderr 等来源
        # 里的 <...> 会被当标签吞掉，普通日志也必须转义（与 log_error 一致）
        self.view.append(f"[{datetime.now():%H:%M:%S}] {html.escape(message)}")

    def log_error(self, message: str) -> None:
        """标红日志（重命名失败、目标冲突等，③-3）"""
        self.view.append(
            f"[{datetime.now():%H:%M:%S}] "
            f'<span style="color:{SEM_BAD}">{html.escape(message)}</span>')
