#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-008 Step 1 旧输出快照：采集 / 归一化工具（非测试脚本，以 test_ 开头才算测试）。

用途：在动 Step 1 代码**之前**用旧代码采集 ``tests/fixtures/bl008_step1_legacy_snapshot.json``；
Step 1 改完后由 ``tests/test_bl008_step1.py`` 重建同一 golden 曲库、重跑同一批命令，
把当前输出归一化后与基线逐项比对，差异只允许落在任务书 §5.6 白名单内。

归一化只抹掉天然易变的内容：
- 曲库根绝对路径 → ``<ROOT>``（正斜杠 / 反斜杠 / resolve 后形式都替换）；
- 时间戳（``YYYY-MM-DD[ T]HH:MM[:SS]…``）→ ``<TS>``；
- envelope ``meta.duration_ms`` → 0。

用法::

    python tests/bl008_snapshot_util.py D:\\path\\to\\snapshot.json   # 采集基线
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?"
    r"(?:Z|[+-]\d{2}:?\d{2})?")

#: BL-008 Step 3（M-7）HTML 批准新增：独立六态汇总区 + 明细行 data-verdict。
#: 旧快照回归时只剥掉这两类新增，剩余旧 DOM / 旧卡 / fake-row / 证据卡须逐字一致。
_SIX_SECTION_RE = re.compile(
    r'\n<section id="verdict-six-summary" data-section="verdict-six".*?</section>',
    re.DOTALL)


def strip_step3_html_additions(text: str) -> str:
    out = _SIX_SECTION_RE.sub("", str(text))
    return re.sub(r' data-verdict="[^"]*"', "", out)


def _root_variants(root) -> list:
    root = Path(root)
    raws = {str(root), str(root.resolve())}
    variants = set()
    for r in raws:
        variants.add(r)
        variants.add(r.replace("\\", "/"))
        variants.add(r.replace("/", "\\"))
    return sorted((v for v in variants if v), key=len, reverse=True)


def norm_text(text: str, root) -> str:
    """把文本里的曲库根路径与时间戳归一化。"""
    out = str(text)
    for v in _root_variants(root):
        out = out.replace(v, "<ROOT>")
    out = _TS_RE.sub("<TS>", out)
    return out


def norm_obj(obj, root):
    """递归归一化 JSON 可序列化对象。

    ``meta.out`` 的 path / size / sha256 随落盘目录与本次输出字节天然变化，
    统一归一化为 ``<OUT>`` / ``<OUT_SIZE>`` / ``<OUT_SHA>``（文件正文本身另有
    md / html / csv 文本快照逐字比对）。
    """
    if isinstance(obj, str):
        return norm_text(obj, root)
    if isinstance(obj, list):
        return [norm_obj(x, root) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "duration_ms":
                out[k] = 0
            elif k == "out" and isinstance(v, dict):
                out[k] = {"path": "<OUT>", "size": "<OUT_SIZE>",
                          "sha256": "<OUT_SHA>"}
            else:
                out[k] = norm_obj(v, root)
        return out
    return obj


def run_cli(args, cfg_dir, *, timeout=180):
    env = dict(os.environ)
    env["SONICCHECK_CONFIG_DIR"] = str(cfg_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "cli", *args], cwd=str(ROOT), env=env,
        capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def _json_envelope(proc, root) -> dict:
    try:
        env = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"CLI 输出不是 JSON（exit={proc.returncode}）: "
            f"{proc.stdout[:300]!r} / {proc.stderr[:300]!r}") from exc
    return norm_obj(env, root)


def collect_snapshot(root, workdir, cfg_dir) -> dict:
    """在 golden 曲库 ``root`` 上采集一组旧输出（已归一化）。

    返回 ``{name: value}``；JSON envelope 为 dict，md / html / csv 为归一化文本。
    采集失败直接抛 RuntimeError（基线必须成功，不能静默写空）。
    """
    root = Path(root)
    workdir = Path(workdir)
    cfg_dir = Path(cfg_dir)
    workdir.mkdir(parents=True, exist_ok=True)
    cfg_dir.mkdir(parents=True, exist_ok=True)
    out = {}

    def _json_case(name, args):
        proc = run_cli(args, cfg_dir)
        if proc.returncode != 0:
            raise RuntimeError(
                f"基线采集失败 {name}: exit={proc.returncode} "
                f"{proc.stderr[:300]}")
        out[name] = _json_envelope(proc, root)

    def _file_case(name, args, out_file):
        proc = run_cli([*args, "--out", str(out_file)], cfg_dir)
        if proc.returncode != 0:
            raise RuntimeError(
                f"基线采集失败 {name}: exit={proc.returncode} "
                f"{proc.stderr[:300]}")
        text = Path(out_file).read_text(encoding="utf-8")
        out[name] = norm_text(text, root)
        out[name + "__envelope"] = _json_envelope(proc, root)

    # ---- query：默认全量 + 单值 fake_lossless + drm（DRM 不属于任一聚合组） ----
    _json_case("query_default", ["query", str(root)])
    _json_case("query_fake_lossless",
               ["query", str(root), "--verdict", "fake_lossless"])
    _json_case("query_drm", ["query", str(root), "--verdict", "drm"])

    # ---- report：json envelope + md / html 文件正文 ----
    _json_case("report_json", ["report", str(root), "--format", "json"])
    _file_case("report_md",
               ["report", str(root), "--format", "md"],
               workdir / "report.md")
    _file_case("report_html",
               ["report", str(root), "--format", "html"],
               workdir / "report.html")

    # ---- export：json / md 复用 build_report_doc；csv / html 走旧导出器 ----
    export_json = workdir / "export.json"
    proc = run_cli(["export", str(root), "--format", "json",
                    "--out", str(export_json)], cfg_dir)
    if proc.returncode != 0:
        raise RuntimeError(f"基线采集失败 export_json: {proc.stderr[:300]}")
    out["export_json__envelope"] = _json_envelope(proc, root)
    out["export_json__doc"] = norm_obj(
        json.loads(export_json.read_text(encoding="utf-8")), root)

    _file_case("export_md",
               ["export", str(root), "--format", "md"],
               workdir / "export.md")
    _file_case("export_csv",
               ["export", str(root), "--format", "csv"],
               workdir / "export.csv")
    _file_case("export_html",
               ["export", str(root), "--format", "html"],
               workdir / "export.html")
    return out


def build_fixture_and_snapshot(work_parent=None) -> dict:
    """新建 golden 曲库并采集当前代码的归一化输出（测试与基线共用入口）。"""
    import tempfile

    from golden_verdict_fixture import build_library

    base = Path(tempfile.mkdtemp(prefix="sc_bl008_"))
    root = base / "lib"
    info = build_library(root)
    snap = collect_snapshot(root, base / "out", base / "cfg")
    return {"snapshot": snap, "info": info, "base": base}


def main():  # pragma: no cover - 一次性采集入口
    if len(sys.argv) < 2:
        print("用法: python tests/bl008_snapshot_util.py <输出的 snapshot.json>")
        return 2
    result = build_fixture_and_snapshot()
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(result["snapshot"], ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    size = target.stat().st_size
    print(f"已写入 {target}（{size} bytes，键={len(result['snapshot'])}）")
    for k, v in result["snapshot"].items():
        if isinstance(v, str):
            print(f"  {k}: {len(v)} chars")
        elif isinstance(v, dict):
            print(f"  {k}: keys={list(v)[:4]}...")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
