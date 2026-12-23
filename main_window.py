#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口：三栏布局（左栏 + 右侧主面板 + 底部日志）、整窗拖拽、状态记忆"""

import json
import sys
import threading
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QEvent, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QCloseEvent, QDragEnterEvent, QDropEvent, QIcon,
                         QKeySequence, QShortcut)
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog,
                             QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                             QLabel, QMainWindow, QMenu, QMessageBox,
                             QProgressDialog, QPushButton, QStackedWidget,
                             QToolButton, QVBoxLayout, QWidget)
from PyQt6.QtCore import QItemSelectionModel

from core.ai_config import (key_fingerprint, key_status,
                            load as load_ai)
from core.analyzer import AudioAnalyzer
from core.ai_providers import supports_vision as ai_supports_vision
from core.csv_exporter import default_csv_name, export_csv
from core.deduper import (CLEAR_DIR_NAME, build_clear_plan,
                          build_restore_plan, execute_move_plan,
                          find_duplicate_groups, prune_restore_map,
                          record_restore_map, load_restore_map)
from core.ffmpeg_locator import find_ffmpeg, find_ffprobe
from core.fingerprint import fingerprint_file
from core.html_report import export_html_report
from core.playlist import copy_matched
from core.quality_marks import POS_SUFFIX, set_config as set_mark_config
from core.renamer import (KIND_AUDIO, build_rename_plan, execute_copy_plan,
                          execute_plan)
from core.portable_vault import crypto_available
from core.scanner import find_audio_files
from core.tag_renamer import (FMT_ARTIST_TITLE, FMT_TITLE_ARTIST,
                              build_tag_rename_plan)
from core.user_paths import (base_config_dir, disable_portable,
                             enable_portable, portable_config_dir,
                             portable_root)
from models.result_item import (STATUS_ANALYZING, STATUS_DONE, ResultItem)
from app_controllers import FileOpsController, ScanController
from threads.scan_manager import ScanManager
from widgets.action_registry import ActionRegistry, ActionSpec
from widgets.command_palette import CommandPalette
from widgets.compare_dialog import MODE_COMPARE, MODE_DEDUPE, CompareDialog
from widgets.detail_dialog import DetailDialog
from widgets.guide_dialog import GuideDialog
from widgets.inspector_panel import InspectorPanel
from widgets.left_panel import LeftPanel
from widgets.log_panel import LogPanel
from widgets.nav_rail import NavRail
from widgets.playlist_dialog import PlaylistDialog
from widgets.progress_bar import ProgressWidget
from widgets.rename_dialog import RenameDialog
from widgets.result_model import RESULT_ITEM_ROLE
from widgets.result_style import verdict_for
from widgets.result_table import ResultTable
from widgets.scan_settings_dialog import ScanSettingsDialog
from widgets.settings_dialog import SettingsDialog
from widgets.shortcuts_dialog import ShortcutsDialog
from widgets.summary_bar import SummaryBar
from widgets.theme import SPACE_LG, SPACE_MD, SPACE_SM, icon
from widgets.ui_kit import Toast
from widgets.unlock_dialog import UnlockDialog

APP_NAME = "SonicCheck"
DISPLAY_NAME = "声鉴·曲库管家"
APP_VERSION = "3.1.0"
ORG_NAME = "SonicCheck"

DEFAULT_W, DEFAULT_H = 1200, 800
MIN_W, MIN_H = 900, 600
# P2b-2 单壳：工作台标签页顺序与左导航 key 一一对应
NAV_WORKBENCH_KEYS = ("overview", "search", "dupes", "receipts")


def resource_path(rel: str) -> str:
    """资源路径：兼容源码运行与 PyInstaller 打包（--add-data）两种环境"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return str(Path(base) / rel)
    return str(Path(__file__).resolve().parent / rel)


class MainWindow(QMainWindow):
    # V20-1.1（审查修复①）：更新检查结果由后台线程 emit 此信号回主线程
    # ——QTimer 不能在无事件循环的 Python 线程里用（原实现提示永不出现）
    update_hint_ready = pyqtSignal(str)
    # v3.0.0（批 10 v3.0-2）：切换曲库真正生效后通知（工作台监听刷新）
    folder_changed = pyqtSignal(str)

    @staticmethod
    def _initial_settings() -> QSettings:
        """启动时按便携模式选择 QSettings 位置（v2.3.0 C2）"""
        root = portable_root()
        if root:
            return QSettings(
                str(portable_config_dir(root) / "settings.ini"),
                QSettings.Format.IniFormat)
        return QSettings()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{DISPLAY_NAME} {APP_NAME} v{APP_VERSION}")
        self.resize(DEFAULT_W, DEFAULT_H)
        self.setMinimumSize(MIN_W, MIN_H)
        self.setAcceptDrops(True)  # P0：整窗接受文件夹拖拽

        self._settings = self._initial_settings()
        self._ready_for_toast = False
        self._current_folder = ""
        self._results = {}  # filepath -> ResultItem（M3 导出/重命名的数据源）
        self._last_scan_stopped = False  # 停止扫描后汇总卡不再写「已扫描完成」
        self._library = None  # 曲库状态库句柄（v2.1 批 0，按文件夹懒开）

        self._migrate_settings()  # V13-2：旧键一次性迁入 settings/
        self._load_marks_config()
        self._build_ui()
        self._connect_signals()
        # 引擎初始化必须先于状态恢复：_restore_state 恢复上次文件夹会走到
        # _refresh_restore_enabled → 读 _scan_manager，晚于此处初始化会
        # AttributeError（v1.1.0 起的存量启动崩溃，扫描后重启即触发）
        self._init_engine()
        self._setup_actions()
        self._restore_state()
        self.refresh_ai_menu_state()
        self.log_panel.log("程序启动，请选择或拖拽一个音乐文件夹")
        self._refresh_restore_enabled()
        self._update_safe_label()
        self._ready_for_toast = True
        # V20-4：启动 3 秒后后台检查新版本（可关，静默失败）
        self.update_hint_ready.connect(self._show_update_hint)
        if self._settings.value("settings/check_updates", True, type=bool):
            QTimer.singleShot(3000, self._check_updates_bg)
        # v2.4-1：便携换机 AI 凭据失效 → 非阻塞一次性提示（不弹窗）
        QTimer.singleShot(0, self._check_portable_ai_key)
        # v3.0-3：便携凭据保险箱已上锁 → 非阻塞提示 + 解锁按钮
        QTimer.singleShot(0, self._check_portable_vault_locked)
        # 首次启动自动打开使用指南（非模态，可边读边用）
        if not self._settings.value("guide_seen", False, type=bool):
            self._settings.setValue("guide_seen", True)
            self._first_guide = GuideDialog(self)
            self._first_guide.show()

    def _load_marks_config(self) -> None:
        """从 QSettings 恢复质量标记配置并注入 core 层"""
        from core.quality_marks import POS_SUFFIX
        set_mark_config(
            mark_true=self._settings.value("settings/marks/true", "_真无损"),
            mark_fake=self._settings.value("settings/marks/fake", "_假无损"),
            position=self._settings.value("settings/marks/position", POS_SUFFIX))

    def _init_engine(self) -> None:
        """M2：检查 ffmpeg/ffprobe 可用性并清理历史临时文件（⑦-7）"""
        ffmpeg, ffprobe = find_ffmpeg(), find_ffprobe()
        if not ffmpeg or not ffprobe:
            self.log_panel.log(
                "⚠ 未找到 ffmpeg/ffprobe：请确认 resources/ffmpeg/ 内置"
                "或系统 PATH 可用，否则扫描会全部失败")
        else:
            self.log_panel.log("分析引擎就绪（ffmpeg/ffprobe 已定位）")
        removed = AudioAnalyzer.sweep_temp_dir()
        if removed > 0:
            self.log_panel.log(f"已清理 {removed} 个历史临时文件")

        self._scan_manager = ScanManager(self)
        mgr = self._scan_manager
        # V20-2：业务控制器（窗口只留布局/状态/转发）
        self.scan = ScanController(self)
        self.ops = FileOpsController(self)
        mgr.file_started.connect(self.on_file_started)
        mgr.file_done.connect(self.on_file_done)
        mgr.progress.connect(self.on_progress)
        mgr.log.connect(self.log_panel.log)
        mgr.scan_finished.connect(self.on_scan_finished)

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())
        self.portable_key_bar = self._build_portable_key_bar()
        root.addWidget(self.portable_key_bar)
        self.vault_locked_bar = self._build_vault_locked_bar()
        root.addWidget(self.vault_locked_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        body_wrap = QWidget(self)
        body_wrap.setLayout(body)
        self.nav_rail = NavRail(body_wrap)
        body.addWidget(self.nav_rail)
        self.page_stack = QStackedWidget(body_wrap)
        self.page_stack.setObjectName("ShellPageStack")

        # 扫描鉴定页：保留原左栏 + 结果区布局，控件对象与接线不变
        self.scan_page = QWidget(self.page_stack)
        self.scan_page.setObjectName("ScanPage")
        scan_lay = QHBoxLayout(self.scan_page)
        scan_lay.setContentsMargins(0, 0, 0, 0)
        scan_lay.setSpacing(0)
        self.left_panel = LeftPanel(self.scan_page)
        scan_lay.addWidget(self.left_panel)

        right = QWidget(self.scan_page)
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_SM)
        right_lay.setSpacing(SPACE_SM)
        self.result_table = ResultTable(right)
        self.inspector = InspectorPanel(right)
        self.result_table.set_side_panel(self.inspector)
        self.progress = ProgressWidget(right)
        self.summary_bar = SummaryBar(right)
        right_lay.addWidget(self.result_table, 1)
        right_lay.addWidget(self.progress)
        right_lay.addWidget(self.summary_bar)
        scan_lay.addWidget(right, 1)
        self.page_stack.addWidget(self.scan_page)

        # 工作台页：WorkbenchWindow 由控制器懒创建，构造时回调挂载到这里
        self.workbench_page = QWidget(self.page_stack)
        self.workbench_page.setObjectName("WorkbenchPage")
        workbench_lay = QVBoxLayout(self.workbench_page)
        workbench_lay.setContentsMargins(0, 0, 0, 0)
        workbench_lay.setSpacing(0)
        self.page_stack.addWidget(self.workbench_page)

        body.addWidget(self.page_stack, 1)
        root.addWidget(body_wrap, 1)

        self.log_panel = LogPanel(self)
        root.addWidget(self.log_panel)
        self.status_bar = self.statusBar()
        self.toast = Toast(
            self,
            bottom_inset_provider=(
                lambda: self.status_bar.height()
                + self.log_panel.occupied_height()
                + self.summary_bar.occupied_height() + SPACE_SM),
            reposition_widgets=(self.log_panel, self.summary_bar,
                                self.status_bar))

        self.setCentralWidget(central)
        self._wire_inspector()

    # ---------------- P1 只读 Inspector 同步（只加视图连接） ----------------
    def _wire_inspector(self) -> None:
        sel = self.result_table.table.selectionModel()
        if sel is not None:
            sel.currentRowChanged.connect(self._on_inspector_row_changed)
            sel.selectionChanged.connect(self._on_inspector_selection_changed)
        self.result_table.model.dataChanged.connect(self._sync_inspector)
        self.result_table.model.modelReset.connect(self._sync_inspector)
        self.inspector.legacy_detail_requested.connect(
            lambda fp: self.ops.open_detail_legacy(fp))
        self.inspector.legacy_compare_requested.connect(
            lambda: self.ops.open_compare_legacy())
        self.inspector.marks_requested.connect(
            lambda fp: self.ops.open_marks_for_item(fp))
        self.inspector.suggestion_review_requested.connect(
            lambda fp: self.ops.open_suggestion_review_for_item(fp))

    def _on_inspector_row_changed(self, current, _previous) -> None:
        if current is not None and current.isValid():
            item = current.data(RESULT_ITEM_ROLE)
            if item is not None:
                self.inspector.set_item(item)
                return
        self._sync_inspector()

    def _on_inspector_selection_changed(self, selected, _deselected) -> None:
        if selected is not None:
            for idx in selected.indexes():
                item = idx.data(RESULT_ITEM_ROLE)
                if item is not None:
                    self.inspector.set_item(item)
                    return
        self._sync_inspector()

    def _sync_inspector(self, *_args) -> None:
        sel = self.result_table.table.selectionModel()
        current = sel.currentIndex() if sel is not None else None
        if current is not None and current.isValid():
            item = current.data(RESULT_ITEM_ROLE)
            if item is not None:
                self.inspector.set_item(item)
                return
        if sel is not None:
            for idx in sel.selectedRows():
                item = idx.data(RESULT_ITEM_ROLE)
                if item is not None:
                    self.inspector.set_item(item)
                    return
        self.inspector.clear_selection()

    # ---------------- P2b-2 单壳：左导航 / 工作台页挂载 / 曲库切换 ----------------
    def mount_workbench(self, workbench) -> None:
        """WorkbenchWindow 构造时回调：嵌入工作台页并同步标签页高亮。"""
        layout = self.workbench_page.layout()
        if layout is not None:
            workbench.hide()
            layout.addWidget(workbench)
        tabs = getattr(workbench, "tabs", None)
        if tabs is not None:
            try:
                tabs.currentChanged.disconnect(self._on_workbench_tab_changed)
            except (TypeError, RuntimeError):
                pass
            tabs.currentChanged.connect(self._on_workbench_tab_changed)

    def activate_workbench_page(self, tab_index=None) -> None:
        """切到工作台页；tab_index 为空时保持工作台当前标签页。"""
        self.page_stack.setCurrentWidget(self.workbench_page)
        wb = getattr(getattr(self, "ops", None), "_workbench", None)
        if wb is not None:
            tabs = getattr(wb, "tabs", None)
            if tabs is not None:
                if tab_index is not None and 0 <= tab_index < tabs.count():
                    tabs.setCurrentIndex(tab_index)
                self._sync_workbench_nav(tabs.currentIndex())

    def _sync_workbench_nav(self, index: int) -> None:
        if self.page_stack.currentWidget() is not self.workbench_page:
            return
        if 0 <= index < len(NAV_WORKBENCH_KEYS):
            self.nav_rail.set_active(NAV_WORKBENCH_KEYS[index])

    def _on_workbench_tab_changed(self, index: int) -> None:
        self._sync_workbench_nav(index)

    def _show_scan_page(self) -> None:
        self.page_stack.setCurrentWidget(self.scan_page)
        self.nav_rail.set_active("scan")

    def _on_nav_requested(self, key: str) -> None:
        if key == "scan":
            self._show_scan_page()
            return
        if key in NAV_WORKBENCH_KEYS:
            self._open_workbench_tab(NAV_WORKBENCH_KEYS.index(key), key)

    def _open_workbench_tab(self, tab_index: int, nav_key: str = "") -> None:
        """走既有控制器入口打开工作台，再切到指定标签页。"""
        self.on_workbench()
        wb = getattr(self.ops, "_workbench", None)
        if wb is None:
            self._show_scan_page()
            return
        self.activate_workbench_page(tab_index)
        if nav_key:
            self.nav_rail.set_active(nav_key)

    def _update_library_switcher(self) -> None:
        folder = self._current_folder or ""
        if not folder:
            self.btn_library.setText("未选择曲库 ▾")
            self.btn_library.setToolTip("切换当前曲库（最近使用 / 选择文件夹…）")
            return
        name = Path(folder).name or folder
        elided = self.btn_library.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideMiddle, 132)
        self.btn_library.setText(f"{elided} ▾")
        self.btn_library.setToolTip(
            f"当前曲库：{folder}\n点击切换最近曲库或选择文件夹")

    def _rebuild_library_menu(self) -> None:
        menu = self.library_menu
        menu.clear()
        folders = self._load_recent_folders()
        if self._current_folder and self._current_folder not in folders:
            folders = [self._current_folder] + folders
        if not folders:
            empty = menu.addAction("暂无最近曲库")
            empty.setEnabled(False)
        else:
            for folder in folders:
                name = Path(folder).name or folder
                act = menu.addAction(name)
                act.setCheckable(True)
                act.setChecked(folder == self._current_folder)
                act.setToolTip(folder)
                act.triggered.connect(
                    lambda _checked=False, path=folder: self.set_folder(path))
        menu.addSeparator()
        pick = menu.addAction("选择文件夹…")
        pick.triggered.connect(lambda *_: self.left_panel.btn_select.click())

    def _build_header(self) -> QFrame:
        header = QFrame(self)
        header.setObjectName("HeaderBar")
        lay = QHBoxLayout(header)
        lay.setContentsMargins(SPACE_LG, SPACE_SM, SPACE_LG, SPACE_SM)
        lay.setSpacing(SPACE_SM)

        icon_label = QLabel(header)
        icon_label.setPixmap(QIcon(resource_path("resources/icon.png")).pixmap(20, 20))
        title = QLabel(f"{DISPLAY_NAME} {APP_NAME}", header)
        title.setObjectName("AppTitle")
        version = QLabel(f"v{APP_VERSION}", header)
        version.setObjectName("VersionLabel")

        self.btn_library = QToolButton(header)
        self.btn_library.setObjectName("LibrarySwitcher")
        self.btn_library.setProperty("class", "librarySwitcher")
        self.btn_library.setIcon(icon("folder", "text_secondary", 14))
        self.btn_library.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_library.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_library.setText("未选择曲库 ▾")
        self.btn_library.setToolTip("切换当前曲库（最近使用 / 选择文件夹…）")
        self.btn_library.setMinimumWidth(110)
        self.btn_library.setMaximumWidth(210)
        self.library_menu = QMenu(self.btn_library)
        self.library_menu.aboutToShow.connect(self._rebuild_library_menu)
        self.btn_library.setMenu(self.library_menu)

        self.btn_command = QPushButton("搜索 / 命令   Ctrl+K", header)
        self.btn_command.setObjectName("CommandTrigger")
        self.btn_command.setProperty("class", "commandTrigger")
        self.btn_command.setIcon(icon("search", "text_muted", 14))
        self.btn_command.setToolTip("打开命令面板，搜索动作并执行（Ctrl+K）")

        self.btn_workbench = QPushButton("工作台", header)
        self.btn_workbench.setProperty("class", "headerPrimary")
        self.btn_workbench.setIcon(icon("grid", "accent_text", 14))
        self.btn_workbench.setToolTip(
            "跨库工作台：曲库健康卡、跨库查歌、跨库查重、整理记录与"
            "待处理/AI 建议快捷入口（非模态，v3.0）")
        self.btn_cockpit = QPushButton("曲库驾驶舱", header)
        self.btn_cockpit.setProperty("class", "headerBtn")
        self.btn_cockpit.setIcon(icon("stack", "text_secondary", 14))
        self.btn_cockpit.setToolTip(
            "多曲库健康卡、跨库查歌、下钻与便携模式（v2.4）")
        # P2d：旧路径退役——入口隐藏不再进顶栏布局，对象保留供兼容调用
        self.btn_cockpit.hide()
        self.btn_settings = QPushButton("设置", header)
        self.btn_settings.setProperty("class", "headerBtn")
        self.btn_settings.setIcon(icon("sliders", "text_secondary", 14))
        self.btn_settings.setToolTip("扫描参数、质量标记等统一设置")

        lay.addWidget(icon_label)
        lay.addWidget(title)
        lay.addWidget(version)
        lay.addWidget(self.btn_library)
        lay.addStretch(1)
        lay.addWidget(self.btn_command)
        lay.addWidget(self.btn_workbench)
        lay.addWidget(self.btn_settings)
        return header

    def _build_portable_key_bar(self) -> QFrame:
        """v2.4-1：便携换机后 AI 凭据解不开时的非阻塞提示条（默认隐藏）"""
        bar = QFrame(self)
        bar.setObjectName("PortableKeyBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE_LG, SPACE_SM, SPACE_LG, SPACE_SM)
        lay.setSpacing(SPACE_SM)
        self.lbl_portable_key = QLabel(
            "便携配置已加载，但本机无法解密其中的 AI 凭据，请重新填写 API Key",
            bar)
        self.btn_portable_key_fix = QPushButton("去填写", bar)
        self.btn_portable_key_dismiss = QPushButton("暂不", bar)
        lay.addWidget(self.lbl_portable_key, 1)
        lay.addWidget(self.btn_portable_key_fix)
        lay.addWidget(self.btn_portable_key_dismiss)
        self.btn_portable_key_fix.clicked.connect(self._on_portable_key_fix)
        self.btn_portable_key_dismiss.clicked.connect(
            self._on_portable_key_dismiss)
        bar.hide()
        return bar

    def _build_vault_locked_bar(self) -> QFrame:
        """v3.0-3：便携凭据保险箱已上锁时的非阻塞提示条（默认隐藏）"""
        bar = QFrame(self)
        bar.setObjectName("VaultLockedBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE_LG, SPACE_SM, SPACE_LG, SPACE_SM)
        lay.setSpacing(SPACE_SM)
        self.lbl_vault_locked = QLabel(
            "AI 凭据已锁定，解锁后可用（口令保护的便携凭据保险箱）", bar)
        self.btn_vault_unlock = QPushButton("解锁", bar)
        self.btn_vault_unlock.setToolTip("输入保险箱口令解锁 AI 凭据（仅本次会话有效）")
        self.btn_vault_dismiss = QPushButton("暂不", bar)
        if not crypto_available():
            self.btn_vault_unlock.setEnabled(False)
            self.btn_vault_unlock.setToolTip("未安装加密组件，改用换机重填")
        lay.addWidget(self.lbl_vault_locked, 1)
        lay.addWidget(self.btn_vault_unlock)
        lay.addWidget(self.btn_vault_dismiss)
        self.btn_vault_unlock.clicked.connect(self._on_vault_unlock)
        self.btn_vault_dismiss.clicked.connect(self._on_vault_dismiss)
        bar.hide()
        return bar

    def _check_portable_vault_locked(self) -> bool:
        """便携配置 + 有凭据保险箱但本机无可用 key → 显示解锁提示条。"""
        bar = getattr(self, "vault_locked_bar", None)
        if bar is None:
            return False
        if not portable_root():
            bar.hide()
            return False
        try:
            locked = key_status() == "vault_locked"
        except Exception:
            locked = False
        if not locked:
            bar.hide()
            return False
        bar.show()
        self.log_panel.log("AI 凭据已锁定，解锁后可用（点击提示条「解锁」输入口令）")
        return True

    def _on_vault_unlock(self) -> None:
        ok = self.ops.on_unlock_ai_vault()
        if ok:
            bar = getattr(self, "vault_locked_bar", None)
            if bar is not None:
                bar.hide()

    def _on_vault_dismiss(self) -> None:
        bar = getattr(self, "vault_locked_bar", None)
        if bar is not None:
            bar.hide()

    def hide_vault_locked_bar(self) -> None:
        bar = getattr(self, "vault_locked_bar", None)
        if bar is not None:
            bar.hide()

    def _portable_notice_file(self) -> Path:
        """本机提示去重状态（不随便携目录走）"""
        return base_config_dir() / "portable_key_notice.json"

    def _check_portable_ai_key(self) -> bool:
        """满足全部条件且本机未提示过该指纹时显示提示条并记指纹。

        条件：便携有效 + key dpapi 解不开 + AI 已启用 + 指纹非空未记过。
        返回本次是否显示了提示条。日志绝不打印 key / 密文。
        """
        bar = getattr(self, "portable_key_bar", None)
        if bar is None:
            return False
        if not portable_root():
            return False
        try:
            if key_status() != "undecryptable":
                return False
            if not load_ai().enabled:
                return False
            fp = key_fingerprint()
        except Exception:
            return False
        if not fp:
            return False
        path = self._portable_notice_file()
        fps: list = []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("fingerprints"),
                                                     list):
                fps = [str(x) for x in raw["fingerprints"] if x]
        except (OSError, ValueError):
            fps = []
        if fp in fps:
            return False
        fps.append(fp)
        fps = fps[-20:]
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"fingerprints": fps}, ensure_ascii=False, indent=1),
                encoding="utf-8")
        except OSError:
            pass
        bar.show()
        self.log_panel.log(
            "便携配置已加载，但本机无法解密其中的 AI 凭据，"
            "请到「设置 → AI」重新填写 API Key")
        return True

    def _on_portable_key_dismiss(self) -> None:
        """暂不：只隐藏当前提示条，不重置指纹（同配置本机不再自动提示）"""
        bar = getattr(self, "portable_key_bar", None)
        if bar is not None:
            bar.hide()

    def _on_portable_key_fix(self) -> None:
        """去填写：打开设置；返回后 key 已可解密则隐藏提示条"""
        self.on_settings()
        try:
            ok = key_status() == "ok"
        except Exception:
            ok = False
        bar = getattr(self, "portable_key_bar", None)
        if ok and bar is not None:
            bar.hide()

    def _connect_signals(self) -> None:
        lp = self.left_panel
        self.nav_rail.navigate_requested.connect(self._on_nav_requested)
        lp.select_clicked.connect(self.on_select_folder)
        lp.folder_dropped.connect(self.set_folder)
        lp.start_clicked.connect(self.on_start_scan)
        lp.stop_clicked.connect(self.on_stop_scan)
        lp.guide_clicked.connect(self.on_guide)
        lp.unlock_clicked.connect(self.on_unlock)
        lp.scan_settings_clicked.connect(self.on_scan_settings)
        lp.scanning_changed.connect(self._on_scanning_changed)
        lp.chk_safe.toggled.connect(self._on_safe_toggled)
        self.result_table.state_action_clicked.connect(
            self._on_table_state_action)
        self.result_table.table.installEventFilter(self)
        self.result_table.export_clicked.connect(self.on_export_csv)
        self.result_table.report_clicked.connect(self.on_report)
        self.result_table.rename_clicked.connect(self.on_rename)
        self.result_table.compare_clicked.connect(self.on_compare)
        self.result_table.dedupe_clicked.connect(self.on_dedupe)
        self.result_table.restore_clicked.connect(self.on_restore)
        self.result_table.tag_rename_clicked.connect(self.on_tag_rename)
        self.result_table.playlist_clicked.connect(self.on_playlist)
        self.result_table.detail_requested.connect(self.on_show_detail)
        self.result_table.play_requested.connect(self.on_play_track)
        # v2.1 批 0：变更历史入口
        self.result_table.undo_batch_clicked.connect(self.on_undo_batch)
        self.result_table.change_report_clicked.connect(self.on_change_report)
        # v2.6.0：整理记录（回执中心）
        self.result_table.receipts_clicked.connect(self.on_receipts)
        # 批 1：待处理队列
        self.result_table.marks_clicked.connect(self.on_marks)
        # 批 2：AI 助手
        self.result_table.ai_clicked.connect(self.on_ai)
        # 批 3：传输清单（导出 / 校验）
        self.result_table.manifest_clicked.connect(self.on_manifest)
        # v2.2.0：整理菜单（写回标签 / 归整目录 / 导出歌单 m3u8）
        self.result_table.organize_clicked.connect(self.on_organize)
        self.btn_command.clicked.connect(self._open_command_palette)
        self.btn_workbench.clicked.connect(self.on_workbench)
        self.btn_cockpit.clicked.connect(self.on_cockpit)
        self.btn_settings.clicked.connect(self.on_settings)
        # V13-2：左栏扫描参数改动即时持久化（设置面板与左栏双向同步）
        self.left_panel.spin_threads.valueChanged.connect(
            lambda v: self._settings.setValue("settings/threads", v))
        self.left_panel.spin_seconds.valueChanged.connect(
            lambda v: self._settings.setValue("settings/seconds", v))

    # ---------------- P2b-1 动作注册表 / 快捷键 / 命令面板 ----------------
    def _setup_actions(self) -> None:
        """只登记动作并把回调接到既有按钮 click()，不改控制器信号接线。"""
        self.action_registry = ActionRegistry()
        self.command_palette = CommandPalette(self.action_registry, self)
        reg = self.action_registry
        lp = self.left_panel
        rt = self.result_table

        reg.register(ActionSpec(
            id="nav_scan", title="扫描鉴定", section="页面",
            shortcut="Ctrl+1", callback=self._show_scan_page,
            keywords=("扫描", "鉴定", "主界面", "首页", "scan", "main")))
        reg.register(ActionSpec(
            id="nav_overview", title="总览", section="页面",
            shortcut="Ctrl+2",
            callback=lambda: self._open_workbench_tab(0, "overview"),
            keywords=("工作台", "总览", "曲库", "健康卡", "overview", "workbench")))
        reg.register(ActionSpec(
            id="nav_search", title="跨库查歌", section="页面",
            shortcut="Ctrl+3",
            callback=lambda: self._open_workbench_tab(1, "search"),
            keywords=("跨库", "查歌", "搜索", "workbench", "search")))
        reg.register(ActionSpec(
            id="nav_dupes", title="跨库查重", section="页面",
            shortcut="Ctrl+4",
            callback=lambda: self._open_workbench_tab(2, "dupes"),
            keywords=("跨库", "查重", "重复", "dupes", "cross")))
        reg.register(ActionSpec(
            id="nav_receipts", title="整理记录", section="页面",
            shortcut="Ctrl+5",
            callback=lambda: self._open_workbench_tab(3, "receipts"),
            keywords=("整理", "记录", "回执", "receipts", "history")))

        reg.register(ActionSpec(
            id="select_folder", title="选择文件夹", section="文件",
            shortcut="Ctrl+O",
            callback=lambda: lp.btn_select.click(),
            enabled_when=lambda: lp.btn_select.isEnabled(),
            keywords=("打开", "文件夹", "目录", "音乐", "folder", "open"),
            disabled_hint="扫描进行中"))
        reg.register(ActionSpec(
            id="new_scan", title="新建扫描", section="文件",
            shortcut="Ctrl+N",
            callback=lambda: lp.btn_select.click(),
            enabled_when=lambda: lp.btn_select.isEnabled(),
            keywords=("新建", "扫描", "选择", "文件夹", "new", "scan"),
            disabled_hint="扫描进行中"))
        reg.register(ActionSpec(
            id="start_scan", title="开始扫描", section="扫描",
            shortcut="F5",
            callback=lambda: lp.btn_start.click(),
            enabled_when=lambda: lp.btn_start.isEnabled(),
            keywords=("扫描", "分析", "开始", "scan", "start"),
            disabled_hint="扫描进行中"))
        reg.register(ActionSpec(
            id="stop_scan", title="停止扫描", section="扫描",
            shortcut="Shift+F5",
            callback=lambda: lp.btn_stop.click(),
            enabled_when=lambda: lp.btn_stop.isEnabled(),
            keywords=("停止", "取消", "中止", "stop", "cancel"),
            disabled_hint="当前没有扫描"))
        reg.register(ActionSpec(
            id="export_report", title="导出报告(HTML)", section="结果",
            shortcut="Ctrl+E",
            callback=lambda: rt.btn_report.click(),
            enabled_when=lambda: rt.btn_report.isEnabled(),
            keywords=("导出", "报告", "html", "report", "export"),
            disabled_hint="扫描完成后可用"))
        reg.register(ActionSpec(
            id="open_pending", title="待处理队列", section="结果",
            shortcut="Ctrl+Shift+M",
            callback=lambda: rt.btn_marks.click(),
            enabled_when=lambda: rt.btn_marks.isEnabled(),
            keywords=("待处理", "标记", "队列", "marks", "pending"),
            disabled_hint="当前不可用"))
        reg.register(ActionSpec(
            id="focus_search", title="搜索曲目", section="视图",
            shortcut="Ctrl+F", callback=self._focus_search,
            keywords=("搜索", "查找", "筛选", "曲目", "search", "find")))
        reg.register(ActionSpec(
            id="next_track", title="下一首（结果表）", section="视图",
            shortcut="J", callback=lambda: self._move_table_selection(1),
            enabled_when=lambda: self.result_table.proxy.rowCount() > 0,
            keywords=("下一首", "下移", "选择", "结果表", "j", "next"),
            disabled_hint="结果表暂无曲目", contextual=True))
        reg.register(ActionSpec(
            id="prev_track", title="上一首（结果表）", section="视图",
            shortcut="K", callback=lambda: self._move_table_selection(-1),
            enabled_when=lambda: self.result_table.proxy.rowCount() > 0,
            keywords=("上一首", "上移", "选择", "结果表", "k", "prev"),
            disabled_hint="结果表暂无曲目", contextual=True))
        reg.register(ActionSpec(
            id="open_inspector", title="展开 Inspector 详情", section="视图",
            shortcut="Enter", callback=self._focus_inspector,
            enabled_when=lambda: self.inspector.current_item is not None,
            keywords=("详情", "inspector", "展开", "聚焦", "enter"),
            disabled_hint="请先在结果表选择曲目", contextual=True))
        reg.register(ActionSpec(
            id="toggle_log", title="切换日志", section="视图",
            shortcut="Ctrl+`", callback=self._toggle_log_drawer,
            keywords=("日志", "展开", "收起", "抽屉", "log", "drawer")))
        reg.register(ActionSpec(
            id="open_workbench", title="打开工作台", section="视图",
            shortcut="Ctrl+Shift+W",
            callback=lambda: self.btn_workbench.click(),
            keywords=("工作台", "跨库", "健康卡", "workbench")))
        reg.register(ActionSpec(
            id="open_settings", title="打开设置", section="视图",
            shortcut="Ctrl+,",
            callback=lambda: self.btn_settings.click(),
            keywords=("设置", "参数", "偏好", "settings", "preferences")))
        reg.register(ActionSpec(
            id="open_guide", title="使用指南", section="帮助",
            shortcut="F1",
            callback=lambda: lp.btn_guide.click(),
            keywords=("指南", "帮助", "说明", "help", "guide")))
        reg.register(ActionSpec(
            id="shortcut_help", title="快捷键帮助", section="帮助",
            shortcut="Ctrl+/", callback=self._show_shortcut_help,
            keywords=("快捷键", "键盘", "帮助", "keys", "shortcuts")))
        reg.register(ActionSpec(
            id="open_command_palette", title="打开命令面板", section="视图",
            shortcut="Ctrl+K", callback=self._open_command_palette,
            keywords=("命令", "面板", "command", "palette", "搜索"),
            show_in_palette=False))

        self._shortcuts = []
        for spec in reg.shortcut_actions():
            if spec.contextual:
                continue
            sequence = QKeySequence(spec.shortcut)
            if sequence.isEmpty():
                continue
            shortcut = QShortcut(sequence, self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(
                lambda action_id=spec.id: self.execute_action(action_id))
            self._shortcuts.append(shortcut)

    def execute_action(self, action_id: str) -> bool:
        """统一执行入口：动作不存在/被禁用时返回 False，禁用给状态栏提示。"""
        spec = self.action_registry.get(action_id)
        if spec is None:
            return False
        if not spec.is_enabled():
            self.statusBar().showMessage(spec.disabled_hint, 3000)
            return False
        return spec.execute()

    def _focus_search(self) -> None:
        edit = self.result_table.edit_search
        edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
        edit.selectAll()

    def _toggle_log_drawer(self) -> None:
        self.log_panel.toggle()

    def _open_command_palette(self) -> None:
        self.command_palette.open_palette()

    # ---------------- P3：上下文快捷键 / 快捷键帮助 / Toast ----------------
    def _move_table_selection(self, delta: int) -> bool:
        """J/K 仅由结果表按键触发；按 proxy 顺序移动选中行并同步 Inspector。"""
        table = self.result_table.table
        model = table.model()
        if model is None or model.rowCount() <= 0:
            return False
        sel = table.selectionModel()
        row = -1
        if sel is not None:
            current = sel.currentIndex()
            if current.isValid():
                row = current.row()
            else:
                rows = sel.selectedRows()
                if rows:
                    row = rows[0].row()
        if row < 0:
            row = 0 if delta >= 0 else model.rowCount() - 1
        else:
            row = max(0, min(model.rowCount() - 1, row + int(delta)))
        idx = model.index(row, 0)
        if sel is not None:
            sel.setCurrentIndex(
                idx,
                QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows)
        table.scrollTo(idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        return True

    def _focus_inspector(self) -> bool:
        """Enter：展开 Inspector 宽度并聚焦详情（无选中曲目时给提示）。"""
        if not self.inspector.focus_detail():
            self.statusBar().showMessage("请先在结果表选择曲目", 2500)
            return False
        sizes = self.result_table.splitter.sizes()
        if len(sizes) == 2 and sizes[1] < 300:
            total = sum(sizes)
            self.result_table.splitter.setSizes(
                [max(360, total - 300), min(320, max(300, total - 360))])
        return True

    def _show_shortcut_help(self) -> None:
        dialog = ShortcutsDialog(self.action_registry, self)
        dialog.exec()

    def _show_toast(self, text: str, tone: str = "info",
                    action_text: str = "", action_callback=None) -> None:
        if not hasattr(self, "toast"):
            return
        self.toast.show_message(
            text, tone, 2600, action_text=action_text,
            action_callback=action_callback)

    def _on_table_state_action(self, action: str) -> None:
        if action == "choose_folder":
            self.left_panel.btn_select.click()
        elif action == "stop_scan":
            self.left_panel.btn_stop.click()
        elif action == "guide":
            self.on_guide()

    def _on_scanning_changed(self, scanning: bool) -> None:
        if scanning:
            self.result_table.set_view_state(
                "loading", title="正在扫描曲库…",
                hint="正在清点文件并分析频谱，可点击「停止扫描」取消。",
                icon_name="wave", action_text="停止扫描", action="stop_scan")
        elif self.result_table._view_mode == "loading":
            self.result_table.set_view_state("auto")

    def eventFilter(self, obj, event) -> bool:
        """P3：J/K/Enter 仅在结果表本身获得焦点时生效。"""
        if (obj is self.result_table.table
                and event.type() == QEvent.Type.KeyPress
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            key = event.key()
            if key == Qt.Key.Key_J:
                return self._move_table_selection(1)
            if key == Qt.Key.Key_K:
                return self._move_table_selection(-1)
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                return self._focus_inspector()
        return super().eventFilter(obj, event)

    def refresh_ai_menu_state(self) -> None:
        """v3.0-4：按当前 AI 配置 capabilities.vision 同步多模态菜单置灰。"""
        try:
            cfg = self.ops._load_ai_cfg()
            vision = bool(ai_supports_vision(cfg))
        except Exception:
            vision = True
        if hasattr(self.result_table, "set_ai_vision_enabled"):
            self.result_table.set_ai_vision_enabled(vision)

    # ---------------- 状态记忆（⑦-10） ----------------
    RECENT_MAX = 5

    def _check_updates_bg(self) -> None:
        """V20-4：后台线程查 Latest，结果回主线程提示（失败静默）"""
        import threading
        def work():
            # 审查修复①：线程里只 emit 信号（queued 回主线程槽）。
            # QTimer.singleShot 不能在无事件循环的 Python 线程使用——
            # 回调永不派发，更新提示曾是静默死功能
            from core.update_check import check
            self.update_hint_ready.emit(check(APP_VERSION))

        threading.Thread(target=work, daemon=True).start()

    def _show_update_hint(self, new_tag: str) -> None:
        if not new_tag:
            return
        self.log_panel.log(
            f"发现新版本 {new_tag}，当前 v{APP_VERSION}——"
            f"下载见 GitHub Releases 页")
        self.statusBar().showMessage(
            f"新版本 {new_tag} 可用（GitHub Releases 可下载）", 15000)

    # V13-2：v1.2.x 及以前的 QSettings 旧键 → settings/ 命名空间
    _SETTINGS_MIGRATIONS = {
        "safe/enabled": "settings/safe",
        "marks/true": "settings/marks/true",
        "marks/fake": "settings/marks/fake",
        "marks/position": "settings/marks/position",
        "last_folder": "settings/last_folder",
        "recent_folders": "settings/recent_folders",
        "table/header_state": "settings/table/header_state",
    }

    def _migrate_settings(self) -> None:
        """一次性迁移：读旧键 → 写新键 → 删旧键。幂等，可反复执行。"""
        for old, new in self._SETTINGS_MIGRATIONS.items():
            if self._settings.contains(old):
                v = self._settings.value(old)
                if v is not None:
                    self._settings.setValue(new, v)
                self._settings.remove(old)

    def _load_recent_folders(self) -> list:
        raw = self._settings.value("settings/recent_folders", []) or []
        if isinstance(raw, str):
            raw = [raw]
        return [f for f in raw if Path(f).is_dir()]

    def _remember_folder(self, folder: str) -> None:
        """V13-4：加入最近列表（去重置顶，5 个滚动淘汰）并刷新菜单"""
        folders = self._load_recent_folders()
        if folder in folders:
            folders.remove(folder)
        folders.insert(0, folder)
        folders = folders[:self.RECENT_MAX]
        self._settings.setValue("settings/recent_folders", folders)
        self.left_panel.set_recent_folders(folders)
        self._update_library_switcher()

    def _restore_state(self) -> None:
        geo = self._settings.value("window_geometry")
        if geo:
            self.restoreGeometry(geo)
        self.left_panel.chk_safe.setChecked(
            self._settings.value("settings/safe", False, type=bool))
        # V13-2：左栏扫描参数从设置持久化恢复（与设置面板同源）
        self.left_panel.spin_threads.setValue(
            self._settings.value("settings/threads", 8, type=int))
        self.left_panel.spin_seconds.setValue(
            self._settings.value("settings/seconds", 30, type=int))
        # V13-3：恢复列宽/排序状态（QByteArray）
        header_state = self._settings.value("settings/table/header_state")
        if header_state:
            self.result_table.restore_header_state(header_state)
        last = self._settings.value("settings/last_folder", "")
        # V13-4：恢复最近文件夹菜单（无论 last 是否有效都要建）
        self.left_panel.set_recent_folders(self._load_recent_folders())
        if last and Path(last).is_dir():
            self.set_folder(last)
            self.log_panel.log("已恢复上次使用的文件夹")
        self._update_library_switcher()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._settings.setValue("window_geometry", self.saveGeometry())
        # V13-3：保存列宽/排序状态
        self._settings.setValue("settings/table/header_state",
                                self.result_table.save_header_state())
        # M2：退出前先停止线程池（协作式取消），再关闭窗口
        if self._scan_manager.is_running:
            self._scan_manager.stop()
            self._scan_manager.wait_done(3000)
        if hasattr(self, "ops"):
            self.ops.close_workbench()   # v3.0-2：主窗口关闭时一并关闭工作台
            self.ops.lock_ai_vault()     # v3.0-3：退出清空会话内存凭据
        self._close_library()   # v2.1 批 0：落盘并关闭曲库状态库
        super().closeEvent(event)

    # ---------------- 整窗拖拽 ----------------
    @staticmethod
    def _first_local_dir(mime) -> str:
        for url in mime.urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if Path(path).is_dir():
                    return path
        return ""

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        # M4：扫描中锁定整窗拖拽（②补充交互，与左栏拖拽区一致）
        if self._scan_manager.is_running:
            event.ignore()
            return
        if event.mimeData().hasUrls() and self._first_local_dir(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if self._scan_manager.is_running:
            event.ignore()
            return
        folder = self._first_local_dir(event.mimeData())
        if folder:
            self.set_folder(folder)
            event.acceptProposedAction()

    # ---------------- 业务槽（M1 为占位实现） ----------------
    def set_folder(self, folder: str) -> None:
        if folder and not Path(folder).is_dir():
            self.log_panel.log_error(f"无法打开文件夹（路径不存在或不是文件夹）: {folder}")
            self.result_table.set_view_state(
                "error", title="无法打开文件夹",
                hint="路径不存在或不是文件夹，请重新选择一个音乐文件夹。",
                icon_name="alert", action_text="重新选择文件夹",
                action="choose_folder")
            return
        self.result_table.set_view_state("auto")
        # 审查修复⑥：切换到不同文件夹时清空上次结果——否则旧文件夹的
        # 结果残留，去重/重命名/歌单会把 A 的文件写进 B 的目录树
        changed = folder != self._current_folder
        if changed and self._results:
            self._results.clear()
            self.result_table.clear_rows()
            self.progress.reset()
            self.summary_bar.reset()
            self.result_table.set_actions_enabled(False)
            self.log_panel.log("已切换文件夹，清空上次扫描结果")
        self._current_folder = folder
        if changed:
            # 曲库状态库随曲库走：换文件夹即换库（v2.1 批 0）
            self._close_library()
        self.left_panel.set_folder_display(folder)
        self._settings.setValue("settings/last_folder", folder)
        self._remember_folder(folder)
        self.log_panel.log(f"当前文件夹: {folder}")
        self._update_safe_label()
        self._refresh_restore_enabled()
        if changed:
            self.folder_changed.emit(folder)

    # ---------------- 质量标记 / 使用指南 / 安全模式 ----------------
    def on_settings(self) -> None:
        return self.ops.on_settings()

    def on_workbench(self) -> None:
        return self.ops.on_workbench()

    def on_cockpit(self) -> None:
        return self.ops.on_cockpit()

    def apply_portable_mode(self, root: str, enabled: bool) -> bool:
        """切换便携模式并把当前 QSettings 值迁到新位置（v2.3.0 C2）"""
        if enabled:
            ok, note = enable_portable(root)
            if not ok:
                self.log_panel.log_error(note)
                return False
            target = QSettings(
                str(portable_config_dir(root) / "settings.ini"),
                QSettings.Format.IniFormat)
        else:
            ok, note = disable_portable()
            if not ok:
                self.log_panel.log_error(note)
                return False
            if hasattr(self, "ops"):
                self.ops.lock_ai_vault()   # v3.0-3：关闭便携后不再保留会话 key
            if hasattr(self, "vault_locked_bar"):
                self.vault_locked_bar.hide()
            target = QSettings()
        for key in self._settings.allKeys():
            target.setValue(key, self._settings.value(key))
        target.sync()
        self._settings = target
        self.log_panel.log(note)
        if enabled:
            self._check_portable_ai_key()
            self._check_portable_vault_locked()
        self.refresh_ai_menu_state()
        return True

    def on_guide(self) -> None:
        return self.ops.on_guide()

    def on_unlock(self) -> None:
        return self.ops.on_unlock()

    def on_scan_settings(self) -> None:
        """P2d：左栏扫描设置弹层——复用左栏隐藏参数控件与 QSettings 键。"""
        lp = self.left_panel
        old = (lp.spin_threads.value(), lp.spin_seconds.value(),
               lp.chk_safe.isChecked())
        dialog = ScanSettingsDialog({
            "threads": lp.spin_threads.value(),
            "seconds": lp.spin_seconds.value(),
            "safe": lp.chk_safe.isChecked(),
        }, self)
        if dialog.exec() != ScanSettingsDialog.DialogCode.Accepted:
            return
        if getattr(dialog, "want_unlock", False):
            # 点「格式解锁…」只做解锁，不保存本次弹层里未确认的参数改动
            self.on_unlock()
            return
        v = dialog.values()
        lp.spin_threads.setValue(int(v["threads"]))
        lp.spin_seconds.setValue(int(v["seconds"]))
        self._apply_safe_checked(bool(v["safe"]), announce=True)
        lp.refresh_scan_summary()
        self.log_panel.log(f"扫描设置已更新：{lp.scan_summary_text()}")

        def undo() -> None:
            lp.spin_threads.setValue(old[0])
            lp.spin_seconds.setValue(old[1])
            self._apply_safe_checked(old[2], announce=False)
            lp.refresh_scan_summary()
            self.log_panel.log(f"已撤销扫描设置变更：{lp.scan_summary_text()}")

        self._show_toast(
            f"扫描设置已更新：{lp.scan_summary_text()}", "ok",
            action_text="撤销", action_callback=undo)

    @property
    def safe_mode_on(self) -> bool:
        return self.left_panel.chk_safe.isChecked()

    def _safe_root(self) -> Path:
        """安全输出目录：目标文件夹同级的 <文件夹名>_安全输出/"""
        target = Path(self._current_folder)
        return target.parent / f"{target.name}_安全输出"

    def _safe_map(self, path: str) -> str:
        """把目标文件夹内的路径映射到安全输出目录（保留相对子目录）"""
        p = Path(path)
        try:
            rel = p.relative_to(self._current_folder)
        except ValueError:
            rel = Path(p.name)
        return str(self._safe_root() / rel)

    def _apply_safe_checked(self, checked: bool, *,
                            announce: bool = True) -> None:
        """程序化写回安全模式：阻断 toggled，避免二次 Toast 与撤销回弹。"""
        lp = self.left_panel
        checked = bool(checked)
        changed = lp.chk_safe.isChecked() != checked
        was_blocked = lp.chk_safe.blockSignals(True)
        try:
            lp.chk_safe.setChecked(checked)
        finally:
            lp.chk_safe.blockSignals(was_blocked)
        self._settings.setValue("settings/safe", checked)
        self._update_safe_label()
        self._refresh_restore_enabled()
        if announce and changed:
            if checked:
                self.log_panel.log(
                    "安全模式已开启：所有产出将写入安全输出目录，原文件零改动")
            else:
                self.log_panel.log(
                    "安全模式已关闭：重命名/去重将直接作用于原文件")

    def _on_safe_toggled(self, checked: bool) -> None:
        self._settings.setValue("settings/safe", checked)
        self._update_safe_label()
        self._refresh_restore_enabled()
        if checked:
            self.log_panel.log(
                "安全模式已开启：所有产出将写入安全输出目录，原文件零改动")
        else:
            self.log_panel.log("安全模式已关闭：重命名/去重将直接作用于原文件")
        if getattr(self, "_ready_for_toast", False):
            self._show_toast(
                "安全模式已开启" if checked else "安全模式已关闭",
                "ok" if checked else "info",
                action_text="撤销",
                action_callback=lambda: self._apply_safe_checked(
                    not checked, announce=False))

    def _update_safe_label(self) -> None:
        if self.safe_mode_on and self._current_folder:
            self.left_panel.safe_label.setText(
                f"安全输出: {self._safe_root()}")
        elif self.safe_mode_on:
            self.left_panel.safe_label.setText(
                "安全模式已开启（选择文件夹后显示输出目录）")
        else:
            self.left_panel.safe_label.setText("")
        self.left_panel.refresh_scan_summary()

    def _refresh_restore_enabled(self) -> None:
        """还原按钮：非安全模式、非扫描中、当前文件夹有可还原记录时可用"""
        # 兜底：初始化早期（_scan_manager 未建）也允许调用，视为非扫描中
        mgr = getattr(self, '_scan_manager', None)
        ok = (not self.safe_mode_on
              and (mgr is None or not mgr.is_running)
              and bool(self._current_folder)
              and bool(load_restore_map(
                  str(Path(self._current_folder) / CLEAR_DIR_NAME))))
        self.result_table.set_restore_enabled(ok)

    def on_select_folder(self) -> None:
        return self.scan.on_select_folder()

    def on_start_scan(self) -> None:
        res = self.scan.on_start_scan()
        if (self._current_folder
                and not self._scan_manager.is_running
                and (not find_ffmpeg() or not find_ffprobe())):
            self.result_table.set_view_state(
                "error", title="无法开始扫描",
                hint="未找到 ffmpeg / ffprobe：请确认内置资源或系统 PATH 可用后重启程序。",
                icon_name="alert", action_text="查看使用指南", action="guide")
        return res

    def on_stop_scan(self) -> None:
        return self.scan.on_stop_scan()

    # ---------------- 扫描回调 ----------------
    def on_file_started(self, filepath: str) -> None:
        return self.scan.on_file_started(filepath)

    def on_file_done(self, item: ResultItem) -> None:
        return self.scan.on_file_done(item)

    def on_progress(self, done: int, total: int) -> None:
        return self.scan.on_progress(done, total)

    def on_scan_finished(self, stopped: bool) -> None:
        return self.scan.on_scan_finished(stopped)

    def _refresh_summary(self) -> None:
        done_items = [i for i in self._results.values()
                      if i.status == STATUS_DONE]
        total = len(done_items)
        fake = sum(1 for i in done_items if i.is_fake)
        true_cnt = sum(1 for i in done_items
                       if verdict_for(i)[0] == "真无损")
        avg = (sum(i.score for i in done_items) / total) if total else 0.0
        caption = ("已停止，未全扫"
                   if getattr(self, "_last_scan_stopped", False)
                   else "已扫描完成")
        self.summary_bar.update_stats(total, fake, avg,
                                      true_count=true_cnt,
                                      status_text=caption)

    # ---------------- 操作范围选择（M4.6） ----------------
    def _pick_scope(self, title: str, allow_fake_filter: bool = False,
                    allow_true_filter: bool = False):
        return self.ops._pick_scope(title, allow_fake_filter,
                                    allow_true_filter)

    def on_export_csv(self) -> None:
        return self.ops.on_export_csv()

    def on_report(self) -> None:
        return self.ops.on_report()

    def on_rename(self) -> None:
        return self.ops.on_rename()



    # ---------------- M4.5 新功能槽 ----------------
    def on_play_track(self, filepath: str) -> None:
        return self.ops.on_play_track(filepath, parent=self)

    def on_show_detail(self, filepath: str) -> None:
        return self.ops.on_show_detail(filepath)

    def on_compare(self) -> None:
        return self.ops.on_compare()

    def on_dedupe(self) -> None:
        return self.ops.on_dedupe()




    def on_restore(self) -> None:
        return self.ops.on_restore()

    def on_tag_rename(self) -> None:
        return self.ops.on_tag_rename()

    def on_playlist(self) -> None:
        return self.ops.on_playlist()

    # ---------------- 曲库状态库（v2.1 批 0） ----------------
    def _open_library(self):
        """按当前文件夹打开曲库状态库；换文件夹即换库。

        建库失败返回 None——调用方退化为「无记忆模式」（v2.0 行为），
        绝不因为状态库不可用而挡住扫描或整理。
        """
        if not self._current_folder:
            return None
        if (self._library is not None
                and self._library.root == self._current_folder):
            return self._library
        self._close_library()
        try:
            from core.library_db import LibraryDB
            self._library = LibraryDB(self._current_folder).open()
        except Exception as exc:
            self.log_panel.log_error(
                f"曲库状态库不可用（退化为无记忆模式）: {exc}")
            self._library = None
        return self._library

    def _close_library(self) -> None:
        if self._library is None:
            return
        try:
            self._library.close()
        except Exception:
            pass
        self._library = None

    def on_undo_batch(self) -> None:
        return self.ops.on_undo_batch()

    def on_change_report(self) -> None:
        return self.ops.on_change_report()

    def on_receipts(self) -> None:
        return self.ops.on_receipts()

    def on_marks(self) -> None:
        return self.ops.on_marks()

    def on_ai(self, action: str) -> None:
        return self.ops.on_ai(action)

    def on_manifest(self, action: str) -> None:
        return self.ops.on_manifest(action)

    def on_organize(self, action: str) -> None:
        return self.ops.on_organize(action)
