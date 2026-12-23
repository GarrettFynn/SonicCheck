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
from widgets.marks_dialog import MarksDialog  # noqa: E402
from widgets.suggestion_review_dialog import (  # noqa: E402
    SuggestionReviewDialog)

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

    print("7. Inspector 写动作入口（只发请求信号，不直接写）")
    insp2 = InspectorPanel()
    mark_reqs, review_reqs = [], []
    insp2.marks_requested.connect(mark_reqs.append)
    insp2.suggestion_review_requested.connect(review_reqs.append)
    insp2.set_item(it_true)
    check("详情模式出现写动作入口且可用",
          not insp2.btn_open_marks.isHidden()
          and not insp2.btn_open_ai_review.isHidden()
          and insp2.btn_open_marks.isEnabled()
          and insp2.btn_open_ai_review.isEnabled())
    insp2.btn_open_marks.click()
    insp2.btn_open_ai_review.click()
    check("入口信号携带当前曲目路径",
          mark_reqs == [it_true.filepath]
          and review_reqs == [it_true.filepath])
    check("Inspector 不包含直接写库/隔离动作 API",
          not hasattr(insp2, "btn_quarantine")
          and not hasattr(insp2, "btn_keep")
          and not hasattr(insp2, "btn_adopt"))

    print("8. MarksDialog 预选当前曲目（含路径归一化 / 找不到降级）")
    rows = [
        {"id": 1, "severity": "high", "severity_label": "高",
         "kind": "fake", "kind_label": "假无损", "filename": "a.flac",
         "abs_path": "C:/tmp/a.flac", "reason": "r1", "suggestion": "s1"},
        {"id": 2, "severity": "medium", "severity_label": "中",
         "kind": "upscale", "kind_label": "疑似升频",
         "filename": "b.flac", "abs_path": "C:\\tmp\\b.flac",
         "reason": "r2", "suggestion": "s2"},
    ]
    md = MarksDialog(rows, focus_path="C:/tmp/b.flac")
    sel_rows = sorted({i.row() for i in md.table.selectedIndexes()})
    check("预选命中目标行",
          md.focus_selected and sel_rows == [1], str(sel_rows))
    md_miss = MarksDialog(rows, focus_path="C:/tmp/nope.flac")
    check("目标不存在时不预选且不报错",
          not md_miss.focus_selected
          and not md_miss.table.selectedIndexes())
    md_plain = MarksDialog(rows)
    check("既有构造方式（不传 focus_path）保持兼容",
          not md_plain.focus_selected and md_plain.table.rowCount() == 2)

    print("9. SuggestionReviewDialog 预选当前曲目所在组")
    review_rows = [
        {"group_key": "gk1", "label": "组A", "members_text": "a.flac / b.flac",
         "keep_display": "a.flac", "confidence": 0.9, "reason": "更完整",
         "current_keep": "a.flac", "status": "待决定",
         "status_key": "pending", "adoptable": True, "can_undo": False},
        {"group_key": "gk2", "label": "组B", "members_text": "c.flac / d.flac",
         "keep_display": "c.flac", "confidence": 0.8, "reason": "更完整",
         "current_keep": "c.flac", "status": "待决定",
         "status_key": "pending", "adoptable": True, "can_undo": False},
    ]
    sd = SuggestionReviewDialog(review_rows, focus_group_key="gk2")
    sd_sel = sorted({i.row() for i in sd.table.selectedIndexes()})
    check("复核对话框按 group_key 预选组行",
          sd.focus_selected and sd_sel == [1], str(sd_sel))
    sd_miss = SuggestionReviewDialog(review_rows, focus_group_key="nope")
    check("建议组不存在时不预选",
          not sd_miss.focus_selected and not sd_miss.table.selectedIndexes())

    print("10. 控制器预填转发与无缓存兜底")
    w4 = MW.MainWindow()
    try:
        w4.inspector.set_item(it_true)
        wired = []
        orig_open_marks = w4.ops.open_marks_for_item
        orig_open_review = w4.ops.open_suggestion_review_for_item
        w4.ops.open_marks_for_item = lambda fp: wired.append(("marks", fp))
        w4.ops.open_suggestion_review_for_item = lambda fp: wired.append(
            ("review", fp))
        w4.inspector.btn_open_marks.click()
        w4.inspector.btn_open_ai_review.click()
        check("MainWindow 把 Inspector 入口接到控制器且带当前路径",
              wired == [("marks", it_true.filepath),
                        ("review", it_true.filepath)], str(wired))
        w4.ops.open_marks_for_item = orig_open_marks
        w4.ops.open_suggestion_review_for_item = orig_open_review

        # MarksDialog 控制器转发 focus_path（不真正弹窗/不写库）
        from PyQt6.QtWidgets import QDialog

        captured_dialog = {}
        orig_marks = AC.MarksDialog

        class FakeMarksDialog:
            DialogCode = QDialog.DialogCode

            def __init__(self, rows_, parent=None, focus_path=""):
                captured_dialog["focus"] = focus_path
                self.focus_selected = True
                self.decision = type("D", (), {
                    "keep": [], "ignored": [], "quarantine": []})()
                captured_dialog["rows"] = len(rows_)

            def exec(self):
                return self.DialogCode.Rejected

        orig_pending = AC.pending_marks
        orig_enrich = AC.enrich
        AC.MarksDialog = FakeMarksDialog
        AC.pending_marks = lambda db: [{"id": 1, "abs_path": "C:/tmp/a.flac",
                                         "severity": "high"}]
        AC.enrich = lambda db, rows_: rows_
        try:
            w4._open_library = lambda: object()
            w4.scan.refresh_marks = lambda *a, **k: None
            w4.ops.open_marks_for_item(it_true.filepath)
            check("待处理队列入口把当前曲目路径传给 MarksDialog",
                  captured_dialog.get("focus") == it_true.filepath
                  and captured_dialog.get("rows") == 1,
                  str(captured_dialog))
        finally:
            AC.MarksDialog = orig_marks
            AC.pending_marks = orig_pending
            AC.enrich = orig_enrich

        # 无缓存：不进复核弹窗、不自动发 AI 请求，给只读结果提示
        class FakeNoCacheDB:
            root = str(ROOT)

            def get_ai_cache(self, _key):
                return None

        from core.deduper import DupGroup
        w4._open_library = lambda: FakeNoCacheDB()
        w4.ops._dupkeep_groups = lambda db_: [DupGroup(
            label="晴天", items=[it_true, it_fake])]
        w4.ops.open_suggestion_review_for_item(it_true.filepath)
        check("无缓存建议时给出只读提示且不弹窗/不请求 AI",
              w4.inspector.current_mode == "result"
              and w4.inspector.result_title.text() == "AI 建议复核"
              and "当前没有可复核" in w4.inspector.result_text.text()
              and "没有可复核的 AI 保留建议缓存"
              in w4.log_panel.view.toPlainText())

        # 有缓存：转发 focus_path 给 _show_dupkeep_suggestions
        cached_hit = []
        w4.ops._show_dupkeep_suggestions = (
            lambda db_, s_, focus_path="": cached_hit.append(
                (len(s_), focus_path)))

        class FakeCacheDB:
            root = str(ROOT)

            def get_ai_cache(self, _key):
                return {"kind": "dupkeep", "key": "k1", "model": "m",
                        "payload": {"version": 2}}

        w4._open_library = lambda: FakeCacheDB()
        orig_validate = AC.validate_suggestion
        AC.validate_suggestion = lambda payload, group, root, *a, **k: (
            {"group_key": "gk", "members": []}, "")
        try:
            w4.ops.open_suggestion_review_for_item(it_true.filepath)
            check("有缓存建议时带当前路径进入复核流程",
                  cached_hit == [(1, it_true.filepath)], str(cached_hit))
        finally:
            AC.validate_suggestion = orig_validate
    finally:
        w4.close()

    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())