#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""左侧面板：来源（选择/拖拽文件夹）、控制（线程数/分析时长）、开始/停止"""

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel,
                             QMenu, QPushButton, QSpinBox, QToolButton,
                             QVBoxLayout, QWidget)

from widgets.theme import SPACE_LG, SPACE_SM, SPACE_XS, icon

PANEL_WIDTH = 220
DEFAULT_THREADS = 8   # ⑦-5：默认保守 8，上限 16
MAX_THREADS = 16
DEFAULT_SECONDS = 30  # ⑦-3：与现有脚本一致，从头取 30 秒
MIN_SECONDS, MAX_SECONDS = 5, 120


class DropArea(QLabel):
    """拖拽区：只接受文件夹，拒绝文件与其他对象"""

    folder_dropped = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__("拖拽文件夹到此处", parent)
        self.setObjectName("DropArea")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(72)
        self.setWordWrap(True)
        self.setAcceptDrops(True)

    @staticmethod
    def _dir_from(mime) -> str:
        for url in mime.urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if Path(path).is_dir():
                    return path
        return ""

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and self._dir_from(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        folder = self._dir_from(event.mimeData())
        if folder:
            self.folder_dropped.emit(folder)
            event.acceptProposedAction()


class LeftPanel(QFrame):
    select_clicked = pyqtSignal()
    start_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    folder_dropped = pyqtSignal(str)
    guide_clicked = pyqtSignal()      # 使用指南
    unlock_clicked = pyqtSignal()     # 格式解锁（ncm/qmc → flac/wav）

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LeftPanel")
        self.setFixedWidth(PANEL_WIDTH)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_LG, SPACE_LG, SPACE_LG, SPACE_LG)
        lay.setSpacing(SPACE_SM)

        lay.addWidget(self._section("来源"))
        self.btn_select = QPushButton("选择文件夹", self)
        self.btn_select.setIcon(icon("folder"))
        self.drop_area = DropArea(self)
        self.folder_label = QLabel("未选择", self)
        self.folder_label.setObjectName("FolderLabel")
        # V13-4：最近文件夹下拉（最多 5 个，去重，最新在前）
        self.btn_recent = QToolButton(self)
        self.btn_recent.setText("最近 ▾")
        self.btn_recent.setPopupMode(QToolButton.ToolButtonPopupMode
                                     .InstantPopup)
        self.btn_recent.setToolTip("最近使用过的文件夹")
        self.btn_recent.setEnabled(False)
        row_src = QHBoxLayout()
        row_src.addWidget(self.btn_select, 1)
        row_src.addWidget(self.btn_recent)
        lay.addLayout(row_src)
        lay.addWidget(self.drop_area)
        lay.addWidget(self.folder_label)

        lay.addWidget(self._separator())
        lay.addWidget(self._section("控制"))
        self.spin_threads = QSpinBox(self)
        self.spin_threads.setRange(1, MAX_THREADS)
        self.spin_threads.setValue(DEFAULT_THREADS)
        self.spin_seconds = QSpinBox(self)
        self.spin_seconds.setRange(MIN_SECONDS, MAX_SECONDS)
        self.spin_seconds.setValue(DEFAULT_SECONDS)
        self.spin_seconds.setSuffix(" 秒")
        lay.addLayout(self._row("线程数", self.spin_threads))
        lay.addLayout(self._row("分析时长", self.spin_seconds))
        # V13-2：质量标记移入「设置」面板，左栏不再重复
        self.btn_unlock = QPushButton("格式解锁…", self)
        self.btn_unlock.setIcon(icon("shield"))
        self.btn_unlock.setToolTip(
            "把网易云 .ncm、QQ音乐 .mflac/.mgg/.qmc 等加密音频\n"
            "解锁为 FLAC/WAV/MP3 等标准格式（源文件只读不动）")
        lay.addWidget(self.btn_unlock)

        # 安全模式：所有产出只写安全输出目录，原文件零改动
        self.chk_safe = QCheckBox("安全模式", self)
        self.chk_safe.setToolTip(
            "开启后：扫描照旧只读原文件；重命名/去重/歌单等所有产出\n"
            "一律复制到「安全输出」目录操作，原文件零改动")
        self.safe_label = QLabel("", self)
        self.safe_label.setObjectName("FolderLabel")
        self.safe_label.setWordWrap(True)
        lay.addWidget(self.chk_safe)
        lay.addWidget(self.safe_label)

        self.btn_start = QPushButton("开始扫描", self)
        self.btn_start.setObjectName("StartButton")
        self.btn_start.setIcon(icon("play", "text_on_accent"))
        self.btn_stop = QPushButton("停止", self)
        self.btn_stop.setIcon(icon("stop"))
        self.btn_stop.setEnabled(False)  # 仅扫描中可用
        lay.addSpacing(SPACE_XS)
        lay.addWidget(self.btn_start)
        lay.addWidget(self.btn_stop)
        self.btn_guide = QPushButton("使用指南", self)
        self.btn_guide.setIcon(icon("note"))
        lay.addSpacing(SPACE_XS)
        lay.addWidget(self.btn_guide)
        lay.addStretch(1)

        self.btn_select.clicked.connect(self.select_clicked)
        self.btn_start.clicked.connect(self.start_clicked)
        self.btn_stop.clicked.connect(self.stop_clicked)
        self.btn_guide.clicked.connect(self.guide_clicked)
        self.btn_unlock.clicked.connect(self.unlock_clicked)
        self.drop_area.folder_dropped.connect(self.folder_dropped)

    @staticmethod
    def _section(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setProperty("class", "SectionTitle")
        return lab

    @staticmethod
    def _separator() -> QFrame:
        line = QFrame()
        line.setObjectName("Separator")
        line.setFrameShape(QFrame.Shape.HLine)
        return line

    @staticmethod
    def _row(label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addStretch(1)
        row.addWidget(widget)
        return row

    @property
    def thread_count(self) -> int:
        return self.spin_threads.value()

    @property
    def analyze_seconds(self) -> int:
        return self.spin_seconds.value()

    def set_folder_display(self, path: str) -> None:
        width = self.folder_label.width() or (PANEL_WIDTH - 40)
        fm = self.folder_label.fontMetrics()
        self.folder_label.setText(
            fm.elidedText(path, Qt.TextElideMode.ElideMiddle, width))
        self.folder_label.setToolTip(path)

    # ---------------- 最近文件夹（V13-4） ----------------
    def set_recent_folders(self, folders: list) -> None:
        """重建「最近 ▾」菜单；空列表时按钮禁用"""
        menu = QMenu(self.btn_recent)
        for f in folders:
            act = menu.addAction(f)
            act.setToolTip(f)
            act.triggered.connect(lambda _=False, path=f: self._pick_recent(path))
        self.btn_recent.setMenu(menu)
        self.btn_recent.setEnabled(bool(folders))

    def _pick_recent(self, path: str) -> None:
        self.folder_dropped.emit(path)   # 复用既有信号：主窗口按选择处理

    def set_scanning(self, scanning: bool) -> None:
        """扫描中锁定来源操作与参数控件（②补充交互 + M4 打磨）"""
        self.btn_select.setEnabled(not scanning)
        self.drop_area.setEnabled(not scanning)
        self.btn_recent.setEnabled(not scanning and self.btn_recent.menu()
                                   and not self.btn_recent.menu().isEmpty())
        self.spin_threads.setEnabled(not scanning)
        self.spin_seconds.setEnabled(not scanning)
        self.btn_start.setEnabled(not scanning)
        self.btn_stop.setEnabled(scanning)
