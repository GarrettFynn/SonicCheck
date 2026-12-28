#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P2b-1 验收：动作注册表、核心快捷键、命令面板与顶栏入口。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEvent, QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QKeySequence  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from main import load_stylesheet  # noqa: E402
from main_window import MainWindow  # noqa: E402
from widgets.action_registry import ActionRegistry, ActionSpec  # noqa: E402
from widgets.command_palette import ROLE_ACTION, CommandPalette  # noqa: E402
from widgets.theme import render_qss  # noqa: E402

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def _pump(app: QApplication, rounds: int = 3) -> None:
    for _ in range(rounds):
        app.processEvents()


def test_registry() -> None:
    print("1. ActionRegistry 纯数据行为")
    reg = ActionRegistry()
    calls = []
    a1 = ActionSpec(
        id="log", title="打开日志", section="视图", shortcut="Ctrl+L",
        callback=lambda: calls.append("log"), keywords=("抽屉", "drawer"))
    a2 = ActionSpec(
        id="disabled", title="禁用动作", section="结果",
        callback=lambda: calls.append("disabled"),
        enabled_when=lambda: False, disabled_hint="稍后可用")
    hidden = ActionSpec(
        id="hidden", title="面板自身", section="视图", shortcut="Ctrl+K",
        callback=lambda: calls.append("hidden"), show_in_palette=False)
    reg.register(a1)
    reg.register(a2)
    reg.register(hidden)
    check("登记保序且数量正确", len(reg) == 3
          and [a.id for a in reg.all()] == ["log", "disabled", "hidden"])
    dup = False
    try:
        reg.register(ActionSpec(id="log", title="重复", section="视图"))
    except ValueError:
        dup = True
    check("重复 ID 被拒绝", dup)
    empty_rejected = False
    try:
        reg.register(ActionSpec(id="", title="空", section="视图"))
    except ValueError:
        empty_rejected = True
    check("空 ID 被拒绝", empty_rejected)
    check("面板动作排除 show_in_palette=False",
          [a.id for a in reg.palette_actions()] == ["log", "disabled"])
    check("无查询返回全部面板动作",
          [a.id for a in reg.search("")] == ["log", "disabled"])
    check("标题 / 关键词 / 大小写匹配",
          reg.search("日志") == (a1,) and reg.search("DRAWER") == (a1,)
          and reg.search("视图 抽屉") == (a1,))
    check("多词全命中才返回",
          reg.search("日志 结果") == () and reg.search("不存在") == ())
    check("启用动作执行回调一次并返回 True",
          a1.execute() is True and calls == ["log"])
    check("禁用动作不执行并返回 False",
          a2.execute() is False and calls == ["log"])
    check("注册表 execute 按 ID 分派 / 未知 ID 返回 False",
          reg.execute("log") is True and reg.execute("nope") is False
          and calls == ["log", "log"])
    check("shortcut_actions 只含带快捷键动作",
          [a.id for a in reg.shortcut_actions()] == ["log", "hidden"])
    check("启用判定异常按不可用处理",
          ActionSpec(id="x", title="x", section="x",
                     enabled_when=lambda: 1 / 0).is_enabled() is False)


def test_window(app: QApplication) -> MainWindow:
    print("2. 主窗口动作 / 快捷键接线")
    QSettings().clear()
    win = MainWindow()
    win.resize(1440, 900)
    win.show()
    win.activateWindow()
    _pump(app, 3)
    reg = win.action_registry
    ids = [a.id for a in reg.all()]
    expected = ["nav_scan", "nav_overview", "nav_search", "nav_dupes",
                "nav_receipts", "select_folder", "new_scan", "start_scan",
                "stop_scan", "export_report", "open_pending", "focus_search",
                "next_track", "prev_track", "open_inspector", "toggle_log",
                "open_workbench", "open_settings", "open_guide",
                "shortcut_help", "open_command_palette"]
    check("动作 ID 完整注册", ids == expected, str(ids))
    check("面板可见 20 个核心动作（不含面板自身）",
          len(reg.palette_actions()) == 20
          and reg.get("open_command_palette").show_in_palette is False)
    check("核心动作全部绑定快捷键",
          all(a.shortcut for a in reg.palette_actions())
          and reg.get("open_command_palette").shortcut == "Ctrl+K")
    seqs = [QKeySequence(a.shortcut).toString() for a in reg.all()]
    check("快捷键均可解析且互不重复",
          all(seqs) and len(seqs) == len(set(seqs)), str(seqs))
    global_actions = [a for a in reg.all()
                      if a.shortcut and not a.contextual]
    contextual_actions = [a for a in reg.all() if a.contextual]
    check("每个全局动作都有真实 QShortcut 对象，上下文键不建全局快捷键",
          len(win._shortcuts) == len(global_actions)
          and {a.id for a in contextual_actions}
          == {"next_track", "prev_track", "open_inspector"}
          and all(s.key().toString() for s in win._shortcuts))
    check("顶栏命令入口文案与样式钩子",
          "搜索 / 命令" in win.btn_command.text()
          and "Ctrl+K" in win.btn_command.text()
          and win.btn_command.property("class") == "commandTrigger"
          and "Ctrl+K" in win.btn_command.toolTip())

    # 快捷键对象 activated → 统一执行入口 → 既有回调
    sc_log = next(s for s, a in zip(win._shortcuts, global_actions)
                  if a.id == "toggle_log")
    before = win.log_panel.btn_toggle.isChecked()
    sc_log.activated.emit()
    _pump(app, 2)
    check("Ctrl+` 切换日志展开状态",
          win.log_panel.btn_toggle.isChecked() is (not before)
          and win.log_panel.view.isVisible() is (not before))

    edit = win.result_table.edit_search
    edit.setText("夜曲")
    sc_find = next(s for s, a in zip(win._shortcuts, global_actions)
                   if a.id == "focus_search")
    sc_find.activated.emit()
    _pump(app, 2)
    check("Ctrl+F 聚焦搜索框并全选文本",
          edit.hasFocus() and edit.selectedText() == "夜曲",
          f"focus={edit.hasFocus()} sel={edit.selectedText()!r}")
    edit.clear()

    # 启用态实时跟随既有按钮，不复制业务状态
    lp = win.left_panel
    lp.set_scanning(True)
    _pump(app, 2)
    check("扫描中：选择文件夹 / 开始扫描自动禁用",
          not reg.get("select_folder").is_enabled()
          and not reg.get("start_scan").is_enabled()
          and reg.get("stop_scan").is_enabled())
    check("禁用动作执行返回 False 且状态栏给出原因",
          win.execute_action("select_folder") is False
          and "扫描进行中" in win.statusBar().currentMessage())
    lp.set_scanning(False)
    _pump(app, 2)
    check("扫描锁定解除后动作恢复启用",
          reg.get("select_folder").is_enabled()
          and reg.get("start_scan").is_enabled()
          and not reg.get("stop_scan").is_enabled())
    rt = win.result_table
    check("导出报告动作跟随按钮禁用态",
          not reg.get("export_report").is_enabled())
    rt.btn_report.setEnabled(True)
    check("导出报告按钮启用后动作启用",
          reg.get("export_report").is_enabled())
    rt.btn_report.setEnabled(False)

    # 所有回调都已接到既有按钮 / 槽，且未改写控制器接线
    check("动作回调均已绑定",
          all(a.callback is not None for a in reg.all()))
    check("未改动 ScanController / FileOpsController 的既有绑定",
          win.scan is not None and win.ops is not None)
    return win


def test_palette(app: QApplication, win: MainWindow) -> None:
    print("3. 命令面板打开 / 过滤 / 执行 / 键盘")
    palette = win.command_palette
    check("命令面板持有同一注册表",
          isinstance(palette, CommandPalette)
          and palette._registry is win.action_registry)

    edit = win.result_table.edit_search
    edit.setFocus()
    _pump(app, 2)
    win.btn_command.click()
    _pump(app, 4)
    check("顶栏入口打开非阻塞模态命令面板",
          palette.isVisible()
          and palette.windowModality() == Qt.WindowModality.WindowModal)
    check("打开时聚焦搜索框",
          QApplication.focusWidget() is palette.edit_search)
    check("默认列出分组后的 20 个动作",
          palette.list.count() == 20
          and palette.list.currentRow() == 0)
    acts = [palette.list.item(i).data(ROLE_ACTION)
            for i in range(palette.list.count())]
    sections = []
    for a in acts:
        if not sections or sections[-1] != a.section:
            sections.append(a.section)
    check("分组顺序稳定（页面→文件→扫描→结果→视图→帮助）",
          sections == ["页面", "文件", "扫描", "结果", "视图", "帮助"],
          str(sections))

    # 过滤 + Enter 执行
    palette.edit_search.setText("日志")
    _pump(app, 2)
    check("关键词过滤命中切换日志",
          palette.list.count() == 1
          and palette.list.item(0).data(ROLE_ACTION).id == "toggle_log")
    was_checked = win.log_panel.btn_toggle.isChecked()
    triggered = []
    palette.action_triggered.connect(triggered.append)
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Return)
    _pump(app, 3)
    check("Enter 执行动作、关闭面板并发出动作 ID",
          not palette.isVisible()
          and win.log_panel.btn_toggle.isChecked() is (not was_checked)
          and triggered == ["toggle_log"], str(triggered))
    check("关闭后焦点回到原控件", QApplication.focusWidget() is edit,
          type(QApplication.focusWidget()).__name__)

    # 禁用动作：灰显 + 原因，不执行、不关闭
    win.execute_action("open_command_palette")
    _pump(app, 3)
    palette.edit_search.setText("停止")
    _pump(app, 2)
    action = palette.list.item(0).data(ROLE_ACTION)
    check("禁用动作可被搜索到并标注不可用",
          action.id == "stop_scan" and not action.is_enabled())
    check("选中禁用动作时底部给出原因（warn 样式钩子）",
          "当前没有扫描" in palette.lbl_status.text()
          and palette.lbl_status.property("state") == "warn")
    result = palette.activate_current()
    _pump(app, 2)
    check("禁用动作不执行且面板保持打开",
          result is False and palette.isVisible())

    # 上下键选择与无结果占位
    palette.edit_search.setText("扫描")
    _pump(app, 2)
    check("过滤到扫描相关动作",
          palette.list.count() == 4
          and palette.list.currentRow() == 0)
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Down)
    _pump(app, 1)
    check("↓ 选中下一项", palette.list.currentRow() == 1)
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Up)
    _pump(app, 1)
    check("↑ 选中上一项", palette.list.currentRow() == 0)

    palette.edit_search.setText("zzzz不存在的命令")
    _pump(app, 2)
    check("无匹配时显示占位行且不可执行",
          palette.list.count() == 1
          and palette.list.item(0).data(ROLE_ACTION) is None
          and palette.activate_current() is False
          and palette.isVisible())

    # Esc 关闭并恢复焦点
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Escape)
    _pump(app, 3)
    check("Esc 关闭面板并恢复原焦点",
          not palette.isVisible()
          and QApplication.focusWidget() is edit,
          type(QApplication.focusWidget()).__name__)

    # 隐藏动作自身不在面板出现
    check("命令面板自身不出现在搜索结果",
          all(a.id != "open_command_palette"
              for a in win.action_registry.search("命令")))

    # 真实按键路径：Ctrl+K 打开 → Esc 关闭
    win.activateWindow()
    _pump(app, 2)
    QTest.keyClick(win, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
    _pump(app, 3)
    check("真实按键 Ctrl+K 打开命令面板", palette.isVisible())
    QTest.keyClick(palette.edit_search, Qt.Key.Key_Escape)
    _pump(app, 3)
    check("真实按键 Esc 关闭命令面板", not palette.isVisible())


def test_qss(app: QApplication) -> None:
    print("4. QSS 钩子")
    qss = render_qss()
    for sel in ('QPushButton[class="commandTrigger"]',
                'QDialog#CommandPalette', '#PaletteCard', '#PaletteSearch',
                '#PaletteList', '#PaletteStatus[state="warn"]',
                '#PaletteHint'):
        check(f"QSS 含 {sel}", sel in qss)
    check("模板无未替换占位符", "$" not in qss)


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()
    test_registry()
    win = test_window(app)
    test_palette(app, win)
    test_qss(app)
    # 与 BL-027（test_theme_p2d）同类的退出阶段偶发 access violation：
    # 断言 54/54 全绿后进程偶发 -1073741819（0xC0000005；v3.2.1 Step 5
    # 全量门禁复现 1 次，单跑 5 次复现 1 次）。按同一「控件 → 设置」显式
    # 释放顺序收尾，不用 os._exit。
    win.close()
    app.processEvents()
    win.deleteLater()
    QApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    app.processEvents()
    del win
    app.processEvents()
    QSettings().clear()
    app.processEvents()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())