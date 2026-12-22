# -*- coding: utf-8 -*-
"""传输清单导出回归（DEC-013 批 3）

覆盖：全文件 hash 正确性 / 清单结构 / 撞名不覆盖 / 版本不符明确报错 /
hash 缓存复用 / v4→v5 迁移。

运行: python tests/test_manifest.py
"""

import json
import os
import sqlite3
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


def main():
    from core.library_db import LibraryDB
    from core.manifest import (FORMAT_VERSION, HASH_ALGO, ManifestError,
                               build_manifest, file_hash, read_manifest,
                               write_manifest, write_manifest_csv)

    tmp = Path(tempfile.mkdtemp(prefix="manifest_"))
    root = tmp / "Music"
    (root / "sub").mkdir(parents=True)

    a = root / "a.flac"
    b = root / "sub" / "b.flac"
    a.write_bytes(b"AAAA" * 100)
    b.write_bytes(b"BBBB" * 100)

    print("1. 全文件 hash")
    h1 = file_hash(str(a))
    h2 = file_hash(str(a))
    check("同内容同 hash", h1 == h2 and h1 != "")
    check("带算法前缀", h1.startswith(HASH_ALGO + ":"), h1[:24])
    a.write_bytes(b"CCCC" * 100)
    check("改一字节 hash 变", file_hash(str(a)) != h1)
    check("读不到返回空串", file_hash(str(root / "nope.flac")) == "")

    print("2. 清单生成")
    db = LibraryDB(str(root)).open()
    for p, score in ((a, 88.0), (b, 61.5)):
        rel = p.relative_to(root).as_posix()
        st = p.stat()
        db.upsert_track(
            rel_path=rel, size=st.st_size, mtime=round(st.st_mtime, 6),
            quick_hash="q", engine_version=1, analyze_seconds=30,
            is_fake=False, insufficient=False, score=score,
            fake_reasons=[], metrics={
                "meta": {"format": "FLAC", "sample_rate": 44100,
                         "bit_depth": 16}}, spectrum=b"")
    m = build_manifest(db, str(root), tool_version="2.0.2")
    check("format_version 正确", m["format_version"] == FORMAT_VERSION)
    check("tool_version 写入", m["tool_version"] == "2.0.2")
    check("root_name 取目录名", m["root_name"] == "Music")
    check("文件数正确", m["file_count"] == 2, str(m["file_count"]))
    check("总字节正确", m["total_bytes"] == a.stat().st_size + b.stat().st_size)
    paths = [f["path"] for f in m["files"]]
    check("相对 POSIX 路径", paths == ["a.flac", "sub/b.flac"], str(paths))
    f0 = m["files"][0]
    check("条目含 hash/size/verdict/score",
          f0["hash"].startswith("blake2b:") and f0["size"] > 0
          and f0["verdict"] == "true" and f0["score"] == 88.0)
    check("条目含格式信息", f0["format"] == "FLAC"
          and f0["sample_rate"] == 44100 and f0["bit_depth"] == 16)
    check("标记快照默认为空", f0["marks"] == [])

    print("3. hash 缓存复用")
    hit = db.get_content_hash("a.flac")
    check("hash 已回写库", hit is not None and hit[3] == HASH_ALGO)
    before = hit[0]
    build_manifest(db, str(root))
    check("二次导出复用缓存（hash 不变）",
          db.get_content_hash("a.flac")[0] == before)
    a.write_bytes(b"DDDD" * 100)          # 内容变了（大小不变）
    os.utime(str(a), (1000000, 1000000))     # 显式定 mtime（P-019）
    m2 = build_manifest(db, str(root))
    new_a = [f for f in m2["files"] if f["path"] == "a.flac"][0]
    check("文件改了则 hash 重算", new_a["hash"] != before)

    print("4. 写出与撞名")
    out = tmp / "manifest.json"
    p1 = write_manifest(m, str(out))
    check("清单已写出", Path(p1).exists())
    check("内容可读回", read_manifest(p1)["file_count"] == 2)
    p2 = write_manifest(m, str(out))
    check("撞名不覆盖（路径不同）", p2 != p1)
    check("原文件未被覆盖",
          json.loads(Path(p1).read_text(encoding="utf-8"))["file_count"] == 2)
    csv_path = write_manifest_csv(m, str(tmp / "manifest.csv"))
    check("CSV 副本已写出", Path(csv_path).exists())
    check("CSV 有表头", "相对路径" in Path(csv_path).read_text(
        encoding="utf-8-sig"))

    print("5. 版本不符明确报错")
    bad = tmp / "bad.json"
    bad.write_text(json.dumps({"format_version": 999, "files": []}),
                   encoding="utf-8")
    try:
        read_manifest(str(bad))
        check("版本不符报错", False)
    except ManifestError as exc:
        check("版本不符报错", "版本不符" in str(exc), str(exc)[:40])
    try:
        read_manifest(str(tmp / "nope.json"))
        check("读不到报错", False)
    except ManifestError:
        check("读不到报错", True)

    print("6. v4→v5 迁移")
    old = tmp / "old"
    (old / ".soniccheck").mkdir(parents=True)
    conn = sqlite3.connect(str(old / ".soniccheck" / "library.db"))
    conn.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE tracks(rel_path TEXT PRIMARY KEY,
            size INTEGER NOT NULL, mtime REAL NOT NULL,
            quick_hash TEXT NOT NULL DEFAULT '',
            engine_version INTEGER NOT NULL DEFAULT 0,
            analyze_seconds INTEGER NOT NULL DEFAULT 0,
            is_fake INTEGER NOT NULL DEFAULT 0,
            insufficient INTEGER NOT NULL DEFAULT 0,
            score REAL NOT NULL DEFAULT 0,
            fake_reasons TEXT NOT NULL DEFAULT '[]',
            metrics TEXT NOT NULL DEFAULT '{}', spectrum BLOB,
            first_seen TEXT NOT NULL, last_checked TEXT NOT NULL);
        INSERT INTO meta VALUES('schema_version','4');
        INSERT INTO tracks VALUES('old.flac',100,1.0,'h',1,30,0,0,80.0,'[]',
                                  '{}',NULL,'2026-01-01','2026-01-01');
    """)
    conn.commit()
    conn.close()
    db2 = LibraryDB(str(old)).open()
    cols = {r[1] for r in db2.conn.execute(
        "PRAGMA table_info(tracks)").fetchall()}
    check("老 tracks 表补上 hash 列",
          {"content_hash", "hash_size", "hash_mtime", "hash_algo"} <= cols)
    ver = db2.conn.execute(
        "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    from core.library_db import SCHEMA_VERSION
    check(f"版本号推进到当前 SCHEMA_VERSION({SCHEMA_VERSION})",
          ver == str(SCHEMA_VERSION), ver)
    check("老数据原样保留", db2.get_track("old.flac")["score"] == 80.0)
    db2.close()
    db.close()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
        sys.exit(1)


if __name__ == "__main__":
    main()
