#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""快捷键帮助页（P3）：从 ActionRegistry 单一来源列出快捷键。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox,
                             QHeaderView, QLabel, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from widgets.theme import SPACE_MD, SPACE_SM


def shortcut_rows(registry) -> list:
    """返回 (快捷键, 动作, 分组) 行，含结果表上下文键与 Esc。"""
    rows = []
    for action in registry.shortcut_actions():
        if action.shortcut:
            rows.append((action.shortcut, action.title, action.section))
    rows.extend([
        ("↑ / ↓", "结果表移动选中行（Inspector 同步）", "结果表"),
        ("J / K", "结果表下一首 / 上一首（仅结果表聚焦时）", "结果表"),
        ("Enter", "展开 / 聚焦 Inspector 详情（仅结果表聚焦时）", "结果表"),
        ("Esc", "关闭浮层 / 取消当前操作", "全局"),
    ])
    return rows


class ShortcutsDialog(QDialog):
    def __init__(self, registry, parent: QWidget = None):
        super().__init__(parent)
        self.setObjectName("ShortcutsDialog")
        self.setWindowTitle("快捷键帮助")
        self.setMinimumSize(560, 520)
        self.registry = registry

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)
        title = QLabel("快捷键与上下文操作", self)
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        hint = QLabel(
            "全局快捷键由动作注册表统一登记；J / K / Enter 仅在结果表获得焦点时生效，"
            "输入框内不会拦截按键。", self)
        hint.setProperty("class", "FieldLabel")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        rows = shortcut_rows(registry)
        self.table = QTableWidget(len(rows), 3, self)
        self.table.setObjectName("ShortcutsTable")
        self.table.setHorizontalHeaderLabels(["快捷键", "动作", "分组"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        for r, (key, title_text, section) in enumerate(rows):
            for c, text in enumerate((key, title_text, section)):
                item = QTableWidgetItem(text)
                if c == 0:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(r, c, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.resizeRowsToContents()
        lay.addWidget(self.table, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close, self)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.clicked.connect(lambda _b: self.accept())
        lay.addWidget(buttons)