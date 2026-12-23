#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P2a 验收：图标完整性、工具栏收敛、左栏卡片化、进度/日志降噪。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QFrame  # noqa: E402

from main import load_stylesheet  # noqa: E402
from main_window import MainWindow  # noqa: E402
from widgets.left_panel import LeftPanel  # noqa: E402
from widgets.log_panel import LogPanel  # noqa: E402
from widgets.progress_bar import ProgressWidget  # noqa: E402
from widgets.result_table import ResultTable  # noqa: E402
from widgets.theme import icon, render_qss  # noqa: E402

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()

    print("1. 图标渲染完整性（修复裁剪）")
    for name in ("folder", "play", "wave", "grid", "shield", "note"):
        img = icon(name, "text_primary", 16).pixmap(16, 16).toImage()
        xs, ys = [], []
        for y in range(img.height()):
            for x in range(img.width()):
                if img.pixelColor(x, y).alpha() > 40:
                    xs.append(x)
                    ys.append(y)
        ok = bool(xs) and max(xs) >= 11 and max(ys) >= 11
        check(f"{name} 图标覆盖完整画布", ok,
              f"bbox=({min(xs) if xs else -1},{min(ys) if ys else -1},"
              f"{max(xs) if xs else -1},{max(ys) if ys else -1})")

    print("2. 结果表工具栏收敛")
    rt = ResultTable()
    rt.resize(1000, 600)
    rt.show()
    app.processEvents()
    check("工具栏收成单排（layout 仅工具栏 + 分栏）",
          rt.layout().count() == 2)
    check("「更多 ▾」为文字按钮且带菜单",
          rt.btn_more.text() == "更多 ▾" and rt.btn_more.menu() is rt.more_menu)
    acts = [a for a in rt.more_menu.actions() if not a.isSeparator()]
    check("「更多」菜单收纳 9 个次级动作（整理记录旧入口退役）",
          len(acts) == 9 and all(a.text() != "整理记录…" for a in acts),
          f"count={len(acts)}")
    check("次级按钮仍存在且已隐藏",
          all(not b.isVisible() for b in (
              rt.btn_export, rt.btn_rename, rt.btn_compare, rt.btn_dedupe,
              rt.btn_restore, rt.btn_tag_rename, rt.btn_playlist,
              rt.btn_undo_batch, rt.btn_change_report, rt.btn_receipts)))
    check("主操作按钮可见",
          all(b.isVisible() for b in (
              rt.btn_report, rt.btn_marks, rt.btn_organize,
              rt.btn_manifest, rt.btn_ai, rt.btn_more)))
    got = []
    rt.receipts_clicked.connect(lambda: got.append("receipts"))
    rt.btn_receipts.click()
    check("整理记录不在菜单，兼容按钮仍可触发既有信号",
          got == ["receipts"], str(got))
    rt.set_actions_enabled(True)
    act_export = next(a for a in acts if a.text() == "导出CSV")
    act_restore = next(a for a in acts if a.text() == "还原清除")
    check("菜单项启用态跟随按钮",
          act_export.isEnabled() and not act_restore.isEnabled()
          and rt.btn_report.isEnabled() and rt.btn_organize.isEnabled())
    rt.set_restore_enabled(True)
    check("set_restore_enabled 同步菜单项", act_restore.isEnabled())
    rt.set_actions_enabled(False)
    check("导出类禁用、常驻入口仍可用",
          not act_export.isEnabled() and rt.btn_marks.isEnabled())
    check("工具按钮类标记保留（toolbarPrimary 未被覆盖）",
          rt.btn_report.property("class") == "toolbarPrimary"
          and rt.btn_marks.property("class") == "toolbar")
    rt.close()

    print("3. 左栏卡片化与控件统一")
    lp = LeftPanel()
    lp.resize(220, 700)
    lp.show()
    app.processEvents()
    cards = [f for f in lp.findChildren(QFrame)
             if f.property("class") == "SidebarCard"]
    check("来源 / 扫描设置分为两张 SidebarCard", len(cards) == 2)
    check("原有对象与文案保留",
          lp.btn_start.objectName() == "StartButton"
          and lp.btn_select.text() == "选择文件夹"
          and lp.btn_recent.text() == "最近 ▾"
          and lp.btn_unlock.property("class") == "ghost"
          and lp.btn_guide.property("class") == "ghost")
    check("扫描参数收进弹层入口并显示摘要",
          lp.btn_scan_settings.isVisible()
          and lp.lbl_scan_summary.text() == "8 线程 · 30 秒 · 安全模式关"
          and all(not w.isVisible() for w in (
              lp.spin_threads, lp.spin_seconds, lp.chk_safe,
              lp.btn_unlock, lp.safe_label)))
    check("参数属性仍可读写",
          lp.thread_count == 8 and lp.analyze_seconds == 30)
    lp.set_scanning(True)
    check("扫描锁定逻辑未变",
          not lp.btn_select.isEnabled() and lp.btn_stop.isEnabled()
          and not lp.btn_scan_settings.isEnabled())
    lp.close()

    print("4. 进度区降噪")
    pw = ProgressWidget()
    pw.resize(600, 80)
    pw.show()
    app.processEvents()
    pw.set_progress(1, 5)
    check("进行中：外部百分比 + active 状态",
          pw.percent_label.text() == "20% (1/5)"
          and pw.bar.property("state") == "active"
          and not pw.bar.isTextVisible() and pw.bar.height() == 6)
    pw.set_progress(5, 5)
    check("完成后：done 状态（中性绿细条）",
          pw.percent_label.text() == "100% (5/5)"
          and pw.bar.property("state") == "done")
    pw.set_current_file("歌曲.flac")
    check("当前文件展示保留", "歌曲.flac" in pw.current_label.toolTip())
    pw.reset()
    check("reset 回到待命",
          pw.percent_label.text() == "待命"
          and pw.bar.property("state") == "idle"
          and pw.current_label.text() == "当前: —")
    pw.close()

    print("5. 日志抽屉降噪")
    lg = LogPanel()
    lg.resize(900, 180)
    lg.show()
    app.processEvents()
    check("默认折叠：正文隐藏、最近一条可见",
          not lg.btn_toggle.isChecked() and not lg.view.isVisible()
          and lg.lbl_last.isVisible())
    lg.log("扫描完成：共 4 首")
    check("日志仍写入正文并更新折叠摘要",
          "扫描完成" in lg.view.toPlainText()
          and lg.lbl_last.text() == "扫描完成：共 4 首")
    lg.btn_toggle.setChecked(True)
    app.processEvents()
    check("展开后显示正文并隐藏摘要",
          lg.view.isVisible() and not lg.lbl_last.isVisible()
          and lg.btn_toggle.text() == "▾ 日志")
    lg.log_error("示例错误")
    check("log_error 仍写入日志", "示例错误" in lg.view.toPlainText())
    lg.btn_toggle.setChecked(False)
    lg.btn_clear.click()
    check("清空后摘要恢复占位",
          lg.view.toPlainText() == "" and lg.lbl_last.text() == "暂无日志")
    lg.close()

    print("6. 主窗口接线与 QSS 钩子")
    win = MainWindow()
    win.resize(1280, 800)
    win.show()
    app.processEvents()
    check("顶栏按钮分级",
          win.btn_workbench.property("class") == "headerPrimary"
          and win.btn_cockpit.property("class") == "headerBtn"
          and not win.btn_cockpit.isVisible()
          and win.btn_settings.property("class") == "headerBtn")
    check("主窗口日志默认折叠且不占高度",
          not win.log_panel.view.isVisible()
          and win.log_panel.height() < 90,
          f"height={win.log_panel.height()}")
    check("主窗口工具栏无第二排残留控件",
          win.result_table.btn_more.isVisible()
          and win.result_table.btn_report.isVisible())
    win.close()
    app.processEvents()

    qss = render_qss()
    for sel in ('QFrame[class="SidebarCard"]',
                'QPushButton[class="toolbarPrimary"]',
                'QPushButton[class="headerPrimary"]',
                'QCheckBox::indicator',
                'QProgressBar#ProgressBar[state="done"]::chunk',
                '#LogPanel', '#MoreActionsButton'):
        check(f"QSS 含 {sel}", sel in qss)

    QSettings().clear()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())