#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标签写回编辑 + 预览确认对话框（v2.2.0 A3）

两段式：TagWriteDialog（可编辑表格 + 从文件名补全）→
TagWritePreviewDialog（展示每项旧值→新值与跳过项）→ 确认后执行。
"""

import re
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                             QHBoxLayout, QHeaderView, QLabel, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from core.renamer import strip_quality_suffix
from core.tag_writer import (FIELD_LABELS, TAG_FIELDS, WRITABLE_EXTS,
                             TagEdit, read_tags)
from widgets.theme import SPACE_LG, SPACE_SM, color

COLOR_SKIP = color("text_muted")
COLOR_WARN = color("sem_warn")
COLOR_OK = color("sem_ok")

_LEADING_TRACK = re.compile(r'^\s*\d{1,3}(?:[\s._\-]+)(?=\S)')


def parse_filename_tags(stem: str) -> tuple:
    """从文件名主干猜 (title, artist)：支持 `歌手 - 歌名` / `歌名 - 歌手`
    形态的 ` - ` / ` – ` 分隔；单段视为歌名；剥掉质量后缀与前导音轨号。"""
    base = strip_quality_suffix(str(stem or '')).strip()
    base = _LEADING_TRACK.sub('', base).strip()
    if not base:
        return "", ""
    for sep in (' - ', ' – ', ' — ', '—'):
        if sep in base:
            left, right = base.split(sep, 1)
            left, right = left.strip(), right.strip()
            if left and right:
                return right, left
    return base, ""


class TagWriteDialog(QDialog):
    """可编辑标签表格：预填当前标签；确认后由调用方生成计划并预览"""

    def __init__(self, items: list, parent: QWidget = None):
        super().__init__(parent)
        self.setWindowTitle("写回标签")
        self.resize(1020, 540)
        self._items = list(items or [])
        self._cover_path = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)
        info = QLabel(
            "编辑要写回的标签字段（已预填当前值；留空=清空该字段）。"
            "仅 FLAC / MP3 / M4A / OGG / OPUS 可写，其余格式会在预览中跳过。"
            "写回前自动备份，可在「撤销上一批」恢复。", self)
        info.setWordWrap(True)
        lay.addWidget(info)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            ["文件名", "歌名", "歌手", "专辑", "音轨", "年份", "封面"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 7):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        lay.addWidget(self.table, 1)

        bar = QHBoxLayout()
        self.btn_fill = QPushButton("从文件名补全", self)
        self.btn_fill.setToolTip(
            "对空白的歌名/歌手，从文件名按「歌手 - 歌名」猜填（不覆盖已填内容）")
        self.btn_fill.clicked.connect(self.fill_from_filenames)
        self.btn_cover = QPushButton("统一设置封面…", self)
        self.btn_cover.clicked.connect(self.pick_cover)
        bar.addWidget(self.btn_fill)
        bar.addWidget(self.btn_cover)
        bar.addStretch(1)
        hint = QLabel("多选文件时可在表格中逐行修改", self)
        hint.setObjectName("MutedHint")
        bar.addWidget(hint)
        lay.addLayout(bar)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("下一步：预览")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self._load_rows()

    def _load_rows(self) -> None:
        for raw in self._items:
            fp, meta = self._item_meta(raw)
            if not fp:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            vals = {k: '' for k in TAG_FIELDS}
            for k in ('title', 'artist'):
                vals[k] = str(meta.get(k, '') or '').strip()
            try:
                tags = read_tags(fp)
                for k in TAG_FIELDS:
                    vals[k] = str(tags.get(k, '') or '').strip()
            except Exception:
                pass  # 不支持/损坏文件：预填 meta，预览时会被跳过
            ext = Path(fp).suffix.lower()
            writable = ext in WRITABLE_EXTS
            name_cell = QTableWidgetItem(Path(fp).name)
            name_cell.setFlags(name_cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            tip = fp if writable else f"{fp}\n该格式不支持写标签，将在预览中跳过"
            name_cell.setToolTip(tip)
            name_cell.setData(Qt.ItemDataRole.UserRole, bool(writable))
            if not writable:
                name_cell.setForeground(COLOR_SKIP)
            self.table.setItem(row, 0, name_cell)
            for col, key in enumerate(TAG_FIELDS, start=1):
                cell = QTableWidgetItem(vals.get(key, ''))
                cell.setToolTip(f"{FIELD_LABELS.get(key, key)}（留空=清空）")
                self.table.setItem(row, col, cell)
            cover_cell = QTableWidgetItem("")
            cover_cell.setFlags(
                cover_cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 6, cover_cell)

    @staticmethod
    def _item_meta(raw) -> tuple:
        if isinstance(raw, dict):
            fp = str(raw.get('filepath') or raw.get('path') or '')
            meta = raw.get('meta') if isinstance(raw.get('meta'), dict) else raw
            return fp, meta
        fp = str(getattr(raw, 'filepath', '') or '')
        detail = getattr(raw, 'detail', None)
        meta = detail.get('meta', {}) if isinstance(detail, dict) else {}
        return fp, meta if isinstance(meta, dict) else {}

    def fill_from_filenames(self) -> int:
        """对空白歌名/歌手用文件名猜填；返回填充单元格数"""
        filled = 0
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 0)
            if name_item is None:
                continue
            if not name_item.data(Qt.ItemDataRole.UserRole):
                continue  # 不支持写标签的格式不补全
            title, artist = parse_filename_tags(Path(name_item.text()).stem)
            for col, guess in ((1, title), (2, artist)):
                cell = self.table.item(row, col)
                if cell is not None and not cell.text().strip() and guess:
                    cell.setText(guess)
                    filled += 1
        return filled

    def pick_cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择封面图片", "", "图片 (*.jpg *.jpeg *.png)")
        if not path:
            return
        self._cover_path = path
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 6)
            if cell is not None:
                cell.setText(Path(path).name)
                cell.setToolTip(path)

    def edits(self) -> list:
        out = []
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 0)
            if name_item is None:
                continue
            fp = name_item.toolTip().split('\n', 1)[0]
            if not fp:
                continue
            fields = {}
            for col, key in enumerate(TAG_FIELDS, start=1):
                cell = self.table.item(row, col)
                fields[key] = cell.text().strip() if cell is not None else ""
            out.append(TagEdit(filepath=fp, cover=self._cover_path, **fields))
        return out


class TagWritePreviewDialog(QDialog):
    """写回标签预览：逐项展示变更字段与跳过项，确认后才执行"""

    def __init__(self, plan: list, skipped: list, parent: QWidget = None):
        super().__init__(parent)
        self.setWindowTitle("写回标签预览")
        self.resize(860, 500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)

        summary = QLabel(
            f"待写回 {len(plan)} 个文件；跳过 {len(skipped)} 项", self)
        summary.setObjectName("TagWriteSummary")
        lay.addWidget(summary)

        self.table = QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels(["文件", "变更内容", "状态"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)

        for op in plan:
            parts = []
            for key in op.changed:
                if key == 'cover':
                    parts.append(f"封面 → {Path(op.cover_path).name}")
                else:
                    old = op.old.get(key, '') or '(空)'
                    new = op.new.get(key, '') or '(空)'
                    parts.append(f"{FIELD_LABELS.get(key, key)}: {old} → {new}")
            self._add_row(Path(op.filepath).name, "\n".join(parts),
                          "待写回", COLOR_OK, op.filepath)
        for sk in skipped:
            self._add_row(Path(sk.path).name if sk.path else "(条目)",
                          sk.why, "跳过", COLOR_SKIP, sk.path)

        warn = QLabel(
            "⚠ 确认后将修改原文件标签字节（不重编码音频）；写前自动备份，"
            "失败项原文件保持不变", self)
        warn.setWordWrap(True)
        warn.setObjectName("WarnLabel")
        lay.addWidget(warn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            f"确认写回（{len(plan)} 个）")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _add_row(self, name: str, detail: str, status: str,
                 color: QColor, tooltip: str = "") -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, text in ((0, name), (1, detail), (2, status)):
            cell = QTableWidgetItem(text)
            cell.setToolTip(tooltip)
            if col == 2:
                cell.setForeground(color)
            self.table.setItem(row, col, cell)


__all__ = ["parse_filename_tags", "TagWriteDialog",
           "TagWritePreviewDialog"]