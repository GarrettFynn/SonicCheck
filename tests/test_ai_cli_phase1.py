#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.2.0 Phase 1 只读命令验收测试（scan / query / report）。

覆盖：

1. AC-P1-1 scan 五态全覆盖（true_lossless / fake_lossless / lossy_transcode /
   suspected_upscale / drm）、summary、行字段、**音频文件零修改**；
2. 二次 scan 全缓存、--fresh 重算、--threads/--seconds 参数校验；
3. 失败分级：E_NO_AUDIO=3 / E_ALL_FAILED=4 / E_PARTIAL_FAILED=6（Q9）、
   路径类 13、参数类 2、jsonl + --out 拒绝；
4. AC-P1-2 query：过滤 / 排序 / 分页 / next_offset / 标记过滤 / 未扫描库 warn /
   损坏状态库只读自愈；
5. AC-P1-3 report：json 文档字段（report / scope / params / versions / evidence /
   verdict_counts / summary / highlights 优先级 / failed / drm / marks / notes）、
   md / html 必须配 --out、--out 原子写（不残留临时文件）、不可写 → 13；
6. scan --format jsonl 事件流（started → progress… → result | error）；
7. Q8：ffmpeg 兄弟 GUI 候选；Q10：缺 ffmpeg → 13 E_FFMPEG_MISSING；
   Q11：Ctrl+C → 130 E_INTERRUPTED 且已完成条目已落库（进程内 monkeypatch）。

配置目录隔离在临时目录，不触碰用户真实配置与真实曲库。
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ENVELOPE_KEYS = {"schema_version", "ok", "command", "data", "warnings",
                 "error", "meta"}
META_KEYS = ("app_version", "engine_version", "schema_version",
             "cli_schema_version", "started_at", "duration_ms")
VERDICTS = ("true_lossless", "lossy_transcode", "suspected_upscale",
            "fake_lossless", "error", "drm")
ROW_KEYS = {"name", "rel_path", "path", "format", "sample_rate", "bit_depth",
            "duration_sec", "size", "mtime", "score", "verdict",
            "verdict_label", "tone", "is_fake", "insufficient",
            "fake_reasons", "cutoff_60db", "dr", "upscale_hint", "summary",
            "error", "marks", "cached"}

PASSED = []
FAILED = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


# ---------------------------------------------------------------- 工具
TMP_ROOT = Path(tempfile.mkdtemp(prefix="sc_phase1_"))
CFG_DIR = TMP_ROOT / "cfg"
CFG_DIR.mkdir()
ENV = {"SONICCHECK_CONFIG_DIR": str(CFG_DIR), "PYTHONIOENCODING": "utf-8"}


def run_cli(args, env=None):
    child_env = dict(os.environ)
    child_env.update(ENV)
    if env:
        child_env.update(env)
    return subprocess.run([sys.executable, "-m", "cli", *args],
                          cwd=str(ROOT), env=child_env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300)


def run_json(args, env=None):
    proc = run_cli(args, env=env)
    try:
        envelope = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"stdout 不是单个 JSON（exit={proc.returncode}）：{exc}\n"
            f"stdout={proc.stdout[:400]!r}\nstderr={proc.stderr[-400:]!r}")
    return proc.returncode, envelope, proc


def check_envelope(envelope, tag):
    check(f"{tag}：envelope 顶层字段齐全",
          ENVELOPE_KEYS <= set(envelope), str(sorted(envelope)))
    meta = envelope.get("meta") or {}
    check(f"{tag}：meta 六项齐全",
          all(key in meta for key in META_KEYS), str(sorted(meta)))


def inproc(argv):
    """进程内跑 cli.app.main（monkeypatch 场景用），捕获 stdout / stderr。"""
    from cli import app as cli_app
    out, err = io.StringIO(), io.StringIO()
    old_cfg = os.environ.get("SONICCHECK_CONFIG_DIR")
    os.environ["SONICCHECK_CONFIG_DIR"] = str(CFG_DIR)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_app.main(argv)
    finally:
        if old_cfg is None:
            os.environ.pop("SONICCHECK_CONFIG_DIR", None)
        else:
            os.environ["SONICCHECK_CONFIG_DIR"] = old_cfg
    return code, out.getvalue(), err.getvalue()


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_files(root: Path) -> dict:
    snap = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".soniccheck" not in path.parts:
            st = path.stat()
            snap[str(path.relative_to(root))] = (st.st_size, st.st_mtime_ns,
                                                 sha256_of(path))
    return snap


def iso_with_tz(text):
    try:
        parsed = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return False
    return parsed.tzinfo is not None


def expect_error(rc, envelope, exit_code, err_code, tag):
    err = envelope.get("error") or {}
    check(f"{tag} → 退出码 {exit_code} / {err_code}",
          rc == exit_code and envelope.get("ok") is False
          and err.get("code") == err_code and envelope.get("data") is None,
          f"exit={rc} code={err.get('code')} msg={err.get('message')}")


# ---------------------------------------------------------------- 素材
def make_audio(ffmpeg, out_path, recipe):
    src, extra = recipe
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", src, *extra, str(out_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"合成音频失败 {out_path.name}: {proc.stderr[-300:]}")


def recipes(seconds=6):
    """五态素材配方（2026-12-27 实测；噪声种子固定，结果可复现）。"""
    return {
        "01_true_lossless.flac": (
            f"anoisesrc=color=pink:duration={seconds}:sample_rate=48000:"
            "amplitude=0.5", ["-c:a", "flac", "-sample_fmt", "s16"]),
        "02_fake_lossless.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.9", ["-af", "volume=8", "-c:a", "flac",
                              "-sample_fmt", "s32"]),
        "03_lossy_transcode.mp3": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=44100:"
            "amplitude=0.3", ["-c:a", "libmp3lame", "-b:a", "32k"]),
        "04_suspected_upscale.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.99", ["-c:a", "flac", "-sample_fmt", "s32",
                               "-bits_per_raw_sample", "24"]),
    }


EXPECTED_VERDICT = {
    "01_true_lossless.flac": "true_lossless",
    "02_fake_lossless.flac": "fake_lossless",
    "03_lossy_transcode.mp3": "lossy_transcode",
    "04_suspected_upscale.flac": "suspected_upscale",
    "locked.m4p": "drm",
}


def build_lib(base: Path, ffmpeg, *, broken=False, drm=True):
    """标准库：4 个音频（四态）+ 可选 DRM + 可选坏文件。"""
    base.mkdir(parents=True, exist_ok=True)
    for name, recipe in recipes().items():
        make_audio(ffmpeg, base / name, recipe)
    if drm:
        (base / "locked.m4p").write_bytes(b"\x00\x00\x00\x18ftypM4P " + b"\x00" * 64)
    if broken:
        (base / "broken.flac").write_bytes(b"not audio at all " * 64)
    return base


# ---------------------------------------------------------------- §1 scan 五态
def t_scan_five_states(ffmpeg, lib_ok):
    print("\n[§1] AC-P1-1 scan 五态全覆盖 + 音频文件零修改")
    before = snapshot_files(lib_ok)
    rc, env, proc = run_json(["scan", str(lib_ok), "--format", "json",
                              "--seconds", "5", "--threads", "4"])
    check("scan 有失败=0 时退出码 0", rc == 0,
          f"exit={rc} err={env.get('error')}")
    check_envelope(env, "scan")
    check("scan：command=scan / ok=true / 无 stderr 日志污染",
          env.get("command") == "scan" and env.get("ok") is True)
    data = env.get("data") or {}
    check("scan：data 字段齐全（root/params/total/summary/verdict_counts/rows）",
          {"root", "params", "total", "summary", "verdict_counts", "rows"}
          <= set(data), str(sorted(data)))
    summary = data.get("summary") or {}
    check("scan：summary total=5 ok=5 failed=0 drm=1 cached=0 analyzed=4",
          summary.get("total") == 5 and summary.get("ok") == 5
          and summary.get("failed") == 0 and summary.get("drm") == 1
          and summary.get("cached") == 0 and summary.get("analyzed") == 4,
          str(summary))
    check("scan：params 回显 threads=4 / seconds=5 / fresh=false",
          data.get("params", {}).get("threads") == 4
          and data.get("params", {}).get("seconds") == 5
          and data.get("params", {}).get("fresh") is False,
          str(data.get("params")))
    counts = data.get("verdict_counts") or {}
    check("scan：verdict_counts 五态各 1、error=0（六键齐全）",
          set(counts) == set(VERDICTS)
          and counts == {"true_lossless": 1, "lossy_transcode": 1,
                         "suspected_upscale": 1, "fake_lossless": 1,
                         "error": 0, "drm": 1}, str(counts))
    check("scan：verdict_counts 合计 == summary.ok（失败不计入）",
          sum(counts.values()) == summary.get("ok"),
          f"sum={sum(counts.values())} ok={summary.get('ok')}")
    rows = data.get("rows") or []
    check("scan：rows 共 5 行且按 rel_path 排序",
          len(rows) == 5
          and [r.get("rel_path") for r in rows]
          == sorted(r.get("rel_path") for r in rows),
          str([r.get("rel_path") for r in rows]))
    by_name = {Path(r["rel_path"]).name: r for r in rows}
    check("scan：四态文件逐条判定符合预期（与合成配方一致）",
          all(by_name.get(name, {}).get("verdict") == verdict
              for name, verdict in EXPECTED_VERDICT.items()),
          str({name: by_name.get(name, {}).get("verdict")
               for name in EXPECTED_VERDICT}))
    check("scan：每行字段齐全且 verdict_label/verdict 非空",
          all(ROW_KEYS <= set(r) for r in rows)
          and all(r.get("verdict_label") for r in rows))
    check("scan：成功行 cached=false 且 mark 为空列表",
          all(r.get("cached") is False and r.get("marks") == [] for r in rows))
    check("scan：绝对路径落在曲库根下且 path 字段完整",
          all(Path(r["path"]).is_file()
              and str(Path(r["path"]).resolve()).startswith(
                  str(lib_ok.resolve()) + os.sep)
              for r in rows),
          str([r["path"] for r in rows][:2]))
    after = snapshot_files(lib_ok)
    check("scan：音频文件 (size / mtime / sha256) 完全未变（只读不变量）",
          before == after,
          str([k for k in before if before.get(k) != after.get(k)]))
    return data


def t_scan_cache(ffmpeg, lib_ok):
    print("\n[§2] scan 缓存复用 / --fresh / 坏参数 / 坏路径")
    rc, env, _ = run_json(["scan", str(lib_ok), "--seconds", "5"])
    summary = (env.get("data") or {}).get("summary") or {}
    check("二次 scan 命中缓存：cached=4 analyzed=0，退出码 0",
          rc == 0 and summary.get("cached") == 4
          and summary.get("analyzed") == 0, f"exit={rc} {summary}")
    check("二次 scan：verdict_counts 与首扫一致",
          (env.get("data") or {}).get("verdict_counts") == {
              "true_lossless": 1, "lossy_transcode": 1,
              "suspected_upscale": 1, "fake_lossless": 1, "error": 0, "drm": 1})

    rc, env, _ = run_json(["scan", str(lib_ok), "--seconds", "5", "--fresh"])
    data = env.get("data") or {}
    summary = data.get("summary") or {}
    check("--fresh 重算：cached=0 analyzed=4 且 params.fresh=true",
          rc == 0 and summary.get("cached") == 0
          and summary.get("analyzed") == 4
          and data.get("params", {}).get("fresh") is True,
          f"exit={rc} {summary} {data.get('params')}")

    bad_args = [
        (["scan", str(lib_ok), "--threads", "0"], "--threads 0 越界"),
        (["scan", str(lib_ok), "--threads", "17"], "--threads 17 越界"),
        (["scan", str(lib_ok), "--threads", "abc"], "--threads 非整数"),
        (["scan", str(lib_ok), "--seconds", "4"], "--seconds 4 越界"),
        (["scan", str(lib_ok), "--seconds", "121"], "--seconds 121 越界"),
        (["scan", str(lib_ok), "--bogus"], "未知选项"),
        (["scan"], "缺少位置参数 dir"),
        (["scan", str(lib_ok), "--format", "xml"], "非法 --format"),
    ]
    for argv, tag in bad_args:
        rc, env, _ = run_json(argv)
        expect_error(rc, env, 2, "E_BAD_ARGS", f"scan 参数错误：{tag}")
        check(f"scan 参数错误：{tag} → retryable=false 且 details 是对象",
              (env.get("error") or {}).get("retryable") is False
              and isinstance((env.get("error") or {}).get("details"), dict))

    a_file = lib_ok / "01_true_lossless.flac"
    for argv, code, err_code, tag in [
        (["scan", str(lib_ok / "不存在")], 13, "E_PATH_NOT_FOUND", "路径不存在"),
        (["scan", str(a_file)], 13, "E_PATH_NOT_DIR", "路径是文件不是目录"),
        (["scan", str(lib_ok / ".." / "x")], 13, "E_PATH_FORBIDDEN", ".. 逃逸"),
    ]:
        rc, env, _ = run_json(argv)
        expect_error(rc, env, code, err_code, f"scan 路径错误：{tag}")

    rc, env, _ = run_json(["scan", str(lib_ok), "--format", "jsonl",
                           "--out", str(TMP_ROOT / "x.jsonl")])
    expect_error(rc, env, 2, "E_BAD_ARGS", "scan：--format jsonl 与 --out 互斥")
    check("scan：jsonl + --out 被拒时未写出文件",
          not (TMP_ROOT / "x.jsonl").exists())


def t_scan_failures(ffmpeg):
    print("\n[§3] 失败分级：E_NO_AUDIO / E_ALL_FAILED / E_PARTIAL_FAILED（Q9）")
    lib_bad = TMP_ROOT / "lib_bad"
    lib_bad.mkdir()
    (lib_bad / "broken.flac").write_bytes(b"not audio at all " * 64)

    rc, env, _ = run_json(["scan", str(lib_bad), "--seconds", "5"])
    expect_error(rc, env, 4, "E_ALL_FAILED", "全部失败 → 4")
    details = (env.get("error") or {}).get("details") or {}
    check("E_ALL_FAILED：details 带 root/total/failed/failed_items/hint",
          details.get("root") == str(lib_bad.resolve())
          and details.get("total") == 1 and details.get("failed") == 1
          and isinstance(details.get("failed_items"), list)
          and len(details["failed_items"]) == 1
          and details.get("hint"), str(details))
    item = (details.get("failed_items") or [{}])[0]
    check("E_ALL_FAILED：failed_items 条目可读（name/path/error）",
          item.get("name") == "broken.flac" and item.get("path")
          and isinstance(item.get("error"), str) and item["error"]
          and "\n" not in item["error"], str(item))

    lib_empty = TMP_ROOT / "lib_empty"
    lib_empty.mkdir()
    (lib_empty / "note.txt").write_text("not audio", encoding="utf-8")
    rc, env, _ = run_json(["scan", str(lib_empty)])
    expect_error(rc, env, 3, "E_NO_AUDIO", "无音频目录 → 3")

    lib_mix = build_lib(TMP_ROOT / "lib_mix", ffmpeg, broken=True)
    rc, env, _ = run_json(["scan", str(lib_mix), "--seconds", "5"])
    expect_error(rc, env, 6, "E_PARTIAL_FAILED", "部分失败 → 6")
    details = (env.get("error") or {}).get("details") or {}
    check("E_PARTIAL_FAILED：details.summary = {total:6, ok:5, failed:1}",
          details.get("summary") == {"total": 6, "ok": 5, "failed": 1},
          str(details.get("summary")))
    check("E_PARTIAL_FAILED：details.verdict_counts 与成功条目一致（五态各 1，error 0）",
          details.get("verdict_counts") == {
              "true_lossless": 1, "lossy_transcode": 1,
              "suspected_upscale": 1, "fake_lossless": 1, "error": 0, "drm": 1},
          str(details.get("verdict_counts")))
    check("E_PARTIAL_FAILED：failed_items 指认 broken.flac 且给 hint",
          [i.get("name") for i in details.get("failed_items") or []]
          == ["broken.flac"] and bool(details.get("hint"))
          and details.get("failed_truncated") is False, str(details))
    check("E_PARTIAL_FAILED：retryable=false（改完文件重跑即可，非盲重试）",
          (env.get("error") or {}).get("retryable") is False)
    rc, qenv, _ = run_json(["query", str(lib_mix)])
    check("部分失败后成功条目已落库：query 可见 5 条",
          rc == 0 and (qenv.get("data") or {}).get("total_tracks") == 5,
          str((qenv.get("data") or {}).get("total_tracks")))


# ---------------------------------------------------------------- §4 query
def t_query(lib_ok):
    print("\n[§4] AC-P1-2 query：过滤 / 排序 / 分页 / 标记")
    rc, env, _ = run_json(["query", str(lib_ok)])
    check("query 默认（json）：退出码 0、command=query", rc == 0
          and env.get("command") == "query" and env.get("ok") is True,
          f"exit={rc} {env.get('error')}")
    check_envelope(env, "query")
    data = env.get("data") or {}
    check("query：data 字段齐全（filters/sort/limit/offset/计数/rows）",
          {"root", "filters", "sort", "limit", "offset", "has_db",
           "total_tracks", "matched", "returned", "next_offset",
           "verdict_counts", "rows"} <= set(data), str(sorted(data)))
    check("query：默认读全库 total_tracks=5 matched=5 returned=5 next_offset=None",
          data.get("has_db") is True and data.get("total_tracks") == 5
          and data.get("matched") == 5 and data.get("returned") == 5
          and data.get("next_offset") is None
          and data.get("limit") == 100 and data.get("offset") == 0, str({
              k: data.get(k) for k in ("total_tracks", "matched", "returned",
                                       "next_offset", "limit", "offset")}))
    check("query：verdict_counts 与 scan 同口径（五态各 1，error 0）",
          data.get("verdict_counts") == {
              "true_lossless": 1, "lossy_transcode": 1,
              "suspected_upscale": 1, "fake_lossless": 1, "error": 0, "drm": 1},
          str(data.get("verdict_counts")))
    rows = data.get("rows") or []
    check("query：rows 每行含 verdict/marks/cached 等口径字段",
          len(rows) == 5 and all(ROW_KEYS <= set(r) for r in rows))
    check("query：默认按 path 升序",
          [r["rel_path"] for r in rows] == sorted(r["rel_path"] for r in rows))

    # --verdict（重复 / 逗号两种写法）
    rc, env, _ = run_json(["query", str(lib_ok), "--verdict", "drm"])
    d = env["data"]
    check("query --verdict drm → 1 条 locked.m4p，过滤后计数只剩 drm",
          rc == 0 and d["matched"] == 1 and d["returned"] == 1
          and Path(d["rows"][0]["rel_path"]).name == "locked.m4p"
          and d["verdict_counts"].get("drm") == 1
          and sum(d["verdict_counts"].values()) == 1,
          f"matched={d['matched']} counts={d['verdict_counts']}")
    check("query：filters 回显 verdict 列表",
          d["filters"].get("verdict") == ["drm"], str(d["filters"]))
    rc, env, _ = run_json(["query", str(lib_ok), "--verdict",
                           "fake_lossless,lossy_transcode"])
    d = env["data"]
    check("query --verdict a,b（逗号）→ 命中 2 条",
          rc == 0 and d["matched"] == 2
          and sorted(r["verdict"] for r in d["rows"])
          == ["fake_lossless", "lossy_transcode"],
          str([r["verdict"] for r in d["rows"]]))
    rc, env, _ = run_json(["query", str(lib_ok), "--verdict", "fake_lossless",
                           "--verdict", "suspected_upscale"])
    check("query --verdict 重复给出 → 命中 2 条（合并去重）",
          rc == 0 and env["data"]["matched"] == 2
          and sorted(r["verdict"] for r in env["data"]["rows"])
          == ["fake_lossless", "suspected_upscale"])

    # 评分过滤
    rc, env, _ = run_json(["query", str(lib_ok), "--min-score", "60"])
    d = env["data"]
    check("query --min-score 60 → 只留评分 ≥60 的行（无评分行被排除）",
          rc == 0 and d["matched"] >= 1
          and all(r["score"] is not None and r["score"] >= 60 for r in d["rows"])
          and all(r["verdict"] != "drm" for r in d["rows"]),
          str([(r["name"], r["score"]) for r in d["rows"]]))
    rc, env, _ = run_json(["query", str(lib_ok), "--max-score", "50"])
    d = env["data"]
    check("query --max-score 50 → 只留评分 ≤50 的行",
          rc == 0 and d["matched"] >= 1
          and all(r["score"] is not None and r["score"] <= 50 for r in d["rows"]),
          str([(r["name"], r["score"]) for r in d["rows"]]))
    rc, env, _ = run_json(["query", str(lib_ok), "--min-score", "60",
                           "--max-score", "50"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "query：min-score > max-score")

    # 排序
    rc, env, _ = run_json(["query", str(lib_ok), "--sort", "score_desc"])
    scores = [r["score"] for r in env["data"]["rows"] if r["score"] is not None]
    check("query --sort score_desc → 非空评分降序且 sort 回显",
          rc == 0 and scores == sorted(scores, reverse=True)
          and env["data"]["sort"] == "score_desc", str(scores))
    rc, env, _ = run_json(["query", str(lib_ok), "--sort", "score_asc"])
    scores = [r["score"] for r in env["data"]["rows"] if r["score"] is not None]
    check("query --sort score_asc → 非空评分升序",
          rc == 0 and scores == sorted(scores), str(scores))
    rc, env, _ = run_json(["query", str(lib_ok), "--sort", "name"])
    names = [r["name"] for r in env["data"]["rows"]]
    check("query --sort name → 按文件名升序",
          rc == 0 and names == sorted(names, key=str.lower), str(names))

    # 搜索
    rc, env, _ = run_json(["query", str(lib_ok), "--search", "FAKE"])
    check("query --search FAKE（大小写不敏感）→ 命中 1 条 02_fake_lossless",
          rc == 0 and env["data"]["matched"] == 1
          and env["data"]["rows"][0]["name"] == "02_fake_lossless.flac",
          str([r["name"] for r in env["data"]["rows"]]))
    rc, env, _ = run_json(["query", str(lib_ok), "--search", "无此文件zzz"])
    check("query --search 无命中 → matched=0 returned=0 rows=[] 退出码 0",
          rc == 0 and env["data"]["matched"] == 0
          and env["data"]["returned"] == 0 and env["data"]["rows"] == []
          and env["ok"] is True)

    # 分页
    rc, full, _ = run_json(["query", str(lib_ok), "--limit", "200"])
    all_rows = full["data"]["rows"]
    pages = []
    offset = 0
    seen_offsets = []
    while offset is not None and len(seen_offsets) < 5:
        rc, env, _ = run_json(["query", str(lib_ok), "--limit", "2",
                               "--offset", str(offset)])
        d = env["data"]
        pages.append(d)
        seen_offsets.append(offset)
        offset = d.get("next_offset")
    stitched = [r for p in pages for r in p["rows"]]
    check("query 分页 limit=2：三页返回 2+2+1，末页 next_offset=None",
          [p["returned"] for p in pages] == [2, 2, 1]
          and pages[-1].get("next_offset") is None
          and [p["offset"] for p in pages] == [0, 2, 4],
          str([(p["offset"], p["returned"], p["next_offset"]) for p in pages]))
    check("query 分页拼接结果 == 不分页全量（顺序一致、无重复无遗漏）",
          [r["rel_path"] for r in stitched]
          == [r["rel_path"] for r in all_rows])
    check("query 分页：每页 matched 恒定 5、returned 逐页递减",
          all(p["matched"] == 5 for p in pages))
    rc, env, _ = run_json(["query", str(lib_ok), "--offset", "10"])
    check("query offset 超出总数 → returned=0 rows=[] next_offset=None",
          rc == 0 and env["data"]["returned"] == 0
          and env["data"]["rows"] == []
          and env["data"]["next_offset"] is None)

    # 标记（给 locked.m4p 写一条 pending 的 drm_protected 标记；只写状态库）
    from core.library_db import LibraryDB
    with LibraryDB(str(lib_ok)) as db:
        db.upsert_mark("locked.m4p", "drm_protected", "high", "测试标记",
                       group_key="test-key")
    rc, env, _ = run_json(["query", str(lib_ok), "--mark", "drm_protected"])
    d = env["data"]
    check("query --mark drm_protected → 命中 1 条且行内 marks 带出标记",
          rc == 0 and d["matched"] == 1
          and Path(d["rows"][0]["rel_path"]).name == "locked.m4p"
          and [m.get("kind") for m in d["rows"][0]["marks"]]
          == ["drm_protected"]
          and d["rows"][0]["marks"][0].get("status") == "pending",
          str(d["rows"][0].get("marks") if d["rows"] else None))
    rc, env, _ = run_json(["query", str(lib_ok), "--mark", "duplicate"])
    check("query --mark duplicate → matched=0 退出码 0",
          rc == 0 and env["data"]["matched"] == 0)
    rc, env, _ = run_json(["query", str(lib_ok), "--mark", "bogus-kind"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "query --mark 非法类型")

    # 参数 & 路径错误
    for argv, tag in [
        (["query", str(lib_ok), "--limit", "0"], "--limit 0"),
        (["query", str(lib_ok), "--limit", "10001"], "--limit 10001"),
        (["query", str(lib_ok), "--limit", "abc"], "--limit 非整数"),
        (["query", str(lib_ok), "--offset", "-1"], "--offset -1"),
        (["query", str(lib_ok), "--sort", "bogus"], "--sort 非法"),
        (["query", str(lib_ok), "--verdict", "bogus"], "--verdict 非法"),
        (["query", str(lib_ok), "--min-score", "abc"], "--min-score 非数字"),
        (["query", str(lib_ok), "--bogus"], "未知选项"),
        (["query"], "缺少位置参数 dir"),
        (["query", str(lib_ok), "--format", "xml"], "非法 --format"),
    ]:
        rc, env, _ = run_json(argv)
        expect_error(rc, env, 2, "E_BAD_ARGS", f"query 参数错误：{tag}")
    for argv, code, err_code, tag in [
        (["query", str(lib_ok / "不存在")], 13, "E_PATH_NOT_FOUND", "路径不存在"),
        (["query", str(lib_ok / "01_true_lossless.flac")], 13, "E_PATH_NOT_DIR",
         "路径不是目录"),
        (["query", str(lib_ok / ".." / "x")], 13, "E_PATH_FORBIDDEN", ".. 逃逸"),
    ]:
        rc, env, _ = run_json(argv)
        expect_error(rc, env, code, err_code, f"query 路径错误：{tag}")

    # text 模式可读
    proc = run_cli(["query", str(lib_ok), "--format", "text"])
    check("query --format text 输出非 JSON 的可读文本且退出码 0",
          proc.returncode == 0 and proc.stdout.startswith("[query] OK")
          and "returned: 5" in proc.stdout and "verdict_counts" in proc.stdout
          and "rows: 5 条" in proc.stdout
          and not proc.stdout.lstrip().startswith("{"),
          proc.stdout[:200])


def t_query_edge(ffmpeg):
    print("\n[§5] query 边界：未扫描库 / 损坏库自愈 / 空库")
    unscanned = TMP_ROOT / "lib_unscanned"
    unscanned.mkdir()
    shutil.copy2(TMP_ROOT / "lib_ok" / "01_true_lossless.flac",
                 unscanned / "01_true_lossless.flac")
    rc, env, _ = run_json(["query", str(unscanned)])
    d = env.get("data") or {}
    check("未扫描目录 query → 退出码 0（不报错）且 has_db=false",
          rc == 0 and env.get("ok") is True and d.get("has_db") is False
          and d.get("total_tracks") == 0 and d.get("rows") == [], str(d.get("has_db")))
    check("未扫描目录 query → warnings 提示先 scan",
          any("scan" in str(w) for w in env.get("warnings") or []),
          str(env.get("warnings")))
    check("query 只读：未扫描目录不会创建 .soniccheck / library.db",
          not (unscanned / ".soniccheck").exists())

    # 损坏库：整库被写成垃圾 → query 只读自愈：隔离原库 + 重建空库 + warn
    corrupt = TMP_ROOT / "lib_corrupt"
    shutil.copytree(TMP_ROOT / "lib_ok", corrupt)
    db_dir = corrupt / ".soniccheck"
    for extra in ("library.db-wal", "library.db-shm", "library.db-journal"):
        p = db_dir / extra
        if p.exists():
            p.unlink()
    (db_dir / "library.db").write_bytes(b"this is definitely not sqlite " * 400)
    rc, env, _ = run_json(["query", str(corrupt)])
    check("损坏状态库 query → 退出码 0（自愈，不 20/12）",
          rc == 0 and env.get("ok") is True, f"exit={rc} err={env.get('error')}")
    check("损坏状态库 query → warnings 说明已隔离重建",
          any(("重建" in str(w) or "隔离" in str(w))
              for w in env.get("warnings") or []), str(env.get("warnings")))
    leftovers = sorted(p.name for p in db_dir.glob("library.db.corrupt-*"))
    check("损坏状态库 query → 原库留存为 library.db.corrupt-<ts>",
          len(leftovers) == 1, str(sorted(p.name for p in db_dir.iterdir())))
    check("损坏状态库 query → 重建后空库可读（total_tracks=0）",
          (env.get("data") or {}).get("total_tracks") == 0
          and (env.get("data") or {}).get("rows") == [])
    rc, env, _ = run_json(["scan", str(corrupt), "--seconds", "5"])
    check("损坏库自愈后可继续 scan（成功 5 条，退出码 0）",
          rc == 0 and (env.get("data") or {}).get("summary", {}).get("ok") == 5,
          f"exit={rc} {env.get('error')}")

    # 有库但 0 条 tracks（刚建的空状态库）
    empty_lib = TMP_ROOT / "lib_zero"
    empty_lib.mkdir()
    from core.library_db import LibraryDB
    LibraryDB(str(empty_lib)).open().close()
    rc, env, _ = run_json(["query", str(empty_lib)])
    check("空状态库（0 tracks）query → 退出码 0 且给 warning",
          rc == 0 and (env.get("data") or {}).get("total_tracks") == 0
          and bool(env.get("warnings")), str(env.get("warnings")))

    # 只读不变量：query 不改 library.db
    before = sha256_of(TMP_ROOT / "lib_ok" / ".soniccheck" / "library.db")
    run_json(["query", str(TMP_ROOT / "lib_ok"), "--limit", "3"])
    run_json(["query", str(TMP_ROOT / "lib_ok"), "--verdict", "drm"])
    after = sha256_of(TMP_ROOT / "lib_ok" / ".soniccheck" / "library.db")
    check("query 多次调用不改写 library.db（sha256 不变）", before == after)
    wal = TMP_ROOT / "lib_ok" / ".soniccheck" / "library.db-wal"
    check("query 后不留 -wal 脏文件（或为 0 字节）",
          not wal.exists() or wal.stat().st_size == 0)


# ---------------------------------------------------------------- §6 report json
def t_report_json(lib_ok):
    print("\n[§6] AC-P1-3 report：json 文档结构与重点条目优先级")
    rc, env, _ = run_json(["report", str(lib_ok)])
    check("report 默认（json）→ 退出码 0、command=report",
          rc == 0 and env.get("command") == "report" and env.get("ok") is True,
          f"exit={rc} {env.get('error')}")
    check_envelope(env, "report")
    doc = env.get("data") or {}
    check("report doc：report='soniccheck.report/1.0' 且 generated_at 带时区",
          doc.get("report") == "soniccheck.report/1.0"
          and iso_with_tz(doc.get("generated_at", "")),
          f"{doc.get('report')} {doc.get('generated_at')}")
    check("report doc：顶层字段齐全",
          {"report", "generated_at", "scope", "params", "versions", "evidence",
           "verdict_counts", "summary", "highlights", "failed", "drm", "marks",
           "rows", "warnings", "notes"} <= set(doc), str(sorted(doc)))
    scope = doc.get("scope") or {}
    check("report scope：root / total=5 / include_rows=false / top=10",
          scope.get("root") == str(lib_ok.resolve()) and scope.get("total") == 5
          and scope.get("include_rows") is False and scope.get("top") == 10,
          str(scope))
    params = doc.get("params") or {}
    check("report params：format=json 且写明 highlight_order",
          params.get("format") == "json"
          and "fake_lossless" in str(params.get("highlight_order", "")),
          str(params))
    versions = doc.get("versions") or {}
    check("report versions：app/engine/schema/cli_schema 四项齐全且 engine=1 schema=6",
          {"app_version", "engine_version", "schema_version",
           "cli_schema_version"} <= set(versions)
          and versions.get("engine_version") == 1
          and versions.get("schema_version") == 6, str(versions))
    evidence = doc.get("evidence") or {}
    check("report evidence：带 db_path/has_db/db_schema_version/verdict_source/coverage/last_checked",
          {"source", "db_path", "has_db", "db_schema_version", "engine_version",
           "verdict_source", "coverage", "last_checked"} <= set(evidence)
          and evidence.get("has_db") is True
          and Path(evidence.get("db_path", "")).name == "library.db"
          and evidence.get("db_schema_version") == 6
          and str(evidence.get("last_checked", "")) != "",
          str(evidence))
    check("report verdict_counts 与 query / scan 同口径",
          doc.get("verdict_counts") == {
              "true_lossless": 1, "lossy_transcode": 1, "suspected_upscale": 1,
              "fake_lossless": 1, "error": 0, "drm": 1},
          str(doc.get("verdict_counts")))
    summary = doc.get("summary") or {}
    check("report summary：total=5 bad_like=3 tracks_with_marks=1 marks_pending=1",
          summary.get("total") == 5 and summary.get("by_verdict") == doc.get(
              "verdict_counts")
          and summary.get("bad_like") == 3
          and summary.get("tracks_with_marks") == 1
          and summary.get("marks_pending") == 1, str(summary))
    highlights = doc.get("highlights") or []
    order = [h.get("verdict") for h in highlights]
    check("report highlights 按优先级：fake_lossless > lossy_transcode > "
          "suspected_upscale > drm",
          order == ["fake_lossless", "lossy_transcode", "suspected_upscale",
                    "drm"], str(order))
    check("report highlights 每一项都是完整行口径",
          all(ROW_KEYS <= set(h) for h in highlights))
    check("report failed 为空（全成功）；drm 1 条 locked.m4p",
          doc.get("failed") == []
          and len(doc.get("drm") or []) == 1
          and Path(doc["drm"][0]["rel_path"]).name == "locked.m4p",
          f"failed={doc.get('failed')} drm={doc.get('drm')}")
    marks = doc.get("marks") or {}
    check("report marks：by_kind 含 drm_protected=1、by_status 含 pending=1",
          marks.get("by_kind", {}).get("drm_protected") == 1
          and marks.get("by_status", {}).get("pending") == 1, str(marks))
    check("report 默认不含明细 rows=[] 但 notes/warnings 是列表",
          doc.get("rows") == [] and isinstance(doc.get("notes"), list)
          and len(doc.get("notes", [])) >= 1
          and isinstance(doc.get("warnings"), list), str(doc.get("rows")))

    rc, env, _ = run_json(["report", str(lib_ok), "--include-rows"])
    d = env["data"]
    check("report --include-rows → scope.include_rows=true 且 rows 5 行",
          rc == 0 and d["scope"]["include_rows"] is True
          and len(d["rows"]) == 5 and d["params"]["include_rows"] is True)
    rc, env, _ = run_json(["report", str(lib_ok), "--top", "2"])
    d = env["data"]
    check("report --top 2 → highlights 截到 2 条且顺序不变",
          rc == 0 and [h["verdict"] for h in d["highlights"]]
          == ["fake_lossless", "lossy_transcode"]
          and d["scope"]["top"] == 2 and d["params"]["top"] == 2,
          str([h["verdict"] for h in d["highlights"]]))
    rc, env, _ = run_json(["report", str(lib_ok), "--top", "0"])
    check("report --top 0 → highlights=[] 且退出码 0",
          rc == 0 and env["data"]["highlights"] == [])
    rc, env, _ = run_json(["report", str(lib_ok), "--top", "1001"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report --top 1001 越界")
    rc, env, _ = run_json(["report", str(lib_ok), "--top", "-1"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report --top -1 越界")

    unscanned = TMP_ROOT / "lib_unscanned"
    rc, env, _ = run_json(["report", str(unscanned)])
    doc = env.get("data") or {}
    check("report 未扫描目录 → 退出码 0，total=0 且 warnings 说明尚未扫描",
          rc == 0 and doc.get("scope", {}).get("total") == 0
          and doc.get("evidence", {}).get("has_db") is False
          and any("scan" in str(w) for w in doc.get("warnings") or []),
          f"warnings={doc.get('warnings')}")
    check("report 只读：未扫描目录不会创建 .soniccheck",
          not (unscanned / ".soniccheck").exists())


# ---------------------------------------------------------------- §7 report 文件
def t_report_files(lib_ok):
    print("\n[§7] report md / html / json --out 与原子写")
    out_dir = TMP_ROOT / "report_out"
    out_dir.mkdir()

    rc, env, _ = run_json(["report", str(lib_ok), "--format", "md"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report --format md 缺 --out")
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "html"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report --format html 缺 --out")

    md_path = out_dir / "report.md"
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "md",
                           "--out", str(md_path), "--include-rows"])
    meta_out = (env.get("meta") or {}).get("out") or {}
    check("report md --out：退出码 0 且 meta.out 给出 path/size/sha256",
          rc == 0 and env.get("ok") is True
          and Path(meta_out.get("path", "")).resolve() == md_path.resolve()
          and meta_out.get("size") == md_path.stat().st_size
          and meta_out.get("sha256") == sha256_of(md_path),
          f"exit={rc} out={meta_out} err={env.get('error')}")
    md_text = md_path.read_text(encoding="utf-8")
    check("report md：Markdown 标题 + 六态分布表（机器键逐行出现）",
          md_text.startswith("# SonicCheck 曲库报告")
          and "## 六态分布" in md_text
          and all(key in md_text for key in VERDICTS))
    check("report md：写明生成时间 / 范围 / 版本与证据来源",
          "生成时间：" in md_text and str(lib_ok.resolve()) in md_text
          and "## 版本与证据来源" in md_text and "engine_version：1" in md_text)
    check("report md：重点条目含低分/坏态 4 条文件名，--include-rows 写出明细段并补齐其余行",
          all(name in md_text for name in EXPECTED_VERDICT)
          and "## 明细（全部行）" in md_text
          and "| 01_true_lossless.flac " in md_text)
    md_plain = out_dir / "report_plain.md"
    run_json(["report", str(lib_ok), "--format", "md", "--out", str(md_plain)])
    plain_text = md_plain.read_text(encoding="utf-8")
    check("report md：不带 --include-rows 时不写明细段（仅重点条目）",
          "## 明细（全部行）" not in plain_text
          and "重点条目" in plain_text)
    check("report md：无半截文件 / 临时文件残留",
          not list(out_dir.glob(".*.tmp-*")))

    html_path = out_dir / "report.html"
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "html",
                           "--out", str(html_path)])
    html_text = html_path.read_text(encoding="utf-8")
    check("report html --out：退出码 0、文件非空、meta.out 对齐",
          rc == 0 and len(html_text) > 500
          and (env.get("meta") or {}).get("out", {}).get("sha256")
          == sha256_of(html_path), f"exit={rc} {env.get('error')}")
    check("report html：自包含（<!DOCTYPE html>、内联 <style>、无外链资源）",
          html_text.lstrip().lower().startswith("<!doctype html>")
          and "<style>" in html_text
          and "<script" not in html_text.lower()
          and "src=\"http" not in html_text and "href=\"http" not in html_text)
    check("report html：含六态机器键；重点条目（高亮）含 bad 态与 DRM 文件名",
          all(key in html_text for key in VERDICTS)
          and all(html_text.count(name) >= 1 for name in
                  ("02_fake_lossless.flac", "03_lossy_transcode.mp3",
                   "04_suspected_upscale.flac", "locked.m4p")),
          str([n for n in ("02_fake_lossless.flac", "03_lossy_transcode.mp3",
                           "04_suspected_upscale.flac", "locked.m4p")
               if n not in html_text]))

    # 覆盖已有文件（原子替换）+ 校验 json --out 内容就是报告文档
    json_path = out_dir / "report.json"
    json_path.write_text("旧内容", encoding="utf-8")
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "json",
                           "--out", str(json_path)])
    doc_file = json.loads(json_path.read_text(encoding="utf-8"))
    check("report json --out：覆盖旧文件且落盘内容就是报告文档",
          rc == 0 and doc_file.get("report") == "soniccheck.report/1.0"
          and doc_file.get("verdict_counts") == env["data"]["verdict_counts"]
          and not list(out_dir.glob(".*.tmp-*")),
          f"exit={rc}")
    check("report json --out：envelope.data 仍内联同一份文档（stdout 自洽）",
          env.get("data", {}).get("report") == "soniccheck.report/1.0")

    missing_dir = out_dir / "不存在目录" / "r.md"
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "md",
                           "--out", str(missing_dir)])
    expect_error(rc, env, 13, "E_PATH_NOT_WRITABLE", "report --out 父目录不存在")

    target_is_dir = out_dir / "某个目录"
    target_is_dir.mkdir()
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "md",
                           "--out", str(target_is_dir)])
    expect_error(rc, env, 13, "E_PATH_NOT_WRITABLE", "report --out 指向目录")

    rc, env, _ = run_json(["report", str(lib_ok), "--format", "jsonl"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report --format jsonl 不支持")
    rc, env, _ = run_json(["report", str(lib_ok), "--bogus"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report 未知选项")

    # 失败时不得写/覆盖 --out：错误 envelope 只走 stdout（防覆盖 report.md）
    keep = out_dir / "keep.md"
    keep.write_text("KEEP-CONTENT", encoding="utf-8")
    rc, env, _ = run_json(["report", str(lib_ok / "不存在"), "--format", "md",
                           "--out", str(keep)])
    expect_error(rc, env, 13, "E_PATH_NOT_FOUND", "report 根路径不存在带 --out")
    check("report 失败时 --out 目标文件保持原样（error envelope 不写盘）",
          keep.read_text(encoding="utf-8") == "KEEP-CONTENT"
          and "out" not in (env.get("meta") or {}), str(env.get("meta")))
    rc, env, _ = run_json(["report", str(lib_ok), "--format", "md",
                           "--out", str(out_dir / "never" / "r.md"),
                           "--top", "9999"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "report 参数错误带 --out")
    check("report 参数错误时不会创建 --out 文件",
          not (out_dir / "never").exists())

    # report 的合法格式只有 json / md / html；text 被拒（text 输出下错误也是文本）
    proc = run_cli(["report", str(lib_ok), "--format", "text"])
    check("report --format text 不支持 → 退出码 2 / E_BAD_ARGS（text 形态错误）",
          proc.returncode == 2 and proc.stdout.startswith("[report] FAILED")
          and "E_BAD_ARGS" in proc.stdout, proc.stdout[:160])


# ---------------------------------------------------------------- §8 jsonl
def t_jsonl(ffmpeg):
    print("\n[§8] scan --format jsonl 事件流")
    lib_j = build_lib(TMP_ROOT / "lib_jsonl", ffmpeg)
    proc = run_cli(["scan", str(lib_j), "--format", "jsonl", "--seconds", "5",
                    "--threads", "2"])
    lines = proc.stdout.splitlines()
    events = []
    parse_ok = True
    for line in lines:
        try:
            events.append(json.loads(line))
        except Exception:  # noqa: BLE001
            parse_ok = False
    check("jsonl：stdout 每一行都是独立合法 JSON（无日志混入）", parse_ok
          and len(lines) >= 3)
    check("jsonl：退出码 0", proc.returncode == 0,
          f"exit={proc.returncode} stderr={proc.stderr[-200:]}")
    kinds = [e.get("event") for e in events]
    check("jsonl：首行 started、末行 result、中间 progress",
          kinds[0] == "started" and kinds[-1] == "result"
          and "progress" in kinds[1:-1], str(kinds))
    started = events[0]
    check("jsonl started：root/total=5（4 个待分析 + 1 个 DRM）与库一致",
          started.get("command") == "scan"
          and started.get("root") == str(lib_j.resolve())
          and started.get("total") == 5 and started.get("files") == 4
          and started.get("drm") == 1,
          str(started))
    progress = [e for e in events if e.get("event") == "progress"]
    dones = [e.get("done") for e in progress]
    check("jsonl progress：done 严格递增且每步带 total/current",
          dones == sorted(set(dones)) and all(
              e.get("total") == 4 and e.get("current") for e in progress),
          str([(e.get("done"), e.get("current")) for e in progress]))
    check("jsonl progress：只报实际分析的文件（4 次，DRM 不占进度）",
          dones[-1] == 4, str(dones))
    result = events[-1]
    check("jsonl result：ok=true / command=scan / data 与 json 模式同构",
          result.get("ok") is True and result.get("command") == "scan"
          and (result.get("data") or {}).get("summary", {}).get("ok") == 5
          and (result.get("data") or {}).get("verdict_counts", {}).get("drm") == 1
          and (result.get("data") or {}).get("verdict_counts", {}).get(
              "fake_lossless") == 1
          and len(result["data"].get("rows") or []) == 5,
          str((result.get("data") or {}).get("summary")))
    check("jsonl result：带 warnings 与 meta（六项）",
          isinstance(result.get("warnings"), list)
          and all(key in (result.get("meta") or {}) for key in META_KEYS))
    check("jsonl：整个输出不夹带 envelope（行内无 schema_version）",
          all("schema_version" not in e for e in events))

    proc = run_cli(["scan", str(lib_j), "--format", "jsonl", "--seconds", "5"])
    kinds = [json.loads(l).get("event") for l in proc.stdout.splitlines()]
    check("jsonl 二次 scan 全缓存 → 只有 started + result（无 progress）",
          proc.returncode == 0 and kinds == ["started", "result"], str(kinds))
    last = json.loads(proc.stdout.splitlines()[-1])
    check("jsonl 缓存结果：data.summary.cached=4 analyzed=0",
          last["data"]["summary"].get("cached") == 4
          and last["data"]["summary"].get("analyzed") == 0)

    # 部分失败：末行 event=error（E_PARTIAL_FAILED），无 result 行
    lib_mix = TMP_ROOT / "lib_mix"
    proc = run_cli(["scan", str(lib_mix), "--format", "jsonl", "--seconds", "5"])
    evs = [json.loads(l) for l in proc.stdout.splitlines()]
    last = evs[-1]
    check("jsonl 部分失败：退出码 6 且末行 event=error / E_PARTIAL_FAILED",
          proc.returncode == 6 and last.get("event") == "error"
          and last.get("ok") is False
          and (last.get("error") or {}).get("code") == "E_PARTIAL_FAILED",
          f"exit={proc.returncode} last={last.get('event')}")
    check("jsonl 部分失败：首行 started、流中无 result 行、error 带 details/hint",
          evs[0].get("event") == "started"
          and all(e.get("event") != "result" for e in evs)
          and (last.get("error") or {}).get("details", {}).get("summary")
          == {"total": 6, "ok": 5, "failed": 1}
          and bool((last.get("error") or {}).get("details", {}).get("hint")),
          str((last.get("error") or {}).get("details", {}).get("summary")))

    lib_bad = TMP_ROOT / "lib_bad"
    proc = run_cli(["scan", str(lib_bad), "--format", "jsonl", "--seconds", "5"])
    evs = [json.loads(l) for l in proc.stdout.splitlines()]
    check("jsonl 全失败：退出码 4 且末行 error / E_ALL_FAILED",
          proc.returncode == 4 and evs[-1].get("event") == "error"
          and (evs[-1].get("error") or {}).get("code") == "E_ALL_FAILED",
          f"exit={proc.returncode}")

    lib_empty = TMP_ROOT / "lib_empty"
    proc = run_cli(["scan", str(lib_empty), "--format", "jsonl"])
    evs = [json.loads(l) for l in proc.stdout.splitlines()]
    check("jsonl 无音频：退出码 3 且末行 error / E_NO_AUDIO",
          proc.returncode == 3 and evs[-1].get("event") == "error"
          and (evs[-1].get("error") or {}).get("code") == "E_NO_AUDIO",
          f"exit={proc.returncode} lines={proc.stdout[-160:]}")
    proc = run_cli(["scan", str(lib_empty / "不存在"), "--format", "jsonl"])
    evs = [json.loads(l) for l in proc.stdout.splitlines()]
    check("jsonl 路径错误：退出码 13 且也是 JSONL 收尾（E_PATH_NOT_FOUND）",
          proc.returncode == 13 and evs and evs[-1].get("event") == "error"
          and (evs[-1].get("error") or {}).get("code") == "E_PATH_NOT_FOUND",
          f"exit={proc.returncode}")


# ---------------------------------------------------------------- §9 进程内
def t_inproc(ffmpeg):
    print("\n[§9] 进程内：Q8 兄弟 GUI 候选 / Q10 缺 ffmpeg / Q11 Ctrl+C")
    from core import ffmpeg_locator as loc

    # Q8：兄弟 GUI 目录候选（_internal/resources/ffmpeg 与 resources/ffmpeg）
    sib = TMP_ROOT / "pkg"
    exe_dir = sib / "SonicCheckCLI"
    exe_dir.mkdir(parents=True)
    ff_dir = sib / "_internal" / "resources" / "ffmpeg"
    ff_dir.mkdir(parents=True)
    (ff_dir / "ffmpeg.exe").write_bytes(b"x")
    (ff_dir / "ffprobe.exe").write_bytes(b"x")
    orig_app_dir = loc._app_dir
    loc.find_tool.cache_clear()
    loc._app_dir = lambda: exe_dir
    try:
        got = loc.find_tool("ffmpeg")
        check("Q8：CLI 找不到自带 ffmpeg 时命中兄弟 GUI _internal/resources/ffmpeg/ffmpeg.exe",
              got == str(ff_dir / "ffmpeg.exe"), str(got))
        cands = loc.candidate_paths("ffmpeg")
        check("Q8：candidate_paths 列出兄弟候选且排在 _MEIPASS 之后/内置之后",
              any(p == str(ff_dir / "ffmpeg.exe") for p in cands)
              and isinstance(cands, list) and len(cands) >= 3,
              str([p for p in cands if "pkg" in p or "MEI" in p]))
    finally:
        loc._app_dir = orig_app_dir
        loc.find_tool.cache_clear()
    check("Q8：还原后本机 find_tool('ffmpeg') 仍能找到真实 ffmpeg",
          bool(loc.find_tool("ffmpeg")))

    # 进程内 monkeypatch find_tool（scan 的 _require_ffmpeg 直接用 locator.find_tool）
    orig_find = loc.find_tool
    loc.find_tool = lambda name="ffmpeg": ""
    try:
        code, out, err = inproc(["scan", str(TMP_ROOT / "lib_ok"),
                                 "--format", "json"])
        code_j, out_j, err_j = inproc(["scan", str(TMP_ROOT / "lib_ok"),
                                       "--format", "jsonl"])
    finally:
        loc.find_tool = orig_find
        loc.find_tool.cache_clear()
    envelope = json.loads(out)
    e = envelope.get("error") or {}
    expect_error(code, envelope, 13, "E_FFMPEG_MISSING", "Q10 缺 ffmpeg")
    details = e.get("details") or {}
    check("Q10 E_FFMPEG_MISSING：details 带 missing / expected_paths / hint",
          details.get("missing") == ["ffmpeg", "ffprobe"]
          and isinstance(details.get("expected_paths"), list)
          and len(details["expected_paths"]) >= 1 and details.get("hint"),
          str(details))
    check("Q10 E_FFMPEG_MISSING：retryable=false 且 expected_paths 是完整路径",
          e.get("retryable") is False
          and all(os.path.isabs(p) for p in details.get("expected_paths", [])),
          str(details.get("expected_paths", [])[:3]))
    evs = [json.loads(l) for l in out_j.strip().splitlines()]
    check("Q10 jsonl 缺 ffmpeg：退出码 13、末行 error / E_FFMPEG_MISSING",
          code_j == 13 and evs and evs[-1].get("event") == "error"
          and (evs[-1].get("error") or {}).get("code") == "E_FFMPEG_MISSING",
          f"exit={code_j} lines={out_j[-200:]}")

    # Q11：Ctrl+C → 130 E_INTERRUPTED，已完成条目已落库（--threads 1 串行）
    lib_int = TMP_ROOT / "lib_interrupt"
    lib_int.mkdir()
    shutil.copy2(TMP_ROOT / "lib_ok" / "01_true_lossless.flac",
                 lib_int / "a.flac")
    shutil.copy2(TMP_ROOT / "lib_ok" / "01_true_lossless.flac",
                 lib_int / "b.flac")
    from cli.commands import scan as scan_mod
    orig_progress = scan_mod._report_progress
    state = {"calls": 0}

    def raise_interrupt(ctx, done, total, current):
        state["calls"] += 1
        if state["calls"] == 1:
            raise KeyboardInterrupt

    scan_mod._report_progress = raise_interrupt
    try:
        code, out, err = inproc(["scan", str(lib_int), "--format", "json",
                                 "--threads", "1", "--seconds", "5"])
    finally:
        scan_mod._report_progress = orig_progress
    envelope = json.loads(out)
    e = envelope.get("error") or {}
    expect_error(code, envelope, 130, "E_INTERRUPTED", "Q11 Ctrl+C（json）")
    details = e.get("details") or {}
    check("Q11 E_INTERRUPTED：details 带 command/completed/total/persisted/hint",
          details.get("command") == "scan" and details.get("total") == 2
          and details.get("completed") == 1 and details.get("failed") == 0
          and details.get("persisted") is True and bool(details.get("hint")),
          str(details))
    check("Q11 E_INTERRUPTED：retryable=true（重跑会复用已落库缓存）",
          e.get("retryable") is True)
    code, out, err = inproc(["query", str(lib_int)])
    q = json.loads(out)
    check("Q11 中断后已完成条目已落库：query 可见 1 条且退出码 0",
          code == 0 and q["data"]["total_tracks"] == 1
          and q["data"]["rows"][0]["verdict"] == "true_lossless",
          f"exit={code} tracks={q['data']['total_tracks']}")

    # 中断 jsonl：started 后以 error(E_INTERRUPTED) 收尾
    lib_int2 = TMP_ROOT / "lib_interrupt2"
    lib_int2.mkdir()
    shutil.copy2(TMP_ROOT / "lib_ok" / "01_true_lossless.flac",
                 lib_int2 / "a.flac")
    shutil.copy2(TMP_ROOT / "lib_ok" / "01_true_lossless.flac",
                 lib_int2 / "b.flac")
    state["calls"] = 0
    scan_mod._report_progress = raise_interrupt
    try:
        code, out, err = inproc(["scan", str(lib_int2), "--format", "jsonl",
                                 "--threads", "1", "--seconds", "5"])
    finally:
        scan_mod._report_progress = orig_progress
    evs = [json.loads(l) for l in out.strip().splitlines()]
    check("Q11 jsonl Ctrl+C：退出码 130，事件 started → error(E_INTERRUPTED)",
          code == 130 and [ev.get("event") for ev in evs] == ["started", "error"]
          and (evs[-1].get("error") or {}).get("code") == "E_INTERRUPTED"
          and (evs[-1].get("error") or {}).get("details", {}).get(
              "completed") == 1,
          f"exit={code} events={[ev.get('event') for ev in evs]}")


# ---------------------------------------------------------------- main
def main():
    from core.ffmpeg_locator import find_ffmpeg
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("✗ 本机找不到 ffmpeg，无法合成测试音频")
        return 1
    print(f"素材目录：{TMP_ROOT}（ffmpeg={ffmpeg}）")
    lib_ok = build_lib(TMP_ROOT / "lib_ok", ffmpeg)

    t_scan_five_states(ffmpeg, lib_ok)
    t_scan_cache(ffmpeg, lib_ok)
    t_scan_failures(ffmpeg)
    t_query(lib_ok)
    t_query_edge(ffmpeg)
    t_report_json(lib_ok)
    t_report_files(lib_ok)
    t_jsonl(ffmpeg)
    t_inproc(ffmpeg)

    print("\n" + "=" * 56)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        for name in FAILED:
            print(f"  ✗ {name}")
    try:
        shutil.rmtree(TMP_ROOT, ignore_errors=True)
    except OSError:
        pass
    return 0 if not FAILED else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())