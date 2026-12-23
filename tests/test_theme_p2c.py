#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P2c 验收：Inspector 只读展示接管 + 写动作入口（预填选中行）。"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import app_controllers as AC  # noqa: E402
import main_window as MW  # noqa: E402
from main import load_stylesheet  # noqa: E402
from models.result_item import (STATUS_DONE, STATUS_DRM,  # noqa: E402
                                ResultItem)
from widgets import inspector_panel as IP  # noqa: E402
from widgets.compare_dialog import MODE_COMPARE  # noqa: E402
from widgets.inspector_panel import InspectorPanel  # noqa: E402

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def spec_bytes() -> bytes:
    return np.linspace(-20.0, -74.0, 128).astype("<f4").tobytes()


def make_item(name: str, status: str = STATUS_DONE, **kwargs) -> ResultItem:
    it = ResultItem(filename=name, stem=Path(name).stem,
                    filepath=f"C:/tmp/{name}", status=status)
    for key, val in kwargs.items():
        setattr(it, key, val)
    return it


def full_detail(spectrum: bytes = b"") -> dict:
    return {
        "meta": {"title": "晴天", "artist": "周杰伦", "format": "FLAC",
                 "codec": "flac", "sample_rate": 44100, "bit_depth": 16,
                 "bitrate": 900000, "duration": 269.0, "channels": 2,
                 "filename": "周杰伦 - 晴天.flac"},
        "cutoffs": {"-40dB": 20000.0, "-60dB": 19800.0, "-80dB": 19000.0},
        "cliff_freq": 19000.0, "cliff": True, "dr": 9.5,
        "correlation": 0.42, "peak": -0.3, "spectrum": spectrum,
    }


def full_item(name: str = "周杰伦 - 晴天.flac", score: float = 88.0,
              is_fake: bool = False, reasons=None, **kwargs) -> ResultItem:
    return make_item(
        name, score=score, is_fake=is_fake,
        fake_reasons=list(reasons or []),
        detail=full_detail(spec_bytes()), **kwargs)


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    load_stylesheet(app)
    QSettings().clear()

    print("1. Inspector 详情模式：完整字段 + 模式条 + 兼容入口")
    insp = InspectorPanel()
    legacy_detail = []
    legacy_compare = []
    insp.legacy_detail_requested.connect(legacy_detail.append)
    insp.legacy_compare_requested.connect(lambda: legacy_compare.append(1))
    item = full_item(reasons=["10kHz 断崖"])
    insp.set_item(item)
    check("详情模式激活且模式条显示",
          insp.current_mode == "detail"
          and not insp.mode_bar.isHidden()
          and insp.mode_bar.buttons[0].isEnabled()
          and not insp.mode_bar.buttons[1].isEnabled()
          and not insp.mode_bar.buttons[2].isEnabled())
    vals = {k: v.text() for k, v in insp.detail_values.items()}
    check("完整详情字段来自结果与 detail",
          vals["path"] == "C:/tmp/周杰伦 - 晴天.flac"
          and vals["tag_title"] == "晴天"
          and vals["tag_artist"] == "周杰伦"
          and vals["format"] == "FLAC / flac"
          and vals["tech"] == "44100 Hz / 16 bit"
          and vals["bitrate"] == "900 kbps"
          and vals["duration"] == "4:29 / 2 声道"
          and vals["cut40"] == "20000 Hz"
          and vals["cut60"] == "19800 Hz"
          and vals["cut80"] == "19000 Hz"
          and "19000 Hz" in vals["cliff"]
          and vals["correlation"] == "0.420"
          and vals["peak"] == "-0.30 dB"
          and vals["verdict"] == "真无损"
          and "10kHz 断崖" in vals["reasons"], str(vals))
    check("旧版详情入口发出当前文件路径",
          (insp.btn_legacy_detail.click() or True) and legacy_detail
          == ["C:/tmp/周杰伦 - 晴天.flac"])
    insp.clear_selection()
    check("clear_selection 详情回空态",
          insp.current_item is None and insp.current_mode == "empty"
          and insp.stack.currentWidget() is insp.empty_state)

    print("2. Inspector 对比模式：组选择 / 指标表 / 双频谱 / 兼容入口")
    it1 = full_item("a.flac", score=90.0)
    it2 = full_item("b.mp3", score=60.0, is_fake=True,
                    reasons=["MP3 转码"])
    it3 = full_item("c.flac", score=55.0)

    class FakeGroup:
        def __init__(self, label, items, fp_note=""):
            self.label = label
            self.items = items
            self.fp_note = fp_note

    g1 = FakeGroup("晴天", [it1, it2], "声纹相似 90%")
    g2 = FakeGroup("七里香", [it3, it1])
    insp.set_item(it2)
    insp.show_compare([g1, g2], focus_item=it2)
    check("对比模式激活且聚焦项所在组被选中",
          insp.current_mode == "compare"
          and insp.stack.currentWidget() is insp._compare_scroll
          and insp.compare_group_combo.currentIndex() == 0
          and "声纹相似 90%" in insp.lbl_compare_hint.text())
    tbl = insp.compare_table
    check("对比表含 METRIC_ROWS 行与 2 文件列",
          tbl.rowCount() == len(IP.METRIC_ROWS)
          and tbl.columnCount() == 3
          and tbl.horizontalHeaderItem(1).text() == "a.flac"
          and tbl.horizontalHeaderItem(2).text() == "b.mp3"
          and tbl.item(0, 0).text() == "评分")
    check("双文件均有频谱时显示叠加频谱",
          not insp.compare_spectrum.isHidden()
          and insp.compare_spectrum._db2 is not None)
    insp.compare_group_combo.setCurrentIndex(1)
    check("切换组刷新表格与说明",
          insp.compare_group_combo.currentIndex() == 1
          and insp.compare_table.horizontalHeaderItem(1).text() == "c.flac"
          and "共 2 个文件" in insp.lbl_compare_hint.text())
    check("旧版对比兼容入口发信号",
          (insp.btn_legacy_compare.click() or True)
          and legacy_compare == [1])
    # 无频谱 / 超过 2 个文件时隐藏叠加频谱
    g3 = FakeGroup("无频谱", [make_item("x.flac", score=80.0),
                              make_item("y.flac", score=70.0)])
    insp.show_compare([g3])
    check("无频谱时隐藏叠加频谱",
          insp.compare_table.rowCount() == len(IP.METRIC_ROWS)
          and insp.compare_spectrum.isHidden())
    insp.clear_selection()
    check("clear_selection 不打断对比模式",
          insp.current_mode == "compare"
          and insp.current_item is None
          and insp.stack.currentWidget() is insp._compare_scroll)
    insp.clear()
    check("clear 清理对比状态回空态",
          insp.current_mode == "empty"
          and insp.current_compare_groups == []
          and insp.mode_bar.isHidden()
          and insp.stack.currentWidget() is insp.empty_state)

    print("3. Inspector 结果模式：只读详细文本 + 动作回调 + 保留")
    called = []
    insp.show_result("传输校验结果", "全部一致（12 个文件）",
                     details="文件A  OK\n文件B  OK", tone="ok",
                     action_text="导出报告", action_callback=lambda: called.append(1))
    check("结果模式展示标题/正文/详情与动作按钮",
          insp.current_mode == "result"
          and insp.stack.currentWidget() is insp._result_scroll
          and insp.result_title.text() == "传输校验结果"
          and insp.result_text.text() == "全部一致（12 个文件）"
          and "文件A" in insp.result_detail.toPlainText()
          and not insp.btn_result_action.isHidden()
          and insp.btn_result_action.text() == "导出报告")
    insp.btn_result_action.click()
    check("动作按钮触发回调", called == [1])
    insp.clear_selection()
    check("clear_selection 不打断结果模式",
          insp.current_mode == "result"
          and insp.current_result.get("title") == "传输校验结果")
    insp.show_result("整库整理顾问", "AI 建议（0 条行动）：")
    check("无 details/action 时隐藏详情框与动作按钮",
          insp.result_detail.isHidden()
          and insp.btn_result_action.isHidden()
          and insp.current_mode == "result")

    print("4. 控制器路由：详情/对比进 Inspector，旧弹窗仅兼容入口")
    w = MW.MainWindow()
    try:
        w.resize(1280, 800)
        it_true = full_item("a.flac", score=90.0)
        it_fake = full_item("b.mp3", score=60.0, is_fake=True,
                            reasons=["MP3 转码"])
        w._results = {it_true.filepath: it_true, it_fake.filepath: it_fake}

        detail_calls = []
        orig_detail = AC.DetailDialog

        class FakeDetail:
            def __init__(self, item, parent=None):
                detail_calls.append(item)

            def exec(self):
                return 0

        AC.DetailDialog = FakeDetail
        try:
            w.ops.on_show_detail(it_true.filepath)
            check("默认双击详情进 Inspector，不弹旧 DetailDialog",
                  len(detail_calls) == 0
                  and w.inspector.current_item is it_true
                  and w.inspector.current_mode == "detail")
            w.inspector.clear()
            w.ops.on_show_detail("不存在")
            check("不存在文件无动作不报错", w.inspector.current_mode == "empty")
            drm = make_item("drm.m4p", status=STATUS_DRM,
                            error_message="DRM 加密")
            w._results[drm.filepath] = drm
            w.ops.on_show_detail(drm.filepath)
            check("DRM 说明进 Inspector 只读结果",
                  w.inspector.current_mode == "result"
                  and w.inspector.result_title.text() == "DRM 保护"
                  and "drm.m4p" in w.inspector.result_text.text())
            w.ops.open_detail_legacy(it_true.filepath)
            check("兼容入口仍打开旧 DetailDialog",
                  len(detail_calls) == 1
                  and detail_calls[0] is it_true)
        finally:
            AC.DetailDialog = orig_detail

        w.ops.on_compare()
        check("只读对比默认进 Inspector 对比模式",
              w.inspector.current_mode == "compare"
              and len(w.inspector.current_compare_groups) >= 1)
        compare_calls = []
        orig_compare = AC.CompareDialog

        class FakeCompare:
            def __init__(self, groups, mode=MODE_COMPARE, parent=None):
                compare_calls.append((groups, mode))

            def exec(self):
                return 0

        AC.CompareDialog = FakeCompare
        try:
            w.ops.open_compare_legacy()
            check("兼容入口仍打开旧 CompareDialog(MODE_COMPARE)",
                  len(compare_calls) == 1
                  and compare_calls[0][1] == MODE_COMPARE)
        finally:
            AC.CompareDialog = orig_compare
    finally:
        w.close()

    print("5. 只读结果迁移：整库顾问 / 校验结果（无模态弹窗）+ 兼容回退")
    w2 = MW.MainWindow()
    shown = []
    orig_exec = AC.QMessageBox.exec

    def fake_exec(box):
        shown.append({"title": box.windowTitle(), "text": box.text(),
                      "detail": box.detailedText()})
        return 0

    AC.QMessageBox.exec = fake_exec
    try:
        w2.ops._show_brief([
            {"priority": "low", "title": "可选整理", "detail": "无"},
            {"priority": "high", "title": "先修断崖", "detail": "10kHz 断崖"},
        ])
        check("整库顾问进 Inspector 结果且无弹窗",
              len(shown) == 0
              and w2.inspector.current_mode == "result"
              and w2.inspector.result_title.text() == "整库整理顾问"
              and "AI 建议（2 条行动）" in w2.inspector.result_text.text()
              and "【优先】先修断崖" in w2.inspector.result_detail.toPlainText()
              and "【可选】可选整理" in w2.inspector.result_detail.toPlainText())
        exported = []
        w2.ops._export_verify_report = lambda report: exported.append(report)
        result = {"ok": True, "checked": 1, "total_bytes": 1024,
                  "missing": [], "size_mismatch": [],
                  "hash_mismatch": [], "extra": []}
        w2.ops._on_verify_done(result)
        check("传输校验结果进 Inspector 且提供导出报告动作",
              len(shown) == 0
              and w2.inspector.current_mode == "result"
              and w2.inspector.result_title.text() == "传输校验结果"
              and "全部一致" in w2.inspector.result_text.text()
              and not w2.inspector.btn_result_action.isHidden()
              and w2.inspector.btn_result_action.text() == "导出报告")
        w2.inspector.btn_result_action.click()
        check("点击导出报告按钮调用导出回调",
              len(exported) == 1 and "全部一致" in exported[0])
    finally:
        AC.QMessageBox.exec = orig_exec
        w2.close()

    print("6. 兼容回退：无 Inspector 对象时 _show_readonly_result 仍走弹窗")
    w3 = MW.MainWindow()
    AC.QMessageBox.exec = fake_exec
    try:
        saved_insp = w3.inspector
        w3.inspector = None
        w3.ops._show_readonly_result("回退标题", "回退正文", details="细节")
        check("无 Inspector 回退 QMessageBox",
              len(shown) == 1
              and shown[0]["title"] == "回退标题"
              and shown[0]["detail"] == "细节")
        w3.inspector = saved_insp
    finally:
        AC.QMessageBox.exec = orig_exec
        w3.close()

    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())