#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库重复候选核心测试（v2.5.0 D-07/D-08/D-09）

覆盖：hash/signature/fingerprint/weak_name 分层、签名不依赖 size/quick_hash、
同库不比较、版本/大小/mtime 失效、磁盘 stale、只读、离线/未扫描/坏库、
坏 JSON 计数、fp 上限、签名对上限/取消 partial、组数上限。
运行: python tests/test_cross_dupes.py
"""

import os
import shutil
import sqlite3
import struct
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


def _metrics(title="歌", artist="人", album="专辑", fmt="FLAC",
             duration=200.0, dr=10.0, corr=0.4, cutoff=18000.0):
    return {
        "meta": {"filename": "a.flac", "format": fmt, "sample_rate": 44100,
                 "bit_depth": 16, "duration": duration, "title": title,
                 "artist": artist, "album": album},
        "cutoffs": {"-60dB": cutoff}, "cliff": False, "cliff_freq": 0.0,
        "dr": dr, "correlation": corr, "peak": -2.0,
        "fake_lossless": False, "fake_reasons": [], "insufficient": False,
        "upscale_hint": "", "score": 88.0,
    }


def _fp_words(base=100000, n=128, flip=0):
    words = []
    for i in range(n):
        w = base + i * 7
        if flip and i < flip:
            w ^= 1
        words.append(w)
    return b"".join(struct.pack("<I", w) for w in words)


def add_track(db, libroot: Path, rel: str, data: bytes, *,
              title="歌", artist="人", album="专辑", fmt="FLAC",
              duration=200.0, dr=10.0, corr=0.4, cutoff=18000.0,
              score=88.0, is_fake=False, quick_hash="q",
              hash_val=None, hash_algo="blake2b", hash_size=None,
              hash_mtime=None, fp=None, fp_size=None, fp_mtime=None,
              fp_version=1):
    p = libroot / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    st = p.stat()
    m = _metrics(title=title, artist=artist, album=album, fmt=fmt,
                 duration=duration, dr=dr, corr=corr, cutoff=cutoff)
    m["meta"]["filename"] = p.name
    db.upsert_track(
        rel_path=rel, size=st.st_size, mtime=st.st_mtime,
        quick_hash=quick_hash, engine_version=1, analyze_seconds=30,
        is_fake=is_fake, insufficient=False, score=score,
        fake_reasons=[], metrics=m, spectrum=b"")
    if hash_val is not None:
        db.set_content_hash(
            rel, hash_val,
            st.st_size if hash_size is None else hash_size,
            st.st_mtime if hash_mtime is None else hash_mtime,
            hash_algo)
    if fp is not None:
        db.set_fingerprint(
            rel, fp,
            st.st_size if fp_size is None else fp_size,
            st.st_mtime if fp_mtime is None else fp_mtime,
            fp_version)
    return st


def main():
    from core.library_db import LibraryDB
    from core.library_registry import register_library
    from core import cross_dupes as CD

    tmp = Path(tempfile.mkdtemp(prefix="cross_dupes_"))

    print("1. hash 证据：有效缓存、跨库、同库不比较、失效校验")
    l1, l2 = tmp / "hash_l1", tmp / "hash_l2"
    l1.mkdir(); l2.mkdir()
    db1, db2 = LibraryDB(str(l1)).open(), LibraryDB(str(l2)).open()
    add_track(db1, l1, "a.flac", b"A" * 100, title="甲", dr=10.0,
              hash_val="H1")
    add_track(db2, l2, "b.flac", b"B" * 100, title="乙", dr=13.0,
              hash_val="H1")
    # 同库同 hash 没有跨库对应：不应成组
    l_same = tmp / "hash_same"
    l_same.mkdir()
    dbs = LibraryDB(str(l_same)).open()
    add_track(dbs, l_same, "s1.flac", b"S" * 10, title="同1",
              duration=520.0, dr=3.0, hash_val="HS")
    add_track(dbs, l_same, "s2.flac", b"S" * 20, title="同2",
              duration=530.0, dr=4.0, hash_val="HS")
    dbs.close()
    db1.close(); db2.close()
    reg = tmp / "registry_hash.json"
    register_library(str(l1), "H1库", path=reg)
    register_library(str(l2), "H2库", path=reg)
    register_library(str(l_same), "同库", path=reg)
    before = {p: (p.stat().st_mtime_ns, p.read_bytes())
              for p in (l1 / ".soniccheck" / "library.db",
                        l2 / ".soniccheck" / "library.db")}
    groups, meta = CD.find_cross_duplicates(registry_path=reg)
    hash_groups = [g for g in groups if not g.weak]
    check("hash 命中跨库组 1 个（同库不单独成组）",
          len(hash_groups) == 1
          and {m.library for m in hash_groups[0].members}
          == {"H1库", "H2库"}
          and hash_groups[0].evidence == ["hash"],
          f"groups={[(g.label, g.evidence) for g in groups]}")
    check("hash 成员证据/非 stale/组标签",
          all(m.evidence == ["hash"] and not m.stale
              for m in hash_groups[0].members)
          and hash_groups[0].label.startswith(("甲", "乙")),
          hash_groups[0].label)
    check("跨库查重只读（DB 字节/mtime 不变）",
          all((p.stat().st_mtime_ns, p.read_bytes()) == before[p]
              for p in before))
    check("meta 统计 libraries/tracks/cache_note",
          meta["libraries"] == 3 and meta["tracks"] == 4
          and meta["cache_note"] == "证据基于上次扫描缓存"
          and meta["candidate_pairs"] >= 1
          and meta["stale_members"] == 0, str(meta))

    # 失效 hash：algo/size/mtime 任一不符都不产 hash 证据
    for tag, kw in (
        ("algo", {"hash_algo": "md5"}),
        ("size", {"hash_size": lambda st: st.st_size + 1}),
        ("mtime", {"hash_mtime": lambda st: st.st_mtime - 10}),
    ):
        a, b = tmp / f"bad_hash_{tag}_a", tmp / f"bad_hash_{tag}_b"
        a.mkdir(); b.mkdir()
        da, dbb = LibraryDB(str(a)).open(), LibraryDB(str(b)).open()
        kw1 = dict(kw)
        if callable(kw1.get("hash_size")):
            kw1["hash_size"] = None  # 占位，下面手工覆盖
        # 用原始 add 后手工改坏对应列更直接
        sa = add_track(da, a, "x.flac", b"X", title=f"{tag}x",
                       dr=2.0, hash_val="HB")
        sb = add_track(dbb, b, "y.flac", b"Y", title=f"{tag}y",
                       dr=7.0, hash_val="HB")
        if tag == "algo":
            da.set_content_hash("x.flac", "HB", sa.st_size, sa.st_mtime, "md5")
        elif tag == "size":
            da.set_content_hash("x.flac", "HB", sa.st_size + 1, sa.st_mtime,
                                "blake2b")
        else:
            da.set_content_hash("x.flac", "HB", sa.st_size,
                                sa.st_mtime - 10, "blake2b")
        da.close(); dbb.close()
        g, _ = CD.find_cross_duplicates(
            targets=[{"root": str(a), "name": "A"},
                     {"root": str(b), "name": "B"}])
        check(f"hash 失效校验：{tag} 不产高置信组",
              all("hash" not in gr.evidence for gr in g), str(g))

    print("2. signature 证据：不依赖 size/quick_hash、退化保护、容差")
    s1, s2 = tmp / "sig1", tmp / "sig2"
    s1.mkdir(); s2.mkdir()
    ds1, ds2 = LibraryDB(str(s1)).open(), LibraryDB(str(s2)).open()
    add_track(ds1, s1, "one.flac", b"1" * 100, title="签A", artist="A",
              duration=300.0, dr=12.0, corr=0.35, cutoff=19000.0,
              quick_hash="qx", score=80)
    add_track(ds2, s2, "two.flac", b"2" * 9000, title="签B", artist="B",
              duration=300.2, dr=12.1, corr=0.355, cutoff=19020.0,
              quick_hash="qy", score=70)
    # 退化值全 0，不应走 signature
    add_track(ds1, s1, "zero1.flac", b"Z" * 50, title="零甲", artist="A",
              duration=0.0, dr=0.0, corr=0.0, cutoff=0.0)
    add_track(ds2, s2, "zero2.flac", b"Z" * 60, title="零乙", artist="B",
              duration=0.0, dr=0.0, corr=0.0, cutoff=0.0)
    # 时长差超过 0.3 不应签名命中
    add_track(ds1, s1, "far1.flac", b"F" * 40, title="远甲", artist="A",
              duration=400.0, dr=11.0, corr=0.5, cutoff=20000.0)
    add_track(ds2, s2, "far2.flac", b"F" * 50, title="远乙", artist="B",
              duration=400.4, dr=11.0, corr=0.5, cutoff=20000.0)
    ds1.close(); ds2.close()
    groups, meta = CD.find_cross_duplicates(
        targets=[{"root": str(s1), "name": "S1"},
                 {"root": str(s2), "name": "S2"}])
    sig_groups = [g for g in groups if "signature" in g.evidence]
    check("签名命中 1 组（size/quick_hash 不同仍命中）",
          len(sig_groups) == 1 and not sig_groups[0].weak
          and {m.library for m in sig_groups[0].members}
          == {"S1", "S2"}, str([(g.label, g.evidence) for g in groups]))
    check("签名不误合退化指标/超时长差",
          all(not ({"零甲", "零乙"} <= {m.detail.get("title")
                                       for m in g.members})
              and not ({"远甲", "远乙"} <= {m.detail.get("title")
                                          for m in g.members})
              for g in groups), str([(g.label, g.evidence) for g in groups]))
    check("签名候选对计数 >0", meta["sig_pairs"] >= 1, str(meta))

    print("3. fingerprint 证据：版本/大小/mtime 校验、上限、相似度")
    f1, f2 = tmp / "fp1", tmp / "fp2"
    f1.mkdir(); f2.mkdir()
    df1, df2 = LibraryDB(str(f1)).open(), LibraryDB(str(f2)).open()
    fp_a = _fp_words(100000, 128, flip=0)
    fp_b = _fp_words(100000, 128, flip=8)   # 相似度约 0.94
    add_track(df1, f1, "fa.flac", b"FA" * 100, title="纹甲", artist="A",
              duration=222.0, dr=5.0, corr=0.1, cutoff=15000.0,
              hash_val="HFA", fp=fp_a)
    add_track(df2, f2, "fb.flac", b"FB" * 100, title="纹乙", artist="B",
              duration=222.1, dr=8.0, corr=0.8, cutoff=16000.0,
              hash_val="HFB", fp=fp_b)
    # 版本不符/大小不符/mtime 不符，不应产 fp 证据
    add_track(df1, f1, "badver.flac", b"V1" * 80, title="版甲", artist="A",
              duration=250.0, dr=1.0, corr=0.1, cutoff=12000.0,
              fp=fp_a, fp_version=0)
    add_track(df2, f2, "badver2.flac", b"V2" * 80, title="版乙", artist="B",
              duration=250.0, dr=2.0, corr=0.2, cutoff=13000.0,
              fp=fp_a, fp_version=0)
    st_sz = add_track(df1, f1, "badsz.flac", b"S1" * 80, title="尺甲",
                      artist="A", duration=260.0, dr=1.0, corr=0.1,
                      cutoff=12000.0, fp=fp_a)
    df1.set_fingerprint("badsz.flac", fp_a, st_sz.st_size + 5,
                        st_sz.st_mtime, 1)
    add_track(df2, f2, "badsz2.flac", b"S2" * 80, title="尺乙", artist="B",
              duration=260.0, dr=2.0, corr=0.2, cutoff=13000.0, fp=fp_a)
    st_mt = add_track(df1, f1, "badmt.flac", b"M1" * 80, title="时甲",
                      artist="A", duration=270.0, dr=1.0, corr=0.1,
                      cutoff=12000.0, fp=fp_a)
    df1.set_fingerprint("badmt.flac", fp_a, st_mt.st_size,
                        st_mt.st_mtime - 20, 1)
    add_track(df2, f2, "badmt2.flac", b"M2" * 80, title="时乙", artist="B",
              duration=270.0, dr=2.0, corr=0.2, cutoff=13000.0, fp=fp_a)
    df1.close(); df2.close()
    groups, meta = CD.find_cross_duplicates(
        targets=[{"root": str(f1), "name": "F1"},
                 {"root": str(f2), "name": "F2"}])
    fp_groups = [g for g in groups
                 if any(e.startswith("fingerprint:") for e in g.evidence)]
    check("指纹命中 1 组且带相似度标记",
          len(fp_groups) == 1
          and any(e.startswith("fingerprint:") for e in fp_groups[0].evidence)
          and float([e for e in fp_groups[0].evidence
                     if e.startswith("fingerprint:")][0].split(":")[1])
          >= 0.7,
          str([(g.label, g.evidence) for g in groups]))
    check("指纹失效（版本/大小/mtime）不成组",
          all(not ({"版甲", "版乙"} <= {m.detail.get("title")
                                       for m in g.members})
              and not ({"尺甲", "尺乙"} <= {m.detail.get("title")
                                          for m in g.members})
              and not ({"时甲", "时乙"} <= {m.detail.get("title")
                                          for m in g.members})
              for g in groups),
          str([(g.label, g.evidence) for g in groups]))
    groups_cap, meta_cap = CD.find_cross_duplicates(
        targets=[{"root": str(f1), "name": "F1"},
                 {"root": str(f2), "name": "F2"}],
        max_fp=1)
    check("fp 上限：超限跳过并写 fp_skipped_reason",
          groups_cap == [] and "超过上限" in meta_cap["fp_skipped_reason"]
          and meta_cap["fp_used"] > 1, str(meta_cap))

    print("4. weak_name 证据：仅弱组、时长预筛、泛化名排除")
    w1, w2 = tmp / "weak1", tmp / "weak2"
    w1.mkdir(); w2.mkdir()
    dw1, dw2 = LibraryDB(str(w1)).open(), LibraryDB(str(w2)).open()
    add_track(dw1, w1, "w1.flac", b"W1" * 10, title="同名歌", artist="同一人",
              duration=180.0, dr=5.0, corr=0.1, cutoff=15000.0)
    add_track(dw2, w2, "w2.flac", b"W2" * 20, title="同名歌", artist="同一人",
              duration=183.0, dr=9.0, corr=0.7, cutoff=17000.0)
    add_track(dw1, w1, "farw1.flac", b"FW1" * 10, title="远同名",
              artist="同人", duration=180.0, dr=4.0, corr=0.1, cutoff=14000.0)
    add_track(dw2, w2, "farw2.flac", b"FW2" * 20, title="远同名",
              artist="同人", duration=190.0, dr=9.0, corr=0.7, cutoff=17000.0)
    # 缺标签：同名 stem 命中，泛化 01 排除
    add_track(dw1, w1, "晴天娃娃.flac", b"Q1" * 10, title="", artist="",
              duration=210.0, dr=4.0, corr=0.1, cutoff=14000.0)
    add_track(dw2, w2, "晴天娃娃.flac", b"Q2" * 20, title="", artist="",
              duration=211.0, dr=9.0, corr=0.7, cutoff=17000.0)
    add_track(dw1, w1, "01.flac", b"G1" * 10, title="", artist="",
              duration=220.0, dr=4.0, corr=0.1, cutoff=14000.0)
    add_track(dw2, w2, "01.flac", b"G2" * 20, title="", artist="",
              duration=220.0, dr=9.0, corr=0.7, cutoff=17000.0)
    dw1.close(); dw2.close()
    groups, meta = CD.find_cross_duplicates(
        targets=[{"root": str(w1), "name": "W1"},
                 {"root": str(w2), "name": "W2"}])
    weak_groups = [g for g in groups if g.weak]
    check("弱同名仅独立弱组，不进高置信",
          all(g.weak and g.evidence == ["weak_name"] for g in groups)
          and len(weak_groups) == 2,
          str([(g.label, g.weak, g.evidence,
                [m.detail.get("title") for m in g.members]) for g in groups]))
    weak_member_sets = [{m.detail.get("title") or m.filename
                         for m in g.members} for g in weak_groups]
    check("弱同名内容不同/时长>5s/泛化 01 均被排除",
          {"同名歌"} in weak_member_sets
          and {"晴天娃娃.flac"} in weak_member_sets
          and all("远同名" not in s for s in weak_member_sets)
          and all("01.flac" not in s for s in weak_member_sets),
          str(weak_member_sets))
    check("弱组证据不算高置信",
          all(not CD.is_high_confidence_evidence(m.evidence)
              for g in weak_groups for m in g.members))

    print("5. stale / 离线 / 未扫描 / 坏库 / 坏 JSON / 组数上限 / 取消")
    st1, st2 = tmp / "stale1", tmp / "stale2"
    st1.mkdir(); st2.mkdir()
    ds1, ds2 = LibraryDB(str(st1)).open(), LibraryDB(str(st2)).open()
    add_track(ds1, st1, "sa.flac", b"SA" * 50, title="旧甲", hash_val="HST")
    add_track(ds2, st2, "sb.flac", b"SB" * 50, title="旧乙", hash_val="HST")
    ds1.close(); ds2.close()
    # 改磁盘 mtime/size 让其中一成员 stale
    os.utime(st1 / "sa.flac", (1700000000.0, 1700000000.0))
    groups, meta = CD.find_cross_duplicates(
        targets=[{"root": str(st1), "name": "ST1"},
                 {"root": str(st2), "name": "ST2"}])
    stale_members = [m for g in groups for m in g.members if m.stale]
    check("磁盘变化成员标 stale=True 且 meta.stale_members 计数",
          len(groups) == 1 and len(stale_members) == 1
          and stale_members[0].library == "ST1"
          and meta["stale_members"] == 1, str((groups, meta)))

    # 离线/未扫描/坏库/坏 JSON
    un = tmp / "unscanned"; un.mkdir()
    gone = tmp / "gone"; gone.mkdir()
    bad = tmp / "badlib"; (bad / ".soniccheck").mkdir(parents=True)
    (bad / ".soniccheck" / "library.db").write_bytes(b"bad" * 120)
    badjson = tmp / "badjson"; badjson.mkdir()
    dbj = LibraryDB(str(badjson)).open()
    add_track(dbj, badjson, "ok.flac", b"OK" * 10, title="好", hash_val="OK1")
    conn = sqlite3.connect(str(badjson / ".soniccheck" / "library.db"))
    with conn:
        conn.execute(
            "INSERT INTO tracks(rel_path,size,mtime,metrics,first_seen,"
            "last_checked) VALUES(?,?,?,?,?,?)",
            ("bad.flac", 1, 1.0, "{坏 JSON", "2026-01-01", "2026-01-01"))
    conn.close(); dbj.close()
    reg2 = tmp / "reg2.json"
    register_library(str(st2), "ST2", path=reg2)
    register_library(str(un), "未扫描X", path=reg2)
    register_library(str(bad), "坏库X", path=reg2)
    register_library(str(badjson), "坏行X", path=reg2)
    register_library(str(gone), "离线X", path=reg2)
    shutil.rmtree(gone)
    groups, meta = CD.find_cross_duplicates(registry_path=reg2)
    check("分类：离线/未扫描/坏库/坏行均进 meta",
          len(meta["offline"]) == 1 and len(meta["unscanned"]) == 1
          and len(meta["errors"]) == 1
          and meta["skipped_bad_json"] == 1,
          str({k: meta[k] for k in ("offline", "unscanned", "errors",
                                    "skipped_bad_json")}))

    # 组数上限：3 对不同 hash -> max_groups=1 时 truncated
    m1, m2 = tmp / "many1", tmp / "many2"
    m1.mkdir(); m2.mkdir()
    dm1, dm2 = LibraryDB(str(m1)).open(), LibraryDB(str(m2)).open()
    for k in range(3):
        add_track(dm1, m1, f"m{k}a.flac", bytes([65 + k]) * 20,
                  title=f"多{k}甲", duration=100.0 + 20 * k,
                  dr=4.0 + k, hash_val=f"HM{k}")
        add_track(dm2, m2, f"m{k}b.flac", bytes([65 + k]) * 20,
                  title=f"多{k}乙", duration=100.0 + 20 * k,
                  dr=4.0 + k, hash_val=f"HM{k}")
    dm1.close(); dm2.close()
    tgt = [{"root": str(m1), "name": "M1"},
           {"root": str(m2), "name": "M2"}]
    g_all, meta_all = CD.find_cross_duplicates(targets=tgt)
    g_cap, meta_cap = CD.find_cross_duplicates(targets=tgt, max_groups=1)
    check("组数上限 200 可配：截断置 meta.truncated=True",
          len(g_all) == 3 and meta_all["truncated"] is False
          and len(g_cap) == 1 and meta_cap["truncated"] is True)

    g_cancel, meta_cancel = CD.find_cross_duplicates(
        targets=tgt, cancel_check=lambda: True)
    check("取消立即返回 partial=True/cancelled=True",
          g_cancel == [] and meta_cancel["partial"] is True
          and meta_cancel["cancelled"] is True)
    g_sigcap, meta_sigcap = CD.find_cross_duplicates(
        targets=[{"root": str(s1), "name": "S1"},
                 {"root": str(s2), "name": "S2"}],
        max_sig_pairs=0)
    check("签名候选对上限：partial=True 且不超上限",
          meta_sigcap["sig_pairs"] == 0
          and meta_sigcap["partial"] is True, str(meta_sigcap))

    empty, note = CD.verify_pair_hashes(g_all)
    check("verify_pair_hashes 预留接口不强算",
          empty == [] and note.get("implemented") is False)

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()