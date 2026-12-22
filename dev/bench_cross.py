#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库查询 / 跨库查重容量基准（v3.0-5，可复现）。

用法:
    python dev/bench_cross.py
    python dev/bench_cross.py --tracks 10000 --libraries 3
    python dev/bench_cross.py --out docs/reviews/bench_cross_v3.0-5.md

夹具完全合成且可复现：默认 3 个曲库 × 10,000 首，metrics 简化，
前 500 首跨库完全相同（hash + 内容签名），其余曲目跨库各不相同；
不创建真实音频文件（因此成员均为 stale，只测只读缓存发现耗时）。
基准场景：
  1. 跨库自然语言过滤（is_fake=False, min_score=85, limit=100）
  2. 跨库查重默认（无 fingerprint 缓存：hash + signature + weak_name）
  3. 跨库查重开启声纹缓存（30,000 条 > CROSS_FP_MAX=10,000，应明示跳过）
输出 Markdown 表格；耗时与峰值 Python 内存因机器而异，夹具与口径可复现。
"""

import argparse
import json
import os
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import cross_dupes as CD
from core.cockpit import query_across_libraries_filtered
from core.fingerprint import FINGERPRINT_VERSION
from core.library_db import DB_DIR_NAME, DB_FILE_NAME, LibraryDB
from core.library_registry import register_library


def _metrics_json(idx: int, lib_idx: int, duplicated: bool) -> str:
    if duplicated:
        duration = 100.0 + idx * 0.25
        dr = round(4.0 + (idx % 8) * 0.5, 2)
        corr = round(0.2 + (idx % 5) * 0.1, 4)
        cutoff = 16000.0 + (idx % 7) * 500.0
        title = f"基准重复{idx:03d}"
        artist = f"基准歌手{idx % 50}"
    else:
        duration = round(100.0 + idx * 0.137 + lib_idx * 0.713, 3)
        dr = round(4.0 + (idx % 12) * 0.5 + lib_idx * 1.3, 2)
        corr = round(0.1 + (idx % 9) * 0.07 + lib_idx * 0.031, 4)
        cutoff = 15000.0 + (idx % 16) * 320.0 + lib_idx * 411.0
        title = f"曲目{chr(65 + lib_idx)}{idx:05d}"
        artist = f"歌手{lib_idx}_{idx % 500}"
    payload = {
        "meta": {
            "title": title,
            "artist": artist,
            "album": f"基准专辑{idx // 100:03d}",
            "duration": duration,
            "format": "FLAC",
        },
        "dr": dr,
        "correlation": corr,
        "cutoffs": {"-60dB": cutoff},
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def build_fixture(base_dir: Path, tracks_per_lib: int,
                  libraries: int) -> tuple:
    """创建 libraries 个合成曲库；返回 (libs, registry_path, tracks_total, seed_ms)。"""
    seed_t0 = time.perf_counter()
    libs = []
    reg = base_dir / "registry.json"
    dup_count = min(500, tracks_per_lib)
    ts = "2026-12-22 00:00:00"
    mtime = 1766361600.0
    for lib_idx in range(libraries):
        root = base_dir / f"基准库{chr(65 + lib_idx)}"
        root.mkdir(parents=True, exist_ok=True)
        with LibraryDB(str(root)).open():
            pass
        db_file = root / DB_DIR_NAME / DB_FILE_NAME
        rows = []
        for idx in range(tracks_per_lib):
            rel = f"专辑_{idx // 100:03d}/曲目_{idx:05d}.flac"
            dup = idx < dup_count
            size = 10_000_000 + idx if dup else 10_000_000 + lib_idx * 100_000 + idx
            score = float(40 + (idx % 61))
            is_fake = 1 if idx % 10 == 0 else 0
            metrics = _metrics_json(idx, lib_idx, dup)
            content_hash = f"BENCHHASH{idx:06d}" if dup else ""
            hash_algo = "blake2b" if dup else ""
            hash_size = size if dup else 0
            hash_mtime = mtime if dup else 0.0
            rows.append((
                rel, size, mtime, "", 1, 0, is_fake, 0, score, "[]",
                metrics, None, ts, ts,
                None, 0, 0.0, 0,
                content_hash, hash_size, hash_mtime, hash_algo,
            ))
        conn = sqlite3.connect(str(db_file))
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO tracks(rel_path, size, mtime, quick_hash,"
                    " engine_version, analyze_seconds, is_fake, insufficient,"
                    " score, fake_reasons, metrics, spectrum, first_seen,"
                    " last_checked, fingerprint, fp_size, fp_mtime,"
                    " fp_version, content_hash, hash_size, hash_mtime,"
                    " hash_algo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,"
                    "?,?,?,?,?,?,?)", rows)
        finally:
            conn.close()
        register_library(str(root), f"基准库{chr(65 + lib_idx)}", path=reg)
        libs.append(root)
    seed_ms = int((time.perf_counter() - seed_t0) * 1000)
    return libs, reg, tracks_per_lib * libraries, seed_ms


def attach_fingerprints(libs: list, tracks_per_lib: int) -> int:
    """为所有合成曲目写入结构合法的 fingerprint 缓存（不计算真实声纹）。"""
    n = 0
    for lib_idx, root in enumerate(libs):
        db_file = root / DB_DIR_NAME / DB_FILE_NAME
        conn = sqlite3.connect(str(db_file))
        try:
            rows = []
            for idx in range(tracks_per_lib):
                rel = f"专辑_{idx // 100:03d}/曲目_{idx:05d}.flac"
                blob = (idx + 1 + lib_idx).to_bytes(8, "little")
                size = (10_000_000 + idx if idx < min(500, tracks_per_lib)
                        else 10_000_000 + lib_idx * 100_000 + idx)
                rows.append((blob, size, 1766361600.0,
                             FINGERPRINT_VERSION, rel))
            with conn:
                conn.executemany(
                    "UPDATE tracks SET fingerprint=?, fp_size=?, fp_mtime=?,"
                    " fp_version=? WHERE rel_path=?", rows)
            n += len(rows)
        finally:
            conn.close()
    return n


def timed(fn) -> tuple:
    tracemalloc.start()
    t0 = time.perf_counter()
    try:
        value = fn()
    finally:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return value, elapsed_ms, peak / (1024.0 * 1024.0)


def _short_reason(text: str) -> str:
    text = str(text or "").strip()
    return re.sub(r"\s+", " ", text)[:120] or "—"


def run_bench(tracks: int, libraries: int) -> dict:
    base_dir = Path(tempfile.mkdtemp(prefix="soniccheck_bench_cross_"))
    try:
        libs, reg, total_tracks, seed_ms = build_fixture(
            base_dir, tracks, libraries)
        results = []

        filters = {"is_fake": False, "min_score": 85, "limit": 100}
        qres, q_ms, q_mb = timed(lambda: query_across_libraries_filtered(
            filters, registry_path=reg))
        q_ok = (
            len(qres.get("searched") or []) == libraries
            and int(qres.get("total_tracks") or 0) == total_tracks
            and len(qres.get("results") or []) == 100
            and bool(qres.get("truncated")) is True
            and bool(qres.get("partial")) is False
        )
        results.append({
            "name": "跨库语义过滤（10k×3，limit=100）",
            "elapsed_ms": q_ms,
            "peak_mb": q_mb,
            "detail": (f"命中 {len(qres.get('results') or [])} 首 / 已扫描 "
                       f"{len(qres.get('searched') or [])} 库 "
                       f"{int(qres.get('total_tracks') or 0)} 首；"
                       f"truncated={bool(qres.get('truncated'))}，"
                       f"partial={bool(qres.get('partial'))}"),
            "ok": q_ok,
        })

        (groups1, meta1), d1_ms, d1_mb = timed(
            lambda: CD.find_cross_duplicates(registry_path=reg))
        d1_ok = (
            int(meta1.get("tracks") or 0) == total_tracks
            and int(meta1.get("libraries") or 0) == libraries
            and 1 <= len(groups1) <= CD.CROSS_GROUP_MAX
            and bool(meta1.get("truncated")) is True
            and int(meta1.get("fp_used") or 0) == 0
            and not str(meta1.get("fp_skipped_reason") or "")
        )
        results.append({
            "name": "跨库查重默认（无 fingerprint 缓存）",
            "elapsed_ms": d1_ms,
            "peak_mb": d1_mb,
            "detail": (f"扫描 {int(meta1.get('tracks') or 0)} 首；组 "
                       f"{len(groups1)}，truncated={bool(meta1.get('truncated'))}；"
                       f"cand_pairs={int(meta1.get('candidate_pairs') or 0)}，"
                       f"sig_pairs={int(meta1.get('sig_pairs') or 0)}，"
                       f"fp_used={int(meta1.get('fp_used') or 0)}，"
                       f"fp_skipped=—"),
            "ok": d1_ok,
        })

        fp_rows = attach_fingerprints(libs, tracks)
        (groups2, meta2), d2_ms, d2_mb = timed(
            lambda: CD.find_cross_duplicates(registry_path=reg))
        reason2 = str(meta2.get("fp_skipped_reason") or "")
        d2_ok = (
            int(meta2.get("tracks") or 0) == total_tracks
            and int(meta2.get("fp_used") or 0) == fp_rows
            and int(meta2.get("fp_used") or 0) > CD.CROSS_FP_MAX
            and "超过上限" in reason2
            and len(groups2) == len(groups1)
        )
        results.append({
            "name": "跨库查重开启声纹缓存（超过 CROSS_FP_MAX）",
            "elapsed_ms": d2_ms,
            "peak_mb": d2_mb,
            "detail": (f"扫描 {int(meta2.get('tracks') or 0)} 首；组 "
                       f"{len(groups2)}；fp_used={int(meta2.get('fp_used') or 0)} "
                       f"> 上限 {CD.CROSS_FP_MAX}；fp_skipped_reason="
                       f"{_short_reason(reason2)}"),
            "ok": d2_ok,
        })

        return {
            "tracks_per_lib": tracks,
            "libraries": libraries,
            "total_tracks": total_tracks,
            "seed_ms": seed_ms,
            "fp_rows": fp_rows,
            "results": results,
            "all_ok": all(r["ok"] for r in results),
        }
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)


def render_markdown(data: dict) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# 跨库查询 / 跨库查重容量基准（v3.0-5）",
        "",
        f"> 生成时间：{now}｜环境：Python {platform.python_version()} / "
        f"{platform.system()} {platform.release()}｜"
        f"夹具：{data['libraries']} 个合成曲库 × "
        f"{data['tracks_per_lib']} 首（合计 {data['total_tracks']} 首，"
        f"无真实音频文件，成员 stale；构建耗时 {data['seed_ms']} ms）",
        "",
        "复现命令：",
        "",
        "```bash",
        f"python dev/bench_cross.py --tracks {data['tracks_per_lib']} "
        f"--libraries {data['libraries']}",
        "```",
        "",
        "| 场景 | 耗时 (ms) | 峰值 Python 内存 (MiB) | 结果摘要 | 判定 |",
        "|---|---:|---:|---|---|",
    ]
    for r in data["results"]:
        lines.append(
            f"| {r['name']} | {r['elapsed_ms']:.1f} | {r['peak_mb']:.2f} "
            f"| {r['detail']} | {'✓' if r['ok'] else '✗'} |")
    lines += [
        "",
        "安全上限：跨库过滤每库 50,000 首 / 10,000 ms（结果命中 1..500 截断）；"
        "跨库查重每库 50,000 首 / 15,000 ms、组数 200、候选对/声纹独立上限；"
        "达到任一上限均置 `partial`/`truncated` 并在 UI 明示具体原因。",
        "",
        f"**结论**：{'全部场景通过' if data['all_ok'] else '存在失败场景'}。"
        " 合成夹具前 500 首跨库相同（hash + 内容签名），其余曲目跨库不同；"
        "第三场景为全部曲目写入合法结构 fingerprint 缓存，"
        f"共 {data['fp_rows']} 条，超过 CROSS_FP_MAX={CD.CROSS_FP_MAX}，"
        "按设计跳过全量声纹比对并明示原因。耗时与内存因机器/磁盘而异，"
        "夹具与判定口径可复现；回归时重新运行本脚本与上表对比。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="SonicCheck 跨库查询/查重基准")
    ap.add_argument("--tracks", type=int, default=10000,
                    help="每个曲库的合成曲目数（默认 10000）")
    ap.add_argument("--libraries", type=int, default=3,
                    help="合成曲库数（默认 3）")
    ap.add_argument("--out", default="",
                    help="可选：写入 Markdown 报告路径")
    args = ap.parse_args()
    if args.tracks < 500 or args.libraries < 2:
        print("参数错误：tracks 至少 500（覆盖重复夹具），libraries 至少 2")
        return 2
    data = run_bench(args.tracks, args.libraries)
    md = render_markdown(data)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"已写入基准报告：{out}")
    print(md)
    return 0 if data["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())