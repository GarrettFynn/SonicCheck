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

import threading
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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

    print("3. 跨库查询目标分类 / 只读过滤（v2.5-2）")
    from core.library_db import LibraryDB
    from core.library_registry import register_library
    from core.cockpit import (list_query_targets,
                              query_across_libraries_filtered)

    tmp = Path(tempfile.mkdtemp(prefix="cross_query_"))
    lib1 = tmp / "库一"
    lib2 = tmp / "库二"
    unscanned = tmp / "未扫描库"
    badlib = tmp / "坏库"
    for d in (lib1, lib2, unscanned, badlib):
        d.mkdir()
    _seed_lib(lib1, [
        ("华语/晴天.flac", False, "晴天", "周杰伦", "叶惠美", "FLAC",
         88.0, 11.0, 20000.0, 240.0, ""),
        ("华语/夜曲.mp3", True, "夜曲", "周杰伦", "十一月的萧邦", "MP3",
         55.0, 6.0, 16000.0, 200.0, ""),
    ])
    _seed_lib(lib2, [
        ("专辑/晴天.flac", False, "晴天", "周杰伦", "叶惠美", "FLAC",
         90.0, 12.0, 20100.0, 241.0, ""),
        ("专辑/升频.flac", False, "升频", "某人", "", "FLAC",
         70.0, 9.0, 19000.0, 120.0, "疑似升频"),
    ])
    (badlib / ".soniccheck").mkdir()
    (badlib / ".soniccheck" / "library.db").write_bytes(b"not sqlite" * 80)
    gone = tmp / "离线库"
    gone.mkdir()
    reg = tmp / "registry.json"
    for root, name in ((lib1, "库一"), (lib2, "库二"),
                       (unscanned, "未扫描库"), (badlib, "坏库"),
                       (gone, "离线库")):
        register_library(str(root), name, path=reg)
    shutil.rmtree(gone)

    online, offline, unsc, errs = list_query_targets(registry_path=reg)
    check("目标分类：online=2 / unscanned=1 / offline=1 / errors=1",
          len(online) == 2 and len(unsc) == 1
          and len(offline) == 1 and len(errs) == 1,
          f"online={len(online)} offline={len(offline)} "
          f"unscanned={len(unsc)} errors={len(errs)}")
    check("未扫描不计入在线", all(e["name"] != "未扫描库" for e in online))

    before = {p: (p.stat().st_mtime_ns, p.read_bytes())
              for p in (lib1 / ".soniccheck" / "library.db",
                        lib2 / ".soniccheck" / "library.db")}
    res = query_across_libraries_filtered(
        {"is_fake": False, "min_score": 85}, registry_path=reg)
    check("跨库过滤命中两库各 1 首",
          len(res["results"]) == 2
          and {r["title"] for r in res["results"]} == {"晴天"}
          and {r["library"] for r in res["results"]} == {"库一", "库二"},
          str(res["results"]))
    check("摘要统计 searched/unscanned/offline/errors 分开且不混",
          len(res["searched"]) == 2
          and len(res["unscanned"]) == 1
          and len(res["offline"]) == 1
          and len(res["errors"]) == 1
          and sum(s["tracks"] for s in res["searched"]) == 4
          and res["truncated"] is False, str(res))
    check("跨库 query 只读（库文件 mtime/字节不变）",
          all((p.stat().st_mtime_ns, p.read_bytes()) == before[p]
              for p in before))
    rows0 = LibraryDB.read_tracks_for_query(str(lib1))
    check("正常库只读查询返回全部有效行",
          len(rows0) == 2
          and any(r["rel_path"] == "华语/晴天.flac" for r in rows0)
          and isinstance(rows0[0]["metrics"], dict), str(rows0))

    res_kw = query_across_libraries_filtered(
        {"keyword": "库二"}, registry_path=reg)
    check("跨库 keyword 可命中库名",
          len(res_kw["results"]) == 2
          and all(r["library"] == "库二" for r in res_kw["results"]),
          str(res_kw["results"]))
    check("单库 keyword 不命中库名",
          apply_natural_query(
              [_item("晴天.flac", title="晴天", artist="周杰伦")],
              {"keyword": "库二"}) == [])

    res_trunc = query_across_libraries_filtered(
        {"limit": 1}, registry_path=reg)
    check("跨库 limit 截断返回 truncated=True",
          len(res_trunc["results"]) == 1 and res_trunc["truncated"] is True)

    res_cancel = query_across_libraries_filtered(
        {}, registry_path=reg, cancel_check=lambda: True)
    check("取消检查提前生效且 cancelled=True",
          res_cancel["cancelled"] is True and res_cancel["results"] == [])

    # 坏行夹具：手工写入坏 JSON 行
    badrow_lib = tmp / "坏行库"
    badrow_lib.mkdir()
    _seed_lib(badrow_lib, [("ok.flac", False, "好", "人", "", "FLAC",
                            80.0, 10.0, 19000.0, 100.0, "")])
    conn = __import__("sqlite3").connect(
        str(badrow_lib / ".soniccheck" / "library.db"))
    with conn:
        conn.execute(
            "INSERT INTO tracks(rel_path,size,mtime,metrics,first_seen,"
            "last_checked) VALUES(?,?,?,?,?,?)",
            ("bad.flac", 1, 1.0, "{坏 JSON", "2026-01-01", "2026-01-01"))
    conn.close()
    rows, skipped = LibraryDB.read_tracks_for_query(
        str(badrow_lib), with_stats=True)
    check("read_tracks_for_query 跳过坏 JSON 并计数",
          len(rows) == 1 and skipped == 1, f"rows={len(rows)} skipped={skipped}")
    rows_cd, skipped_cd = LibraryDB.read_tracks_for_cross_dup(
        str(badrow_lib), with_stats=True)
    check("read_tracks_for_cross_dup 不读 spectrum 且跳过坏行",
          len(rows_cd) == 1 and skipped_cd == 1
          and "spectrum" not in rows_cd[0]
          and "content_hash" in rows_cd[0]
          and isinstance(rows_cd[0]["metrics"], dict), str(rows_cd))

    print("4. AI 查询消息 / 本地过滤 worker 线程与取消（v2.5-3）")
    from core.ai_advisor import build_query_messages
    msgs = build_query_messages("两库里所有假无损且评分低于 60 的 FLAC")
    joined = json.dumps(msgs, ensure_ascii=False)
    check("查询消息结构：两条 + 含查询句与字段说明",
          len(msgs) == 2 and "两库里所有假无损" in joined
          and "min_score" in joined)
    check("消息不包含夹具曲目/曲库信息",
          "晴天" not in joined and "周杰伦" not in joined
          and "库一" not in joined and "库二" not in joined)
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import QEventLoop, QTimer
    import app_controllers as AC
    app = QApplication.instance() or QApplication([])
    main_tid = threading.get_ident()
    seen_tids = []
    orig_q = AC.query_across_libraries_filtered

    def spy_q(*a, **kw):
        seen_tids.append(threading.get_ident())
        return orig_q(*a, **kw)

    AC.query_across_libraries_filtered = spy_q
    try:
        loop = QEventLoop()
        out = {}
        w = AC._CrossQueryWorker({"is_fake": False, "min_score": 85},
                                 cancel=threading.Event(),
                                 registry_path=reg)
        def on_done(res):
            out["res"] = res
            out["slot_tid"] = threading.get_ident()
            loop.quit()
        w.signals.done.connect(on_done)
        QTimer.singleShot(5000, loop.quit)
        AC.QThreadPool.globalInstance().start(w)
        loop.exec()
        check("worker 在独立线程执行且槽回主线程填表",
              bool(seen_tids) and seen_tids[0] != main_tid
              and out.get("slot_tid") == main_tid
              and len(out.get("res", {}).get("results", [])) == 2,
              f"seen={seen_tids} main={main_tid} slot={out.get('slot_tid')}")
        cancel_ev = threading.Event()
        cancel_ev.set()
        loop2 = QEventLoop()
        out2 = {}
        w2 = AC._CrossQueryWorker({"is_fake": False},
                                  cancel=cancel_ev, registry_path=reg)
        w2.signals.done.connect(
            lambda res: (out2.update({"res": res}), loop2.quit()))
        QTimer.singleShot(5000, loop2.quit)
        AC.QThreadPool.globalInstance().start(w2)
        loop2.exec()
        check("取消事件生效：cancelled=True 且不返回结果",
              out2.get("res", {}).get("cancelled") is True
              and out2.get("res", {}).get("results") == [],
              str(out2))
    finally:
        AC.query_across_libraries_filtered = orig_q

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()