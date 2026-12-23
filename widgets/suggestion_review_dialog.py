#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""建议复核对话框（v2.4.0，纯视图）

只展示 build_review_rows 产出的行，并通过信号把用户动作交给控制器：
- adopt_requested(dict) —— 采用所选
- ignore_requested(dict) —— 忽略所选
- undo_requested(str)   —— 撤销所选（group_key）

本模块不写库、不访问文件系统、不弹任何模态框；按钮禁用逻辑只依据行字段。
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout,
                             QHeaderView, QLabel, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout)

COLUMNS = ["组", "成员", "AI 建议保留", "置信度", "理由", "当前保留", "状态"]
IMPLICIT_STATUS = {
    "pending": "待决定",
    "adopted": "已采用",
    "ignored": "已忽略",
    "stale": "已失效（组已变化）",
    "conflict": "同名冲突，需手工处理",
    "legacy": "旧缓存（不可采用）",
}


class SuggestionReviewDialog(QDialog):
    adopt_requested = pyqtSignal(dict)
    ignore_requested = pyqtSignal(dict)
    undo_requested = pyqtSignal(str)

    def __init__(self, rows: list, parent=None,
                 focus_group_key: str = ""):
        super().__init__(parent)
        self.setWindowTitle("AI 重复组保留建议复核")
        self.setMinimumSize(980, 420)
        self._rows: list = []
        self.focus_selected = False
        lay = QVBoxLayout(self)
        self.lbl_hint = QLabel(
            "以下均为 AI 建议：采用只改保留项与待处理标记，"
            "不会移动、删除或改名任何文件。", self)
        lay.addWidget(self.lbl_hint)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        hdr = self.table.horizontalHeader()
        for col in (0, 1, 2, 3, 5, 6):
            hdr.setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table, 1)

        btns = QHBoxLayout()
        self.btn_adopt = QPushButton("采用所选", self)
        self.btn_adopt.setObjectName("btn_adopt")
        self.btn_ignore = QPushButton("忽略所选", self)
        self.btn_ignore.setObjectName("btn_ignore")
        self.btn_undo = QPushButton("撤销所选", self)
        self.btn_undo.setObjectName("btn_undo")
        self.btn_close = QPushButton("关闭", self)
        self.btn_close.setObjectName("btn_close")
        btns.addWidget(self.btn_adopt)
        btns.addWidget(self.btn_ignore)
        btns.addWidget(self.btn_undo)
        btns.addStretch(1)
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)

        self.btn_adopt.clicked.connect(self._emit_adopt)
        self.btn_ignore.clicked.connect(self._emit_ignore)
        self.btn_undo.clicked.connect(self._emit_undo)
        self.btn_close.clicked.connect(self.reject)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.set_rows(rows)
        if focus_group_key:
            self.focus_selected = self.select_group(focus_group_key)

    def select_group(self, group_key: str) -> bool:
        """按 group_key 预选行（Inspector 发起入口时用）；找不到返回 False。"""
        target = str(group_key or "")
        if not target:
            return False
        for i, r in enumerate(self._rows):
            if str(r.get("group_key") or "") == target:
                self.table.selectRow(i)
                item = self.table.item(i, 0)
                if item is not None:
                    self.table.scrollToItem(item)
                self._update_buttons()
                return True
        return False

    def set_rows(self, rows: list) -> None:
        """刷新表格（采用/忽略/撤销后不关闭对话框直接重绘）。"""
        self._rows = [dict(r) for r in (rows or []) if isinstance(r, dict)]
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(0)
        for r in self._rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            try:
                conf = float(r.get("confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                conf = 0.0
            status_text = str(
                r.get("status")
                or IMPLICIT_STATUS.get(str(r.get("status_key") or ""), ""))
            vals = [
                str(r.get("label") or ""),
                str(r.get("members_text") or ""),
                str(r.get("keep_display") or ""),
                f"{conf * 100:.0f}%",
                str(r.get("reason") or ""),
                str(r.get("current_keep") or "—"),
                status_text,
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(row, col, item)
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)
        self.table.blockSignals(False)
        self._update_buttons()

    def _selected_row(self):
        sel = self.table.selectionModel()
        if sel is None:
            return None
        rows = sel.selectedRows()
        if not rows:
            return None
        idx = rows[0].row()
        if 0 <= idx < len(self._rows):
            return self._rows[idx]
        return None

    def _update_buttons(self, *_args) -> None:
        row = self._selected_row()
        status_key = str((row or {}).get("status_key") or "")
        self.btn_adopt.setEnabled(
            bool(row) and bool(row.get("adoptable"))
            and status_key != "adopted")
        self.btn_ignore.setEnabled(
            bool(row) and status_key in ("pending", "adopted", "ignored"))
        self.btn_undo.setEnabled(bool(row) and bool(row.get("can_undo")))
        self.btn_close.setEnabled(True)

    def _emit_adopt(self) -> None:
        row = self._selected_row()
        if row is not None:
            self.adopt_requested.emit(dict(row))

    def _emit_ignore(self) -> None:
        row = self._selected_row()
        if row is not None:
            self.ignore_requested.emit(dict(row))

    def _emit_undo(self) -> None:
        row = self._selected_row()
        if row is not None and row.get("group_key"):
            self.undo_requested.emit(str(row["group_key"]))