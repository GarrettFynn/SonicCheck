#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-008 Step 1（core + CLI 六态聚合契约）验收测试。

覆盖：
1. core.verdicts：两侧聚合常量 / verdict_group_of / verdict_group_counts；
   共享 golden fixture（六态 + 三种过渡态 + 优先级「24bit+截止」+ unknown 行）；
   旧 verdict_counts 契约（键形 / extra / unknown）不变；
2. capabilities / version：cli_schema_version 1.2、query 与 plan 范围参数新增
   --verdict-group（tag-write / report 不带）、conventions 口径说明；
3. query：--verdict-group true_side / fake_side 行集与计数、与 --verdict 互斥
   （E_BAD_ARGS + details 固定字段）、单值 --verdict fake_lossless 精确回归；
4. report：verdict_group_counts 只挂在报告文档（report 任意格式 envelope.data、
   report --out JSON、export --format json 文件）；md / html 正文不出现该字段；
   export stdout data 与 csv / html 文件不出现该字段；
5. plan：rename / organize / dedupe 支持 --verdict-group；与 --verdict 互斥同规则；
6. 旧输出快照回归：与 tests/fixtures/bl008_step1_legacy_snapshot.json 比对，
   差异只允许落在任务书 §5.6 白名单（协议版本 1.2、report 新字段、filters 回显
   verdict_group、capabilities 另见第 2 节；md / html 正文只允许 cli_schema_version
   版本行 1.0 → 1.2（Step 2 协议 1.2 契约更新，仅期望值随协议版本平移））。另：旧快照采于 v3.2.2，发版升 v3.3.0 后仅把
   app_version（meta / versions / 正文版本行）的期望同步为当前版本，其余仍逐键比对。

运行: python tests/test_bl008_step1.py
"""

import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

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


def main():
    from core.verdicts import (ALL_VERDICT_KEYS, TRANSITIONAL_KEYS,
                              VERDICT_GROUPS, VERDICT_GROUP_KEYS,
                              VERDICT_KEYS, verdict_counts, verdict_group_counts,
                              verdict_group_of, verdict_key)
    from cli.rows import count_rows_by_verdict
    import bl008_snapshot_util as snap_util
    import golden_verdict_fixture as golden

    print("\n[1] core：聚合常量 / 谓词 / 计数 / 旧契约")
    check("VERDICT_GROUPS 固定顺序",
          VERDICT_GROUPS == ("true_side", "fake_side"), str(VERDICT_GROUPS))
    check("VERDICT_GROUP_KEYS 只含 done 四态键",
          VERDICT_GROUP_KEYS == {
              "true_side": ("true_lossless", "suspected_upscale"),
              "fake_side": ("fake_lossless", "lossy_transcode")},
          str(VERDICT_GROUP_KEYS))

    want_group = {
        "true_lossless": "true_side", "suspected_upscale": "true_side",
        "fake_lossless": "fake_side", "lossy_transcode": "fake_side",
        "error": "", "drm": "", "analyzing": "", "pending": "",
        "cancelled": "", "unknown": "",
    }
    check("verdict_group_of 覆盖全部机器键（error/drm/过渡态/unknown 不属于任一组）",
          set(want_group) == set(ALL_VERDICT_KEYS)
          and all(verdict_group_of(k) == v for k, v in want_group.items()),
          str({k: verdict_group_of(k) for k in ALL_VERDICT_KEYS}))

    # golden items：六态 + 过渡态 + 优先级 + 未知状态降级
    items = golden.build_items()
    bad = [(name, verdict_key(it), key) for name, it, key in items
           if verdict_key(it) != key]
    check("golden items：逐条 verdict_key 与独立 oracle 一致", not bad, str(bad))
    by_name = {name: it for name, it, _k in items}
    pr = by_name["06_priority_24bit_cutoff.flac"]
    check("golden：24bit/DR仅 + 截止 同时存在 → fake_lossless（24bit 优先）",
          "24bit" in " ".join(pr.fake_reasons)
          and "截止" in " ".join(pr.fake_reasons)
          and verdict_key(pr) == "fake_lossless")

    c_legacy = verdict_counts([it for _n, it, _k in items])
    check("旧 verdict_counts（默认）键形不变：无 unknown、无过渡态",
          list(c_legacy) == list(VERDICT_KEYS)
          and c_legacy == {"true_lossless": 1, "suspected_upscale": 1,
                           "fake_lossless": 2, "lossy_transcode": 1,
                           "error": 1, "drm": 1}, str(c_legacy))
    c_all = verdict_counts([it for _n, it, _k in items],
                           include_transitional=True)
    check("旧 verdict_counts（含过渡态）键形不变",
          list(c_all) == list(VERDICT_KEYS) + list(TRANSITIONAL_KEYS)
          and "unknown" not in c_all
          and (c_all["analyzing"], c_all["pending"], c_all["cancelled"])
          == (1, 2, 1), str(c_all))

    g_items = verdict_group_counts(c_legacy)
    check("golden items 两侧聚合：true_side=2 / fake_side=3（error/drm 不进）",
          g_items == {"true_side": 2, "fake_side": 3}
          and list(g_items) == ["true_side", "fake_side"], str(g_items))

    # golden rows：六态键 + unknown + 过渡态（行字典口径）
    rows = golden.build_rows()
    c_rows = count_rows_by_verdict(rows)
    check("count_rows_by_verdict：六态键序不变，unknown 作为 extra 追加",
          list(c_rows)[:6] == list(VERDICT_KEYS)
          and {k: c_rows[k] for k in ["true_lossless", "lossy_transcode",
                                      "suspected_upscale", "fake_lossless",
                                      "error", "drm"]}
          == golden.ROWS_SIX_COUNTS
          and c_rows.get("unknown") == 1, str(c_rows))
    check("golden rows：过渡态行保留为 extra 键",
          all(c_rows.get(k) == 1 for k in golden.ROWS_TRANSITIONAL_COUNTS),
          str(c_rows))
    g_rows = verdict_group_counts(c_rows)
    check("golden rows 两侧聚合：unknown / error / drm / 过渡态全部不进",
          g_rows == golden.ROWS_GROUP_COUNTS, str(g_rows))
    pollute = dict(c_rows, error=9, drm=8, unknown=7, analyzing=6,
                   pending=5, cancelled=4)
    check("聚合对 extra 大计数免疫",
          verdict_group_counts(pollute) == {"true_side": 2, "fake_side": 2},
          str(verdict_group_counts(pollute)))
    check("聚合计数：缺失键按 0",
          verdict_group_counts({"true_lossless": 3})
          == {"true_side": 3, "fake_side": 0})

    # ---------------------------------------------------------------- 临时环境
    base = Path(tempfile.mkdtemp(prefix="sc_bl008_step1_"))
    cfg = base / "cfg"
    lib = base / "lib"
    info = golden.build_library(lib)

    def run_json(args):
        proc = snap_util.run_cli(args, cfg)
        try:
            env = json.loads(proc.stdout)
        except Exception:  # noqa: BLE001
            env = {}
        return proc.returncode, env, proc

    def _params_of(commands, name, sub=None):
        entry = next((c for c in commands if c.get("name") == name), None)
        if entry is None:
            return None
        if sub is not None:
            entry = next((s for s in (entry.get("subcommands") or [])
                          if s.get("name") == sub), None)
            if entry is None:
                return None
        return {p.get("name"): p for p in (entry.get("params") or [])}

    print("\n[2] capabilities / version：协议版本与参数面")
    rc, env, proc = run_json(["capabilities"])
    cap = env.get("data") or {}
    commands = cap.get("commands") or []
    qp = _params_of(commands, "query") or {}
    rp = _params_of(commands, "report") or {}
    ep = _params_of(commands, "export") or {}
    pg = qp.get("--verdict-group") or {}
    check("capabilities：envelope/cli_schema_version 均为 1.2",
          rc == 0 and env.get("schema_version") == "1.2"
          and cap.get("cli_schema_version") == "1.2",
          f"rc={rc} env={env.get('schema_version')} cap={cap.get('cli_schema_version')}")
    check("query params 含 --verdict-group（choice=true_side|fake_side，默认空）",
          pg.get("type") == "choice"
          and pg.get("choices") == ["true_side", "fake_side"]
          and pg.get("default") == ""
          and "互斥" in str(pg.get("description")), str(pg))
    check("report / export 不带 --verdict / --verdict-group",
          not ({"--verdict", "--verdict-group"} & set(rp))
          and not ({"--verdict", "--verdict-group"} & set(ep)),
          f"report={sorted(rp)} export={sorted(ep)}")
    sub_ok = {}
    for sub in ("rename", "organize", "dedupe", "tag-write"):
        sp = _params_of(commands, "plan", sub) or {}
        sub_ok[sub] = sp.get("--verdict-group")
    check("plan rename/organize/dedupe 带 --verdict-group（consistency）",
          all(sub_ok[s] and sub_ok[s].get("choices") == ["true_side", "fake_side"]
              for s in ("rename", "organize", "dedupe")),
          str({k: bool(v) for k, v in sub_ok.items()}))
    check("plan tag-write 不带 --verdict / --verdict-group",
          not sub_ok["tag-write"], str(sub_ok["tag-write"]))
    conv = cap.get("conventions") or {}
    vg = str(conv.get("verdict_groups") or "")
    check("conventions.verdict_groups 写明口径 / 出现位置 / 互斥",
          "true_side = true_lossless + suspected_upscale" in vg
          and "fake_side = fake_lossless + lossy_transcode" in vg
          and "error / drm" in vg and "unknown" in vg
          and "互斥" in vg and "verdict_group_counts" in vg, vg[:120])

    rc, env, _ = run_json(["version"])
    check("version：cli_schema_version=1.2、envelope 1.2",
          rc == 0 and env.get("schema_version") == "1.2"
          and (env.get("data") or {}).get("cli_schema_version") == "1.2",
          f"rc={rc} env={env.get('schema_version')} data={(env.get('data') or {}).get('cli_schema_version')}")

    print("\n[3] query：聚合过滤 / 互斥 / 精确单值回归")
    rc, env, _ = run_json(["query", str(lib), "--format", "json"])
    d = env.get("data") or {}
    check("query 默认：status ok / 6 行 / filters 回显 verdict_group 空串",
          rc == 0 and env.get("ok") is True
          and d.get("matched") == 6 and d.get("returned") == 6
          and (d.get("filters") or {}).get("verdict_group") == ""
          and "verdict_group" in (d.get("filters") or {}),
          str(d.get("filters")))
    check("query 默认：verdict_counts 与 golden 一致（键序六态）",
          d.get("verdict_counts") == info["verdict_counts"]
          and list(d.get("verdict_counts") or {}) == list(VERDICT_KEYS),
          str(d.get("verdict_counts")))
    check("query 默认：rows 排序与集合符合 golden",
          [r.get("rel_path") for r in (d.get("rows") or [])]
          == info["rel_paths"],
          str([r.get("rel_path") for r in (d.get("rows") or [])]))

    rc, env, _ = run_json(["query", str(lib), "--verdict-group", "true_side"])
    d = env.get("data") or {}
    rels = [r.get("rel_path") for r in (d.get("rows") or [])]
    check("query --verdict-group true_side：只含真无损侧两行（DRM 不在内）",
          rc == 0 and env.get("ok") is True and rels == [
              "01_true_lossless.flac", "04_suspected_upscale.flac"]
          and d.get("matched") == 2, str(rels))
    check("query true_side：counts 只含 true_lossless/suspected_upscale",
          d.get("verdict_counts") == {
              "true_lossless": 1, "lossy_transcode": 0,
              "suspected_upscale": 1, "fake_lossless": 0, "error": 0, "drm": 0},
          str(d.get("verdict_counts")))
    check("query true_side：filters.verdict_group 回显",
          (d.get("filters") or {}).get("verdict_group") == "true_side",
          str(d.get("filters")))

    rc, env, _ = run_json(["query", str(lib), "--verdict-group", "fake_side"])
    d = env.get("data") or {}
    rels = [r.get("rel_path") for r in (d.get("rows") or [])]
    check("query --verdict-group fake_side：含 24bit+截止 优先级行；不含 DRM",
          rc == 0 and rels == [
              "02_fake_lossless.flac", "03_lossy_transcode.mp3",
              "06_priority_24bit_cutoff.flac"] and d.get("matched") == 3,
          str(rels))
    check("query fake_side：counts 只含 fake_lossless/lossy_transcode",
          d.get("verdict_counts") == {
              "true_lossless": 0, "lossy_transcode": 1,
              "suspected_upscale": 0, "fake_lossless": 2, "error": 0, "drm": 0},
          str(d.get("verdict_counts")))
    check("query fake_side：filters.verdict_group 回显",
          (d.get("filters") or {}).get("verdict_group") == "fake_side",
          str(d.get("filters")))

    rc, env, _ = run_json(["query", str(lib), "--verdict", "fake_lossless"])
    d = env.get("data") or {}
    rels = [r.get("rel_path") for r in (d.get("rows") or [])]
    check("query --verdict fake_lossless 单值精确：只命中 02 / 06（不含 lossy）",
          rc == 0 and rels == ["02_fake_lossless.flac",
                               "06_priority_24bit_cutoff.flac"],
          str(rels))
    check("query --verdict fake_lossless：verdict_counts 六键（无 group 字段）",
          d.get("verdict_counts") == {
              "true_lossless": 0, "lossy_transcode": 0,
              "suspected_upscale": 0, "fake_lossless": 2, "error": 0, "drm": 0},
          str(d.get("verdict_counts")))

    rc, env, _ = run_json(["query", str(lib), "--verdict", "drm"])
    drm_rows = (env.get("data") or {}).get("rows") or []
    check("query --verdict drm：只命中 locked.m4p",
          rc == 0 and [r.get("rel_path") for r in drm_rows] == ["locked.m4p"],
          str([r.get("rel_path") for r in drm_rows]))

    for bad_args, tag in [
        (["query", str(lib), "--verdict-group", "bogus"], "非法取值"),
        (["query", str(lib), "--verdict", "fake_lossless",
          "--verdict-group", "fake_side"], "query 同给"),
        (["query", str(lib), "--verdict", "drm",
          "--verdict-group", "true_side"], "query drm+true_side"),
    ]:
        rc, env, _ = run_json(bad_args)
        err = env.get("error") or {}
        det = err.get("details") or {}
        ok_bad = (rc == 2 and env.get("ok") is False
                  and err.get("code") == "E_BAD_ARGS")
        if tag != "非法取值":
            ok_bad = ok_bad and det.get("param") == "--verdict-group" \
                and det.get("conflict_with") == "--verdict"
        check(f"query E_BAD_ARGS：{tag}", ok_bad,
              f"rc={rc} err={err}")

    print("\n[4] report / export：verdict_group_counts 只挂报告文档")
    rc, env, _ = run_json(["report", str(lib), "--format", "json"])
    d = env.get("data") or {}
    check("report json：verdict_group_counts == golden（true_side 2 / fake_side 3）",
          rc == 0 and d.get("verdict_group_counts") == info["verdict_group_counts"]
          and list(d.get("verdict_group_counts") or {})
          == ["true_side", "fake_side"],
          str(d.get("verdict_group_counts")))
    check("report json：同源派生（= verdict_counts 对应键之和）",
          d.get("verdict_counts") == info["verdict_counts"]
          and d["verdict_group_counts"]["true_side"]
          == d["verdict_counts"]["true_lossless"]
          + d["verdict_counts"]["suspected_upscale"]
          and d["verdict_group_counts"]["fake_side"]
          == d["verdict_counts"]["fake_lossless"]
          + d["verdict_counts"]["lossy_transcode"])
    check("report json：versions.cli_schema_version=1.2",
          ((d.get("versions") or {}).get("cli_schema_version")) == "1.2",
          str(d.get("versions")))

    md_path = base / "out" / "report.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    rc, env, _ = run_json(["report", str(lib), "--format", "md",
                           "--out", str(md_path)])
    md_text = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    check("report md：正文出现 cli_schema_version：1.2、不出现 verdict_group_counts",
          rc == 0 and "cli_schema_version：1.2" in md_text
          and "verdict_group_counts" not in md_text
          and "true_side" not in md_text and "fake_side" not in md_text,
          f"rc={rc}")
    check("report md：envelope.data 仍是文档（含 verdict_group_counts）",
          ((env.get("data") or {}).get("verdict_group_counts")
           == info["verdict_group_counts"]))

    html_path = base / "out" / "report.html"
    rc, env, _ = run_json(["report", str(lib), "--format", "html",
                           "--out", str(html_path)])
    html_text = html_path.read_text(encoding="utf-8") if html_path.is_file() else ""
    check("report html：正文出现 cli_schema_version：1.2、不出现 verdict_group_counts",
          rc == 0 and "cli_schema_version：1.2" in html_text
          and "verdict_group_counts" not in html_text
          and "true_side" not in html_text and "fake_side" not in html_text,
          f"rc={rc}")

    exp_json = base / "out" / "export.json"
    rc, env, _ = run_json(["export", str(lib), "--format", "json",
                           "--out", str(exp_json)])
    doc = json.loads(exp_json.read_text(encoding="utf-8")) \
        if exp_json.is_file() else {}
    check("export json 文件（复用 build_report_doc）含 verdict_group_counts",
          rc == 0 and doc.get("verdict_group_counts")
          == info["verdict_group_counts"]
          and list(doc.get("verdict_group_counts") or {})
          == ["true_side", "fake_side"]
          and (doc.get("versions") or {}).get("cli_schema_version") == "1.2",
          str(doc.get("verdict_group_counts")))
    check("export stdout data 不含 verdict_group_counts",
          rc == 0 and "verdict_group_counts" not in (env.get("data") or {})
          and "verdict_group_counts" not in json.dumps(env.get("data") or {},
                                                       ensure_ascii=False),
          str(list(env.get("data") or {})))

    for fmt, fname, must_not in [
        ("csv", "export.csv", "verdict_group_counts"),
        ("html", "export.html", "verdict_group_counts"),
        ("md", "export.md", "verdict_group_counts"),
    ]:
        path = base / "out" / fname
        rc, env, _ = run_json(["export", str(lib), "--format", fmt,
                               "--out", str(path)])
        text = path.read_text(encoding="utf-8-sig"
                              if fmt == "csv" else "utf-8") \
            if path.is_file() else ""
        check(f"export {fmt} 文件不出现 {must_not}",
              rc == 0 and text and must_not not in text
              and "true_side" not in text and "fake_side" not in text,
              f"rc={rc} len={len(text)}")
        check(f"export {fmt} envelope.data 不含 verdict_group_counts",
              rc == 0 and "verdict_group_counts" not in (env.get("data") or {}))

    print("\n[5] plan：rename / organize / dedupe 支持 --verdict-group + 互斥")
    rc, env, _ = run_json(["plan", "rename", str(lib), "--policy", "quality",
                           "--verdict-group", "fake_side"])
    d = env.get("data") or {}
    check("plan rename --verdict-group fake_side：matched=3、filters 回显",
          rc == 0 and env.get("ok") is True
          and (d.get("stats") or {}).get("matched") == 3
          and (d.get("filters") or {}).get("verdict_group") == "fake_side",
          f"rc={rc} stats={d.get('stats')} filters={d.get('filters')}")

    rc, env, _ = run_json(["plan", "rename", str(lib), "--policy", "quality",
                           "--verdict-group", "true_side"])
    d = env.get("data") or {}
    check("plan rename --verdict-group true_side：matched=2",
          rc == 0 and (d.get("stats") or {}).get("matched") == 2,
          f"rc={rc} stats={d.get('stats')}")

    rc, env, _ = run_json(["plan", "organize", str(lib),
                           "--verdict-group", "fake_side"])
    d = env.get("data") or {}
    check("plan organize --verdict-group fake_side：matched=3、filters 回显",
          rc == 0 and (d.get("stats") or {}).get("matched") == 3
          and (d.get("filters") or {}).get("verdict_group") == "fake_side",
          f"rc={rc} stats={d.get('stats')}")

    rc, env, _ = run_json(["plan", "dedupe", str(lib),
                           "--verdict-group", "fake_side"])
    d = env.get("data") or {}
    check("plan dedupe --verdict-group fake_side：接受参数并回显（无重复组→空计划 exit0）",
          rc == 0 and env.get("ok") is True
          and (d.get("filters") or {}).get("verdict_group") == "fake_side",
          f"rc={rc} filters={d.get('filters')} err={env.get('error')}")

    for sub in ("rename", "organize", "dedupe"):
        args = ["plan", sub, str(lib), "--verdict", "fake_lossless",
                "--verdict-group", "fake_side"]
        rc, env, _ = run_json(args)
        err = env.get("error") or {}
        det = err.get("details") or {}
        check(f"plan {sub} 互斥 → E_BAD_ARGS（param/conflict_with 固定）",
              rc == 2 and err.get("code") == "E_BAD_ARGS"
              and det.get("param") == "--verdict-group"
              and det.get("conflict_with") == "--verdict",
              f"rc={rc} err={err}")

    rc, env, _ = run_json(["plan", "tag-write", str(lib),
                           "--edits-json", str(base / "edits.json"),
                           "--verdict-group", "fake_side"])
    check("plan tag-write 不接受 --verdict-group（E_BAD_ARGS）",
          rc == 2 and (env.get("error") or {}).get("code") == "E_BAD_ARGS",
          f"rc={rc} err={env.get('error')}")

    print("\n[6] 旧输出快照回归（只允许 §5.6 白名单差异）")
    snap_base = json.loads(
        (HERE / "fixtures" / "bl008_step1_legacy_snapshot.json")
        .read_text(encoding="utf-8"))
    from cli.runtime import resolve_app_version
    current_app_version = resolve_app_version()
    lib2 = base / "lib_snapshot"
    golden.build_library(lib2)
    snap_cur = snap_util.collect_snapshot(lib2, base / "out2", cfg)

    check("快照键集合未变", set(snap_base) == set(snap_cur),
          f"base={sorted(snap_base)} cur={sorted(snap_cur)}")

    def _patch_report_doc(doc):
        out = {}
        for k, v in doc.items():
            if k == "verdict_counts":
                out[k] = copy.deepcopy(v)
                vc = v or {}
                out["verdict_group_counts"] = {
                    "true_side": vc.get("true_lossless", 0)
                    + vc.get("suspected_upscale", 0),
                    "fake_side": vc.get("fake_lossless", 0)
                    + vc.get("lossy_transcode", 0),
                }
            elif k == "versions":
                v2 = copy.deepcopy(v)
                if v2.get("cli_schema_version") == "1.0":
                    v2["cli_schema_version"] = "1.2"
                v2["app_version"] = current_app_version
                out[k] = v2
            else:
                out[k] = copy.deepcopy(v)
        return out

    def _patch_envelope(env):
        out = copy.deepcopy(env)
        out["schema_version"] = "1.2"
        if isinstance(out.get("meta"), dict):
            out["meta"]["cli_schema_version"] = "1.2"
            out["meta"]["app_version"] = current_app_version
        data = out.get("data")
        if isinstance(data, dict):
            if out.get("command") == "query":
                new_filters = {}
                for fk, fv in (data.get("filters") or {}).items():
                    new_filters[fk] = fv
                    if fk == "verdict":
                        new_filters["verdict_group"] = ""
                data["filters"] = new_filters
            if data.get("report") == "soniccheck.report/1.0":
                out["data"] = _patch_report_doc(data)
        return out

    expected = copy.deepcopy(snap_base)
    for k, v in list(expected.items()):
        if k == "export_json__doc":
            continue
        if isinstance(v, dict):
            expected[k] = _patch_envelope(v)
        elif isinstance(v, str) and k in ("report_md", "report_html",
                                          "export_md"):
            expected[k] = v.replace("cli_schema_version：1.0",
                                    "cli_schema_version：1.2").replace(
                "app_version：3.2.2",
                f"app_version：{current_app_version}")
    expected["export_json__doc"] = _patch_report_doc(
        copy.deepcopy(snap_base["export_json__doc"]))

    def _first_diff(a, b, path="$"):
        if type(a) is not type(b):
            return f"{path}: 类型不同 {type(a).__name__} vs {type(b).__name__}"
        if isinstance(a, dict):
            ka, kb = list(a), list(b)
            if set(ka) != set(kb):
                return f"{path}: 键不同 多={sorted(set(ka) - set(kb))} 少={sorted(set(kb) - set(ka))}"
            for k in ka:
                if k not in b:
                    continue
                d = _first_diff(a[k], b[k], f"{path}.{k}")
                if d:
                    return d
            return ""
        if isinstance(a, list):
            if len(a) != len(b):
                return f"{path}: 长度不同 {len(a)} vs {len(b)}"
            for i, (x, y) in enumerate(zip(a, b)):
                d = _first_diff(x, y, f"{path}[{i}]")
                if d:
                    return d
            return ""
        if a != b:
            sa, sb = repr(a), repr(b)
            return f"{path}: {sa[:160]} != {sb[:160]}"
        return ""

    # Step 3（M-7）批准的 HTML 新增：独立六态汇总区 + 每行 data-verdict。
    # 把这两类新增剥掉后，旧 HTML DOM / 旧卡 / fake-row / 证据卡必须与基线逐字一致。
    snap_cur_old_html = snap_util.strip_step3_html_additions(
        snap_cur.get("export_html", ""))
    snap_cur_cmp = dict(snap_cur)
    snap_cur_cmp["export_html"] = snap_cur_old_html

    differ = []
    for k in expected:
        if k not in snap_cur_cmp:
            differ.append(f"缺少键 {k}")
            continue
        msg = _first_diff(expected[k], snap_cur_cmp[k], k)
        if msg:
            differ.append(msg)
    check("旧输出快照：与白名单预期逐键一致（md/html 仅 cli_schema_version 行与"
          "发版 app_version 变化；export_html 已剥离 Step 3 批准新增）",
          not differ, "; ".join(differ[:4]))
    check("旧快照 md/html 差异只在协议版本行与 app_version 发版行："
          "report_md/report_html/export_md 各 1 处",
          all(snap_cur[k].replace("cli_schema_version：1.2",
                                  "cli_schema_version：1.0").replace(
              f"app_version：{current_app_version}",
              "app_version：3.2.2") == snap_base[k]
              and snap_base[k].count("cli_schema_version：1.0") == 1
              and snap_base[k].count("app_version：3.2.2") == 1
              for k in ("report_md", "report_html", "export_md")),
          "")
    cur_html = snap_cur.get("export_html", "")
    check("旧快照 export_csv 文本完全不变；export_html 仅新增 M-7 六态区与 data-verdict",
          snap_cur.get("export_csv") == snap_base.get("export_csv")
          and '<section id="verdict-six-summary" data-section="verdict-six"' in cur_html
          and cur_html.count(" data-verdict=") >= 7
          and snap_base.get("export_html", "").count(" data-verdict=") == 0,
          f"data-verdict={cur_html.count(' data-verdict=')}")

    shutil.rmtree(base, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
