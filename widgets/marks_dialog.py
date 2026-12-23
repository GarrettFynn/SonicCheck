#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""待处理队列对话框（批 1）：集中处置标记

标记 ≠ 删除：本对话框只产出「人工决定」，真正的文件移动由控制器
执行（移入 _待清除/ 隔离区，走 journal 可撤销）。

三种处置：
- 保留：确认这个文件要留（落库 keep，之后不再提示）
- 忽略：先放着（落库 ignored，之后不再提示）
- 移入隔离区：文件移进 _待清除/（可「还原清除」移回，或 journal 撤销）

表格用 QTableWidget 批量填充（标记量级远小于扫描结果；填充期间关
updatesEnabled，避免逐行重绘——P-012 的教训是"逐行插行"而非控件本身）。
"""

import os
from dataclasses import dataclass, field

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout,
                             QHeaderView, QLabel, QMessageBox, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout)

from widgets.theme import color as token_color

COLUMNS = ("严重度", "类型", "文件", "理由", "建议", "AI 建议")

_SEVERITY_COLOR = {
    "high": token_color("sem_bad"),
    "medium": token_color("sem_warn"),
    "low": token_color("text_muted"),
}

_VERDICT_TEXT = {"fake": "倾向假无损", "true": "倾向真无损",
                 "uncertain": "拿不准"}


def _ai_text(row: dict) -> str:
    """把缓存里的 AI 结论渲染成一行（批 2）。没有结论返回空串。"""
    note = row.get("ai_note")
    if not isinstance(note, dict) or not note:
        return ""
    label = _VERDICT_TEXT.get(str(note.get("verdict", "")), "未给出倾向")
    try:
        conf = float(note.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    reason = str(note.get("reason", "")).strip()
    text = f"{label}（{conf:.0%}）"
    return f"{text} {reason}" if reason else text


@dataclass
class MarksDecision:
    """对话框产出的人工决定（控制器据此落库与执行）"""
    keep: list = field(default_factory=list)        # 标记 id
    ignored: list = field(default_factory=list)     # 标记 id
    quarantine: list = field(default_factory=list)  # 绝对路径


class MarksDialog(QDialog):
    def __init__(self, rows: list, parent=None, focus_path: str = ""):
        super().__init__(parent)
        self.setWindowTitle("待处理队列")
        self.resize(1000, 560)
        self._rows = [dict(r) for r in rows]
        self._decision = MarksDecision()
        self.focus_selected = False

        lay = QVBoxLayout(self)
        high = sum(1 for r in self._rows if r.get("severity") == "high")
        self.lbl_summary = QLabel(
            f"待处理 {len(self._rows)} 条（高危 {high} 条）。"
            f"标记只是提示，文件只有经你确认才会被移入隔离区。", self)
        lay.addWidget(self.lbl_summary)

        self.table = QTableWidget(len(self._rows), len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self._fill()
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 3, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.table, 1)

        bar = QHBoxLayout()
        self.btn_keep = QPushButton("保留所选", self)
        self.btn_keep.setToolTip("确认保留这些文件，之后不再提示")
        self.btn_ignore = QPushButton("忽略所选", self)
        self.btn_ignore.setToolTip("先放着不管，之后不再提示")
        self.btn_quarantine = QPushButton("移入隔离区…", self)
        self.btn_quarantine.setToolTip(
            "把所选文件移入 _待清除/（不删除，可还原）")
        self.btn_all = QPushButton("全选", self)
        btn_close = QPushButton("关闭", self)
        bar.addWidget(self.btn_keep)
        bar.addWidget(self.btn_ignore)
        bar.addWidget(self.btn_quarantine)
        bar.addWidget(self.btn_all)
        bar.addStretch(1)
        bar.addWidget(btn_close)
        lay.addLayout(bar)

        self.btn_keep.clicked.connect(self._on_keep)
        self.btn_ignore.clicked.connect(self._on_ignore)
        self.btn_quarantine.clicked.connect(self._on_quarantine)
        self.btn_all.clicked.connect(self.table.selectAll)
        btn_close.clicked.connect(self.accept)
        for b in (self.btn_keep, self.btn_ignore, self.btn_quarantine):
            b.setEnabled(bool(self._rows))
        if focus_path:
            self.focus_selected = self.select_path(focus_path)

    def select_path(self, abs_path: str) -> bool:
        """按绝对路径预选行（Inspector 发起入口时用）；找不到返回 False。"""
        target = str(abs_path or "").strip()
        if not target:
            return False
        try:
            norm_target = os.path.normcase(os.path.normpath(target))
        except (OSError, ValueError):
            norm_target = target
        for i, r in enumerate(self._rows):
            rp = str(r.get("abs_path") or "").strip()
            if not rp:
                continue
            try:
                norm_rp = os.path.normcase(os.path.normpath(rp))
            except (OSError, ValueError):
                norm_rp = rp
            if norm_rp == norm_target:
                self.table.selectRow(i)
                item = self.table.item(i, 0)
                if item is not None:
                    self.table.scrollToItem(item)
                return True
        return False

    # ---------------- 填充 ----------------
    def _fill(self) -> None:
        self.table.setUpdatesEnabled(False)
        try:
            for i, r in enumerate(self._rows):
                cells = (r.get("severity_label", ""), r.get("kind_label", ""),
                         r.get("filename", ""), r.get("reason", ""),
                         r.get("suggestion", ""), _ai_text(r))
                for c, text in enumerate(cells):
                    item = QTableWidgetItem(str(text))
                    if c == 0:
                        item.setForeground(
                            _SEVERITY_COLOR.get(r.get("severity"), QColor()))
                    item.setToolTip(str(r.get("abs_path", "")) if c == 2
                                    else str(text))
                    self.table.setItem(i, c, item)
        finally:
            self.table.setUpdatesEnabled(True)

    # ---------------- 选中行 ----------------
    def _selected(self) -> list:
        idxs = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self._rows[i] for i in idxs if 0 <= i < len(self._rows)]

    def _drop_rows(self, rows: list) -> None:
        """已处置的行从表格移除（视觉反馈），避免重复处置"""
        ids = {id(r) for r in rows}
        self._rows = [r for r in self._rows if id(r) not in ids]
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(self._rows))
            self._fill()
        finally:
            self.table.setUpdatesEnabled(True)
        self.table.clearSelection()
        high = sum(1 for r in self._rows if r.get("severity") == "high")
        self.lbl_summary.setText(
            f"待处理 {len(self._rows)} 条（高危 {high} 条）。"
            f"标记只是提示，文件只有经你确认才会被移入隔离区。")
        for b in (self.btn_keep, self.btn_ignore, self.btn_quarantine):
            b.setEnabled(bool(self._rows))

    # ---------------- 处置 ----------------
    def _on_keep(self) -> None:
        rows = self._selected()
        if not rows:
            return
        self._decision.keep.extend(int(r["id"]) for r in rows)
        self._drop_rows(rows)

    def _on_ignore(self) -> None:
        rows = self._selected()
        if not rows:
            return
        self._decision.ignored.extend(int(r["id"]) for r in rows)
        self._drop_rows(rows)

    def _on_quarantine(self) -> None:
        rows = self._selected()
        if not rows:
            return
        paths = [r.get("abs_path", "") for r in rows if r.get("abs_path")]
        if not paths:
            return
        # 破坏性操作：预览 → 确认（AGENTS.md 宁漏勿错）
        box = QMessageBox(self)
        box.setWindowTitle("移入隔离区")
        box.setText(f"将把 {len(paths)} 个文件移入 _待清除/，继续？")
        box.setInformativeText(
            "文件不会被删除。确认无误后可手动删除该目录；\n"
            "误判可用「还原清除」移回，或用「撤销上一批」回滚本次操作。")
        btn_ok = box.addButton("移入隔离区",
                               QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not btn_ok:
            return
        self._decision.quarantine.extend(paths)
        self._drop_rows(rows)

    @property
    def decision(self) -> MarksDecision:
        return self._decision
