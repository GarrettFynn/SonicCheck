#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交叉审查修复回归（P1-01～P1-04、P2-01～P2-07、P3-01～P3-03）。

运行: python tests/test_theme_review_fixes.py
"""

import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QSettings, QThreadPool, Qt  # noqa: E402

# 测试隔离：避免直接运行本文件时 QSettings().clear() 清空真实注册表配置
_QSETTINGS_DIR = tempfile.mkdtemp(prefix="soniccheck_review_settings_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  _QSETTINGS_DIR)
# 隔离曲库注册表/配置文件，避免 MainWindow.set_folder 写入真实 ~/.soniccheck
_CFG_DIR = tempfile.mkdtemp(prefix="soniccheck_review_cfg_")
os.environ["SONICCHECK_CONFIG_DIR"] = _CFG_DIR
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox,  # noqa: E402
                             QRadioButton, QStyle, QStyleOptionButton,
                             QVBoxLayout, QWidget)

import app_controllers as AC  # noqa: E402
import main_window as MW  # noqa: E402
from main import load_stylesheet  # noqa: E402
from models.result_item import (STATUS_ANALYZING, STATUS_DONE,  # noqa: E402
                                STATUS_DRM, STATUS_ERROR, STATUS_PENDING,
                                ResultItem)
from widgets.compare_dialog import METRIC_ROWS  # noqa: E402
from widgets.health_panel import HealthPanel  # noqa: E402
from widgets.inspector_panel import (InspectorPanel,  # noqa: E402
                                     _display_paths)
from widgets.result_style import verdict_for  # noqa: E402
from widgets.shortcuts_dialog import shortcut_rows  # noqa: E402
from widgets.theme.qss import render_qss  # noqa: E402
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


def pump(app: QApplication, n: int = 3) -> None:
    for _ in range(n):
        app.processEvents()


def item(name: str, status: str = STATUS_DONE, *, is_fake=False,
         reasons=None, detail=None, score=88.0) -> ResultItem:
    return ResultItem(
        filename=name, stem=Path(name).stem, filepath=f"C:/tmp/{name}",
        status=status, score=score, is_fake=is_fake,
        fake_reasons=list(reasons or []),
        detail=detail or {
            "meta": {"format": "FLAC", "sample_rate": 44100,
                     "bit_depth": 16, "duration": 180.0},
            "cutoffs": {"-60dB": 19000}, "dr": 9.0,
            "correlation": 0.5,
        })


def six_state_items() -> list[ResultItem]:
    return [
        item("ok.flac", detail={"meta": {"format": "FLAC"},
                                "cutoffs": {"-60dB": 19000}, "dr": 12.0}),
        item("up.flac", detail={"meta": {"format": "FLAC"},
                                "cutoffs": {"-60dB": 19000}, "dr": 12.0,
                                "upscale_hint": "疑似升频"}),
        item("fake.flac", is_fake=True, reasons=["24bit 低 DR"],
             detail={"meta": {"format": "FLAC"}, "cutoffs": {"-60dB": 18000},
                     "dr": 5.0}),
        item("lossy.flac", is_fake=True, reasons=["16kHz 截止"],
             detail={"meta": {"format": "FLAC"}, "cutoffs": {"-60dB": 16000},
                     "dr": 7.0}),
        item("err.flac", status=STATUS_ERROR),
        item("drm.m4p", status=STATUS_DRM),
    ]


def test_geometry(app: QApplication) -> None:
    print("1. P1-01 列宽与按钮几何（1280×800 / 1440×900）")
    QSettings().clear()
    win = MW.MainWindow()
    win.show()
    for width, height in ((1280, 800), (1440, 900)):
        win.resize(width, height)
        pump(app, 4)
        rt = win.result_table
        col0 = rt.table.horizontalHeader().sectionSize(0)
        check(f"{width} 档文件名列 ≥ 200px", col0 >= 200, f"col0={col0}")
        if width == 1280:
            check("1280 档列不足时出现横向滚动",
                  rt.table.horizontalScrollBar().maximum() > 0
                  and rt.table.horizontalScrollBar().isVisible())
        check(f"{width} 档左栏选择按钮不截断",
              win.left_panel.btn_select.width()
              >= win.left_panel.btn_select.sizeHint().width(),
              f"{win.left_panel.btn_select.width()} vs "
              f"{win.left_panel.btn_select.sizeHint().width()}")
        btns = (rt.btn_report, rt.btn_marks, rt.btn_organize,
                rt.btn_manifest, rt.btn_ai, rt.btn_more)
        bad = [(b.text(), b.width(), b.sizeHint().width()) for b in btns
               if b.width() < b.sizeHint().width()]
        check(f"{width} 档工具栏按钮不截断", not bad, str(bad))
    win.close()
    pump(app)
    QSettings().clear()


def test_verdicts(app: QApplication) -> None:
    print("2. P1-02 六态判定：Inspector 详情 / 对比表 / CompareDialog 同源")
    items = six_state_items()
    insp = InspectorPanel()
    bad = []
    for it in items:
        insp.set_item(it)
        shown = insp.detail_values["verdict"].text()
        expected = verdict_for(it)[0]
        if shown != expected:
            bad.append((it.filename, shown, expected))
    check("Inspector 详情六态与共享 verdict_for 一致", not bad, str(bad))

    class G:
        label = "组"
        fp_note = ""
        keep = 0
        clear = []
        __slots__ = ("items",)

    g = G()
    g.items = [items[1], items[3]]
    insp.show_compare([g], focus_item=items[1])
    verdict_row = [insp.compare_table.item(1, c).text()
                   for c in range(1, 3)]
    check("Inspector 对比判定行不再二态",
          verdict_row == ["疑似升频", "有损转码"], str(verdict_row))
    dialog_getter = next(fn for name, fn in METRIC_ROWS if name == "判定")
    check("CompareDialog 判定行复用 verdict_for",
          dialog_getter(items[1]) == "疑似升频"
          and dialog_getter(items[3]) == "有损转码")


def test_enum_cancel(app: QApplication) -> None:
    print("3. P1-03 清点阶段停止：立即恢复 UI 且丢弃迟到枚举结果")
    QSettings().clear()
    win = MW.MainWindow()
    win.show()
    pump(app)
    started = threading.Event()
    release = threading.Event()
    mp3 = Path("C:/tmp/cancel_test.flac")

    orig_find = AC.find_audio_files
    orig_ff, orig_fp = AC.find_ffmpeg, AC.find_ffprobe

    def slow_find(_root):
        started.set()
        release.wait(3)
        return [str(mp3)], 0

    AC.find_audio_files = slow_find
    AC.find_ffmpeg = lambda: "ffmpeg"
    AC.find_ffprobe = lambda: "ffprobe"
    try:
        with tempfile.TemporaryDirectory() as td:
            win.set_folder(td)
            win.on_start_scan()
            check("进入枚举态且尚未启动分析", started.wait(2)
                  and win.scan._enumerating
                  and not win._scan_manager.is_running)
            pump(app)
            check("加载态提示可停止", win.result_table.empty_state.isVisible()
                  and win.result_table.empty_state.action_btn.text() == "停止扫描")
            win.on_stop_scan()
            pump(app)
            check("停止后立即恢复按钮与扫描态",
                  not win.scan._enumerating
                  and not win._scan_manager.is_running
                  and not win.left_panel.btn_stop.isEnabled()
                  and win.left_panel.btn_start.isEnabled()
                  and win.result_table._view_mode == "auto",
                  f"enum={win.scan._enumerating} "
                  f"mode={win.result_table._view_mode}")
            release.set()
            QThreadPool.globalInstance().waitForDone(3000)
            pump(app, 6)
            check("迟到枚举结果不产生行/结果/扫描",
                  win.result_table.proxy.rowCount() == 0
                  and not win._results and not win._scan_manager.is_running)

        # 异常分支：枚举抛错也必须回到主线程复位 UI，不能让 loading 永久悬挂
        def fail_find(_root):
            raise OSError("SIMULATED_ENUM_IO_ERROR")

        AC.find_audio_files = fail_find
        with tempfile.TemporaryDirectory() as td:
            win.set_folder(td)
            win.on_start_scan()
            deadline = time.time() + 2.0
            while win.scan._enumerating and time.time() < deadline:
                pump(app)
                time.sleep(0.02)
            pump(app, 4)
            check("枚举异常自动恢复按钮/扫描态并给错误提示",
                  not win.scan._enumerating
                  and not win.left_panel._scanning
                  and win.left_panel.btn_start.isEnabled()
                  and win.left_panel.btn_select.isEnabled()
                  and win.result_table._view_mode == "error"
                  and win.result_table.empty_state.title_label.text()
                  == "无法读取文件夹"
                  and "清点文件夹失败" in win.log_panel.view.toPlainText(),
                  f"enum={win.scan._enumerating} "
                  f"mode={win.result_table._view_mode}")

            # R3 P2-A：同目录已有旧结果时重扫异常，必须清空旧行/结果并禁用动作
            win.set_folder(td)
            for idx in range(2):
                old = item(f"旧结果{idx}.flac")
                win._results[old.filepath] = old
                win.result_table.add_row(old)
            win._refresh_summary()
            win.on_start_scan()
            deadline = time.time() + 2.0
            while win.scan._enumerating and time.time() < deadline:
                pump(app)
                time.sleep(0.02)
            pump(app, 4)
            check("重扫枚举异常清空旧行/结果并显示错误覆盖层、禁用动作",
                  win.result_table.proxy.rowCount() == 0
                  and not win._results
                  and win.summary_bar.card_total.value_label.text() == "—"
                  and not win.result_table.btn_export.isEnabled()
                  and not win.result_table.btn_rename.isEnabled()
                  and not win.result_table.btn_restore.isEnabled()
                  and win.result_table.empty_state.isVisible()
                  and win.result_table.empty_state.title_label.text()
                  == "无法读取文件夹",
                  f"rows={win.result_table.proxy.rowCount()} "
                  f"results={len(win._results)} "
                  f"overlay={win.result_table.empty_state.isVisible()} "
                  f"export={win.result_table.btn_export.isEnabled()}")
    finally:
        release.set()
        AC.find_audio_files = orig_find
        AC.find_ffmpeg, AC.find_ffprobe = orig_ff, orig_fp
        win.close()
        pump(app)
        QSettings().clear()


def test_summary_and_log(app: QApplication) -> None:
    print("4. P2-05 汇总与日志按严格六态口径计数")
    QSettings().clear()
    win = MW.MainWindow()
    items = six_state_items()[:4]  # 真无损 + 疑似升频 + 假无损 + 有损转码
    for it in items:
        win._results[it.filepath] = it
    win._refresh_summary()
    check("「通过无损/真无损」只计严格真无损",
          win.summary_bar.card_true.value_label.text() == "1",
          win.summary_bar.card_true.value_label.text())
    win.scan.on_scan_finished(False)
    log_text = win.log_panel.view.toPlainText()
    check("扫描结束日志按六态明细计数",
          "真无损 1 首，疑似升频 1 首，假无损 1 首，有损转码 1 首"
          in log_text, log_text[-160:])
    # R2-09：自然语言查询明细同源六态
    win.ops._show_query_results("升频", {}, items=[items[1]])
    pump(app)
    check("自然语言查询明细不再把疑似升频写成真无损",
          "疑似升频" in win.inspector.result_detail.toPlainText()
          and "真无损" not in win.inspector.result_detail.toPlainText())
    # R2-03：中途停止时 cancelled 不计入失败
    win._results.clear()
    win.result_table.clear_rows()
    for it in (items[0], items[1],
               item("wait1.flac", status=STATUS_PENDING),
               item("wait2.flac", status=STATUS_PENDING),
               item("wait3.flac", status=STATUS_PENDING),
               item("ana1.flac", status=STATUS_ANALYZING),
               item("ana2.flac", status=STATUS_ANALYZING)):
        win._results[it.filepath] = it
        win.result_table.add_row(it)
    win.scan.on_scan_finished(True)
    stop_text = win.log_panel.view.toPlainText()
    check("停止日志不把已取消重复计为失败",
          "失败 0 首" in stop_text and "5 首已取消" in stop_text
          and "失败 5 首" not in stop_text,
          stop_text[-180:])
    check("停止后进度不伪装 100%",
          win.progress.percent_label.text() == "已停止 (2/7)",
          win.progress.percent_label.text())
    check("停止后汇总卡不写已扫描完成",
          win.summary_bar.card_total.value_label.text() == "2"
          and win.summary_bar.card_total.sub_label.text()
          == "已停止，未全扫",
          f"{win.summary_bar.card_total.value_label.text()} / "
          f"{win.summary_bar.card_total.sub_label.text()}")
    win.close()
    pump(app)
    QSettings().clear()


def test_rescan_empty(app: QApplication) -> None:
    print("5. P2-06 目录移空后重扫：清空旧行与汇总并给空态")
    QSettings().clear()
    win = MW.MainWindow()
    win.show()
    for it in six_state_items()[:2]:
        win._results[it.filepath] = it
        win.result_table.add_row(it)
    win.summary_bar.update_stats(2, 0, 88.0, true_count=2)
    pump(app)
    win.scan._on_files_enumerated([], 0)
    pump(app)
    check("空目录重扫清掉旧行/结果/汇总",
          win.result_table.proxy.rowCount() == 0
          and not win._results
          and win.summary_bar.card_total.value_label.text() == "—")
    check("空目录给出明确空态",
          win.result_table.empty_state.isVisible()
          and win.result_table.empty_state.title_label.text() == "没有找到音频文件",
          win.result_table.empty_state.title_label.text())
    win.close()
    pump(app)
    QSettings().clear()


def test_checkbox_radio_pixels(app: QApplication) -> None:
    print("6. P2-01 QCheckBox 勾号 / QRadioButton 圆点像素")
    qss = render_qss()
    check("QSS 为勾选态提供独立 image 资源",
          "QCheckBox::indicator:checked" in qss
          and "QRadioButton::indicator:checked" in qss
          and "check.svg" in qss and "radio-dot.svg" in qss)
    icon_urls = re.findall(r'url\("?([^")]*(?:check|radio-dot)\.svg)"?\)', qss)
    check("QSS 中控件图标 URL 指向真实文件",
          len(icon_urls) == 2 and all(Path(u).is_file() for u in icon_urls),
          str(icon_urls))
    holder = QWidget()
    lay = QVBoxLayout(holder)
    cb = QCheckBox("复选", holder)
    cb.setChecked(True)
    rb = QRadioButton("单选", holder)
    rb.setChecked(True)
    cb_off = QCheckBox("复选未选", holder)
    rb_off = QRadioButton("单选未选", holder)
    for w in (cb, rb, cb_off, rb_off):
        lay.addWidget(w)
    holder.resize(180, 150)
    holder.show()
    pump(app)

    def indicator_white(widget) -> int:
        opt = QStyleOptionButton()
        widget.initStyleOption(opt)
        sub = (QStyle.SubElement.SE_CheckBoxIndicator
               if isinstance(widget, QCheckBox)
               else QStyle.SubElement.SE_RadioButtonIndicator)
        rect = widget.style().subElementRect(sub, opt, widget)
        img = widget.grab().toImage()
        white = 0
        for y in range(max(0, rect.top()), min(img.height(), rect.bottom() + 1)):
            for x in range(max(0, rect.left()), min(img.width(), rect.right() + 1)):
                c = img.pixelColor(x, y)
                if c.red() > 220 and c.green() > 220 and c.blue() > 220:
                    white += 1
        return white

    for label, widget in (("QCheckBox", cb), ("QRadioButton", rb)):
        img = widget.grab().toImage()
        purple = 0
        for y in range(img.height()):
            for x in range(img.width()):
                c = img.pixelColor(x, y)
                if c.red() > 90 and c.blue() > 180 and c.green() < 160:
                    purple += 1
        roi_white = indicator_white(widget)
        check(f"{label} 勾选态指示框内含白色符号像素",
              roi_white >= 8 and purple >= 50,
              f"roi_white={roi_white} purple={purple}")
    check("未选中态指示框内无白色符号",
          indicator_white(cb_off) <= 3 and indicator_white(rb_off) <= 3,
          f"cb={indicator_white(cb_off)} rb={indicator_white(rb_off)}")
    holder.close()
    pump(app)


def test_toast_layout(app: QApplication) -> None:
    print("7. P2-02 Toast 避开状态栏/汇总卡片/日志条并可随抽屉重定位")
    QSettings().clear()
    win = MW.MainWindow()
    win.resize(1440, 900)
    win.show()
    pump(app, 4)
    win.log_panel.btn_toggle.setChecked(False)
    pump(app)
    win.toast.show_message("已保存", "ok", 2600, action_text="撤销",
                           action_callback=lambda: None)
    pump(app)

    def rect_in_win(widget):
        p = widget.mapTo(win, widget.rect().topLeft())
        return p.x(), p.y(), widget.width(), widget.height()

    def overlaps(a, b):
        return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                    or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])

    toast_rect = win.toast.geometry().getRect()
    check("Toast 不遮挡汇总卡片 / 日志条 / 状态栏",
          not overlaps(toast_rect, rect_in_win(win.summary_bar))
          and not overlaps(toast_rect, rect_in_win(win.log_panel))
          and toast_rect[1] + toast_rect[3]
          <= win.height() - win.status_bar.height() + 1,
          f"toast={toast_rect} summary={rect_in_win(win.summary_bar)} "
          f"log={rect_in_win(win.log_panel)}")
    blank = MW.Toast(win, bottom_inset_provider=lambda: 100)
    blank.show_message("普通提示", "info", 500)
    pump(app)
    check("无操作按钮的纯提示不拦截鼠标",
          blank.testAttribute(
              Qt.WidgetAttribute.WA_TransparentForMouseEvents))
    win.log_panel.btn_toggle.setChecked(True)
    pump(app, 4)
    toast_rect2 = win.toast.geometry().getRect()
    check("展开日志抽屉后 Toast 跟随重定位且不压日志/卡片",
          not overlaps(toast_rect2, rect_in_win(win.summary_bar))
          and not overlaps(toast_rect2, rect_in_win(win.log_panel)),
          f"toast={toast_rect2} log={rect_in_win(win.log_panel)}")
    clicked = []
    win.toast.show_message("可撤销", "warn", 500, action_text="撤销",
                           action_callback=lambda: clicked.append(1))
    pump(app)
    win.toast.action_btn.click()
    pump(app)
    check("带撤销按钮 Toast 仍可点击执行回调", clicked == [1])
    blank.close()
    win.close()
    pump(app)
    QSettings().clear()


def test_filter_over_error(app: QApplication) -> None:
    print("8. P2-03 过期错误态不覆盖搜索无匹配提示")
    QSettings().clear()
    win = MW.MainWindow()
    win.show()
    for it in six_state_items()[:4]:
        win._results[it.filepath] = it
        win.result_table.add_row(it)
    pump(app)
    with tempfile.TemporaryDirectory() as td:
        missing = str(Path(td) / "not_exist")
        win.set_folder(missing)
        pump(app)
        check("非法路径设置错误态但保留旧行",
              win.result_table._view_mode == "error"
              and win.result_table.proxy.rowCount() == 4)
        win.result_table.edit_search.setText("___no_match___")
        win.result_table.apply_filter(win.result_table.combo_filter.currentText())
        pump(app)
        check("搜索无匹配优先显示「没有匹配的曲目」",
              win.result_table.empty_state.isVisible()
              and win.result_table.empty_state.title_label.text() == "没有匹配的曲目"
              and win.result_table._state_action == "clear_filter",
              win.result_table.empty_state.title_label.text())
    win.close()
    pump(app)
    QSettings().clear()


def test_scan_settings_unlock(app: QApplication) -> None:
    print("9. P2-04 扫描设置里点「格式解锁…」不保存未确认参数")
    QSettings().clear()
    win = MW.MainWindow()
    win.show()
    pump(app)
    lp = win.left_panel
    lp.spin_threads.setValue(8)
    win._settings.setValue("settings/threads", 8)
    unlock_calls = []
    win.on_unlock = lambda: unlock_calls.append(1)
    orig_exec = MW.ScanSettingsDialog.exec

    def fake_exec(dlg):
        dlg.spin_threads.setValue(16)
        dlg.chk_safe.setChecked(True)
        dlg.want_unlock = True
        return MW.ScanSettingsDialog.DialogCode.Accepted

    MW.ScanSettingsDialog.exec = fake_exec
    try:
        win.on_scan_settings()
        pump(app)
    finally:
        MW.ScanSettingsDialog.exec = orig_exec
    check("仅执行一次格式解锁",
          unlock_calls == [1], str(unlock_calls))
    check("不写回左栏参数 / QSettings / 不弹保存 Toast",
          lp.spin_threads.value() == 8 and not lp.chk_safe.isChecked()
          and win._settings.value("settings/threads", type=int) == 8
          and "扫描设置已更新" not in win.toast.label.text())

    # R2-05：保存后再撤销，不应触发「安全模式已关闭」二次 Toast / 回弹
    def fake_save(dlg):
        dlg.spin_threads.setValue(11)
        dlg.spin_seconds.setValue(25)
        dlg.chk_safe.setChecked(True)
        dlg.want_unlock = False
        return MW.ScanSettingsDialog.DialogCode.Accepted

    MW.ScanSettingsDialog.exec = fake_save
    try:
        win.on_scan_settings()
        pump(app)
    finally:
        MW.ScanSettingsDialog.exec = orig_exec
    check("保存扫描设置写回安全模式与 QSettings",
          lp.chk_safe.isChecked()
          and win._settings.value("settings/safe", False, type=bool) is True
          and "扫描设置已更新" in win.toast.label.text())
    win.toast.action_btn.click()
    pump(app)
    check("撤销扫描设置不残留安全模式 Toast 且状态/QSettings 同步回滚",
          not win.toast.isVisible()
          and "安全模式已关闭" not in win.toast.label.text()
          and not lp.chk_safe.isChecked()
          and win._settings.value("settings/safe", True, type=bool) is False
          and lp.spin_threads.value() == 8
          and lp.scan_summary_text() == "8 线程 · 30 秒 · 安全模式关",
          f"toast={win.toast.label.text()!r} "
          f"summary={lp.scan_summary_text()!r}")

    # R3 P2-B：左栏手动开关安全模式后点撤销，也必须静默回滚且不弹反向 Toast
    lp.chk_safe.setChecked(True)
    pump(app)
    check("手动开启安全模式弹出撤销 Toast",
          win.toast.isVisible() and "\u5b89\u5168\u6a21\u5f0f\u5df2\u5f00\u542f"
          in win.toast.label.text(),
          f"visible={win.toast.isVisible()} text={win.toast.label.text()!r}")
    win.toast.action_btn.click()
    pump(app)
    check("手动撤销安全模式静默回滚且不残留反向 Toast",
          not lp.chk_safe.isChecked()
          and win._settings.value("settings/safe", True, type=bool) is False
          and not win.toast.isVisible()
          and "\u5b89\u5168\u6a21\u5f0f\u5df2\u5173\u95ed"
          not in win.toast.label.text(),
          f"visible={win.toast.isVisible()} text={win.toast.label.text()!r}")
    win.close()
    pump(app)
    QSettings().clear()


def test_compare_widths(app: QApplication) -> None:
    print("10. P2-07 Inspector 对比表文件名表头不截断")
    QSettings().clear()
    win = MW.MainWindow()
    win.resize(1440, 900)
    win.show()
    pump(app)
    a = item("a.flac", detail={"meta": {"format": "FLAC"}, "cutoffs":
                               {"-60dB": 19000}, "dr": 10.0,
                               "correlation": 0.4})
    b = item("很长的文件名_b.flac", is_fake=True, reasons=["16kHz 截止"],
             detail={"meta": {"format": "FLAC"}, "cutoffs":
                     {"-60dB": 16000}, "dr": 8.0, "correlation": 0.5})
    long_dir = "C:/Music/VeryLongDirectoryName/" + "深层目录/" * 12
    a.filepath = long_dir + a.filename
    b.filepath = long_dir + b.filename

    class G:
        label = "组"
        items = [a, b]
        fp_note = ""
        keep = 0
        clear = []

    win.inspector.show_compare([G()], focus_item=a)
    pump(app, 4)
    tbl = win.inspector.compare_table
    fm = tbl.fontMetrics()
    widths = [tbl.columnWidth(i) for i in range(3)]
    h1 = tbl.horizontalHeaderItem(1).text()
    h2 = tbl.horizontalHeaderItem(2).text()
    check("对比表列宽按完整表头铺开、封顶且可横向滚动",
          widths[1] >= fm.horizontalAdvance(h1) + 8
          and widths[2] >= fm.horizontalAdvance(h2) + 8
          and all(w <= 240 for w in widths)
          and tbl.horizontalScrollBar().isVisible(),
          f"widths={widths} h1={fm.horizontalAdvance(h1)} "
          f"h2={fm.horizontalAdvance(h2)}")
    check("文件列表头带完整路径 tooltip",
          tbl.horizontalHeaderItem(1).toolTip() == a.filepath
          and tbl.horizontalHeaderItem(2).toolTip() == b.filepath)
    last_idx = tbl.model().index(tbl.rowCount() - 1, 0)
    last_rect = tbl.visualRect(last_idx)
    path_row = next(r for r, (name, _fn) in enumerate(METRIC_ROWS)
                    if name == "文件路径")
    path_cell = tbl.item(path_row, 1)
    check("对比表末行完整位于视口内且路径行只显示文件名/tooltip 全路径",
          last_rect.bottom() <= tbl.viewport().rect().bottom()
          and path_cell.text() == a.filename
          and path_cell.toolTip() == a.filepath
          and tbl.horizontalScrollMode()
          == QAbstractItemView.ScrollMode.ScrollPerPixel,
          f"last_bottom={last_rect.bottom()} "
          f"viewport_bottom={tbl.viewport().rect().bottom()} "
          f"path={path_cell.text()!r}")
    win.close()
    pump(app)
    QSettings().clear()


def test_compare_path_disambiguation(app: QApplication) -> None:
    print("10b. BL-010 Inspector 对比表文件路径行同名消歧")
    QSettings().clear()
    win = MW.MainWindow()
    win.resize(1440, 900)
    win.show()
    pump(app)

    def make(name, filepath, **kw):
        it = item(name, **kw)
        it.filepath = filepath
        return it

    class G:
        label = "组"
        fp_note = ""
        keep = 0
        clear = []

        def __init__(self, files):
            self.items = files

    def show(files):
        win.inspector.show_compare([G(files)], focus_item=files[0])
        pump(app, 4)
        tbl = win.inspector.compare_table
        row = next(r for r, (n, _fn) in enumerate(METRIC_ROWS)
                   if n == "文件路径")
        return tbl, row

    def cells(tbl, row, n):
        return [tbl.item(row, c).text() for c in range(1, n + 1)]

    def tips(tbl, row, n):
        return [tbl.item(row, c).toolTip() for c in range(1, n + 1)]

    # a. 文件名唯一 → 仍只显示文件名，tooltip 全路径（旧行为回归）
    a = make("a.flac", "C:/Music/AlbumA/a.flac")
    b = make("b.flac", "C:/Music/AlbumB/b.flac")
    tbl, row = show([a, b])
    check("BL-010a 文件名唯一仍只显示文件名、tooltip 全路径",
          cells(tbl, row, 2) == ["a.flac", "b.flac"]
          and tips(tbl, row, 2) == [a.filepath, b.filepath],
          str(cells(tbl, row, 2)))
    c1 = make("Same.flac", "C:/Music/AlbumA/Same.flac")
    c2 = make("same.flac", "C:/Music/AlbumA/same.flac")
    tbl, row = show([c1, c2])
    check("BL-010 D1 仅大小写不同按不同名处理（保持文件名）",
          cells(tbl, row, 2) == ["Same.flac", "same.flac"],
          str(cells(tbl, row, 2)))

    # b. 两列同名、父目录不同 → 父目录/文件名，tooltip 仍全路径
    a = make("same.flac", "C:/Music/AlbumA/same.flac")
    b = make("same.flac", "C:/Music/AlbumB/same.flac")
    tbl, row = show([a, b])
    check("BL-010b 同名不同父目录显示父目录/文件名、tooltip 全路径",
          cells(tbl, row, 2) == ["AlbumA/same.flac", "AlbumB/same.flac"]
          and tips(tbl, row, 2) == [a.filepath, b.filepath],
          str(cells(tbl, row, 2)))

    # c. 父目录也同名 → 继续向上取最短可区分后缀；已可区分的不多取
    a = make("same.flac", "C:/X/AlbumA/same.flac")
    b = make("same.flac", "C:/Y/AlbumA/same.flac")
    tbl, row = show([a, b])
    check("BL-010c 父目录同名继续向上取最短可区分后缀",
          cells(tbl, row, 2) == ["X/AlbumA/same.flac",
                                 "Y/AlbumA/same.flac"]
          and tips(tbl, row, 2) == [a.filepath, b.filepath],
          str(cells(tbl, row, 2)))
    a = make("same.flac", "C:/X/AlbumA/same.flac")
    b = make("same.flac", "C:/Y/AlbumA/same.flac")
    c = make("same.flac", "C:/Z/Other/same.flac")
    tbl, row = show([a, b, c])
    check("BL-010c 逐列取各自最少层级（可区分者不升级）",
          cells(tbl, row, 3) == ["X/AlbumA/same.flac",
                                 "Y/AlbumA/same.flac",
                                 "Other/same.flac"],
          str(cells(tbl, row, 3)))

    # d. 完整路径完全相同 → 回退文件名、不抛异常，tooltip 仍全路径
    a = make("same.flac", "C:/Music/AlbumA/same.flac")
    b = make("same.flac", "C:/Music/AlbumA/same.flac")
    tbl, row = show([a, b])
    check("BL-010d 完整路径相同回退只显示文件名、tooltip 全路径",
          cells(tbl, row, 2) == ["same.flac", "same.flac"]
          and tips(tbl, row, 2) == [a.filepath, b.filepath],
          str(cells(tbl, row, 2)))

    # e. 混合组（同名对 + 唯一名）→ 唯一名不受影响
    a = make("same.flac", "C:/Music/AlbumA/same.flac")
    b = make("same.flac", "C:/Music/AlbumB/same.flac")
    c = make("only.flac", "C:/Music/AlbumC/only.flac")
    tbl, row = show([a, b, c])
    check("BL-010e 混合组同名对消歧且唯一名不受影响",
          cells(tbl, row, 3) == ["AlbumA/same.flac",
                                 "AlbumB/same.flac", "only.flac"]
          and tips(tbl, row, 3) == [a.filepath, b.filepath, c.filepath],
          str(cells(tbl, row, 3)))

    # D5 纯函数可直接断言（不依赖 Qt 控件）
    class Stub:
        def __init__(self, fp):
            self.filepath = fp

    pure = _display_paths([Stub("C:/a/b/x.flac"), Stub("C:/a/c/x.flac"),
                           Stub("C:/a/b/y.flac"), Stub("D:/r/z.flac")])
    check("BL-010 D5 _display_paths 纯函数可独立断言（无盘符、/ 分隔）",
          pure == ["b/x.flac", "c/x.flac", "y.flac", "z.flac"],
          str(pure))

    # f. 表头仍文件名 / 表头 tooltip 全路径；列宽 ≤240、横向滚动、末行可见
    long_dir = "C:/Music/VeryLongDirectoryName/" + "深层目录/" * 12
    a = make("same.flac", long_dir + "AlbumA/same.flac")
    b = make("same.flac", long_dir + "AlbumB/same.flac")
    c = make("很长的文件名_c.flac", long_dir + "很长的文件名_c.flac",
             is_fake=True, reasons=["16kHz 截止"])
    tbl, row = show([a, b, c])
    fm = tbl.fontMetrics()
    widths = [tbl.columnWidth(i) for i in range(4)]
    last_idx = tbl.model().index(tbl.rowCount() - 1, 0)
    last_rect = tbl.visualRect(last_idx)
    check("BL-010f 表头仍文件名/tooltip 全路径、列宽≤240、横向滚动、末行可见",
          tbl.horizontalHeaderItem(1).text() == "same.flac"
          and tbl.horizontalHeaderItem(2).text() == "same.flac"
          and tbl.horizontalHeaderItem(3).text() == "很长的文件名_c.flac"
          and tbl.horizontalHeaderItem(1).toolTip() == a.filepath
          and tbl.horizontalHeaderItem(2).toolTip() == b.filepath
          and tbl.horizontalHeaderItem(3).toolTip() == c.filepath
          and all(w <= 240 for w in widths)
          and widths[3] >= fm.horizontalAdvance(
              tbl.horizontalHeaderItem(3).text()) + 8
          and tbl.horizontalScrollBar().isVisible()
          and last_rect.bottom() <= tbl.viewport().rect().bottom()
          and tbl.horizontalScrollMode()
          == QAbstractItemView.ScrollMode.ScrollPerPixel,
          f"widths={widths} last={last_rect.bottom()}/"
          f"{tbl.viewport().rect().bottom()}")
    check("BL-010f 长路径下路径行仍显示短后缀不发散",
          cells(tbl, row, 3) == ["AlbumA/same.flac",
                                 "AlbumB/same.flac", "很长的文件名_c.flac"],
          str(cells(tbl, row, 3)))
    win.close()
    pump(app)
    QSettings().clear()


def test_p3_cleanups(app: QApplication) -> None:
    print("11. P3-01/P3-02/P3-03 快捷键去重 / 内嵌工作台 tabBar / 健康表后缀")
    QSettings().clear()
    win = MW.MainWindow()
    rows = shortcut_rows(win.action_registry)
    keys = [r[0] for r in rows]
    pairs = [(r[0], r[1]) for r in rows]
    check("快捷键帮助无重复行（无硬编码 J/K/Enter 副本）",
          len(pairs) == len(set(pairs))
          and keys.count("Enter") == 1
          and "J / K" not in keys
          and keys.count("J") == 1 and keys.count("K") == 1,
          f"rows={len(rows)} keys={keys}")
    win.nav_rail.buttons["overview"].click()
    pump(app, 3)
    wb = win.ops._workbench
    check("嵌入单壳隐藏内层重复 tabBar",
          wb is not None and wb._embedded
          and not wb.tabs.tabBar().isVisible())
    win.nav_rail.buttons["dupes"].click()
    pump(app)
    check("左导航仍可切换内层标签页", wb.tabs.currentIndex() == 2)
    win.close()
    pump(app)

    hp = HealthPanel()
    hp.set_rows([{"name": "music_p4t（当前）", "root": "D:/x",
                  "status": "在线", "has_db": True, "ok": True,
                  "tracks": 2, "fake": 0, "pending": 0,
                  "last_checked": "—", "current": True,
                  "registered": False}])
    name = hp.table.item(0, 0).text()
    check("健康表当前/未登记后缀只出现一次",
          name.count("（当前）") == 1 and name.count("（未登记）") == 1,
          name)
    hp.close()

    # 独立工作台仍显示标签页
    standalone = WorkbenchWindow()
    standalone.show()
    pump(app)
    check("独立 WorkbenchWindow 兼容模式保留标签栏",
          not standalone._embedded
          and not standalone.tabs.tabBar().isHidden()
          and standalone.tabs.count() == 4)
    standalone.close()
    pump(app)
    QSettings().clear()


def test_release_notes() -> None:
    print("12. P1-04 发布说明与 README 事实修正")
    notes = (ROOT / "docs" / "release" / "release_notes_v3.1.0.md").read_text(
        encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("发布说明无未跟踪任务书死链、无 SearchBox、无待回填占位",
          "../tasks/TASK_ModernDark" not in notes
          and "SearchBox" not in notes
          and "待回填" not in notes
          and "SearchEdit" in notes)
    check("发布说明披露独立交叉审查与修复及已知边界",
          "交叉审查" in notes and "已知问题" in notes
          and "列宽" in notes and "Toast" in notes)
    check("README 已把 v3.4.0 写成当前正式发布版本",
          "当前正式发布版本 v3.4.0" in readme
          and "当前正式发布版本 v3.3.0" not in readme
          and "当前正式发布版本 v3.2.2" not in readme
          and "当前正式发布版本 v3.2.0" not in readme
          and "当前正式发布版本 v3.1.0" not in readme
          and "当前正式发布版本 v3.0.0" not in readme
          and "待发布版本 v3.4.0" not in readme)
    check("README 下载区直接引导下载 v3.4.0 正式安装包",
          "下载当前正式版 `SonicCheck_v3.4.0_win64.zip`" in readme
          and "下载当前正式版 `SonicCheck_v3.3.0_win64.zip`" not in readme
          and "下载当前正式版 `SonicCheck_v3.2.2_win64.zip`" not in readme
          and "下载当前正式版 `SonicCheck_v3.2.0_win64.zip`" not in readme
          and "下载当前正式版 `SonicCheck_v3.1.0_win64.zip`" not in readme
          and "下载当前正式版 `SonicCheck_v3.0.0_win64.zip`" not in readme)
    check("README 结果表列数与六态状态描述与当前界面一致",
          "结果表六列：文件名 / 评分 / 截止(-60dB) / DR(dB) / 状态 / 标记"
          in readme
          and "结果表五列" not in readme
          and "真无损 / 疑似升频 / 假无损 / 有损转码 / 失败 / DRM 保护"
          in readme)


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()
    try:
        test_geometry(app)
        test_verdicts(app)
        test_enum_cancel(app)
        test_summary_and_log(app)
        test_rescan_empty(app)
        test_checkbox_radio_pixels(app)
        test_toast_layout(app)
        test_filter_over_error(app)
        test_scan_settings_unlock(app)
        test_compare_widths(app)
        test_compare_path_disambiguation(app)
        test_p3_cleanups(app)
        test_release_notes()
    finally:
        QSettings().clear()
        shutil.rmtree(_QSETTINGS_DIR, ignore_errors=True)
        shutil.rmtree(_CFG_DIR, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())