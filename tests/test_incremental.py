#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""增量扫描判定回归（v2.1 批 0）

覆盖 decide() 的每条分支（口径/参数/大小/时间/哈希二次确认）、quick_hash
的稳定性，以及「分析结果 → 状态库 → ResultItem」的往返同构。
纯文件 + SQLite，不需要 ffmpeg。
运行: python tests/test_incremental.py
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _row_of(path: Path, engine_version: int = 1, analyze_seconds: int = 30,
            quick_hash: str = "") -> dict:
    st = os.stat(path)
    from core.incremental import quick_hash as qh
    return {
        "rel_path": path.name,
        "size": int(st.st_size),
        # 与实现同精度（core/incremental.py round 6 位），否则缓存记录与
        # stat 回来差一点点，会被误判成「时间变了」而多走一次哈希复核
        "mtime": round(float(st.st_mtime), 6),
        "quick_hash": quick_hash or qh(str(path)),
        "engine_version": engine_version,
        "analyze_seconds": analyze_seconds,
    }


def main():
    from core.incremental import (DECISION_ANALYZE, DECISION_REUSE,
                                  cache_kwargs, decide, item_from_cache,
                                  quick_hash)
    from core.library_db import LibraryDB, to_rel
    from models.result_item import STATUS_DONE

    tmp = Path(tempfile.mkdtemp(prefix="incr_"))
    f = tmp / "a.flac"
    f.write_bytes(b"A" * 5000)

    print("1. 命中与失效分支")
    d, why, patch = decide(str(f), None, 1, 30)
    check("无缓存 → 分析", d == DECISION_ANALYZE and not patch, why)

    row = _row_of(f)
    d, why, patch = decide(str(f), row, 1, 30)
    check("大小与修改时间一致 → 复用", d == DECISION_REUSE and not patch, why)

    d, why, _ = decide(str(f), row, 2, 30)
    check("判定口径版本变化 → 分析（缓存绑定口径）",
          d == DECISION_ANALYZE, why)

    d, why, _ = decide(str(f), row, 1, 60)
    check("分析时长变化 → 分析（缓存绑定参数）", d == DECISION_ANALYZE, why)

    big = dict(row, size=row["size"] + 1)
    d, why, _ = decide(str(f), big, 1, 30)
    check("大小变化 → 分析", d == DECISION_ANALYZE, why)

    print("2. mtime 变化时的哈希二次确认")
    old_mtime = row["mtime"]
    os.utime(f, (old_mtime + 100, old_mtime + 100))   # 只改时间，内容不变
    d, why, patch = decide(str(f), row, 1, 30)
    check("内容未变仅时间变 → 复用并回写新 mtime",
          d == DECISION_REUSE and patch.get("mtime") is not None, why)

    f.write_bytes(b"B" * 5000)                        # 同长度，内容变了
    # 显式改 mtime：文件系统时间戳粒度可能让「刚写入」的 mtime 与缓存
    # 记录相同（同一毫秒/同一秒），那样会走「大小+时间命中」分支，
    # 这条用例就测不到哈希复核——用例本身必须是确定性的
    os.utime(f, (old_mtime + 200, old_mtime + 200))
    d, why, _ = decide(str(f), row, 1, 30)
    check("同大小但内容变化 → 分析", d == DECISION_ANALYZE, why)

    stale = dict(row, quick_hash="")
    d, why, _ = decide(str(f), stale, 1, 30)
    check("缓存无哈希记录 → 保守重算", d == DECISION_ANALYZE, why)

    print("3. quick_hash")
    h1 = quick_hash(str(f))
    check("哈希稳定且非空", h1 and h1 == quick_hash(str(f)))
    check("读不到文件返回空串", quick_hash(str(tmp / "不存在.flac")) == "")
    other = tmp / "b.flac"
    other.write_bytes(b"C" * 5000)
    check("不同内容哈希不同", quick_hash(str(other)) != h1)

    print("4. 分析结果 → 状态库 → ResultItem 往返")
    result = {
        "meta": {"filename": "a.flac", "format": "FLAC", "sample_rate": 44100,
                 "bit_depth": 16, "channels": 2, "bitrate": 900,
                 "duration": 180.0, "title": "歌名", "artist": "歌手"},
        "cutoffs": {"-40dB": 20000.0, "-60dB": 15800.0, "-80dB": 15000.0},
        "cliff": True, "cliff_freq": 15800.0, "dr": 9.5, "correlation": 0.4,
        "peak": -2.0, "fake_lossless": True,
        "fake_reasons": ["频谱在 15800Hz 处断崖式截断"],
        "insufficient": False, "upscale_hint": "",
        "spectrum": b"\x01\x02\x03\x04" * 64,
        "score": 55.0, "filepath": str(f),
    }
    db = LibraryDB(str(tmp)).open()
    rel = to_rel(str(tmp), str(f))
    kw = cache_kwargs(result)
    check("cache_kwargs 不含 spectrum（BINARY 单独存）",
          "spectrum" not in kw["metrics"] and kw["spectrum"] == result["spectrum"])
    db.upsert_track(rel_path=rel, size=os.path.getsize(f),
                    mtime=round(os.stat(f).st_mtime, 3), quick_hash=h1,
                    engine_version=1, analyze_seconds=30, **kw)
    item = item_from_cache(str(f), db.get_track(rel))
    check("重建行状态为 done", item.status == STATUS_DONE)
    check("判定与原因一致", item.is_fake and item.fake_reasons == result["fake_reasons"])
    check("数值字段一致",
          item.score == 55.0 and item.cutoff_60db == 15800.0
          and item.dr == 9.5)
    check("detail 完整（含 meta/cutoffs/spectrum/filepath）",
          item.detail["meta"]["title"] == "歌名"
          and item.detail["cutoffs"]["-60dB"] == 15800.0
          and item.detail["spectrum"] == result["spectrum"]
          and item.detail["filepath"] == str(f))
    check("filename/stem 由 meta 与路径还原",
          item.filename == "a.flac" and item.stem == "a")

    print("5. 异常记录兜底")
    bare = {"rel_path": rel, "metrics": "{}", "spectrum": None, "score": 0.0,
            "fake_reasons": "[]", "is_fake": 0}
    item2 = item_from_cache(str(f), bare)
    check("缺 spectrum 时补零线（下游解码不崩）",
          isinstance(item2.detail["spectrum"], bytes)
          and len(item2.detail["spectrum"]) == 256 * 4)
    broken = dict(bare, metrics="{不是 JSON")
    item3 = item_from_cache(str(f), broken)
    check("metrics 损坏时退化为空 detail 而不抛错",
          item3.status == STATUS_DONE and item3.cutoff_60db == 0.0)
    db.close()

    print(f"\n✓ 全部 {len(PASS)} 项通过")


if __name__ == '__main__':
    main()
