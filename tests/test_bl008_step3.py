#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-008 Step 3（CSV + HTML 收口 / M-6 + M-7）验收测试。

覆盖：
1. core.csv_exporter：legacy 默认旧 17 列 + 旧行集合逐字节不变；six 追加
   verdict_key / verdict_label / verdict_group（17+3 固定顺序），纳入当前内存
   error 行、排除过渡态；error 行旧 17 列空白模板（文件名 stem 公式转义 +
   完整路径，其余为空）；verdict_group 仅 done 四态落组；
2. CLI export --verdict-csv legacy|six：默认 legacy；非 CSV 显式传 legacy
   或 six 均报 E_BAD_ARGS（json / md / html × 两值 6 个负例）；six 输出 20 列、
   done + DRM、行序与取值；capabilities 声明参数；
3. GUI 导出 CSV：二选一对话框文案 / 默认 index=0 / 取消不写文件；legacy 旧
   列 + 旧行集合；six 20 列 + done + DRM + 当前内存 error、排除过渡态；
4. HTML（M-7）：旧 6 卡 DOM / 文案 / 数值、fake-row、证据卡标题不变；新增
   <section id="verdict-six-summary" data-section="verdict-six"> 六键齐全
   且固定序含 0 项；每行 data-verdict；过渡态单列且不进六态合计。

运行: python tests/test_bl008_step3.py
"""

import csv
import io
import os
import re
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


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def _read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def main():
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication, QWidget

    _settings_dir = tempfile.mkdtemp(prefix="soniccheck_bl008_step3_settings_")
    _cfg_dir = tempfile.mkdtemp(prefix="soniccheck_bl008_step3_cfg_")
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      _settings_dir)
    os.environ["SONICCHECK_CONFIG_DIR"] = _cfg_dir

    import app_controllers as AC
    import bl008_snapshot_util as snap_util
    import golden_verdict_fixture as golden
    from core import csv_exporter as ce
    from core.html_report import export_html_report
    from core.verdicts import (TRANSITIONAL_KEYS, VERDICT_KEYS,
                               VERDICT_LABEL_BY_KEY)
    from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED,
                                    STATUS_DONE, STATUS_DRM, STATUS_ERROR,
                                    STATUS_PENDING, ResultItem)

    base = Path(tempfile.mkdtemp(prefix="bl008_step3_"))
    out_dir = base / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    items = []
    for idx, (name, it, key) in enumerate(golden.build_items()):
        it.filepath = f"C:/bl008_step3/{idx:02d}_{name}"
        items.append((name, it, key))
    by_name = {name: it for name, it, _k in items}
    by_key = {}
    for name, _it, key in items:
        by_key.setdefault(key, set()).add(name)

    print("\n[1] core.csv_exporter：legacy 不变 + six 17+3 列 / 行集合 / 空值")

    legacy_path = out_dir / "core_legacy.csv"
    n_legacy = ce.export_csv([it for _n, it, _k in items], str(legacy_path))
    cols_l, rows_l = _read_csv(legacy_path)
    check("legacy 默认：旧 17 列名 / 顺序完全不变",
          cols_l == ce.CSV_COLUMNS and len(cols_l) == 17, str(cols_l))
    check("legacy 默认：只导 done + DRM（6 行；error / 过渡态不写入）",
          n_legacy == 6 and len(rows_l) == 6
          and {r["文件名"] for r in rows_l} == {
              "01_true_lossless", "02_fake_lossless", "03_lossy_transcode",
              "04_suspected_upscale", "06_priority_24bit_cutoff", "08_drm"},
          f"n={n_legacy} rows={[r['文件名'] for r in rows_l]}")

    legacy2_path = out_dir / "core_legacy_explicit.csv"
    ce.export_csv([it for _n, it, _k in items], str(legacy2_path),
                  verdict_csv="legacy")
    check("legacy 显式传参：与默认输出逐字节一致",
          legacy_path.read_bytes() == legacy2_path.read_bytes())

    six_path = out_dir / "core_six.csv"
    n_six = ce.export_csv([it for _n, it, _k in items], str(six_path),
                          verdict_csv="six")
    cols_s, rows_s = _read_csv(six_path)
    check("six：旧 17 列原样在前 + 固定追加 3 列（共 20 列）",
          cols_s == ce.CSV_COLUMNS + [
              "verdict_key", "verdict_label", "verdict_group"]
          and cols_s[:17] == ce.CSV_COLUMNS, str(cols_s))
    six_names = [r["文件名"] for r in rows_s]
    check("six：GUI 行集合 = done + DRM + 当前内存 error（7 行；排除过渡态）",
          n_six == 7 and len(rows_s) == 7
          and six_names == [
              "01_true_lossless", "02_fake_lossless", "03_lossy_transcode",
              "04_suspected_upscale", "06_priority_24bit_cutoff",
              "07_error", "08_drm"],
          f"n={n_six} names={six_names}")
    rows_map = {r["文件名"]: r for r in rows_s}
    expected_triplets = {
        "01_true_lossless": ("true_lossless", "真无损", "true_side"),
        "02_fake_lossless": ("fake_lossless", "假无损", "fake_side"),
        "03_lossy_transcode": ("lossy_transcode", "有损转码", "fake_side"),
        "04_suspected_upscale": ("suspected_upscale", "疑似升频", "true_side"),
        "06_priority_24bit_cutoff": ("fake_lossless", "假无损", "fake_side"),
        "07_error": ("error", "失败", ""),
        "08_drm": ("drm", "DRM 保护", ""),
    }
    ok_triplets = True
    for name, want in expected_triplets.items():
        r = rows_map.get(name) or {}
        got = (r.get("verdict_key"), r.get("verdict_label"),
               r.get("verdict_group"))
        if got != want:
            ok_triplets = False
            print(f"    mismatch {name}: got={got} want={want}")
    check("six：追加三列取值 / 空值规则（含 24bit+截止优先级 → fake_lossless；"
          "error / DRM group 为空）", ok_triplets)
    err_rows = [r for r in rows_s if r["文件名"] == "07_error"]
    err_row = err_rows[0] if err_rows else {}
    check("six：error 行旧 17 列 = 空白模板（仅文件名 stem 与完整路径）",
          err_row.get("完整路径") == by_name["07_error.flac"].filepath
          and all(err_row.get(c, "") == "" for c in ce.CSV_COLUMNS
                  if c not in ("文件名", "完整路径")),
          str({k: v for k, v in err_row.items() if v}))
    drm_row = rows_map.get("08_drm") or {}
    check("six：DRM 行旧 17 列仍与 legacy 完全一致",
          all(drm_row.get(c) == next(
              (r for r in rows_l if r["文件名"] == "08_drm"), {}).get(c)
              for c in ce.CSV_COLUMNS))

    # 独立补一条错误文件名以 = 开头，验证 error 行也走 _esc_formula
    bad_err = ResultItem(filename="=evil.flac", stem="=evil",
                         filepath="D:/x/=evil.flac", status=STATUS_ERROR,
                         error_message="boom", detail={})
    bad_path = out_dir / "core_six_bad_error.csv"
    ce.export_csv([by_name["01_true_lossless.flac"], bad_err], str(bad_path),
                  verdict_csv="six")
    _cols_b, rows_b = _read_csv(bad_path)
    bad_row = next((r for r in rows_b if r["verdict_key"] == "error"), {})
    check("six：error 行文件名公式注入防护（_esc_formula）",
          bad_row.get("文件名") == "'=evil"
          and bad_row.get("完整路径") == "D:/x/=evil.flac"
          and bad_row.get("verdict_group") == "",
          str(bad_row))

    orig_vk = ce.verdict_key
    try:
        ce.verdict_key = lambda _item: "unknown"
        cell_unknown = ce._verdict_cells(SimpleNamespace(status=STATUS_DONE))
    finally:
        ce.verdict_key = orig_vk
    check("six：unknown 兜底 → verdict_label=未知 / verdict_group 空",
          cell_unknown == {"verdict_key": "unknown",
                           "verdict_label": "未知", "verdict_group": ""},
          str(cell_unknown))
    check("six：verdict_label 取自 VERDICT_LABEL_BY_KEY",
          all(r["verdict_label"] == VERDICT_LABEL_BY_KEY[r["verdict_key"]]
              for r in rows_s if r["verdict_key"] != "unknown"))

    print("\n[2] CLI export --verdict-csv：默认 legacy / six / 非 CSV 负例 / capabilities")
    root = base / "lib"
    info = golden.build_library(root)
    cli_cfg = base / "cli_cfg"

    def run_json(args):
        proc = snap_util.run_cli(args, cli_cfg)
        try:
            env = __import__("json").loads(proc.stdout)
        except Exception:  # noqa: BLE001
            env = {}
        return proc.returncode, env, proc

    rc, env, _ = run_json(["capabilities"])
    cap = env.get("data") or {}
    exp_entry = next((c for c in cap.get("commands") or []
                      if c.get("name") == "export"), {})
    exp_params = {p.get("name"): p for p in exp_entry.get("params") or []}
    vcp = exp_params.get("--verdict-csv") or {}
    check("capabilities：export 声明 --verdict-csv（choice legacy|six，默认 legacy）",
          rc == 0 and vcp.get("type") == "choice"
          and vcp.get("choices") == ["legacy", "six"]
          and vcp.get("default") == "legacy"
          and "verdict_group" in str(vcp.get("description")), str(vcp))

    cli_def = out_dir / "cli_default.csv"
    rc, env, _ = run_json(["export", str(root), "--format", "csv",
                           "--out", str(cli_def)])
    check("CLI export csv 默认（未传 --verdict-csv）成功",
          rc == 0 and env.get("ok") is True, f"rc={rc} env={env.get('error')}")
    cli_leg = out_dir / "cli_legacy.csv"
    rc2, env2, _ = run_json(["export", str(root), "--format", "csv",
                             "--out", str(cli_leg),
                             "--verdict-csv", "legacy"])
    check("CLI 默认 legacy 与显式 legacy 输出逐字节一致",
          rc2 == 0 and cli_def.read_bytes() == cli_leg.read_bytes(),
          f"rc={rc2}")
    cols_cd, rows_cd = _read_csv(cli_def)
    check("CLI legacy：17 列 / done + DRM 6 行 / 旧快照口径一致",
          cols_cd == ce.CSV_COLUMNS and len(rows_cd) == 6
          and all("verdict_key" not in r for r in rows_cd))

    cli_six = out_dir / "cli_six.csv"
    rc3, env3, _ = run_json(["export", str(root), "--format", "csv",
                             "--out", str(cli_six),
                             "--verdict-csv", "six"])
    cols_cs, rows_cs = _read_csv(cli_six)
    six_keys = {r["文件名"]: (r["verdict_key"], r["verdict_label"],
                             r["verdict_group"]) for r in rows_cs}
    check("CLI six：20 列 / 5 done + 1 DRM（6 行，无历史 error）/ rel_path 升序",
          rc3 == 0 and cols_cs == ce.CSV_COLUMNS + [
              "verdict_key", "verdict_label", "verdict_group"]
          and len(rows_cs) == 6
          and [r["文件名"] for r in rows_cs] == [
              "01_true_lossless", "02_fake_lossless", "03_lossy_transcode",
              "04_suspected_upscale", "06_priority_24bit_cutoff", "locked"]
          and (env3.get("data") or {}).get("rows_exported") == 6,
          f"rc={rc3} rows={[r['文件名'] for r in rows_cs]}")
    check("CLI six：键 / 标签 / group 正确；DRM group 为空、不进 true_side",
          six_keys.get("01_true_lossless") == ("true_lossless", "真无损", "true_side")
          and six_keys.get("04_suspected_upscale") == (
              "suspected_upscale", "疑似升频", "true_side")
          and six_keys.get("02_fake_lossless") == (
              "fake_lossless", "假无损", "fake_side")
          and six_keys.get("06_priority_24bit_cutoff") == (
              "fake_lossless", "假无损", "fake_side")
          and six_keys.get("03_lossy_transcode") == (
              "lossy_transcode", "有损转码", "fake_side")
          and six_keys.get("locked") == ("drm", "DRM 保护", ""),
          str(six_keys))

    neg_ok = True
    neg_detail = []
    for fmt in ("json", "md", "html"):
        for val in ("legacy", "six"):
            p = out_dir / f"neg_{fmt}_{val}.out"
            rc, env, _ = run_json(["export", str(root), "--format", fmt,
                                   "--out", str(p),
                                   "--verdict-csv", val])
            err = env.get("error") or {}
            det = err.get("details") or {}
            ok_neg = (rc == 2 and env.get("ok") is False
                      and err.get("code") == "E_BAD_ARGS"
                      and det.get("param") == "--verdict-csv"
                      and det.get("format") == fmt
                      and det.get("value") == val
                      and not p.exists())
            if not ok_neg:
                neg_ok = False
                neg_detail.append(f"{fmt}/{val}: rc={rc} err={err}")
    check("CLI 非 CSV 显式传 --verdict-csv（json/md/html × legacy/six）全部 "
          "E_BAD_ARGS(param=--verdict-csv) 且不写文件",
          neg_ok, "; ".join(neg_detail[:3]))

    json_ok_path = out_dir / "no_flag.json"
    rc, env, _ = run_json(["export", str(root), "--format", "json",
                           "--out", str(json_ok_path)])
    check("CLI 非 CSV 省略 --verdict-csv 仍正常导出（默认不被误杀）",
          rc == 0 and json_ok_path.is_file(), f"rc={rc} err={env.get('error')}")

    rc, env, _ = run_json(["export", str(root), "--format", "csv",
                           "--out", str(out_dir / "eq_six.csv"),
                           "--verdict-csv=six"])
    eq_exists = (out_dir / "eq_six.csv").is_file()
    check("CLI --verdict-csv=six 等号形式同样生效",
          rc == 0 and eq_exists, f"rc={rc} err={env.get('error')}")

    print("\n[3] GUI 导出 CSV 二选一：默认 legacy / six 行集合 / 取消")
    app = QApplication.instance() or QApplication([])
    gui_items = []
    for idx, (name, it, key) in enumerate(golden.build_items()):
        it.filepath = str(base / "gui" / f"{idx:02d}_{name}")
        gui_items.append((name, it, key))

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
            _FakeQMB.last = self

        def setWindowTitle(self, t):
            pass

        def setText(self, t):
            pass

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
        def __init__(self, its):
            super().__init__()
            self._results = {it.filepath: it for _n, it, _k in its}
            self.result_table = SimpleNamespace(selected_paths=lambda: [])
            self._current_folder = str(base / "gui")
            self.log_panel = _FakeLog()

    class _FakeFD:
        out_path = ""
        calls = []

        @staticmethod
        def getSaveFileName(*args, **kwargs):
            _FakeFD.calls.append((args, kwargs))
            return (_FakeFD.out_path, "")

    class _FakeID:
        answer = ("旧版兼容（旧列＋旧行集合）", True)
        calls = []

        @staticmethod
        def getItem(*args, **kwargs):
            _FakeID.calls.append((args, kwargs))
            return _FakeID.answer

    def run_gui_export(mode_answer, filename):
        out_path = base / "gui_out" / filename
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _FakeQMB.choice = "全部文件"
        _FakeFD.out_path = str(out_path)
        _FakeID.answer = mode_answer
        _FakeID.calls = []
        _FakeFD.calls = []
        old_box, old_fd, old_id = AC.QMessageBox, AC.QFileDialog, AC.QInputDialog
        AC.QMessageBox, AC.QFileDialog, AC.QInputDialog = (
            _FakeQMB, _FakeFD, _FakeID)
        try:
            mw = _FakeMW(gui_items)
            ops = AC.FileOpsController(mw)
            ops.on_export_csv()
        finally:
            AC.QMessageBox, AC.QFileDialog, AC.QInputDialog = old_box, old_fd, old_id
        return out_path, mw

    legacy_label, six_label = [lbl for _m, lbl in ce.CSV_VERDICT_MODE_LABELS]
    check("GUI 二选一文案固定（默认项第一）",
          ce.CSV_VERDICT_MODE_LABELS == (
              ("legacy", "旧版兼容（旧列＋旧行集合）"),
              ("six", "六态完整（追加 verdict_key / verdict_label / verdict_group）")),
          str(ce.CSV_VERDICT_MODE_LABELS))

    gui_leg_path, gui_leg_mw = run_gui_export((legacy_label, True),
                                             "gui_legacy.csv")
    id_call = _FakeID.calls[0] if _FakeID.calls else ((), {})
    id_args, id_kwargs = id_call
    items_arg = id_args[3] if len(id_args) > 3 else None
    current_arg = id_args[4] if len(id_args) > 4 else None
    editable_arg = id_args[5] if len(id_args) > 5 else None
    check("GUI 模式对话框：选项文案正确 / current=0（默认旧版兼容）/ 不可编辑",
          list(items_arg or []) == [legacy_label, six_label]
          and current_arg == 0 and editable_arg is False
          and len(_FakeFD.calls) == 1,
          f"args={id_args} kwargs={id_kwargs}")
    g_cols_l, g_rows_l = _read_csv(gui_leg_path)
    check("GUI legacy：17 列 / done + DRM 6 行（error 不写入）",
          g_cols_l == ce.CSV_COLUMNS and len(g_rows_l) == 6
          and all(r.get("文件名") != "07_error" for r in g_rows_l)
          and not gui_leg_mw.log_panel.errors,
          str([r["文件名"] for r in g_rows_l]))

    gui_six_path, gui_six_mw = run_gui_export((six_label, True),
                                             "gui_six.csv")
    g_cols_s, g_rows_s = _read_csv(gui_six_path)
    g_names = [r["文件名"] for r in g_rows_s]
    check("GUI six：20 列 / done + DRM + 当前内存 error（7 行；排除过渡态）",
          g_cols_s == ce.CSV_COLUMNS + [
              "verdict_key", "verdict_label", "verdict_group"]
          and len(g_rows_s) == 7
          and g_names == [
              "01_true_lossless", "02_fake_lossless", "03_lossy_transcode",
              "04_suspected_upscale", "06_priority_24bit_cutoff",
              "07_error", "08_drm"]
          and not any(n in g_names for n in (
              "09_analyzing", "10_pending", "11_cancelled",
              "12_weird_status"))
          and not gui_six_mw.log_panel.errors,
          str(g_names))
    g_map = {r["文件名"]: r for r in g_rows_s}
    check("GUI six：error / DRM / done 的追加列取值符合 M-6",
          (g_map.get("07_error") or {}).get("verdict_key") == "error"
          and (g_map.get("07_error") or {}).get("verdict_label") == "失败"
          and (g_map.get("07_error") or {}).get("verdict_group") == ""
          and (g_map.get("08_drm") or {}).get("verdict_key") == "drm"
          and (g_map.get("08_drm") or {}).get("verdict_group") == ""
          and (g_map.get("04_suspected_upscale") or {}).get("verdict_group")
          == "true_side"
          and (g_map.get("03_lossy_transcode") or {}).get("verdict_group")
          == "fake_side", str(g_map.get("07_error")))

    cancel_path, cancel_mw = run_gui_export((legacy_label, False),
                                           "gui_cancel.csv")
    check("GUI 取消模式选择：不弹保存框、不写文件",
          not cancel_path.exists() and len(_FakeFD.calls) == 0
          and not cancel_mw.log_panel.errors)

    print("\n[4] HTML（M-7）：旧卡 / fake-row / 证据卡不变 + 六态区 + data-verdict")
    html_path = out_dir / "report_six.html"
    all_items = [it for _n, it, _k in items]
    n_rows = export_html_report(all_items, str(base), str(html_path))
    html_text = html_path.read_text(encoding="utf-8")
    done = [it for it in all_items if it.status == STATUS_DONE]
    fake = [it for it in done if it.is_fake]
    drm = [it for it in all_items if it.status == STATUS_DRM]
    err = len(all_items) - len(done) - len(drm)
    avg = sum(it.score for it in done) / len(done) if done else 0.0
    old_cards = (
        '<div class="cards">\n'
        f'<div class="card"><div class="num">{len(done)}</div>扫描成功</div>\n'
        f'<div class="card true"><div class="num">{len(done) - len(fake)}</div>真无损</div>\n'
        f'<div class="card fake"><div class="num">{len(fake)}</div>假无损</div>\n'
        f'<div class="card"><div class="num">{len(drm)}</div>DRM 保护</div>\n'
        f'<div class="card err"><div class="num">{err}</div>失败/其他</div>\n'
        f'<div class="card"><div class="num">{avg:.1f}</div>平均评分</div>\n'
        '</div>')
    check("HTML：旧 6 张汇总卡 DOM / 文案 / 数值完全保留",
          old_cards in html_text and html_text.count('<div class="cards">') == 1,
          f"done={len(done)} fake={len(fake)} drm={len(drm)} err={err}")
    check("HTML：明细行数不变，每行新增 data-verdict（11 行）",
          n_rows == 11 and len(re.findall(r'<tr class="[^"]*" data-verdict="[^"]+">',
                                          html_text)) == 11,
          f"n_rows={n_rows}")

    sec_match = re.search(
        r'<section id="verdict-six-summary" data-section="verdict-six".*?</section>',
        html_text, re.DOTALL)
    section = sec_match.group(0) if sec_match else ""
    six_items = re.findall(
        r'<li data-verdict="([a-z_]+)" data-count="(\d+)"', section)
    check("HTML：六态汇总区存在，六键固定序齐全且含 0 项结构",
          [(k, int(v)) for k, v in six_items] == [
              ("true_lossless", 1), ("suspected_upscale", 1),
              ("fake_lossless", 2), ("lossy_transcode", 1),
              ("error", 1), ("drm", 1)],
          str(six_items))
    check("HTML：六态合计 7，不含过渡态（analyzing/pending/cancelled 单列）",
          "六态合计 7" in section
          and re.findall(r'data-transitional="([a-z]+)" data-count="(\d+)"',
                         section) == [
              ("analyzing", "1"), ("pending", "2"), ("cancelled", "1")],
          section[:500])

    # 明细 data-verdict 与逐行 verdict_key 一致；旧 fake-row / err-row 钩子不变
    row_pairs = re.findall(
        r'<tr class="([^"]*)" data-verdict="([^"]+)"><td>([^<]*)</td>',
        html_text)
    row_map = {name: (cls, key) for cls, key, name in row_pairs}
    expected_rows = {
        "01_true_lossless.flac": ("", "true_lossless"),
        "02_fake_lossless.flac": ("fake-row", "fake_lossless"),
        "03_lossy_transcode.mp3": ("fake-row", "lossy_transcode"),
        "04_suspected_upscale.flac": ("", "suspected_upscale"),
        "06_priority_24bit_cutoff.flac": ("fake-row", "fake_lossless"),
        "07_error.flac": ("err-row", "error"),
        "08_drm.m4p": ("", "drm"),
        "09_analyzing.flac": ("err-row", "analyzing"),
        "10_pending.flac": ("err-row", "pending"),
        "11_cancelled.flac": ("err-row", "cancelled"),
        "12_weird_status.flac": ("err-row", "pending"),
    }
    check("HTML：每行 data-verdict == verdict_key，旧 fake-row / err-row 类名不变",
          row_map == expected_rows, str({k: row_map.get(k) for k in expected_rows
                                         if row_map.get(k) != expected_rows[k]}))
    check("HTML：fake-row 仍只勾 done 假无损（3 行），err-row 仍为非 done 非 DRM（5 行）",
          html_text.count('class="fake-row"') == 3
          and html_text.count('class="err-row"') == 5)

    check("HTML：证据卡标题不变（默认仅假无损 3 张）",
          "02_fake_lossless.flac　假无损（评分 40）" in html_text
          and "03_lossy_transcode.mp3　假无损（评分 55）" in html_text
          and "06_priority_24bit_cutoff.flac　假无损（评分 35）" in html_text
          and "01_true_lossless.flac　真无损（评分 98）" not in html_text)

    html_true_path = out_dir / "report_true_cards.html"
    export_html_report(all_items, str(base), str(html_true_path),
                       include_true_cards=True)
    true_html = html_true_path.read_text(encoding="utf-8")
    check("HTML：include_true_cards=True 时旧证据卡标题仍为「真无损」",
          "01_true_lossless.flac　真无损（评分 98）" in true_html)

    cli_html = out_dir / "cli_export.html"
    rc, env, _ = run_json(["export", str(root), "--format", "html",
                           "--out", str(cli_html)])
    cli_html_text = cli_html.read_text(encoding="utf-8") if cli_html.is_file() else ""
    check("CLI export html 集成：旧输出含 M-7 六态区与 data-verdict，且无 verdict-csv 误报",
          rc == 0
          and '<section id="verdict-six-summary" data-section="verdict-six"' in cli_html_text
          and cli_html_text.count(" data-verdict=") == 12,
          f"rc={rc} count={cli_html_text.count(' data-verdict=')}")

    shutil.rmtree(base, ignore_errors=True)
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
