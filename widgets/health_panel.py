#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""曲库健康卡只读面板（v3.0.0 批 10，v3.0-1 自 CockpitDialog 抽离）

纯视图：展示多曲库健康卡摘要与表格；打开/移除/登记/刷新/查重等动作
只发信号，不直接访问文件系统、不写配置、不写状态库。

v3.1.1（BL-026）：可选的「便携模式」开关（`show_portable=True`）——驾驶舱
在 v3.1.0 P2d 隐藏后，单壳里没有可见入口；工作台健康卡承接该入口。开关
只发 `portable_toggled(bool)`，启用/关闭仍由控制器调
`MainWindow.apply_portable_mode`；`set_portable_state` 同步状态时屏蔽信号，
避免回环。`show_portable=False`（默认）时不创建控件，驾驶舱兼容入口不变。
"""

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QHeaderView, QLabel,
                             QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS

HEALTH_HEADERS = ["名称", "路径", "状态", "曲目", "假无损", "待处理", "上次校验"]


class HealthPanel(QWidget):
    """曲库健康卡：健康表 / 摘要 / 下钻动作（纯视图）"""

    open_requested = pyqtSignal(str)       # 打开所选曲库
    remove_requested = pyqtSignal(str)     # 移除所选登记
    refresh_requested = pyqtSignal()       # 刷新健康卡
    register_requested = pyqtSignal()      # 登记当前曲库
    cross_dup_requested = pyqtSignal()     # 跨库查重入口
    open_pending_requested = pyqtSignal(str)   # 曲库根
    portable_toggled = pyqtSignal(bool)    # 便携模式开关（仅 show_portable）

    def __init__(self, parent=None, show_portable: bool = False):
        super().__init__(parent)
        self.setProperty("class", "CardPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.chk_portable = None
        self.lbl_portable = None
        self._build_ui(show_portable=bool(show_portable))

    # ---------------- UI ----------------
    def _build_ui(self, show_portable: bool = False) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        self.summary_label = QLabel("曲库健康卡", self)
        self.summary_label.setProperty("class", "PanelSummary")
        self.summary_label.setWordWrap(True)
        lay.addWidget(self.summary_label)

        self.table = QTableWidget(0, len(HEALTH_HEADERS), self)
        self.table.setHorizontalHeaderLabels(HEALTH_HEADERS)
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (0, 2, 3, 4, 5, 6):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.installEventFilter(self)
        lay.addWidget(self.table, 1)

        self.btn_open = QPushButton("打开所选", self)
        self.btn_open.setToolTip("切换主窗口到所选曲库文件夹")
        self.btn_open_pending = QPushButton("打开待处理队列", self)
        self.btn_open_pending.setToolTip(
            "切到所选曲库并打开待处理队列（不重新扫描）")
        self.btn_register = QPushButton("登记当前曲库", self)
        self.btn_register.setToolTip("把主窗口当前文件夹登记进多盘注册表")
        self.btn_remove = QPushButton("移除所选", self)
        self.btn_remove.setToolTip("仅移除登记，不删除音频或状态库文件")
        self.btn_refresh = QPushButton("刷新", self)
        self.btn_cross_dup = QPushButton("跨库查重…", self)
        self.btn_cross_dup.setToolTip(
            "跨库查重：只读扫描在线曲库状态库缓存，按 hash / 内容签名 / 声纹 / "
            "弱同名分层展示跨库重复候选；\n高置信候选可按所属曲库逐一确认"
            "移入该库隔离区（不删除、可撤销），不跨库移动")
        combos = [self.btn_open, self.btn_open_pending, self.btn_register,
                  self.btn_remove, self.btn_refresh, self.btn_cross_dup]
        for b in combos:
            b.setProperty("class", "toolbar")
        row1 = QHBoxLayout()
        row1.setSpacing(SPACE_XS)
        for b in (self.btn_open, self.btn_open_pending, self.btn_cross_dup):
            row1.addWidget(b)
        row1.addStretch(1)
        lay.addLayout(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(SPACE_XS)
        for b in (self.btn_register, self.btn_remove, self.btn_refresh):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)

        if show_portable:
            # v3.1.1 BL-026：便携模式开关（作用对象 = 主窗口当前曲库）
            self.chk_portable = QCheckBox("便携模式（配置随当前曲库走）", self)
            self.chk_portable.setToolTip(
                "开启后把设置 / AI 配置 / 多曲库注册表 / 凭据保险箱放到当前曲库的 "
                ".soniccheck/config/，本机只留指针；U 盘拔出自动退回本机配置\n"
                "需先在主窗口选择曲库文件夹；关闭只删本机指针，U 盘里的配置保留")
            row3 = QHBoxLayout()
            row3.setSpacing(SPACE_XS)
            row3.addWidget(self.chk_portable)
            row3.addStretch(1)
            lay.addLayout(row3)
            self.lbl_portable = QLabel("未开启：配置在本机", self)
            self.lbl_portable.setObjectName("PortableStatus")
            self.lbl_portable.setWordWrap(True)
            lay.addWidget(self.lbl_portable)
            self.chk_portable.toggled.connect(self.portable_toggled.emit)

        self.btn_open.clicked.connect(self._emit_open)
        self.btn_open_pending.clicked.connect(
            lambda _checked=False: self._emit_open_pending())
        self.btn_remove.clicked.connect(self._emit_remove)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        self.btn_register.clicked.connect(self.register_requested.emit)
        self.btn_cross_dup.clicked.connect(self.cross_dup_requested.emit)
        self.table.cellDoubleClicked.connect(self._on_health_activated)

    def eventFilter(self, obj, event) -> bool:
        """健康表回车激活（v2.4-2）"""
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if obj is self.table:
                self._emit_open_pending(self.table.currentRow())
                return True
        return super().eventFilter(obj, event)

    # ---------------- 外部状态更新 ----------------
    @staticmethod
    def _is_countable(r: dict) -> bool:
        """健康卡是否可统计：在线 + 有库 + 读取成功（缺一即显示 —）"""
        return (r.get("status") == "在线" and bool(r.get("has_db"))
                and bool(r.get("ok")))

    def set_rows(self, rows) -> None:
        """填充健康卡表（rows 来自 core.cockpit.collect_cockpit）"""
        prev = self.selected_root()
        rows = list(rows or [])
        self.table.setRowCount(0)
        for r in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name = str(r.get("name") or "")
            if r.get("current") and "（当前）" not in name:
                name = f"{name}（当前）" if name else "当前曲库"
            if not r.get("registered", True) and "（未登记）" not in name:
                name = f"{name}（未登记）" if name else "未登记曲库"
            countable = self._is_countable(r)
            if countable:
                counts = [str(int(r.get(k) or 0))
                          for k in ("tracks", "fake", "pending")]
            else:
                counts = ["—", "—", "—"]
            vals = [
                name,
                str(r.get("root") or ""),
                str(r.get("status") or ""),
                *counts,
                str(r.get("last_checked") or "—"),
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole,
                                 str(r.get("root") or ""))
                if col == 2:
                    err = str(r.get("error") or "")
                    item.setToolTip(err or str(r.get("root") or ""))
                if col == 1:
                    item.setToolTip(str(r.get("root") or ""))
                self.table.setItem(row, col, item)
        online = sum(1 for r in rows if r.get("status") == "在线")
        countable_n = sum(1 for r in rows if self._is_countable(r))
        total_tracks = sum(int(r.get("tracks") or 0)
                           for r in rows if self._is_countable(r))
        self.summary_label.setText(
            f"曲库健康卡：共 {len(rows)} 个曲库（在线 {online} 个，"
            f"可统计 {countable_n} 个；曲目合计 {total_tracks} 首）")
        if prev:
            for i in range(self.table.rowCount()):
                it = self.table.item(i, 0)
                if it is not None and it.data(Qt.ItemDataRole.UserRole) == prev:
                    self.table.selectRow(i)
                    return
        if rows:
            self.table.selectRow(0)

    # ---------------- 便携模式开关（v3.1.1 BL-026） ----------------
    def set_portable_state(self, enabled: bool, bound_root: str = "") -> None:
        """同步便携开关与状态说明（屏蔽信号，避免回环）。

        `bound_root` 只用于展示，不做路径判断——是否允许切换由控制器决定。
        """
        if self.chk_portable is None:
            return
        root = str(bound_root or "")
        self.chk_portable.blockSignals(True)
        self.chk_portable.setChecked(bool(enabled))
        self.chk_portable.blockSignals(False)
        if enabled and root:
            self.lbl_portable.setText(f"已开启：配置随「{root}」走")
            self.chk_portable.setToolTip(
                f"便携模式已开启：{root} 的 .soniccheck/config/\n"
                "关闭只删本机指针，U 盘里的配置保留，可随时重开")
        elif enabled:
            self.lbl_portable.setText("已开启：配置随曲库走")
            self.chk_portable.setToolTip(
                "便携模式已开启；关闭只删本机指针，U 盘里的配置保留，可随时重开")
        else:
            self.lbl_portable.setText("未开启：配置在本机")
            self.chk_portable.setToolTip(
                "开启后把设置 / AI 配置 / 多曲库注册表 / 凭据保险箱放到当前曲库的 "
                ".soniccheck/config/，本机只留指针；U 盘拔出自动退回本机配置\n"
                "需先在主窗口选择曲库文件夹；关闭只删本机指针，U 盘里的配置保留")

    # ---------------- 查询接口 ----------------
    def selected_root(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        it = self.table.item(row, 0)
        if it is None:
            return ""
        return str(it.data(Qt.ItemDataRole.UserRole) or "")

    def selected_row(self) -> dict:
        """当前选中曲库的展示信息（便于测试与调试）"""
        row = self.table.currentRow()
        if row < 0:
            return {}
        status = (self.table.item(row, 2).text()
                  if self.table.item(row, 2) else "")
        tracks = (self.table.item(row, 3).text()
                  if self.table.item(row, 3) else "")
        if status != "在线":
            tracks = "—"
        return {
            "root": self.selected_root(),
            "status": status,
            "tracks": tracks,
        }

    def _root_of_row(self, row: int) -> str:
        if row < 0:
            return ""
        it = self.table.item(row, 0)
        if it is None:
            return ""
        return str(it.data(Qt.ItemDataRole.UserRole) or "")

    def _emit_open(self) -> None:
        root = self.selected_root()
        if root:
            self.open_requested.emit(root)

    def _emit_open_pending(self, row: int = -1) -> None:
        if row is None or row < 0:
            root = self.selected_root()
        else:
            root = self._root_of_row(row)
        if root:
            self.open_pending_requested.emit(root)

    def _on_health_activated(self, row: int, _col: int = 0) -> None:
        self._emit_open_pending(row)

    def _emit_remove(self) -> None:
        root = self.selected_root()
        if root:
            self.remove_requested.emit(root)