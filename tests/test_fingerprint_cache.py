#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""声纹指纹缓存与分片比对回归（DEC-013 批 1c）

覆盖：candidate_pairs 分片后结果与不分片一致（同字必同分片，候选对
不漏）、指纹缓存读写与复用判据、find_duplicate_groups 接受后台算好的
fp_matches（不重复比对）。纯 numpy + SQLite，不需要 ffmpeg。
运行: python tests/test_fingerprint_cache.py
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _fp(words) -> bytes:
    return np.asarray(list(words), dtype='<u4').tobytes()


def main():
    from core import fingerprint as F
    from core.deduper import find_duplicate_groups
    from core.library_db import LibraryDB
    from models.result_item import STATUS_DONE, ResultItem

    print("1. 分片比对的正确性")
    shared = list(range(1000, 1300))          # 300 个共享字，模数覆盖各分片
    fps = {
        "a": _fp(shared + list(range(5000, 5200))),
        "b": _fp(list(range(2000, 2100)) + shared),
        "c": _fp(list(range(9000, 9500))),    # 与谁都不共享
    }
    base = set(F.candidate_pairs(fps, shards=1))
    check("不分片时命中共享字的那一对", base == {("a", "b")}, f"实得 {base}")
    for s in (2, 3, 8, 16):
        got = set(F.candidate_pairs(fps, shards=s))
        check(f"{s} 分片结果与不分片一致", got == base, f"实得 {got}")

    # 共享字刻意稀疏（少于门槛）→ 不应产生候选对
    sparse = {"x": _fp(list(range(1, 200)) + [7777]),
              "y": _fp(list(range(500, 700)) + [7777])}
    check("共享字不足门槛 → 无候选对（分片不改变门槛口径）",
          not F.candidate_pairs(sparse, shards=8))

    # 短指纹（<64 字）不参与
    tiny = {"p": _fp(range(1, 20)), "q": _fp(range(1, 20))}
    check("短指纹被排除", not F.candidate_pairs(tiny, shards=4))

    print("2. 指纹缓存读写")
    tmp = Path(tempfile.mkdtemp(prefix="fpcache_"))
    root = tmp / "music"
    root.mkdir()
    db = LibraryDB(str(root)).open()
    db.upsert_track(rel_path="a.flac", size=1234, mtime=1700000000.5,
                    quick_hash="h", engine_version=1, analyze_seconds=30,
                    is_fake=False, insufficient=False, score=80.0,
                    fake_reasons=[], metrics={}, spectrum=b"")
    check("无缓存时返回 None", db.get_fingerprint("a.flac") is None)
    check("写入指纹缓存成功", db.set_fingerprint(
        "a.flac", b"\x01" * 64, 1234, 1700000000.5, F.FINGERPRINT_VERSION))
    got = db.get_fingerprint("a.flac")
    check("读回指纹与版本判据",
          got == (b"\x01" * 64, 1234, 1700000000.5, F.FINGERPRINT_VERSION),
          f"实得 {got}")
    check("不为不存在的 track 单独建行",
          db.set_fingerprint("不存在.flac", b"\x02" * 64, 1, 1.0, 1) is False
          and db.get_fingerprint("不存在.flac") is None)
    check("重复写入覆盖旧指纹",
          db.set_fingerprint("a.flac", b"\x03" * 32, 999, 2.0, 1)
          and db.get_fingerprint("a.flac")[0] == b"\x03" * 32)
    db.close()

    print("3. find_duplicate_groups 接受后台算好的 fp_matches")
    def _item(name, dur):
        p = root / name
        return ResultItem(
            filename=name, stem=Path(name).stem, filepath=str(p),
            score=80.0, status=STATUS_DONE,
            detail={"meta": {"duration": dur, "title": name, "artist": ""},
                    "cutoffs": {"-60dB": 20000.0}, "dr": 10.0,
                    "correlation": 0.5})

    i1, i2 = _item("x.flac", 200.0), _item("y.flac", 205.0)
    matches = {i1.filepath: {i2.filepath: 0.91},
               i2.filepath: {i1.filepath: 0.91}}

    # 传入 fp_matches 时不得再触发比对（比对已移到后台线程）
    import core.fingerprint as _fpm
    original = _fpm.fingerprint_matches

    def _boom(*a, **k):
        raise AssertionError("传入 fp_matches 后不应重复比对")

    _fpm.fingerprint_matches = _boom
    try:
        groups = find_duplicate_groups([i1, i2], fp_matches=matches)
    finally:
        _fpm.fingerprint_matches = original
    check("用后台结果完成声纹路合并", len(groups) == 1
          and len(groups[0].items) == 2)
    check("组标注声纹相似度", groups and groups[0].fp_note.startswith("声纹相似"),
          groups[0].fp_note if groups else "")
    check("不传 fp_matches 时行为不变（签名可辨不合并）",
          not find_duplicate_groups([i1, i2]))

    print(f"\n✓ 全部 {len(PASS)} 项通过")


if __name__ == '__main__':
    main()
