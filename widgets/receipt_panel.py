#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整理记录只读面板（v3.0.0 批 10，v3.0-1 自 ReceiptCenterDialog 抽离）

纯视图：只负责展示与收集用户选择，不读库、不执行撤销/导出：
- 主表：按批次倒序展示回执（时间/批次号/类型/摘要/成功/跳过或失败/可撤销/状态）；
  支持类型、时间范围（近 7 天/30 天/全部）、仅看可撤销筛选；
- 明细表：展示选中批次的文件条目与决定条目；仅可撤销条目可勾选，
  不勾选任何条目时「撤销所选…」语义 = 整批撤销；
- 信号：
  undo_requested(int batch_id, list[(source, entry_id)])（空列表=整批）
  export_requested(int batch_id, str path)
  refresh_requested()
"""

from datetime import datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                             QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                             QPushButton, QSplitter, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS

BATCH_COLUMNS = ("时间", "批次号", "类型", "摘要", "成功",
                 "跳过或失败", "可撤销", "状态")
DETAIL_COLUMNS = ("勾选", "序号", "动作", "对象", "结果",
                  "原因或跳过说明", "是否已撤销")


def _parse_started(text: str):
    text = str(text or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


class ReceiptPanel(QWidget):
    undo_requested = pyqtSignal(int, list)
    export_requested = pyqtSignal(int, str)
    refresh_requested = pyqtSignal()
    close_requested = pyqtSignal()

    def __init__(self, library_name: str = "", root_path: str = "",
                 parent=None, with_close: bool = False):
        super().__init__(parent)
        self.setProperty("class", "CardPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._library_name = str(library_name or "")
        self._root_path = str(root_path or "")
        self._batches: list = []
        self._by_id: dict = {}
        self._current_batch = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        self.lbl_header = QLabel(self)
        self.lbl_header.setProperty("class", "PanelSummary")
        self.lbl_header.setWordWrap(True)
        self.lbl_header.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl_header)
        self._update_header()

        # ---- 筛选条 ----
        filters = QHBoxLayout()
        filters.addWidget(QLabel("类型:", self))
        self.combo_kind = QComboBox(self)
        self.combo_kind.addItem("全部类型", "")
        filters.addWidget(self.combo_kind)
        filters.addSpacing(SPACE_SM)
        filters.addWidget(QLabel("时间:", self))
        self.combo_time = QComboBox(self)
        self.combo_time.addItem("全部", "all")
        self.combo_time.addItem("近 7 天", 7)
        self.combo_time.addItem("近 30 天", 30)
        filters.addWidget(self.combo_time)
        filters.addSpacing(SPACE_SM)
        self.chk_undoable = QCheckBox("仅看可撤销", self)
        filters.addWidget(self.chk_undoable)
        filters.addStretch(1)
        lay.addLayout(filters)

        # ---- 主表（批次）+ 明细表 ----
        self.splitter = QSplitter(Qt.Orientation.Vertical, self)
        self.batch_table = QTableWidget(0, len(BATCH_COLUMNS), self)
        self.batch_table.setHorizontalHeaderLabels(BATCH_COLUMNS)
        self.batch_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.batch_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.batch_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.batch_table.verticalHeader().setVisible(False)
        self.batch_table.setAlternatingRowColors(True)
        hdr = self.batch_table.horizontalHeader()
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 4, 5, 6, 7):
            hdr.setSectionResizeMode(col,
                                     QHeaderView.ResizeMode.ResizeToContents)
        self.splitter.addWidget(self.batch_table)

        detail_box = QWidget(self)
        dlay = QVBoxLayout(detail_box)
        dlay.setContentsMargins(0, SPACE_XS, 0, 0)
        self.lbl_detail = QLabel("明细（勾选可撤销条目；不勾选=整批）",
                                 detail_box)
        self.lbl_detail.setProperty("class", "MutedNote")
        self.lbl_detail.setWordWrap(True)
        dlay.addWidget(self.lbl_detail)
        self.detail_table = QTableWidget(0, len(DETAIL_COLUMNS), detail_box)
        self.detail_table.setHorizontalHeaderLabels(DETAIL_COLUMNS)
        self.detail_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.detail_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.detail_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.detail_table.verticalHeader().setVisible(False)
        self.detail_table.setAlternatingRowColors(True)
        dhdr = self.detail_table.horizontalHeader()
        dhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 4, 5, 6):
            dhdr.setSectionResizeMode(col,
                                      QHeaderView.ResizeMode.ResizeToContents)
        dlay.addWidget(self.detail_table, 1)
        self.splitter.addWidget(detail_box)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        lay.addWidget(self.splitter, 1)

        # ---- 底部按钮 ----
        bar = QHBoxLayout()
        self.btn_undo = QPushButton("撤销所选…", self)
        self.btn_undo.setToolTip(
            "撤销选中条目；未勾选任何明细条目时撤销整批（会先预览确认）")
        self.btn_export = QPushButton("导出回执…", self)
        self.btn_export.setToolTip("导出当前批次的回执（.md / .csv / .html）")
        self.btn_refresh = QPushButton("刷新", self)
        for b in (self.btn_undo, self.btn_export, self.btn_refresh):
            b.setProperty("class", "toolbar")
        bar.addWidget(self.btn_undo)
        bar.addWidget(self.btn_export)
        bar.addStretch(1)
        bar.addWidget(self.btn_refresh)
        self.btn_close = None
        if with_close:
            self.btn_close = QPushButton("关闭", self)
            self.btn_close.setProperty("class", "toolbar")
            self.btn_close.clicked.connect(self.close_requested.emit)
            bar.addWidget(self.btn_close)
        lay.addLayout(bar)

        self.combo_kind.currentIndexChanged.connect(
            self._on_filters_changed)
        self.combo_time.currentIndexChanged.connect(
            self._on_filters_changed)
        self.chk_undoable.toggled.connect(self._on_filters_changed)
        self.batch_table.itemSelectionChanged.connect(
            self._on_main_selection_changed)
        self.btn_undo.clicked.connect(self._on_undo)
        self.btn_export.clicked.connect(self._on_export)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        self._update_buttons()

    # ---------------- 外部方法 ----------------
    def _update_header(self) -> None:
        name = self._library_name or "未选择曲库"
        root = self._root_path or "—"
        self.lbl_header.setText(f"当前曲库：{name}　根路径：{root}")
        self.lbl_header.setToolTip(self._root_path)

    def set_context(self, library_name: str = "", root_path: str = "") -> None:
        """更新面板顶部的当前曲库名称与根路径（供工作台切库刷新）"""
        self._library_name = str(library_name or "")
        self._root_path = str(root_path or "")
        self._update_header()

    def current_batch(self):
        return self._current_batch

    def current_batch_id(self):
        return (int(self._current_batch.batch_id)
                if self._current_batch is not None else None)

    def checked_entry_ids(self) -> list:
        """明细表里已勾选的可撤销条目 [(source, entry_id), ...]。"""
        out = []
        for row in range(self.detail_table.rowCount()):
            item = self.detail_table.item(row, 0)
            if item is None:
                continue
            if item.checkState() != Qt.CheckState.Checked:
                continue
            token = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(token, (tuple, list)) and len(token) == 2:
                out.append((str(token[0]), int(token[1])))
        return out

    def set_batches(self, batches: list) -> None:
        self._batches = list(batches or [])
        self._by_id = {int(b.batch_id): b for b in self._batches}
        self._rebuild_kind_combo()
        self._rebuild_main_table()

    def set_detail(self, batch) -> None:
        self._current_batch = batch
        self.detail_table.setUpdatesEnabled(False)
        try:
            entries = list(getattr(batch, "entries", []) or []) \
                if batch is not None else []
            self.detail_table.setRowCount(len(entries))
            for i, e in enumerate(entries):
                checkable = bool(getattr(e, "ok", False)
                                 and getattr(e, "reversible", False)
                                 and not getattr(e, "undone", False))
                c0 = QTableWidgetItem("")
                if checkable:
                    c0.setFlags(Qt.ItemFlag.ItemIsEnabled
                                | Qt.ItemFlag.ItemIsUserCheckable)
                    c0.setCheckState(Qt.CheckState.Unchecked)
                    c0.setData(Qt.ItemDataRole.UserRole,
                               (str(e.source), int(e.entry_id)))
                    c0.setToolTip("勾选后只撤销该条目")
                else:
                    c0.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    if getattr(e, "undone", False):
                        c0.setToolTip("该条目已撤销")
                    elif not getattr(e, "ok", False):
                        c0.setToolTip("原条目失败，不可撤销")
                    else:
                        c0.setToolTip("该条目不可自动撤销")
                self.detail_table.setItem(i, 0, c0)
                cells = (
                    str(getattr(e, "entry_id", "")),
                    str(getattr(e, "label", "") or getattr(e, "action", "")),
                    str(getattr(e, "target", "")),
                    "成功" if getattr(e, "ok", False) else "失败",
                    str(getattr(e, "reason", "") or ""),
                    "已撤销" if getattr(e, "undone", False) else "",
                )
                for j, text in enumerate(cells, start=1):
                    it = QTableWidgetItem(text)
                    it.setToolTip(text)
                    self.detail_table.setItem(i, j, it)
        finally:
            self.detail_table.setUpdatesEnabled(True)
        self._update_buttons()

    # ---------------- 内部刷新 ----------------
    def _rebuild_kind_combo(self) -> None:
        prev = self.combo_kind.currentData() or ""
        kinds = []
        for b in self._batches:
            kind = str(getattr(b, "kind", "") or "")
            if kind and kind not in kinds:
                kinds.append(kind)
        self.combo_kind.blockSignals(True)
        try:
            self.combo_kind.clear()
            self.combo_kind.addItem("全部类型", "")
            for kind in kinds:
                sample = next(b for b in self._batches
                              if getattr(b, "kind", "") == kind)
                label = getattr(sample, "kind_label", kind) or kind
                self.combo_kind.addItem(str(label), kind)
            idx = self.combo_kind.findData(prev)
            self.combo_kind.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.combo_kind.blockSignals(False)

    def _filtered_batches(self) -> list:
        kind = self.combo_kind.currentData() or ""
        days = self.combo_time.currentData()
        undoable_only = self.chk_undoable.isChecked()
        cutoff = None
        if isinstance(days, int) and days > 0:
            cutoff = datetime.now() - timedelta(days=days)
        out = []
        for b in self._batches:
            if kind and str(getattr(b, "kind", "") or "") != kind:
                continue
            if cutoff is not None:
                dt = _parse_started(getattr(b, "started", ""))
                if dt is not None and dt < cutoff:
                    continue
            if undoable_only and int(getattr(b, "undoable_count", 0)) <= 0:
                continue
            out.append(b)
        return out

    @staticmethod
    def _status_text(b) -> str:
        if not str(getattr(b, "finished", "") or "").strip():
            return "未收尾"
        if (int(getattr(b, "undoable_count", 0)) <= 0
                and int(getattr(b, "undone_count", 0)) > 0):
            return "已撤销"
        return "已收尾"

    def _rebuild_main_table(self) -> None:
        prev_id = self.current_batch_id()
        rows = self._filtered_batches()
        self.batch_table.setUpdatesEnabled(False)
        self.batch_table.blockSignals(True)
        try:
            self.batch_table.setRowCount(len(rows))
            for i, b in enumerate(rows):
                entries = list(getattr(b, "entries", []) or [])
                ok_cnt = sum(1 for e in entries
                             if getattr(e, "ok", False))
                fail_cnt = sum(1 for e in entries
                               if not getattr(e, "ok", False))
                cells = (
                    str(getattr(b, "started", "") or "—"),
                    str(getattr(b, "batch_id", "")),
                    str(getattr(b, "kind_label", "")
                        or getattr(b, "kind", "")),
                    str(getattr(b, "summary", "") or "—"),
                    str(ok_cnt),
                    str(fail_cnt),
                    str(int(getattr(b, "undoable_count", 0))),
                    self._status_text(b),
                )
                for c, text in enumerate(cells):
                    it = QTableWidgetItem(text)
                    it.setToolTip(text)
                    if c == 0:
                        it.setData(Qt.ItemDataRole.UserRole,
                                   int(b.batch_id))
                    self.batch_table.setItem(i, c, it)
            target_row = -1
            for i, b in enumerate(rows):
                if int(b.batch_id) == prev_id:
                    target_row = i
                    break
            if rows:
                row = target_row if target_row >= 0 else 0
                self.batch_table.setCurrentCell(row, 0)
                self.batch_table.selectRow(row)
        finally:
            self.batch_table.blockSignals(False)
            self.batch_table.setUpdatesEnabled(True)
        self._on_main_selection_changed()

    def _on_filters_changed(self, *_args) -> None:
        self._rebuild_main_table()

    def _on_main_selection_changed(self) -> None:
        row = self.batch_table.currentRow()
        if row < 0:
            self.set_detail(None)
            return
        item = self.batch_table.item(row, 0)
        bid = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        try:
            bid = int(bid)
        except (TypeError, ValueError):
            bid = None
        self.set_detail(self._by_id.get(bid))

    def _update_buttons(self) -> None:
        batch = self._current_batch
        has_batch = batch is not None
        can_undo = (has_batch
                    and int(getattr(batch, "undoable_count", 0)) > 0)
        self.btn_undo.setEnabled(bool(can_undo))
        self.btn_export.setEnabled(bool(has_batch))

    # ---------------- 按钮动作 ----------------
    def _on_undo(self) -> None:
        batch = self._current_batch
        if batch is None or int(getattr(batch, "undoable_count", 0)) <= 0:
            return
        self.undo_requested.emit(int(batch.batch_id),
                                 self.checked_entry_ids())

    def _on_export(self) -> None:
        batch = self._current_batch
        if batch is None:
            return
        bid = int(batch.batch_id)
        base = Path(self._root_path) if self._root_path else Path.home()
        default = str(base / f"SonicCheck回执_批次{bid}_"
                            f"{datetime.now():%Y%m%d_%H%M}.md")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出回执", default,
            "Markdown (*.md);;CSV (*.csv);;HTML (*.html)")
        if path:
            self.export_requested.emit(bid, str(path))