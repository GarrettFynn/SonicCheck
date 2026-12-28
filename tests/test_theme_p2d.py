#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P2d 验收：顶栏入口收口、扫描设置弹层与旧入口兼容。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEvent, QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import main_window as MW  # noqa: E402
from main import load_stylesheet  # noqa: E402
from widgets.left_panel import LeftPanel  # noqa: E402
from widgets.scan_settings_dialog import ScanSettingsDialog  # noqa: E402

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
    app = QApplication.instance() or QApplication(sys.argv)
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    QSettings().clear()
    load_stylesheet(app)

    print("1. 左栏精简与扫描设置入口")
    lp = LeftPanel()
    lp.resize(220, 700)
    lp.show()
    app.processEvents()
    check("左栏摘要显示当前扫描参数",
          lp.lbl_scan_summary.text() == "8 线程 · 30 秒 · 安全模式关",
          lp.lbl_scan_summary.text())
    check("扫描设置按钮可见且带图标",
          lp.btn_scan_settings.isVisible()
          and lp.btn_scan_settings.text() == "调整扫描设置…")
    check("旧参数控件隐藏但对象仍可读写",
          all(not w.isVisible() for w in (
              lp.spin_threads, lp.spin_seconds, lp.chk_safe,
              lp.btn_unlock, lp.safe_label))
          and lp.spin_threads.value() == 8 and lp.spin_seconds.value() == 30)
    summary_events = []
    lp.scan_settings_clicked.connect(lambda: summary_events.append("settings"))
    lp.btn_scan_settings.click()
    check("入口点击发出 scan_settings_clicked", summary_events == ["settings"])
    unlock_events = []
    lp.unlock_clicked.connect(lambda: unlock_events.append("unlock"))
    lp.btn_unlock.click()
    check("隐藏格式解锁按钮仍兼容转发 unlock_clicked",
          unlock_events == ["unlock"])
    lp.spin_threads.setValue(12)
    lp.spin_seconds.setValue(45)
    lp.chk_safe.setChecked(True)
    check("旧控件变更同步刷新摘要",
          lp.lbl_scan_summary.text() == "12 线程 · 45 秒 · 安全模式开",
          lp.lbl_scan_summary.text())
    lp.set_scanning(True)
    check("扫描中锁定扫描设置入口",
          not lp.btn_scan_settings.isEnabled()
          and not lp.spin_threads.isEnabled())
    lp.set_scanning(False)
    check("扫描结束恢复扫描设置入口", lp.btn_scan_settings.isEnabled())
    lp.close()

    print("2. 扫描设置弹层字段与解锁入口")
    dlg = ScanSettingsDialog({"threads": 10, "seconds": 60, "safe": True})
    check("字段范围/后缀与 SettingsDialog 扫描组一致",
          (dlg.spin_threads.minimum(), dlg.spin_threads.maximum()) == (1, 16)
          and (dlg.spin_seconds.minimum(), dlg.spin_seconds.maximum()) == (5, 120)
          and dlg.spin_seconds.suffix() == " 秒")
    check("初值读入且 values 键名一致",
          dlg.values() == {"threads": 10, "seconds": 60, "safe": True},
          str(dlg.values()))
    check("弹层含格式解锁按钮且为 ghost 样式",
          dlg.btn_unlock.text() == "格式解锁…"
          and dlg.btn_unlock.property("class") == "ghost")
    unlock_signals = []
    dlg.unlock_requested.connect(lambda: unlock_signals.append("unlock"))
    dlg.btn_unlock.click()
    check("点击格式解锁请求关闭弹层并标记解锁",
          dlg.want_unlock and unlock_signals == ["unlock"])
    dlg2 = ScanSettingsDialog({"threads": 8, "seconds": 30, "safe": False})
    check("默认值兜底", dlg2.values() == {"threads": 8, "seconds": 30,
                                          "safe": False})
    dlg.deleteLater()
    dlg2.deleteLater()

    print("3. 主窗口接线 / QSettings 持久化 / 取消分支")
    win = MW.MainWindow()
    win.resize(1440, 900)
    win.show()
    app.processEvents()
    lp = win.left_panel
    orig_exec = MW.ScanSettingsDialog.exec

    def fake_accept(self):
        self.spin_threads.setValue(12)
        self.spin_seconds.setValue(45)
        self.chk_safe.setChecked(True)
        self.want_unlock = False
        return MW.ScanSettingsDialog.DialogCode.Accepted

    MW.ScanSettingsDialog.exec = fake_accept
    try:
        win.on_scan_settings()
    finally:
        MW.ScanSettingsDialog.exec = orig_exec
    app.processEvents()
    check("保存后回写左栏兼容控件与摘要",
          lp.spin_threads.value() == 12 and lp.spin_seconds.value() == 45
          and lp.chk_safe.isChecked()
          and lp.lbl_scan_summary.text() == "12 线程 · 45 秒 · 安全模式开",
          lp.lbl_scan_summary.text())
    check("沿用既有 QSettings 键",
          win._settings.value("settings/threads", 0, type=int) == 12
          and win._settings.value("settings/seconds", 0, type=int) == 45
          and win._settings.value("settings/safe", False, type=bool) is True)
    check("安全模式属性与隐藏 label 兼容",
          win.safe_mode_on
          and "安全模式已开启" in lp.safe_label.text())

    def fake_cancel(self):
        self.spin_threads.setValue(2)
        self.spin_seconds.setValue(5)
        self.chk_safe.setChecked(False)
        return MW.ScanSettingsDialog.DialogCode.Rejected

    MW.ScanSettingsDialog.exec = fake_cancel
    try:
        win.on_scan_settings()
    finally:
        MW.ScanSettingsDialog.exec = orig_exec
    check("取消不改左栏参数",
          lp.spin_threads.value() == 12 and lp.spin_seconds.value() == 45
          and lp.chk_safe.isChecked())

    def fake_unlock(self):
        self.want_unlock = True
        return MW.ScanSettingsDialog.DialogCode.Accepted

    unlock_calls = []
    orig_unlock = win.on_unlock
    win.on_unlock = lambda: unlock_calls.append(1)
    MW.ScanSettingsDialog.exec = fake_unlock
    try:
        win.on_scan_settings()
    finally:
        MW.ScanSettingsDialog.exec = orig_exec
        win.on_unlock = orig_unlock
    check("弹层内格式解锁入口转到既有 on_unlock",
          unlock_calls == [1], str(unlock_calls))

    print("4. 顶栏与旧入口收口")
    check("顶栏驾驶舱按钮对象保留但已隐藏",
          hasattr(win, "btn_cockpit")
          and win.btn_cockpit.text() == "曲库驾驶舱"
          and not win.btn_cockpit.isVisible())
    check("整理记录不在「更多」菜单，按钮对象保留且隐藏",
          all(a.text() != "整理记录…" for a in win.result_table.more_menu.actions())
          and hasattr(win.result_table, "btn_receipts")
          and not win.result_table.btn_receipts.isVisible())
    check("旧对话框类仍可导入（薄兼容）",
          __import__("widgets.cockpit_dialog", fromlist=["CockpitDialog"]).CockpitDialog
          is not None
          and __import__("widgets.cross_dup_dialog",
                         fromlist=["CrossDupDialog"]).CrossDupDialog is not None
          and __import__("widgets.receipt_center_dialog",
                         fromlist=["ReceiptCenterDialog"]).ReceiptCenterDialog
          is not None)

    print("5. QSS 钩子")
    qss = app.styleSheet()
    check("QSS 含扫描设置摘要样式",
          "#ScanSummary" in qss and "#ScanSettingsButton" in qss)

    # BL-027：解释器退出阶段偶发 access violation（断言 22/22 全绿后崩溃；
    # 2026-12-29 修前基线 3/20，退出码 -1073741819 = 0xC0000005）。
    # 根因是收尾顺序：QSettings 存储先被 clear()，而窗口 / 面板仍持有
    # QSettings（win._settings）与子控件，退出阶段与 QApplication 以不确定
    # 顺序析构。这里显式按「控件 → 设置」顺序释放；不用 os._exit
    # （会跳过 atexit 与临时目录清理）。
    win.close()
    app.processEvents()
    del lp, dlg, dlg2, orig_unlock     # 丢掉所有指向 Qt 对象的 Python 引用
    win.deleteLater()
    QApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    app.processEvents()
    del win                            # 顶层窗口无父对象：引用归零即析构
    app.processEvents()
    QSettings().clear()                # 此时已无存活控件持有 QSettings
    app.processEvents()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())