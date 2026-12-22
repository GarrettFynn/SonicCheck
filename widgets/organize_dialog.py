#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目录归整预览确认对话框（v2.2.0 A3：预览 → 确认 → 执行）"""

from pathlib import Path

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QLabel,
                             QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from core.renamer import KIND_AUDIO, KIND_LRC
from widgets.theme import SPACE_LG, SPACE_SM, color

COLOR_OK = color("sem_ok")
COLOR_SKIP = color("text_muted")


class OrganizePreviewDialog(QDialog):
    """展示目录归整计划（含跳过项）；确认后才由调用方执行移动"""

    def __init__(self, plan: list, skipped: list, template: str,
                 root: str, parent: QWidget = None):
        super().__init__(parent)
        self.setWindowTitle("目录归整预览")
        self.resize(900, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)

        root_path = Path(root)
        audio_cnt = sum(1 for op in plan if op.kind == KIND_AUDIO)
        lrc_cnt = sum(1 for op in plan if op.kind == KIND_LRC)
        summary = QLabel(
            f"按模板 {template} 归整：待移动 {audio_cnt} 首音频"
            f"（含同步歌词 {lrc_cnt} 个）；跳过 {len(skipped)} 项", self)
        summary.setObjectName("OrganizeSummary")
        lay.addWidget(summary)

        self.table = QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels(["类型", "原位置（相对曲库）", "目标位置"])
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)

        for op in plan:
            old_p, new_p = Path(op.old_path), Path(op.new_path)
            try:
                old_show = str(old_p.relative_to(root_path))
            except ValueError:
                old_show = str(old_p)
            try:
                new_show = str(new_p.relative_to(root_path))
            except ValueError:
                new_show = str(new_p)
            self._add_row("音频" if op.kind == KIND_AUDIO else "歌词",
                          old_show, new_show, COLOR_OK,
                          f"{old_p}\n→ {new_p}")
        for sk in skipped:
            self._add_row("跳过", Path(sk.path).name if sk.path else "",
                          sk.why, COLOR_SKIP, sk.path)

        warn = QLabel(
            "⚠ 确认后将移动原文件到新目录（绝不覆盖已有文件；同名槽跳过）。"
            "变更记入历史，可在「撤销上一批」还原。", self)
        warn.setWordWrap(True)
        warn.setObjectName("WarnLabel")
        lay.addWidget(warn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            f"确认归整（{len(plan)} 项）")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _add_row(self, kind: str, old_name: str, new_name: str,
                 color: QColor, tooltip: str = "") -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, text in ((0, kind), (1, old_name), (2, new_name)):
            cell = QTableWidgetItem(text)
            cell.setToolTip(tooltip)
            if col != 1:
                cell.setForeground(color)
            self.table.setItem(row, col, cell)


__all__ = ["OrganizePreviewDialog"]