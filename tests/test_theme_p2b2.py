#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P2b-2 验收：单壳合壳（左导航 + 工作台嵌入 + 曲库切换器）。

只验证视图与导航行为；不触碰控制器信号接线，不搬迁对话框。
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from main import load_stylesheet  # noqa: E402
from main_window import MainWindow  # noqa: E402
from widgets.command_palette import ROLE_ACTION  # noqa: E402
from widgets.nav_rail import NAV_ITEMS, NavRail  # noqa: E402
from widgets.theme import render_qss  # noqa: E402
from widgets.workbench_window import WorkbenchWindow  # noqa: E402

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def _pump(app: QApplication, rounds: int = 4) -> None:
    for _ in range(rounds):
        app.processEvents()


def _new_dir(prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


def _x_in_win(widget, win) -> int:
    return widget.mapTo(win, QPoint(0, 0)).x()


def test_shell_structure(app: QApplication, win: MainWindow,
                         root1: Path) -> None:
    print("1. 单壳结构 / 左导航 / 顶栏曲库切换器")
    check("MainWindow 持有 NavRail / QStackedWidget / 两个页面",
          isinstance(win.nav_rail, NavRail)
          and win.page_stack.currentWidget() is win.scan_page
          and win.page_stack.count() == 2
          and win.page_stack.widget(1) is win.workbench_page)
    labels = [b.text() for b in win.nav_rail.buttons.values()]
    check("左导航五项文案与顺序固定",
          labels == ["扫描鉴定", "总览", "跨库查歌", "跨库查重", "整理记录"]
          and [k for k, _, _ in NAV_ITEMS]
          == ["scan", "overview", "search", "dupes", "receipts"])
    check("初始高亮扫描鉴定、宽度固定 148",
          win.nav_rail.active_key() == "scan"
          and win.nav_rail.minimumWidth() == 148
          and win.nav_rail.maximumWidth() == 148)
    check("扫描页控件保持原对象并可见",
          win.left_panel.isVisible() and win.result_table.isVisible()
          and win.inspector.isVisible())
    check("初始未创建 WorkbenchWindow（懒创建）",
          win.ops._workbench is None
          and len(win.findChildren(WorkbenchWindow)) == 0)
    check("顶栏存在曲库切换器且初始为未选择",
          win.btn_library.objectName() == "LibrarySwitcher"
          and win.btn_library.property("class") == "librarySwitcher"
          and win.btn_library.text() == "未选择曲库 ▾"
          and win.btn_library.menu() is win.library_menu)
    check("左导航/曲库切换器无内联样式",
          not win.nav_rail.styleSheet()
          and all(not b.styleSheet() for b in win.nav_rail.buttons.values())
          and not win.btn_library.styleSheet())

    win.set_folder(str(root1))
    _pump(app)
    check("选择曲库后切换器显示目录名（长名省略）与完整路径提示",
          win.btn_library.text() != "未选择曲库 ▾"
          and root1.name[:4] in win.btn_library.text()
          and win.btn_library.text().endswith("▾")
          and str(root1) in win.btn_library.toolTip(),
          win.btn_library.text())

    win._rebuild_library_menu()
    acts = [a for a in win.library_menu.actions() if not a.isSeparator()]
    check("曲库菜单列出最近曲库并勾选当前项",
          len(acts) == 2
          and acts[0].text() == root1.name
          and acts[0].isCheckable() and acts[0].isChecked()
          and acts[-1].text() == "选择文件夹…",
          str([a.text() for a in acts]))

    # 两档分辨率：顶栏按钮不截断、不重叠、曲库切换器不挤压右侧动作
    for width, height in ((1440, 900), (1280, 800)):
        win.resize(width, height)
        _pump(app)
        header_children = (win.btn_command, win.btn_workbench,
                           win.btn_cockpit, win.btn_settings,
                           win.btn_library)
        within = all(
            _x_in_win(w, win) >= 0
            and _x_in_win(w, win) + w.width() <= win.width()
            for w in header_children)
        no_overlap = (
            _x_in_win(win.btn_library, win) + win.btn_library.width()
            < _x_in_win(win.btn_command, win)
            and _x_in_win(win.btn_command, win) + win.btn_command.width()
            <= _x_in_win(win.btn_workbench, win))
        not_clipped = all(
            w.width() >= w.sizeHint().width()
            for w in (win.btn_command, win.btn_workbench, win.btn_cockpit,
                      win.btn_settings))
        check(f"{width}×{height} 顶栏完整无重叠",
              within and no_overlap and not_clipped,
              f"lib_x={_x_in_win(win.btn_library, win)} "
              f"cmd_x={_x_in_win(win.btn_command, win)} "
              f"settings_right="
              f"{_x_in_win(win.btn_settings, win) + win.btn_settings.width()}")


def test_navigation(app: QApplication, win: MainWindow) -> None:
    print("2. 左导航 / 工作台标签 / 顶栏入口联动")
    win.resize(1440, 900)
    _pump(app)
    win.nav_rail.buttons["overview"].click()
    _pump(app)
    wb = win.ops._workbench
    check("点击左导航「总览」懒创建唯一 WorkbenchWindow 并嵌入主壳",
          isinstance(wb, WorkbenchWindow)
          and wb.parentWidget() is win.workbench_page
          and win.page_stack.currentWidget() is win.workbench_page
          and wb.isVisible()
          and len(win.findChildren(WorkbenchWindow)) == 1
          and win.workbench_page.layout().count() == 1
          and win.workbench_page.layout().itemAt(0).widget() is wb)
    check("工作台页高亮总览且扫描页隐藏",
          win.nav_rail.active_key() == "overview"
          and wb.tabs.currentIndex() == 0
          and not win.left_panel.isVisible()
          and not win.result_table.isVisible())

    for key, idx in (("search", 1), ("dupes", 2), ("receipts", 3),
                     ("overview", 0)):
        win.nav_rail.buttons[key].click()
        _pump(app, 3)
        check(f"左导航 {key} -> 复用同一工作台实例并切到标签 {idx}",
              win.ops._workbench is wb
              and len(win.findChildren(WorkbenchWindow)) == 1
              and win.page_stack.currentWidget() is win.workbench_page
              and wb.tabs.currentIndex() == idx
              and win.nav_rail.active_key() == key)

    wb.tabs.setCurrentIndex(2)
    _pump(app, 2)
    check("工作台内部切标签同步左导航高亮",
          win.nav_rail.active_key() == "dupes")
    wb.tabs.setCurrentIndex(0)
    _pump(app, 2)
    wb.health_panel.btn_cross_dup.click()
    _pump(app, 3)
    check("健康卡「跨库查重」下钻后左导航同步到查重",
          wb.tabs.currentIndex() == 2
          and win.nav_rail.active_key() == "dupes")

    win.nav_rail.buttons["scan"].click()
    _pump(app, 3)
    check("左导航「扫描鉴定」切回扫描页且不销毁工作台",
          win.page_stack.currentWidget() is win.scan_page
          and win.nav_rail.active_key() == "scan"
          and win.left_panel.isVisible()
          and win.result_table.isVisible()
          and not wb.isVisible()
          and win.ops._workbench is wb)

    win.btn_workbench.click()
    _pump(app, 4)
    check("顶栏「工作台」按钮回到工作台页并保留上次标签",
          win.page_stack.currentWidget() is win.workbench_page
          and wb.isVisible()
          and wb.tabs.currentIndex() == 2
          and win.nav_rail.active_key() == "dupes"
          and win.ops._workbench is wb)

    win.nav_rail.buttons["scan"].click()
    _pump(app, 2)
    win.on_workbench()
    _pump(app, 4)
    check("控制器直接调用 on_workbench 也会切到单壳工作台页",
          win.page_stack.currentWidget() is win.workbench_page
          and wb.isVisible()
          and win.nav_rail.active_key() == "dupes")

    wb.close()
    _pump(app, 3)
    check("关闭工作台只隐藏自己，主窗口仍显示",
          not wb.isVisible() and win.isVisible())
    win.on_workbench()
    _pump(app, 4)
    check("关闭后可再次打开同一工作台实例",
          wb.isVisible()
          and win.page_stack.currentWidget() is win.workbench_page
          and len(win.findChildren(WorkbenchWindow)) == 1)


def test_library_switch(app: QApplication, win: MainWindow,
                        root1: Path) -> None:
    print("3. 顶栏曲库切换器菜单切换")
    root2 = _new_dir("soniccheck_shell_lib2_")
    try:
        win.set_folder(str(root2))
        _pump(app, 3)
        check("切库后切换器文本/提示同步新曲库",
              win.btn_library.text() != "未选择曲库 ▾"
              and root2.name[:4] in win.btn_library.text()
              and str(root2) in win.btn_library.toolTip())
        win._rebuild_library_menu()
        acts = [a for a in win.library_menu.actions() if not a.isSeparator()]
        check("最近曲库按最近使用排序且只勾选当前",
              [a.text() for a in acts[:2]]
              == [root2.name, root1.name]
              and acts[0].isChecked() and not acts[1].isChecked(),
              str([(a.text(), a.isChecked()) for a in acts[:2]]))
        check("菜单项 tooltip 存完整路径",
              acts[0].toolTip() == str(root2)
              and acts[1].toolTip() == str(root1))
        # 触发最近曲库项：走既有 set_folder，不新建壳/不丢工作台
        wb_before = win.ops._workbench
        acts[1].trigger()
        _pump(app, 4)
        check("从曲库菜单切换回上一曲库",
              win._current_folder == str(root1)
              and root1.name[:4] in win.btn_library.text()
              and str(root1) in win.btn_library.toolTip()
              and win.ops._workbench is wb_before)
    finally:
        shutil.rmtree(root2, ignore_errors=True)


def test_actions_and_palette(app: QApplication, win: MainWindow) -> None:
    print("4. 页面动作 / 快捷键 / 命令面板可搜")
    reg = win.action_registry
    nav_ids = ["nav_scan", "nav_overview", "nav_search", "nav_dupes",
               "nav_receipts"]
    specs = [reg.get(i) for i in nav_ids]
    check("五个页面动作登记在「页面」分组并带 Ctrl+1..5",
          all(s is not None and s.section == "页面" for s in specs)
          and [s.shortcut for s in specs]
          == ["Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+4", "Ctrl+5"]
          and all(s.callback is not None for s in specs))
    check("命令面板可搜到页面动作",
          reg.search("跨库查重")[0].id == "nav_dupes"
          and reg.search("整理记录")[0].id == "nav_receipts"
          and any(a.id == "nav_scan" for a in reg.search("扫描鉴定"))
          and any(a.id == "nav_overview" for a in reg.search("总览")))
    check("页面动作全部出现在面板动作集",
          all(i in [a.id for a in reg.palette_actions()] for i in nav_ids))

    checks = [
        ("nav_scan", "scan", None),
        ("nav_overview", "overview", 0),
        ("nav_search", "search", 1),
        ("nav_dupes", "dupes", 2),
        ("nav_receipts", "receipts", 3),
    ]
    for action_id, key, idx in checks:
        ok = win.execute_action(action_id)
        _pump(app, 3)
        wb = win.ops._workbench
        if idx is None:
            passed = (ok and win.page_stack.currentWidget() is win.scan_page
                      and win.nav_rail.active_key() == "scan")
        else:
            passed = (ok and wb is not None
                      and win.page_stack.currentWidget() is win.workbench_page
                      and wb.isVisible()
                      and wb.tabs.currentIndex() == idx
                      and win.nav_rail.active_key() == key)
        check(f"执行动作 {action_id} 跳到对应页面", passed)
    check("多次页面动作后仍只有一个 WorkbenchWindow",
          len(win.findChildren(WorkbenchWindow)) == 1)

    # 真实快捷键 Ctrl+4 走 QShortcut -> execute_action
    win.activateWindow()
    _pump(app, 2)
    QTest.keyClick(win, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
    _pump(app, 4)
    wb = win.ops._workbench
    check("真实按键 Ctrl+4 切到「跨库查重」",
          win.page_stack.currentWidget() is win.workbench_page
          and wb.isVisible() and wb.tabs.currentIndex() == 2
          and win.nav_rail.active_key() == "dupes")

    # 命令面板过滤并执行页面动作
    win.execute_action("nav_scan")
    _pump(app, 2)
    win.execute_action("open_command_palette")
    _pump(app, 3)
    palette = win.command_palette
    palette.edit_search.setText("跨库查重")
    _pump(app, 2)
    check("命令面板过滤命中跨库查重页面动作",
          palette.list.count() == 1
          and palette.list.item(0).data(ROLE_ACTION).id == "nav_dupes")
    palette.edit_search.setText("整理记录")
    _pump(app, 2)
    first = palette.list.item(0).data(ROLE_ACTION)
    # 通过 Enter 执行当前命中项，验证走通面板 -> 主壳切页
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Return)
    _pump(app, 4)
    check("命令面板 Enter 跳转到「整理记录」",
          first is not None and first.id == "nav_receipts"
          and win.page_stack.currentWidget() is win.workbench_page
          and win.ops._workbench.tabs.currentIndex() == 3
          and win.nav_rail.active_key() == "receipts",
          f"item={getattr(first, 'id', None)}")


def test_qss_and_standalone(app: QApplication) -> None:
    print("5. QSS 钩子与 WorkbenchWindow 独立兼容")
    qss = render_qss()
    for sel in ("#NavRail", 'QPushButton[class="navItem"]',
                'QPushButton[class="navItem"]:checked',
                'QToolButton[class="librarySwitcher"]',
                "#WorkbenchPage", "#WorkbenchWindow"):
        check(f"QSS 含 {sel}", sel in qss)
    check("模板无未替换占位符", "$" not in qss)

    wb = WorkbenchWindow()
    try:
        wb.resize(1320, 820)
        wb.show()
        _pump(app, 3)
        labels = [wb.tabs.tabText(i) for i in range(wb.tabs.count())]
        check("独立使用仍可显示（无父壳时保留窗口尺寸兼容）",
              wb.isWindow() and wb.isVisible()
              and wb._embedded is False
              and labels == ["总览", "跨库查歌", "跨库查重", "整理记录"]
              and wb.minimumWidth() == 1040 and wb.minimumHeight() == 640)
        wb.close()
        _pump(app, 2)
        check("独立使用关闭行为不变", not wb.isVisible())
    finally:
        wb.close()


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()
    root1 = _new_dir("soniccheck_shell_lib1_")
    win = MainWindow()
    try:
        win.resize(1440, 900)
        win.show()
        _pump(app, 4)
        test_shell_structure(app, win, root1)
        test_navigation(app, win)
        test_library_switch(app, win, root1)
        test_actions_and_palette(app, win)
        test_qss_and_standalone(app)
    finally:
        win.close()
        _pump(app, 2)
        shutil.rmtree(root1, ignore_errors=True)
        QSettings().clear()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())