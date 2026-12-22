#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回执中心对话框（v2.6.0 批 9；v3.0-1 改为只读面板薄包装）

只负责展示与收集用户选择，不读库、不执行撤销/导出。
v3.0.1 起界面主体抽离为 ReceiptPanel，本对话框保留为兼容入口
（属性、方法与信号保持兼容）。
"""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QDialog, QVBoxLayout

from widgets.receipt_panel import (BATCH_COLUMNS, DETAIL_COLUMNS,
                                   ReceiptPanel, _parse_started)
from widgets.theme import SPACE_MD


class ReceiptCenterDialog(QDialog):
    undo_requested = pyqtSignal(int, list)
    export_requested = pyqtSignal(int, str)
    refresh_requested = pyqtSignal()

    def __init__(self, library_name: str = "", root_path: str = "",
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("整理记录（回执中心）")
        self.resize(1100, 680)
        self.setModal(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(0)
        self.panel = ReceiptPanel(library_name, root_path, self,
                                  with_close=True)
        lay.addWidget(self.panel)

        # 兼容旧属性：直接指向面板内同一控件（不复制状态）
        for attr in ("lbl_header", "combo_kind", "combo_time", "chk_undoable",
                     "splitter", "batch_table", "detail_table", "btn_undo",
                     "btn_export", "btn_refresh", "btn_close"):
            setattr(self, attr, getattr(self.panel, attr))

        self.panel.undo_requested.connect(self.undo_requested.emit)
        self.panel.export_requested.connect(self.export_requested.emit)
        self.panel.refresh_requested.connect(self.refresh_requested.emit)
        self.panel.close_requested.connect(self.reject)

    def __getattr__(self, name):
        # 兼容旧测试/调用读取内部状态（如 _batches/_current_batch）
        panel = self.__dict__.get("panel")
        if panel is not None and hasattr(panel, name):
            return getattr(panel, name)
        raise AttributeError(name)

    # ---------------- 外部方法（兼容转发） ----------------
    def current_batch(self):
        return self.panel.current_batch()

    def current_batch_id(self):
        return self.panel.current_batch_id()

    def checked_entry_ids(self) -> list:
        return self.panel.checked_entry_ids()

    def set_batches(self, batches: list) -> None:
        self.panel.set_batches(batches)

    def set_detail(self, batch) -> None:
        self.panel.set_detail(batch)

    def set_context(self, library_name: str = "", root_path: str = "") -> None:
        self.panel.set_context(library_name, root_path)