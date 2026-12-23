#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描设置弹层（P2d，纯视图）。

字段与 SettingsDialog 的「扫描」分组保持一致（线程数 / 每首分析时长 /
安全模式），值仍由主窗口写回左栏兼容控件与既有 QSettings 键；同时提供
「格式解锁…」入口，复用既有 unlock_clicked 流程。不访问文件系统。
"""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                             QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                             QPushButton, QSpinBox, QVBoxLayout, QWidget)

from widgets.theme import SPACE_MD, SPACE_SM, icon


class ScanSettingsDialog(QDialog):
    """exec 接受后用 values() 取扫描参数（threads / seconds / safe）。"""

    unlock_requested = pyqtSignal()

    def __init__(self, values: dict, parent: QWidget = None):
        super().__init__(parent)
        self.setWindowTitle("扫描设置")
        self.setMinimumWidth(400)
        self.want_unlock = False
        v = values or {}

        lay = QVBoxLayout(self)
        lay.setSpacing(SPACE_MD)

        grp = QGroupBox("扫描参数", self)
        form = QFormLayout(grp)
        form.setSpacing(SPACE_SM)
        self.spin_threads = QSpinBox(self)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setToolTip("并行分析的线程数；过大可能拖满 CPU")
        self.spin_threads.setValue(int(v.get("threads", 8)))
        self.spin_seconds = QSpinBox(self)
        self.spin_seconds.setRange(5, 120)
        self.spin_seconds.setSuffix(" 秒")
        self.spin_seconds.setToolTip("每首歌从头分析的时长（越长越准越慢）")
        self.spin_seconds.setValue(int(v.get("seconds", 30)))
        form.addRow("线程数", self.spin_threads)
        form.addRow("每首分析时长", self.spin_seconds)
        self.chk_safe = QCheckBox(
            "默认开启安全模式（产出写入安全输出目录）", self)
        self.chk_safe.setChecked(bool(v.get("safe", False)))
        form.addRow("", self.chk_safe)
        hint = QLabel(
            "安全模式开启后：重命名/去重/歌单等所有产出复制到「安全输出」目录操作，"
            "原文件零改动；扫描本身始终只读。", grp)
        hint.setWordWrap(True)
        hint.setProperty("class", "FieldLabel")
        form.addRow("", hint)
        lay.addWidget(grp)

        bottom = QHBoxLayout()
        bottom.setSpacing(SPACE_SM)
        self.btn_unlock = QPushButton("格式解锁…", self)
        self.btn_unlock.setObjectName("UnlockButton")
        self.btn_unlock.setProperty("class", "ghost")
        self.btn_unlock.setIcon(icon("shield"))
        self.btn_unlock.setToolTip(
            "把网易云 .ncm、QQ音乐 .mflac/.mgg/.qmc 等加密音频"
            "解锁为 FLAC/WAV/MP3 等标准格式（源文件只读不动）")
        self.btn_unlock.clicked.connect(self._on_unlock_clicked)
        bottom.addWidget(self.btn_unlock)
        bottom.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        lay.addLayout(bottom)

    def _on_unlock_clicked(self) -> None:
        self.want_unlock = True
        self.unlock_requested.emit()
        self.accept()

    def values(self) -> dict:
        return {
            "threads": self.spin_threads.value(),
            "seconds": self.spin_seconds.value(),
            "safe": self.chk_safe.isChecked(),
        }