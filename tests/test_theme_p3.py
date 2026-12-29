#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P3 验收：三态、快捷键、Toast、动效、设置页重排与对比度。"""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QCoreApplication, Qt  # noqa: E402
from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QGridLayout, QGroupBox,  # noqa: E402
                             QScrollArea, QWidget)

import main_window as MW  # noqa: E402
from main import load_stylesheet  # noqa: E402
from models.result_item import ResultItem  # noqa: E402
from widgets.result_table import ResultTable  # noqa: E402
from widgets.settings_dialog import SettingsDialog  # noqa: E402
from widgets.shortcuts_dialog import ShortcutsDialog  # noqa: E402
from widgets.theme.qss import render_qss  # noqa: E402
from widgets.theme.tokens import (BG_CARD, SEM_BAD, SEM_OK, SEM_WARN,  # noqa: E402
                                  TEXT_PRIMARY, TEXT_SECONDARY)
from widgets.ui_kit import EmptyState, Toast  # noqa: E402
from widgets.ui_kit import motion  # noqa: E402

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def _luminance(hex_color: str) -> float:
    c = QColor(hex_color)
    vals = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        vals.append(v / 12.92 if v <= 0.03928
                    else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def _contrast(a: str, b: str) -> float:
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _item(name: str) -> ResultItem:
    return ResultItem(filename=name, stem=Path(name).stem,
                      filepath=f"C:/tmp/{name}")


def test_motion_and_toast(app: QApplication) -> None:
    print("1. 动效开关与 Toast 动作")
    old = os.environ.get("SONICCHECK_REDUCE_MOTION")
    try:
        os.environ["SONICCHECK_REDUCE_MOTION"] = "1"
        check("环境变量强制关闭动效",
              motion.animations_enabled() is False
              and motion.MOTION_FAST_MS == 120
              and motion.MOTION_NORMAL_MS == 180)
        holder = QWidget()
        holder.resize(360, 220)
        holder.show()
        app.processEvents()
        test_widget = QWidget(holder)
        test_widget.resize(40, 20)
        check("关闭动效时 fade_in 立即显示不加特效",
              motion.fade_in(test_widget, 120) is None
              and test_widget.isVisible()
              and test_widget.graphicsEffect() is None)
        os.environ["SONICCHECK_REDUCE_MOTION"] = "0"
        check("环境变量可强制开启动效",
              motion.animations_enabled() is True)
        test_widget.hide()
        anim = motion.fade_in(test_widget, 120)
        check("开启动效时创建 120ms 淡入动画",
              anim is not None and anim.duration() == 120
              and test_widget.graphicsEffect() is not None)
        # v3.2.2 门禁顺手修：固定 qWait(180) 在满套件负载下偶发超时
        # （120ms 动画未跑完，全量门禁 1 次失败）；改为轮询至多 2s。
        deadline = time.monotonic() + 2.0
        while (test_widget.graphicsEffect() is not None
               and time.monotonic() < deadline):
            QTest.qWait(20)
        check("淡入结束清理透明特效",
              test_widget.graphicsEffect() is None)
    finally:
        if old is None:
            os.environ.pop("SONICCHECK_REDUCE_MOTION", None)
        else:
            os.environ["SONICCHECK_REDUCE_MOTION"] = old

    holder = QWidget()
    holder.resize(360, 220)
    holder.show()
    app.processEvents()
    toast = Toast(holder, bottom_inset_provider=lambda: 40)
    got = []
    toast.action_clicked.connect(lambda: got.append("signal"))
    cb = []
    toast.show_message("已保存", "ok", 500, action_text="撤销",
                       action_callback=lambda: cb.append(1))
    app.processEvents()
    check("Toast 显示并带操作入口",
          toast.isVisible() and toast.action_text == "撤销"
          and toast.action_btn.isVisible())
    check("Toast 定位避开底部 40px 区域",
          toast.y() + toast.height() <= holder.height() - 40 + 1,
          f"y={toast.y()} h={toast.height()} bh={holder.height()}")
    toast.action_btn.click()
    check("点击 Toast 操作执行回调并隐藏",
          cb == [1] and got == ["signal"] and not toast.isVisible())
    holder.close()


def test_states(app: QApplication) -> None:
    print("2. 空态 / 加载态 / 错误态三件套")
    rt = ResultTable()
    rt.resize(800, 420)
    rt.show()
    app.processEvents()
    check("空态：标题/提示/图标/操作入口齐备",
          rt.empty_state.isVisible()
          and rt.empty_state.title_label.text() == "还没有曲目"
          and "选择或拖入" in rt.empty_state.hint_label.text()
          and rt.empty_state.icon_label.pixmap() is not None
          and not rt.empty_state.icon_label.pixmap().isNull()
          and rt.empty_state.action_btn.text() == "选择文件夹…"
          and rt.empty_state.action_btn.isVisible())
    actions = []
    rt.state_action_clicked.connect(actions.append)
    rt.empty_state.action_btn.click()
    check("空态操作入口发出 choose_folder", actions == ["choose_folder"])

    rt.edit_search.setText("不存在的歌")
    rt.apply_filter(rt.combo_filter.currentText())
    app.processEvents()
    check("无匹配筛选态：文案与清除筛选入口",
          rt.empty_state.title_label.text() == "没有匹配的曲目"
          and rt.empty_state.action_btn.text() == "清除筛选")
    rt.empty_state.action_btn.click()
    check("清除筛选恢复空态",
          rt.edit_search.text() == "" and actions == ["choose_folder"])

    rt.set_view_state("loading", title="正在扫描曲库…",
                      hint="正在清点文件并分析频谱。", icon_name="wave",
                      action_text="停止扫描", action="stop_scan")
    app.processEvents()
    check("加载态：文案/图标/停止入口",
          rt.empty_state.isVisible()
          and rt.empty_state.title_label.text() == "正在扫描曲库…"
          and rt.empty_state.action_btn.text() == "停止扫描")
    rt.empty_state.action_btn.click()
    check("加载态操作入口发出 stop_scan",
          actions[-1] == "stop_scan")

    rt.set_view_state("error", title="无法打开文件夹",
                      hint="请重新选择。", icon_name="alert",
                      action_text="重新选择文件夹", action="choose_folder")
    app.processEvents()
    check("错误态：文案/图标/恢复入口",
          rt.empty_state.title_label.text() == "无法打开文件夹"
          and rt.empty_state.action_btn.text() == "重新选择文件夹")
    rt.empty_state.action_btn.click()
    check("错误态操作入口发出 choose_folder",
          actions[-1] == "choose_folder")

    rt.set_view_state("auto")
    rt.add_row(_item("a.flac"))
    app.processEvents()
    check("有数据时覆盖层隐藏", not rt.empty_state.isVisible())
    rt.close()


def test_shortcuts_and_toast_wiring(app: QApplication) -> None:
    print("3. 快捷键 / 快捷键帮助 / 主窗口 Toast 接线")
    QSettings().clear()
    win = MW.MainWindow()
    win.resize(1440, 900)
    win.show()
    app.processEvents()
    rt = win.result_table
    rt.set_view_state("auto")
    rt.edit_search.clear()
    for i in range(4):
        rt.add_row(_item(f"track{i}.flac"))
    app.processEvents()
    rt.table.selectRow(0)
    app.processEvents()
    rt.table.setFocus()
    app.processEvents()
    QTest.keyClick(rt.table, Qt.Key.Key_J)
    app.processEvents()
    row_j = rt.table.selectionModel().currentIndex().row()
    check("结果表聚焦时 J 下移选中行并同步 Inspector",
          row_j == 1 and win.inspector.current_item is not None
          and win.inspector.current_item.filename == "track1.flac",
          f"row={row_j}")
    QTest.keyClick(rt.table, Qt.Key.Key_K)
    app.processEvents()
    check("结果表聚焦时 K 上移选中行",
          rt.table.selectionModel().currentIndex().row() == 0)
    selected_before = rt.table.selectionModel().currentIndex().row()
    rt.edit_search.setFocus()
    app.processEvents()
    QTest.keyClick(rt.edit_search, Qt.Key.Key_J)
    app.processEvents()
    check("搜索框内按 J 不移动结果表选中行",
          rt.table.selectionModel().currentIndex().row() == selected_before)
    rt.edit_search.clear()
    rt.table.setFocus()
    app.processEvents()
    QTest.keyClick(rt.table, Qt.Key.Key_Return)
    app.processEvents()
    sizes = rt.splitter.sizes()
    check("结果表聚焦时 Enter 展开并聚焦 Inspector 详情",
          win.inspector.current_mode == "detail"
          and len(sizes) == 2 and sizes[1] >= 300
          and win.inspector._scroll.hasFocus(),
          f"sizes={sizes} focus={type(QApplication.focusWidget()).__name__}")

    calls = []
    orig_scan_select = win.scan.on_select_folder
    win.scan.on_select_folder = lambda: calls.append("select")
    try:
        ok = win.execute_action("new_scan")
    finally:
        win.scan.on_select_folder = orig_scan_select
    check("Ctrl+N 新建扫描只打开选择文件夹、不自动开始扫描",
          ok and calls == ["select"] and not win._scan_manager.is_running)

    dlg = ShortcutsDialog(win.action_registry)
    keys = [dlg.table.item(r, 0).text() for r in range(dlg.table.rowCount())]
    titles = [dlg.table.item(r, 1).text() for r in range(dlg.table.rowCount())]
    check("快捷键帮助页覆盖全局与上下文快捷键",
          "Ctrl+N" in keys and "Ctrl+`" in keys and "Ctrl+/" in keys
          and "J" in keys and "K" in keys and "Enter" in keys
          and any("快捷键帮助" in t for t in titles))
    dlg.close()

    opened = []
    orig_exec = MW.ShortcutsDialog.exec
    MW.ShortcutsDialog.exec = lambda self: opened.append(self.windowTitle()) or 0
    try:
        win._show_shortcut_help()
    finally:
        MW.ShortcutsDialog.exec = orig_exec
    check("快捷键帮助动作能打开帮助页",
          opened == ["快捷键帮助"], str(opened))

    # 安全模式 Toast + 撤销
    win.left_panel.chk_safe.setChecked(True)
    app.processEvents()
    check("安全模式切换触发可撤销 Toast",
          win.toast.isVisible() and "安全模式已开启" in win.toast.label.text()
          and win.toast.action_text == "撤销")
    win.toast.action_btn.click()
    app.processEvents()
    check("Toast「撤销」静默回滚安全模式且不弹反向 Toast",
          not win.left_panel.chk_safe.isChecked()
          and not win.toast.isVisible()
          and "安全模式已关闭" not in win.toast.label.text())
    # Toast 位于折叠日志条上方
    win.log_panel.btn_toggle.setChecked(False)
    app.processEvents()
    win.toast.show_message("状态提示", "info", 500)
    app.processEvents()
    check("Toast 定位避开折叠日志条",
          win.toast.y() + win.toast.height()
          <= win.height() - win.log_panel.occupied_height(),
          f"toast_bottom={win.toast.y() + win.toast.height()} "
          f"log_top={win.height() - win.log_panel.occupied_height()}")

    # 扫描设置保存 Toast + 撤销（沿用 P2d 弹层）
    lp = win.left_panel
    orig_r = lp.spin_threads.value()
    orig_s = lp.spin_seconds.value()
    orig_exec2 = MW.ScanSettingsDialog.exec

    def fake_accept(self):
        self.spin_threads.setValue(orig_r + 1)
        self.spin_seconds.setValue(60)
        self.chk_safe.setChecked(False)
        self.want_unlock = False
        return MW.ScanSettingsDialog.DialogCode.Accepted

    MW.ScanSettingsDialog.exec = fake_accept
    try:
        win.on_scan_settings()
    finally:
        MW.ScanSettingsDialog.exec = orig_exec2
    app.processEvents()
    check("保存扫描设置触发可撤销 Toast",
          win.toast.isVisible() and "扫描设置已更新" in win.toast.label.text()
          and win.toast.action_text == "撤销")
    win.toast.action_btn.click()
    app.processEvents()
    check("Toast「撤销」恢复扫描参数",
          lp.spin_threads.value() == orig_r
          and lp.spin_seconds.value() == orig_s)

    # 扫描态联动加载/空态（真实扫描开始时会先清空旧行）
    rt.clear_rows()
    lp.set_scanning(True)
    app.processEvents()
    check("进入扫描且有 0 行时显示加载态",
          rt.empty_state.isVisible()
          and rt.empty_state.title_label.text() == "正在扫描曲库…"
          and rt.empty_state.action_btn.text() == "停止扫描")
    lp.set_scanning(False)
    app.processEvents()
    check("扫描结束从加载态回到空态",
          rt.empty_state.title_label.text() == "还没有曲目")
    win.close()
    app.processEvents()


def test_settings_layout() -> None:
    print("4. 设置页分组卡片重排（字段与键不变）")
    values = {
        "threads": 8, "seconds": 30, "safe": False,
        "mark_true": "_真无损", "mark_fake": "_假无损", "position": "suffix",
        "check_updates": True, "ai_enabled": False,
        "ai_provider_type": "openai", "ai_base_url": "", "ai_model": "",
        "ai_api_key": "", "ai_vision": True, "ai_remember_local": True,
        "ai_max_tokens": 200000, "ai_batch_size": 25,
        "ai_vault_enabled": False, "vault_portable": False,
        "vault_crypto_ok": True,
    }
    dlg = SettingsDialog(values)
    dlg.show()
    QApplication.processEvents()
    scroll = dlg.findChild(QScrollArea, "SettingsScroll")
    groups = dlg.findChildren(QGroupBox)
    check("设置页使用滚动容器 + 全部组为 SettingsCard",
          scroll is not None and len(groups) == 5
          and all(g.property("class") == "SettingsCard" for g in groups),
          f"groups={len(groups)}")
    grid = scroll.widget().layout() if scroll is not None else None
    positions = []
    if isinstance(grid, QGridLayout) and len(groups) == 5:
        for g in groups:
            positions.append(grid.getItemPosition(grid.indexOf(g)))
    check("前两组并排、其余通栏卡片重排",
          len(positions) == 5
          and positions[0][:2] == (0, 0) and positions[1][:2] == (0, 1)
          and positions[2][:2] == (1, 0) and positions[2][3] == 2
          and positions[3][:2] == (2, 0) and positions[3][3] == 2
          and positions[4][:2] == (3, 0) and positions[4][3] == 2,
          str(positions))
    out = dlg.values()
    check("字段对象与 values() 键结构保持原样",
          out["threads"] == 8 and out["seconds"] == 30
          and "ai_provider_type" in out and "ai_vault_enabled" in out
          and hasattr(dlg, "spin_threads") and hasattr(dlg, "combo_ai_provider"))
    dlg.close()


def test_qss_and_contrast() -> None:
    print("5. QSS 钩子与 token 对比度")
    qss = render_qss()
    for sel in ("QPushButton[class=\"emptyAction\"]",
                "QPushButton[class=\"toastAction\"]",
                "QGroupBox[class=\"SettingsCard\"]",
                "QScrollArea#SettingsScroll",
                "QTableWidget#ShortcutsTable",
                "QDialog#ShortcutsDialog"):
        check(f"QSS 含 {sel}", sel in qss)
    check("模板无未替换占位符", "$" not in qss)
    for label, color in (("正文", TEXT_PRIMARY), ("次要文字", TEXT_SECONDARY)):
        ratio = _contrast(color, BG_CARD)
        check(f"{label}对卡片底 ≥ 4.5:1", ratio >= 4.5, f"{ratio:.2f}:1")
    for label, color in (("ok", SEM_OK), ("warn", SEM_WARN), ("bad", SEM_BAD)):
        ratio = _contrast(color, BG_CARD)
        check(f"语义色 {label} 对卡片底 ≥ 3:1", ratio >= 3.0, f"{ratio:.2f}:1")


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()
    test_motion_and_toast(app)
    test_states(app)
    test_shortcuts_and_toast_wiring(app)
    test_settings_layout()
    test_qss_and_contrast()
    QSettings().clear()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())