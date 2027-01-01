#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-008 Step 2（GUI 六态契约迁移）验收测试。

覆盖：
1. core.verdicts：共享排序键 / 排序位次 / 筛选谓词与共享显示文案；
2. 结果表筛选：旧聚合入口改名 + 4 个六态精确项 + 只看待处理保留；
   搜索与六态筛选叠加；
3. 共享稳定六态排序：ResultTableModel.sort_by_column(4)；
4. 顶栏 SummaryBar（M-5 双卡可见消歧）：严格真无损 / 假无损侧，
   可见口径 + 可访问说明 + tooltip 含「总曲目 = 严格真无损 + 疑似升频 + 假无损侧」；
5. 自然语言查询：verdict_keys 白名单清洗、is_fake / upscale_only 兼容 + 交集；
   normalize_track_row 产出 verdict_key；
6. GUI 导出范围（M-1）：谓词按 verdict_key；严格真无损排除 DRM / 未完成 /
   error 行；CSV / HTML 两类回归。

运行: python tests/test_bl008_step2.py
"""

import csv
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PASS = FAIL = 0
FORMULA = "总曲目 = 严格真无损 + 疑似升频 + 假无损侧"


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def main():
    from PyQt6.QtCore import QSettings, Qt
    from PyQt6.QtWidgets import QApplication, QWidget

    _settings_dir = tempfile.mkdtemp(prefix="soniccheck_bl008_step2_settings_")
    _cfg_dir = tempfile.mkdtemp(prefix="soniccheck_bl008_step2_cfg_")
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      _settings_dir)
    os.environ["SONICCHECK_CONFIG_DIR"] = _cfg_dir

    import app_controllers as AC
    import golden_verdict_fixture as golden
    from core import query_filters as qf
    from core.ai_advisor import (_QUERY_SYSTEM, apply_natural_query,
                                 parse_query_reply)
    from core.verdicts import (VERDICT_GROUP_LABELS,
                               VERDICT_KEY_FILTER_LABELS, VERDICT_KEYS,
                               VERDICT_SORT_KEYS, VERDICT_SORT_RANK,
                               verdict_group_counts, verdict_key,
                               verdict_matches_filter, verdict_sort_rank)
    from widgets.result_model import ResultTableModel
    from widgets.result_table import (FILTER_ALL, FILTER_FAKE,
                                      FILTER_FAKE_LOSSLESS, FILTER_ITEMS,
                                      FILTER_LOSSY, FILTER_PENDING,
                                      FILTER_TRUE, FILTER_TRUE_LOSSLESS,
                                      FILTER_UPSCALE, ResultTable)
    from widgets.summary_bar import SUMMARY_SCOPE_TEXT, SummaryBar

    app = QApplication.instance() or QApplication([])

    print("\n[1] core：共享排序 / 筛选谓词 / 显示文案")
    check("VERDICT_SORT_KEYS 固定顺序（六态 → 过渡态 → unknown）",
          VERDICT_SORT_KEYS == (
              "true_lossless", "suspected_upscale", "fake_lossless",
              "lossy_transcode", "error", "drm",
              "analyzing", "pending", "cancelled", "unknown"),
          str(VERDICT_SORT_KEYS))
    check("VERDICT_SORT_RANK 与 VERDICT_SORT_KEYS 逐项一致",
          all(VERDICT_SORT_RANK[k] == i
              for i, k in enumerate(VERDICT_SORT_KEYS)))
    check("两侧聚合文案",
          VERDICT_GROUP_LABELS == {
              "true_side": "真无损侧（含疑似升频）",
              "fake_side": "假无损侧（含有损转码）"},
          str(VERDICT_GROUP_LABELS))
    check("四个精确项文案 / 键",
          VERDICT_KEY_FILTER_LABELS == (
              ("true_lossless", "严格真无损"),
              ("suspected_upscale", "疑似升频"),
              ("fake_lossless", "假无损（狭义）"),
              ("lossy_transcode", "有损转码")),
          str(VERDICT_KEY_FILTER_LABELS))

    items = golden.build_items()
    by_name = {name: it for name, it, _k in items}
    by_key = {}
    for name, it, key in items:
        by_key.setdefault(key, set()).add(name)

    def keys_for(spec):
        return {name for name, it, _k in items
                if verdict_matches_filter(it, spec)}

    check("谓词 true_side = true_lossless + suspected_upscale",
          keys_for("true_side") == (by_key["true_lossless"]
                                    | by_key["suspected_upscale"]),
          str(keys_for("true_side")))
    check("谓词 fake_side = fake_lossless + lossy_transcode",
          keys_for("fake_side") == (by_key["fake_lossless"]
                                    | by_key["lossy_transcode"]),
          str(keys_for("fake_side")))
    check("error / drm / 过渡态不属于任一组（不是 not is_fake）",
          all(not verdict_matches_filter(by_name[n], "true_side")
              and not verdict_matches_filter(by_name[n], "fake_side")
              for key in ("error", "drm", "analyzing", "pending",
                          "cancelled")
              for n in by_key[key]))
    check("六态精确谓词逐键命中",
          all(keys_for(k) == by_key[k] for k in VERDICT_KEYS),
          str({k: sorted(keys_for(k)) for k in VERDICT_KEYS}))
    check("verdict_sort_rank：六态在前、过渡态在后、unknown 最后",
          all(verdict_sort_rank(by_name[n]) < verdict_sort_rank(
              by_name["09_analyzing.flac"])
              for n in ("01_true_lossless.flac", "03_lossy_transcode.mp3",
                        "07_error.flac", "08_drm.m4p"))
          and verdict_sort_rank(by_name["09_analyzing.flac"])
          < verdict_sort_rank(by_name["10_pending.flac"])
          < verdict_sort_rank(by_name["11_cancelled.flac"])
          < VERDICT_SORT_RANK["unknown"])

    # 给 GUI 用的唯一 filepath
    gui_items = []
    for idx, (name, it, key) in enumerate(golden.build_items()):
        it.filepath = f"C:/bl008_step2/{idx:02d}_{name}"
        gui_items.append((name, it, key))
    all_names = {name for name, _it, _k in gui_items}
    names_by_key = {}
    for name, _it, key in gui_items:
        names_by_key.setdefault(key, set()).add(name)

    print("\n[2] 结果表筛选：旧聚合入口改名 + 4 精确项")
    rt = ResultTable()
    rt.show()
    for _name, it, _k in gui_items:
        rt.add_row(it)
    app.processEvents()
    check("下拉项集合 / 顺序（含只看待处理）",
          [rt.combo_filter.itemText(i)
           for i in range(rt.combo_filter.count())] == list(FILTER_ITEMS),
          str([rt.combo_filter.itemText(i)
               for i in range(rt.combo_filter.count())]))
    check("旧聚合常量采用新文案",
          FILTER_TRUE == "真无损侧（含疑似升频）"
          and FILTER_FAKE == "假无损侧（含有损转码）"
          and FILTER_TRUE_LOSSLESS == "严格真无损"
          and FILTER_UPSCALE == "疑似升频"
          and FILTER_FAKE_LOSSLESS == "假无损（狭义）"
          and FILTER_LOSSY == "有损转码"
          and FILTER_PENDING == "只看待处理")
    expected_scope = {
        FILTER_ALL: all_names,
        FILTER_TRUE: names_by_key["true_lossless"]
        | names_by_key["suspected_upscale"],
        FILTER_FAKE: names_by_key["fake_lossless"]
        | names_by_key["lossy_transcode"],
        FILTER_TRUE_LOSSLESS: names_by_key["true_lossless"],
        FILTER_UPSCALE: names_by_key["suspected_upscale"],
        FILTER_FAKE_LOSSLESS: names_by_key["fake_lossless"],
        FILTER_LOSSY: names_by_key["lossy_transcode"],
        FILTER_PENDING: set(),
    }
    for label, want in expected_scope.items():
        rt.combo_filter.setCurrentText(label)
        rt.apply_filter(label)
        app.processEvents()
        got = {rt.proxy.index(r, 0).data()
               for r in range(rt.proxy.rowCount())}
        check(f"筛选「{label}」行集正确", got == want,
              f"got={sorted(got)} want={sorted(want)}")
    rt.combo_filter.setCurrentText(FILTER_FAKE_LOSSLESS)
    rt.apply_filter(FILTER_FAKE_LOSSLESS)
    rt.edit_search.setText("06_priority")
    rt.apply_filter(FILTER_FAKE_LOSSLESS)
    app.processEvents()
    got_search = {rt.proxy.index(r, 0).data()
                  for r in range(rt.proxy.rowCount())}
    check("搜索与六态精确筛选叠加（交集）",
          got_search == {"06_priority_24bit_cutoff.flac"},
          str(got_search))
    rt.edit_search.setText("")
    rt.combo_filter.setCurrentText(FILTER_ALL)
    rt.apply_filter(FILTER_ALL)
    rt.close()

    print("\n[3] 共享稳定六态排序")
    model = ResultTableModel()
    model.reset_rows([it for _name, it, _k in gui_items])
    model.sort_by_column(4, Qt.SortOrder.AscendingOrder)
    got_keys = [verdict_key(r) for r in model.rows]
    orig_keys = [key for _name, _it, key in gui_items]
    want_keys = sorted(orig_keys, key=lambda k: VERDICT_SORT_RANK[k])
    check("第 4 列排序按 VERDICT_SORT_RANK 稳定升序",
          got_keys == want_keys, f"got={got_keys} want={want_keys}")
    check("过渡态排在六态之后（单列定序）",
          got_keys[:2] == ["true_lossless", "suspected_upscale"]
          and got_keys[2:4] == ["fake_lossless", "fake_lossless"]
          and got_keys[4:7] == ["lossy_transcode", "error", "drm"]
          and got_keys[7:] == ["analyzing", "pending", "pending",
                               "cancelled"],
          str(got_keys))

    print("\n[4] 顶栏 SummaryBar（M-5 双卡可见消歧）")
    sb = SummaryBar()
    sb.show()
    sb.update_stats(10, 2, 87.3, true_count=6)
    app.processEvents()
    check("双卡标题改为「严格真无损」「假无损侧」",
          sb.card_true.title_label.text() == "严格真无损"
          and sb.card_fake.title_label.text() == "假无损侧",
          f"{sb.card_true.title_label.text()} / "
          f"{sb.card_fake.title_label.text()}")
    check("可见口径行未隐藏且含完整等式",
          (not sb.scope_label.isHidden())
          and FORMULA in sb.scope_label.text()
          and SUMMARY_SCOPE_TEXT == FORMULA,
          sb.scope_label.text())
    check("两张卡的可访问说明 / tooltip 含完整等式",
          all(FORMULA in c.accessibleDescription()
              and FORMULA in c.toolTip()
              for c in (sb.card_true, sb.card_fake)))
    check("可见副文案说明口径（含升频 / 含有损转码）",
          "不含升频" in sb.card_true.sub_label.text()
          and "含有损转码" in sb.card_fake.sub_label.text(),
          f"{sb.card_true.sub_label.text()} / "
          f"{sb.card_fake.sub_label.text()}")
    sb.update_stats(0, 0, 0.0)
    check("空统计仍保持口径文案",
          "不含升频" in sb.card_true.sub_label.text()
          and "含有损转码" in sb.card_fake.sub_label.text())
    sb.close()

    print("\n[5] 自然语言查询：verdict_keys 白名单 + 兼容交集")
    check("_QUERY_SYSTEM 声明 verdict_keys 与六态键",
          all(s in _QUERY_SYSTEM for s in (
              "verdict_keys", "true_lossless", "suspected_upscale",
              "fake_lossless", "lossy_transcode", "error", "drm")))
    parsed = parse_query_reply(
        '{"filters":{"verdict_keys":["true_lossless","fake_lossless",'
        '"unknown","analyzing","error","drm","true_lossless"]},'
        '"explain":"六态"}')
    check("verdict_keys 白名单清洗（仅留六态键、去重保序）",
          parsed["filters"].get("verdict_keys")
          == ["true_lossless", "fake_lossless", "error", "drm"],
          str(parsed["filters"]))
    parsed_bad = parse_query_reply(
        '{"filters":{"verdict_keys":["unknown","true_side","分析中"]}}')
    check("非白名单 verdict_keys 全部丢弃后不保留空字段",
          "verdict_keys" not in parsed_bad["filters"],
          str(parsed_bad["filters"]))
    parsed_str = parse_query_reply(
        '{"filters":{"verdict_keys":"true_lossless, suspected_upscale"}}')
    check("verdict_keys 字符串形态同样按白名单清洗",
          parsed_str["filters"].get("verdict_keys")
          == ["true_lossless", "suspected_upscale"],
          str(parsed_str["filters"]))

    def nl_names(filters):
        hits = apply_natural_query([it for _n, it, _k in gui_items],
                                   filters)
        return {it.filename for it in hits}

    check("verdict_keys=[true_lossless]",
          nl_names({"verdict_keys": ["true_lossless"]})
          == {"01_true_lossless.flac"})
    check("verdict_keys=[fake_lossless] 含 24bit+截止优先级行",
          nl_names({"verdict_keys": ["fake_lossless"]})
          == {"02_fake_lossless.flac",
              "06_priority_24bit_cutoff.flac"})
    check("verdict_keys 与 upscale_only 取交集",
          nl_names({"verdict_keys": ["true_lossless", "suspected_upscale"],
                    "upscale_only": True})
          == {"04_suspected_upscale.flac"})
    check("verdict_keys 与 is_fake=True 取交集",
          nl_names({"verdict_keys": ["fake_lossless", "lossy_transcode"],
                    "is_fake": True})
          == {"02_fake_lossless.flac", "03_lossy_transcode.mp3",
              "06_priority_24bit_cutoff.flac"})
    check("verdict_keys 与 is_fake=False 取交集",
          nl_names({"verdict_keys": ["true_lossless", "suspected_upscale"],
                    "is_fake": False})
          == {"01_true_lossless.flac", "04_suspected_upscale.flac"})
    check("verdict_keys 与矛盾旧条件 → 空集",
          nl_names({"verdict_keys": ["true_lossless"], "is_fake": True})
          == set())
    check("旧 is_fake / upscale_only 兼容面不变",
          nl_names({"is_fake": True})
          == {"02_fake_lossless.flac", "03_lossy_transcode.mp3",
              "06_priority_24bit_cutoff.flac"}
          and nl_names({"upscale_only": True})
          == {"04_suspected_upscale.flac"})
    check("normalize_item 带 verdict_key",
          all(qf.normalize_item(it).get("verdict_key") == key
              for _name, it, key in gui_items))

    row_ok = []
    for rel_path, spec, key in golden.DONE_SPECS:
        metrics = {
            "meta": dict(spec["meta"]),
            "cutoffs": dict(spec["cutoffs"]),
            "dr": spec["dr"],
            "correlation": spec["correlation"],
            "fake_lossless": spec["is_fake"],
            "fake_reasons": list(spec["fake_reasons"]),
            "score": spec["score"],
        }
        if spec.get("upscale_hint"):
            metrics["upscale_hint"] = spec["upscale_hint"]
        row = {"rel_path": rel_path, "is_fake": int(spec["is_fake"]),
               "score": spec["score"], "metrics": metrics}
        tr = qf.normalize_track_row(row, "D:/LIB", "测试库")
        row_ok.append(tr is not None and tr.get("verdict_key") == key
                      and qf.matches(tr, {"verdict_keys": [key]}))
    check("normalize_track_row 同口径产出 verdict_key（5 条 done 素材）",
          all(row_ok))

    print("\n[6] 导出范围（M-1）：verdict_key 谓词 + CSV / HTML 回归")
    tmp_root = Path(tempfile.mkdtemp(prefix="bl008_step2_export_"))
    keep_export_dir = str(tmp_root)

    class _FakeQMBtn:
        def __init__(self, text, role):
            self._text = text
            self.role = role

        def text(self):
            return self._text

    _RealQMB = AC.QMessageBox

    class _FakeQMB:
        ButtonRole = _RealQMB.ButtonRole
        choice = None
        last = None

        def __init__(self, parent=None):
            self._buttons = []
            self.title = ""
            self.body = ""
            _FakeQMB.last = self

        def setWindowTitle(self, t):
            self.title = t

        def setText(self, t):
            self.body = t

        def addButton(self, text, role=None):
            b = _FakeQMBtn(text, role)
            self._buttons.append(b)
            return b

        def exec(self):
            return 0

        def clickedButton(self):
            for b in self._buttons:
                if b.text() == _FakeQMB.choice:
                    return b
            return None

    class _FakeLog:
        def __init__(self):
            self.lines = []
            self.errors = []

        def log(self, msg):
            self.lines.append(str(msg))

        def log_error(self, msg):
            self.errors.append(str(msg))

    class _FakeMW(QWidget):
        def __init__(self, items):
            super().__init__()
            self._results = {it.filepath: it for _n, it, _k in items}
            self.result_table = SimpleNamespace(selected_paths=lambda: [])
            self._current_folder = str(tmp_root)
            self.log_panel = _FakeLog()

    def pick(choice, selected_paths=None):
        _FakeQMB.choice = choice
        _FakeQMB.last = None
        old = AC.QMessageBox
        AC.QMessageBox = _FakeQMB
        try:
            mw = _FakeMW(gui_items)
            if selected_paths is not None:
                mw.result_table = SimpleNamespace(
                    selected_paths=lambda: list(selected_paths))
            ops = AC.FileOpsController(mw)
            res = ops._pick_scope("测试范围", allow_fake_filter=True,
                                  allow_true_filter=True)
        finally:
            AC.QMessageBox = old
        return res, [b.text() for b in _FakeQMB.last._buttons]

    res, labels = pick("取消")
    check("导出范围按钮文案 / 顺序（两侧聚合 + 4 精确项）",
          labels == ["全部文件", "真无损侧（含疑似升频）",
                     "假无损侧（含有损转码）", "严格真无损", "疑似升频",
                     "假无损（狭义）", "有损转码", "取消"], str(labels))
    check("取消返回 None", res is None)
    scope_ok = {
        "全部文件": all_names,
        "真无损侧（含疑似升频）": names_by_key["true_lossless"]
        | names_by_key["suspected_upscale"],
        "假无损侧（含有损转码）": names_by_key["fake_lossless"]
        | names_by_key["lossy_transcode"],
        "严格真无损": names_by_key["true_lossless"],
        "疑似升频": names_by_key["suspected_upscale"],
        "假无损（狭义）": names_by_key["fake_lossless"],
        "有损转码": names_by_key["lossy_transcode"],
    }
    for label, want in scope_ok.items():
        res, _ = pick(label)
        got = {it.filename for it in (res or [])}
        check(f"范围「{label}」集合正确", got == want,
              f"got={sorted(got)} want={sorted(want)}")
    # M-1：旧「仅真无损」= not is_fake 会混入 DRM / 未完成 / error；
    # 新谓词严格按 verdict_key，必须排除这些非 done 行。
    res_strict, _ = pick("严格真无损")
    strict_names = {it.filename for it in res_strict}
    forbidden = (names_by_key["error"] | names_by_key["drm"]
                 | names_by_key["analyzing"] | names_by_key["pending"]
                 | names_by_key["cancelled"])
    check("M-1 严格真无损有意排除 DRM / error / 未完成行",
          not (strict_names & forbidden) and strict_names ==
          {"01_true_lossless.flac"}, str(sorted(strict_names)))

    sel_path = gui_items[0][1].filepath
    res_sel, labels_sel = pick("仅选中行（1）", [sel_path])
    check("有选中行时出现「仅选中行（N）」且返回该行",
          "仅选中行（1）" in labels_sel
          and {it.filename for it in (res_sel or [])}
          == {"01_true_lossless.flac"},
          str(labels_sel))

    class _FakeFD:
        out_path = ""

        @staticmethod
        def getSaveFileName(*args, **kwargs):
            return (_FakeFD.out_path, "")

    class _FakeID:
        @staticmethod
        def getItem(*args, **kwargs):
            return ("旧版兼容（旧列＋旧行集合）", True)

    def run_export(kind, choice, filename):
        out_path = tmp_root / filename
        _FakeFD.out_path = str(out_path)
        _FakeQMB.choice = choice
        _FakeQMB.last = None
        old_box, old_fd, old_id = AC.QMessageBox, AC.QFileDialog, AC.QInputDialog
        AC.QMessageBox, AC.QFileDialog, AC.QInputDialog = _FakeQMB, _FakeFD, _FakeID
        try:
            mw = _FakeMW(gui_items)
            ops = AC.FileOpsController(mw)
            if kind == "csv":
                ops.on_export_csv()
            else:
                ops.on_report()
        finally:
            AC.QMessageBox, AC.QFileDialog, AC.QInputDialog = old_box, old_fd, old_id
        return Path(out_path), mw

    csv_path, csv_mw = run_export("csv", "严格真无损",
                                  "strict_true.csv")
    csv_rows = []
    if csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            csv_rows = list(csv.DictReader(f))
    check("M-1 CSV 回归：严格真无损只写 true_lossless（DRM/error 不写入）",
          len(csv_rows) == 1
          and csv_rows[0].get("文件名") == "01_true_lossless"
          and not csv_mw.log_panel.errors,
          str([r.get("文件名") for r in csv_rows]))
    check("M-1 CSV 回归：导出范围不含假无损 / 升频行",
          all(r.get("文件名") in ("01_true_lossless",) for r in csv_rows)
          and len(csv_rows) == 1)

    html_path, html_mw = run_export("html", "严格真无损",
                                    "strict_true.html")
    html_text = html_path.read_text(encoding="utf-8") if html_path.exists() \
        else ""
    tbody = (html_text.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
             if "<tbody>" in html_text else "")
    check("M-1 HTML 回归：严格真无损明细只 1 行",
          tbody.count("<tr ") == 1
          and "01_true_lossless.flac" in tbody
          and not html_mw.log_panel.errors,
          f"rows={tbody.count('<tr ')}")
    check("M-1 HTML 回归：DRM / 未完成 / error / 假无损 / 升频均不出现",
          all(name not in html_text for name in (
              "02_fake_lossless.flac", "03_lossy_transcode.mp3",
              "04_suspected_upscale.flac", "06_priority_24bit_cutoff.flac",
              "07_error.flac", "08_drm.m4p", "09_analyzing.flac",
              "10_pending.flac", "11_cancelled.flac")),
          "")

    shutil.rmtree(keep_export_dir, ignore_errors=True)
    shutil.rmtree(_settings_dir, ignore_errors=True)
    shutil.rmtree(_cfg_dir, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
