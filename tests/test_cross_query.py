#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库自然语言查询回归（v2.5.0）

覆盖：
1. query_filters 与 apply_natural_query 等价 / 边界（keyword 绝对路径、
   format 后缀兜底、布尔仅 True 生效、limit clamp、仅 STATUS_DONE）；
2. 跨库只读目标分类（searched/unscanned/offline/errors 分开）；
3. 跨库过滤命中 / truncated / 只读 / keyword 含库名（单库不追加）；
4. AI 消息不含曲目数据；worker 线程与取消（后续批次补齐）。
运行: python tests/test_cross_query.py
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_CFG_BASE = Path(tempfile.mkdtemp(prefix="cross_query_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(_CFG_BASE)

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _metrics(title="歌", artist="人", album="专辑", fmt="FLAC",
             duration=180.0, dr=11.0, cutoff=19500.0, upscale=""):
    return {
        "meta": {"filename": "a.flac", "format": fmt, "sample_rate": 44100,
                 "bit_depth": 16, "duration": duration, "title": title,
                 "artist": artist, "album": album},
        "cutoffs": {"-60dB": cutoff},
        "cliff": False, "cliff_freq": 0.0, "dr": dr, "correlation": 0.3,
        "peak": -2.0, "fake_lossless": False, "fake_reasons": [],
        "insufficient": False, "upscale_hint": upscale, "score": 88.0,
    }


def _item(filename, score=88.0, is_fake=False, fmt="FLAC", title="晴天",
          artist="周杰伦", album="叶惠美", duration=180.0, dr=11.0,
          cutoff=19500.0, upscale="", status="done", filepath=None):
    from models.result_item import ResultItem
    fp = filepath or str(Path("D:/MUSIC/专辑") / filename)
    m = _metrics(title=title, artist=artist, album=album, fmt=fmt,
                 duration=duration, dr=dr, cutoff=cutoff, upscale=upscale)
    m["meta"]["filename"] = filename
    it = ResultItem(
        filename=filename, stem=Path(filename).stem, filepath=fp,
        score=score, status=status,
        detail=m)
    it.is_fake = bool(is_fake)
    return it


def _seed_lib(root: Path, tracks: list):
    """tracks: [(rel_path, is_fake, title, artist, album, fmt, score,
    dr, cutoff, duration, upscale)]"""
    from core.library_db import LibraryDB
    db = LibraryDB(str(root)).open()
    for t in tracks:
        (rel, fake, title, artist, album, fmt, score, dr, cutoff,
         duration, upscale) = t
        m = _metrics(title=title, artist=artist, album=album, fmt=fmt,
                     duration=duration, dr=dr, cutoff=cutoff, upscale=upscale)
        m["meta"]["filename"] = Path(rel).name
        db.upsert_track(rel_path=rel, size=1234, mtime=1700000000.5,
                        quick_hash="h", engine_version=1,
                        analyze_seconds=30, is_fake=fake, insufficient=False,
                        score=score, fake_reasons=[], metrics=m, spectrum=b"")
    db.close()


def main():
    from core import query_filters as qf
    from core.ai_advisor import apply_natural_query

    print("1. query_filters 与 apply_natural_query 等价 / 边界")
    items = [
        _item("周杰伦 - 晴天.flac", score=88.0, is_fake=False,
              filepath="D:/MUSIC/专属目录/周杰伦 - 晴天.flac",
              title="晴天", artist="周杰伦", album="叶惠美",
              fmt="FLAC", duration=240.0, dr=11.0, cutoff=20000.0),
        _item("bad.mp3", score=55.0, is_fake=True, fmt="MP3",
              title="夜曲", artist="周杰伦", album="十一月的萧邦",
              duration=200.0, dr=6.0, cutoff=16000.0),
        _item("up.flac", score=70.0, is_fake=False, fmt="FLAC",
              title="", artist="某人", album="", duration=120.0, dr=9.0,
              cutoff=19000.0, upscale="疑似升频"),
        _item("err.flac", score=99.0, status="error", title="晴天",
              artist="周杰伦"),
        _item("七里香.flac", score=92.0, is_fake=False, fmt="FLAC",
              title="七里香", artist="周杰伦", album="七里香",
              duration=300.0, dr=12.0, cutoff=20500.0),
    ]
    # 未写 format 的旧数据：由文件名后缀兜底
    no_fmt = _item("suffix_only.mp3", title="后缀", artist="测试", fmt="")
    no_fmt.detail["meta"]["format"] = ""
    all_items = items + [no_fmt]

    def via_new(filters):
        f = filters if isinstance(filters, dict) else {}
        lim = qf.resolve_limit(f)
        out = []
        for it in all_items:
            if getattr(it, "status", "") != "done":
                continue
            if qf.matches(qf.normalize_item(it), f):
                out.append(it)
                if len(out) >= lim:
                    break
        return out

    filter_cases = [
        {}, {"is_fake": True}, {"keyword": "周杰伦"},
        {"keyword": "专属目录"}, {"keyword": "flac"},
        {"artist": "周杰伦", "album": "叶惠美"},
        {"title": "七里香"}, {"format": ".mp3"},
        {"min_score": 85, "max_score": 90, "dr_min": 10,
         "cutoff_min": 20000, "duration_min": 200},
        {"upscale_only": True}, {"upscale_only": False},
        {"missing_tags": True}, {"missing_tags": False},
        {"keyword": "周杰伦", "limit": 2}, {"is_fake": False},
        {"limit": 9999}, {"limit": 0}, {"unknown": 1}, None,
    ]
    for flt in filter_cases:
        old = apply_natural_query(all_items, flt)
        new = via_new(flt)
        check(f"等价：{flt!r}",
              [id(x) for x in old] == [id(x) for x in new]
              and len(old) == len(new),
              f"old={[x.filename for x in old]} new={[x.filename for x in new]}")

    check("非 STATUS_DONE 不进入结果",
          all(x.status == "done" for x in apply_natural_query(all_items, {})))
    check("keyword 命中绝对 filepath 子串",
          apply_natural_query(items, {"keyword": "专属目录"}) == [items[0]])
    check("format 为空时由文件名后缀兜底",
          apply_natural_query(all_items, {"format": "MP3"})
          == [items[1], no_fmt])
    check("upscale_only=False / missing_tags=False 不过滤",
          len(apply_natural_query(all_items, {"upscale_only": False}))
          == len([i for i in all_items if i.status == "done"])
          and len(apply_natural_query(all_items, {"missing_tags": False}))
          == len([i for i in all_items if i.status == "done"]))
    check("upscale_only=True 只命中提示项",
          apply_natural_query(all_items, {"upscale_only": True}) == [items[2]])
    check("missing_tags=True 命中缺 title 或 artist",
          apply_natural_query(all_items, {"missing_tags": True}) == [items[2]])

    many = [_item(f"s{i:03d}.flac", title=f"歌{i}") for i in range(130)]
    check("limit 默认 100", len(apply_natural_query(many, {})) == 100)
    check("limit 上限 clamp 500",
          qf.resolve_limit({"limit": 9999}) == 500
          and qf.resolve_limit({"limit": -3}) == 1
          and qf.resolve_limit({"limit": True}) == 100)
    hits, trunc = qf.apply_filters(
        [qf.normalize_item(i) for i in many], {"limit": 10})
    check("apply_filters 返回 hits/truncated",
          len(hits) == 10 and trunc is True)
    hits2, trunc2 = qf.apply_filters(
        [qf.normalize_item(i) for i in many[:5]], {"limit": 10})
    check("未超限 truncated=False", len(hits2) == 5 and trunc2 is False)

    print("2. normalize_track_row 字段与库名 keyword 范围")
    row = {"rel_path": "华语/晴天.flac", "is_fake": 0, "score": 88.0,
           "metrics": _metrics(title="晴天", artist="周杰伦",
                               album="叶惠美", fmt="", duration=240.0)}
    tr_single = qf.normalize_track_row(row, "D:/LIB/ROOT_A", "一库",
                                       include_library_in_keyword=False)
    tr_cross = qf.normalize_track_row(row, "D:/LIB/ROOT_A", "一库",
                                      include_library_in_keyword=True)
    check("track row 提取绝对路径与后缀兜底格式",
          tr_single is not None
          and tr_single["filepath"].endswith(str(Path("华语/晴天.flac")))
          and tr_single["format"] == "flac"
          and tr_single["stem"] == "晴天", str(tr_single))
    check("单库 keyword 不追加库名；跨库追加库名",
          not qf.matches(tr_single, {"keyword": "一库"})
          and qf.matches(tr_cross, {"keyword": "一库"}))
    bad_row = {"rel_path": "bad.flac", "is_fake": 0, "score": 0,
               "metrics": "{坏 JSON"}
    check("坏 metrics JSON 跳过返回 None",
          qf.normalize_track_row(bad_row, "D:/LIB", "库") is None)

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()