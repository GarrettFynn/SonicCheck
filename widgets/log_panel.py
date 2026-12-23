#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可折叠日志面板（P1）"""

import html
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QTextEdit,
                             QVBoxLayout, QWidget)

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS
from widgets.theme.tokens import SEM_BAD


class LogPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LogPanel")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, 0, SPACE_MD, SPACE_XS)
        lay.setSpacing(SPACE_XS)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(SPACE_SM)
        self.btn_toggle = QPushButton("▸ 日志", self)
        self.btn_toggle.setObjectName("LogToggle")
        self.btn_toggle.setFlat(True)
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setChecked(False)
        bar.addWidget(self.btn_toggle)
        self.lbl_last = QLabel("暂无日志", self)
        self.lbl_last.setProperty("class", "MutedNote")
        self.lbl_last.setMinimumWidth(0)
        bar.addWidget(self.lbl_last, 1)
        self.btn_clear = QPushButton("清空", self)
        self.btn_clear.setObjectName("LogClear")
        self.btn_clear.setFlat(True)
        bar.addWidget(self.btn_clear)
        lay.addLayout(bar)

        self.view = QTextEdit(self)
        self.view.setObjectName("LogView")
        self.view.setReadOnly(True)
        self.view.setMaximumHeight(150)
        # M4：防超大曲库日志撑爆内存（maximumBlockCount 在 document 上）
        self.view.document().setMaximumBlockCount(5000)
        lay.addWidget(self.view)

        self.btn_toggle.toggled.connect(self._on_toggled)
        self.btn_clear.clicked.connect(self._on_clear)
        self._on_toggled(False)

    def toggle(self) -> None:
        """展开 / 收起日志正文（命令面板与快捷键共用）。"""
        self.btn_toggle.toggle()

    def occupied_height(self) -> int:
        """当前占用高度（P3：Toast 底部避让折叠日志条）。"""
        return self.height()

    def _on_toggled(self, checked: bool) -> None:
        self.view.setVisible(checked)
        self.lbl_last.setVisible(not checked)
        self.btn_toggle.setText("▾ 日志" if checked else "▸ 日志")

    def _on_clear(self) -> None:
        self.view.clear()
        self.lbl_last.setText("暂无日志")
        self.lbl_last.setToolTip("")

    def _update_preview(self, message: str) -> None:
        one_line = " ".join(str(message).split())
        width = max(self.lbl_last.width(), 360)
        self.lbl_last.setText(self.lbl_last.fontMetrics().elidedText(
            one_line, Qt.TextElideMode.ElideRight, width))
        self.lbl_last.setToolTip(one_line)

    def log(self, message: str) -> None:
        # QTextEdit.append 按 HTML 富文本解释内容，ffmpeg stderr 等来源
        # 里的 <...> 会被当标签吞掉，普通日志也必须转义（与 log_error 一致）
        self.view.append(f"[{datetime.now():%H:%M:%S}] {html.escape(message)}")
        self._update_preview(message)

    def log_error(self, message: str) -> None:
        """标红日志（重命名失败、目标冲突等，③-3）"""
        self.view.append(
            f"[{datetime.now():%H:%M:%S}] "
            f'<span style="color:{SEM_BAD}">{html.escape(message)}</span>')
        self._update_preview(message)
