#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""曲库状态库回归（v2.1 批 0）

覆盖：建库与表结构、相对路径往返、tracks 读写与覆盖更新、批次与
journal 记账、可撤销筛选、库损坏自愈。纯 SQLite + 临时目录，不需要 ffmpeg。
运行: python tests/test_library_db.py
"""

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


def _sample_metrics() -> dict:
    return {
        "meta": {"filename": "a.flac", "format": "FLAC", "sample_rate": 44100,
                 "bit_depth": 16, "duration": 180.0, "title": "歌", "artist": "人"},
        "cutoffs": {"-40dB": 20000.0, "-60dB": 19500.0, "-80dB": 18000.0},
        "cliff": False, "cliff_freq": 0.0, "dr": 11.5, "correlation": 0.3,
        "peak": -2.0, "fake_lossless": False, "fake_reasons": [],
        "insufficient": False, "upscale_hint": "", "score": 88.0,
        "filepath": "/x/a.flac",
    }


def main():
    from core.library_db import LibraryDB, to_abs, to_rel

    tmp = Path(tempfile.mkdtemp(prefix="libdb_"))

    print("1. 建库与表结构")
    root = tmp / "music"
    root.mkdir()
    (root / "sub").mkdir()
    db = LibraryDB(str(root)).open()
    check("库文件落在 <曲库根>/.soniccheck/library.db",
          db.db_path == root / ".soniccheck" / "library.db"
          and db.db_path.exists())
    tables = {r[0] for r in db.conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    check("三表齐备", {"tracks", "journal", "batches"} <= tables,
          f"实得 {sorted(tables)}")
    check("空库 track 计数为 0", db.count_tracks() == 0)

    print("2. 相对路径往返")
    abs_a = str(root / "sub" / "a.flac")
    rel = to_rel(str(root), abs_a)
    check("绝对→相对为 POSIX 相对路径", rel == "sub/a.flac", f"实得 {rel!r}")
    check("相对→绝对还原", Path(to_abs(str(root), rel)) == Path(abs_a))
    check("曲库外路径返回空串", to_rel(str(root), str(tmp / "other" / "x.flac")) == "")

    print("3. tracks 读写与覆盖更新")
    db.upsert_track(rel_path=rel, size=1234, mtime=1700000000.5,
                    quick_hash="h1", engine_version=1, analyze_seconds=30,
                    is_fake=False, insufficient=False, score=88.0,
                    fake_reasons=[], metrics=_sample_metrics(),
                    spectrum=b"\x01\x02\x03")
    row = db.get_track(rel)
    check("按相对路径取回", row is not None and row["size"] == 1234)
    check("spectrum BLOB 原样往返", row["spectrum"] == b"\x01\x02\x03")
    check("metrics JSON 可解析", '"cutoffs"' in row["metrics"])
    check("不存在的路径返回 None", db.get_track("nope.flac") is None)

    db.upsert_track(rel_path=rel, size=2222, mtime=1700000009.0,
                    quick_hash="h2", engine_version=1, analyze_seconds=60,
                    is_fake=True, insufficient=False, score=40.0,
                    fake_reasons=["频谱在 16000Hz 处断崖式截断"],
                    metrics=_sample_metrics(), spectrum=b"")
    row = db.get_track(rel)
    check("同键覆盖更新（不产生第二行）",
          db.count_tracks() == 1 and row["size"] == 2222
          and row["is_fake"] == 1 and row["analyze_seconds"] == 60)
    check("假无损原因可读回", "断崖" in row["fake_reasons"])

    print("4. touch / rename / delete")
    db.touch_track(rel, 1700000123.0)
    check("touch 只改 mtime", db.get_track(rel)["mtime"] == 1700000123.0
          and db.get_track(rel)["size"] == 2222)
    db.rename_track(rel, "sub/b.flac")
    check("rename 后旧键消失、新键可取",
          db.get_track(rel) is None
          and db.get_track("sub/b.flac") is not None)
    db.delete_track("sub/b.flac")
    check("delete 后计数归零", db.count_tracks() == 0)

    print("5. 批次与 journal")
    b1 = db.begin_batch("rename")
    check("begin_batch 返回正整数 id", isinstance(b1, int) and b1 > 0)
    db.end_batch(b1, "成功 2 个")
    got = db.get_batch(b1)
    check("批次收尾写入摘要与结束时间",
          got["summary"] == "成功 2 个" and got["finished"])
    check("list_batches 倒序返回", db.list_batches(10)[0]["id"] == b1)

    j1 = db.append_journal(b1, "rename", src="/x/a.flac", dst="/x/a_真无损.flac",
                           reason="真无损", ok=True, reversible=True)
    db.append_journal(b1, "rename", src="/x/c.flac", dst="/x/c2.flac",
                      ok=False, error="文件被占用", reversible=True)
    db.append_journal(b1, "copy", src="/x/d.flac", dst="/x/out/d.flac",
                      ok=True, reversible=False)
    entries = db.journal_of_batch(b1)
    check("journal 逐条落库", len(entries) == 3)
    check("失败条目带错误信息",
          any(e["error"] == "文件被占用" and not e["ok"] for e in entries))
    undoable = db.undoable_entries(b1)
    check("可撤销筛选：只留成功且可逆的条目",
          len(undoable) == 1 and undoable[0]["id"] == j1)
    check("last_undoable_batch 命中该批",
          (db.last_undoable_batch() or {}).get("id") == b1)

    db.mark_undone(j1, 999)
    check("标记撤销后不再可撤销", db.undoable_entries(b1) == [])
    check("全部撤销后 last_undoable_batch 为 None",
          db.last_undoable_batch() is None)
    db.close()

    print("6. 库损坏自愈")
    root2 = tmp / "broken"
    (root2 / ".soniccheck").mkdir(parents=True)
    (root2 / ".soniccheck" / "library.db").write_bytes(b"this is not sqlite" * 200)
    db2 = LibraryDB(str(root2)).open()
    check("坏库重建后可正常读写", db2.count_tracks() == 0)
    quarantined = list((root2 / ".soniccheck").glob("library.db.corrupt-*"))
    check("坏库改名留存（不静默删除用户数据）", len(quarantined) >= 1,
          f"实得 {[p.name for p in quarantined]}")
    db2.close()

    print("7. 关闭后 WAL 落盘")
    root3 = tmp / "wal"
    root3.mkdir()
    db3 = LibraryDB(str(root3)).open()
    db3.begin_batch("scan")
    db3.close()
    wal = Path(str(db3.db_path) + "-wal")
    check("close 后 -wal 已清理或已截断",
          (not wal.exists()) or wal.stat().st_size == 0)

    print(f"\n✓ 全部 {len(PASS)} 项通过")


if __name__ == '__main__':
    main()
