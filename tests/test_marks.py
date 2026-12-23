#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一标记与决策记忆回归（DEC-013 批 1）

覆盖：四类标记的生成口径、重复组标识的稳定性、决策记忆（已决定的标记
不被重新扫描覆盖）、隔离区清理、孤儿标记清理、v1→v2 库迁移只增不改。
纯文件 + SQLite，不需要 ffmpeg。
运行: python tests/test_marks.py
"""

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


def _item(root: Path, name: str, score: float = 80.0, is_fake: bool = False,
          reasons=(), hint: str = "", insufficient: bool = False):
    from models.result_item import STATUS_DONE, ResultItem
    p = root / name
    p.write_bytes(b"x" * 32)
    return ResultItem(
        filename=name, stem=Path(name).stem, filepath=str(p), score=score,
        is_fake=is_fake, fake_reasons=list(reasons), status=STATUS_DONE,
        detail={"meta": {}, "cutoffs": {"-60dB": 20000.0},
                "upscale_hint": hint, "insufficient": insufficient})


def main():
    from core.deduper import DupGroup
    from core.library_db import LibraryDB
    from core.marks import (DEFAULT_LOW_SCORE, KIND_DUPLICATE, KIND_FAKE,
                            KIND_LOW_SCORE, KIND_UPSCALE, SEV_HIGH, SEV_LOW,
                            SEV_MEDIUM, STATUS_IGNORED, STATUS_KEEP,
                            STATUS_PENDING, build_marks, decide_marks,
                            dismiss_marks_of, enrich, group_key_of,
                            pending_marks, prune_stale_file_marks, sync_marks)

    tmp = Path(tempfile.mkdtemp(prefix="marks_"))
    root = tmp / "music"
    root.mkdir()

    print("1. 四类标记的生成口径")
    fake = _item(root, "fake.flac", score=40.0, is_fake=True,
                 reasons=["频谱在 16000Hz 处断崖式截断"])
    up = _item(root, "up.flac", score=75.0,
               hint="疑似升频（96000Hz 采样但 -60dB 截止仅 18000Hz）")
    low = _item(root, "low.flac", score=50.0)
    verylow = _item(root, "verylow.flac", score=30.0)
    ok = _item(root, "ok.flac", score=88.0)
    insuff = _item(root, "insuff.flac", score=0.0, insufficient=True)

    marks = build_marks([fake, up, low, verylow, ok, insuff], str(root))
    by_path = {}
    for m in marks:
        by_path.setdefault(m.rel_path, []).append(m)

    check("假无损 → high 且带判定原因",
          len(by_path["fake.flac"]) == 1
          and by_path["fake.flac"][0].kind == KIND_FAKE
          and by_path["fake.flac"][0].severity == SEV_HIGH
          and "断崖" in by_path["fake.flac"][0].reason)
    check("假无损不再叠加低分（同一问题不报两次）",
          len(by_path["fake.flac"]) == 1)
    check("疑似升频 → medium",
          by_path["up.flac"][0].kind == KIND_UPSCALE
          and by_path["up.flac"][0].severity == SEV_MEDIUM)
    check("低分 → low；远低于阈值 → medium",
          by_path["low.flac"][0].kind == KIND_LOW_SCORE
          and by_path["low.flac"][0].severity == SEV_LOW
          and by_path["verylow.flac"][0].severity == SEV_MEDIUM)
    check("正常文件不产生标记", "ok.flac" not in by_path)
    check("数据不足（静音/过短）不标低分", "insuff.flac" not in by_path)

    print("2. 重复组标记与组标识")
    a = _item(root, "a.flac", score=90.0)
    b = _item(root, "b.flac", score=70.0)
    g = DupGroup(label="组", items=[a, b])          # items[0] 为建议保留
    g.fp_note = "声纹相似 93%"
    dup_marks = build_marks([a, b], str(root), groups=[g])
    check("只标非保留项", len(dup_marks) == 1
          and dup_marks[0].rel_path == "b.flac")
    check("重复标记为 high 且带保留项与声纹来源",
          dup_marks[0].kind == KIND_DUPLICATE
          and dup_marks[0].severity == SEV_HIGH
          and "a.flac" in dup_marks[0].reason
          and "声纹" in dup_marks[0].reason)

    k1 = group_key_of(["x.flac", "y.flac"])
    check("组标识与成员顺序无关",
          k1 == group_key_of(["y.flac", "x.flac"]))
    check("成员变化 → 组标识变化（情况变了就该重新提示）",
          k1 != group_key_of(["x.flac", "y.flac", "z.flac"]))
    check("重复标记携带组标识", dup_marks[0].group_key == k1 or
          dup_marks[0].group_key == group_key_of(["a.flac", "b.flac"]))

    print("3. 落库、决策记忆与队列")
    db = LibraryDB(str(root)).open()
    stats = sync_marks(db, marks)
    check("首次同步全部为新增", stats["new"] == len(marks)
          and stats["kept_decided"] == 0)
    pend = pending_marks(db)
    check("待处理队列按严重度排序（high 在前）",
          pend[0]["severity"] == SEV_HIGH
          and all(p["severity"] != SEV_HIGH for p in pend[-1:]))

    keep_id = by_path["low.flac"][0]
    mid = db.list_marks(kind=KIND_LOW_SCORE)[0]["id"]
    decide_marks(db, [mid], STATUS_KEEP)
    check("人工决定后状态落库", db.list_marks()[0]["status"] in
          (STATUS_KEEP, STATUS_PENDING)
          and any(m["status"] == STATUS_KEEP for m in db.list_marks()))

    # 重新扫描：理由变了（评分变化），但决定不能被覆盖
    low.score = 45.0
    marks2 = build_marks([fake, up, low, verylow, ok, insuff], str(root))
    stats2 = sync_marks(db, marks2)
    check("重新扫描不覆盖人工决定",
          stats2["kept_decided"] == 1
          and db.list_marks(kind=KIND_LOW_SCORE)[0]["status"] == STATUS_KEEP)
    check("待处理队列不再包含已保留项",
          all(m["id"] != mid for m in pending_marks(db)))
    check("未决定的标记理由被刷新", stats2["refreshed"] >= 1)

    ign = db.list_marks(kind=KIND_UPSCALE)[0]["id"]
    decide_marks(db, [ign], STATUS_IGNORED)
    check("忽略同样不再提示",
          all(m["id"] != ign for m in pending_marks(db)))

    try:
        decide_marks(db, [mid], "乱来的状态")
        check("非法状态被拒绝", False)
    except ValueError:
        check("非法状态被拒绝", True)

    print("4. 隔离区清理与孤儿标记")
    # 真实场景里标记对应的文件都在 tracks 表中；这里补上，否则 prune_marks
    # 会把全部标记都当孤儿清掉（测试就测不出「只清孤儿」了）
    for m in db.list_marks():
        db.upsert_track(rel_path=m["rel_path"], size=32, mtime=1.0,
                        quick_hash="h", engine_version=1, analyze_seconds=30,
                        is_fake=False, insufficient=False, score=80.0,
                        fake_reasons=[], metrics={}, spectrum=b"")
    before = db.count_marks()
    n = dismiss_marks_of(db, [str(root / "fake.flac")])
    check("文件移入隔离区后清掉其标记",
          n >= 1 and db.count_marks() == before - n
          and not any(m["rel_path"] == "fake.flac" for m in db.list_marks()))

    orphan = db.upsert_mark("已不存在.flac", KIND_LOW_SCORE, SEV_LOW,
                            "孤儿", "", "")
    pruned = db.prune_marks()
    check("孤儿标记被清理（tracks 里没有该文件）",
          pruned >= 1
          and not any(m["rel_path"] == "已不存在.flac" for m in db.list_marks()))

    print("4b. 同路径覆盖重扫后清理已失效的旧文件级标记")
    stale = _item(root, "stale.flac", score=40.0, is_fake=True,
                  reasons=["频谱截断"])
    sync_marks(db, build_marks([stale], str(root)))
    stale.is_fake = False
    stale.fake_reasons = []
    stale.score = 88.0
    fresh_marks = build_marks([stale], str(root))
    sync_marks(db, fresh_marks)
    removed_stale = prune_stale_file_marks(db, [stale], fresh_marks)
    check("旧假无损标记在文件改为真无损后被清理",
          removed_stale == 1
          and not any(m["rel_path"] == "stale.flac"
                      and m["kind"] == KIND_FAKE
                      for m in db.list_marks()))
    check("其他轨道的已决定标记不被误清",
          any(m["status"] == STATUS_KEEP for m in db.list_marks()))

    print("5. 展示层 enrich")
    rows = enrich(db, pending_marks(db))
    # 与扫描器同口径：resolve 后的根（临时目录可能含 8.3 短名，
    # str(root) 与 resolve 后不是同一个字符串）
    root_resolved = str(root.resolve())
    check("补上绝对路径/文件名/中文标签",
          bool(rows) and all(r["abs_path"].startswith(root_resolved)
                             and r["filename"] and r["kind_label"]
                             and r["severity_label"] for r in rows))

    # 回归（批 1 冒烟踩过）：root 未规范化时也必须输出 resolve 后的路径，
    # 否则标记匹配不到表格行（扫描器返回的是 resolve 后的路径）
    from core.library_db import LibraryDB as _LibDB
    raw_db = _LibDB(str(root / "sub" / ".."))     # 不 open，只用 root 字段
    rows_raw = enrich(raw_db, db.list_marks())
    check("未规范化的 root 也输出 resolve 后的路径",
          bool(rows_raw) and all(".." not in r["abs_path"] for r in rows_raw)
          and all(Path(r["abs_path"]).is_absolute() for r in rows_raw))
    db.close()

    print("6. v1 → 当前版本库迁移（只增不改）")
    root2 = tmp / "old_lib"
    (root2 / ".soniccheck").mkdir(parents=True)
    conn = sqlite3.connect(str(root2 / ".soniccheck" / "library.db"))
    conn.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE tracks(
            rel_path TEXT PRIMARY KEY, size INTEGER NOT NULL,
            mtime REAL NOT NULL, quick_hash TEXT NOT NULL DEFAULT '',
            engine_version INTEGER NOT NULL DEFAULT 0,
            analyze_seconds INTEGER NOT NULL DEFAULT 0,
            is_fake INTEGER NOT NULL DEFAULT 0,
            insufficient INTEGER NOT NULL DEFAULT 0,
            score REAL NOT NULL DEFAULT 0,
            fake_reasons TEXT NOT NULL DEFAULT '[]',
            metrics TEXT NOT NULL DEFAULT '{}', spectrum BLOB,
            first_seen TEXT NOT NULL, last_checked TEXT NOT NULL);
        CREATE TABLE batches(id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, started TEXT NOT NULL,
            finished TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '');
        CREATE TABLE journal(id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL, ts TEXT NOT NULL, action TEXT NOT NULL,
            src TEXT NOT NULL DEFAULT '', dst TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '', ok INTEGER NOT NULL DEFAULT 1,
            error TEXT NOT NULL DEFAULT '', reversible INTEGER NOT NULL DEFAULT 1,
            undone INTEGER NOT NULL DEFAULT 0, undo_of INTEGER NOT NULL DEFAULT 0);
        INSERT INTO meta VALUES('schema_version','1');
        INSERT INTO tracks VALUES('old.flac',100,1.0,'h',1,30,0,0,80.0,'[]',
                                  '{}',NULL,'2026-01-01','2026-01-01');
    """)
    conn.commit()
    conn.close()

    db2 = LibraryDB(str(root2)).open()
    tables = {r[0] for r in db2.conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    check("旧库自动补上 marks 表", "marks" in tables)
    ver = db2.conn.execute(
        "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    from core.library_db import SCHEMA_VERSION
    check("版本号推进到当前 SCHEMA_VERSION",
          ver == str(SCHEMA_VERSION), f"实得 {ver}")
    cols = {r[1] for r in db2.conn.execute(
        "PRAGMA table_info(tracks)").fetchall()}
    check("老 tracks 表自动补上指纹列（批 1c）",
          {"fingerprint", "fp_size", "fp_mtime", "fp_version"} <= cols)
    check("老数据原样保留", db2.get_track("old.flac") is not None
          and db2.get_track("old.flac")["score"] == 80.0)
    db2.upsert_mark("old.flac", KIND_LOW_SCORE, SEV_LOW, "新标记")
    check("新表可正常写入", db2.count_marks() == 1)
    db2.close()

    print("7. 隔离区计划（build_quarantine_plan，与去重清除同机制）")
    from core.deduper import CLEAR_DIR_NAME, build_quarantine_plan
    q1, q2 = root / "q1.flac", root / "q2.flac"
    q1.write_bytes(b"q" * 40)
    q2.write_bytes(b"q" * 40)
    (root / "q1.lrc").write_bytes(b"lyric")
    plan, skipped = build_quarantine_plan([str(q1), str(q2)], str(root),
                                          "人工处置")
    check("音频与同 stem 的 .lrc 一并入计划", len(plan) == 3)
    check("目标都落在 _待清除/ 下",
          all(Path(op.new_path).parent.name == CLEAR_DIR_NAME for op in plan))
    check("原因写入计划", all(op.group_label == "人工处置" for op in plan))

    clear_dir = root / CLEAR_DIR_NAME
    clear_dir.mkdir(exist_ok=True)
    (clear_dir / "q1.flac").write_bytes("旧件".encode("utf-8"))
    plan2, _ = build_quarantine_plan([str(q1)], str(root))
    check("目标撞名自动加序号（绝不覆盖）",
          Path(plan2[0].new_path).name == "q1 (1).flac")

    print("8. v2.6 标记决定回执（单事务/撤销恢复）")
    with tempfile.TemporaryDirectory() as td8:
        db8 = LibraryDB(td8).open()
        d_id = db8.upsert_mark("m.flac", KIND_LOW_SCORE, SEV_LOW, "低分")
        old8 = next(m for m in db8.list_marks() if m["id"] == d_id)
        b8 = db8.begin_batch("decide", "待处理队列：保留 1 条", backup=False)
        res8 = db8.apply_mark_decisions_with_log(b8, [d_id], "keep")
        now8 = next(m for m in db8.list_marks() if m["id"] == d_id)
        check("标记决定写回执并更新 marks",
              res8["updated"] == 1
              and now8["status"] == STATUS_KEEP
              and db8.get_decision(res8["entry_ids"][0])["kind"] == "mark_keep")
        bu8 = db8.begin_batch("undo", "撤销标记", backup=False)
        ok8, err8 = db8.undo_decision_entry(bu8, res8["entry_ids"][0])
        back8 = next(m for m in db8.list_marks() if m["id"] == d_id)
        check("撤销标记决定恢复旧 status/decided_at",
              ok8 and back8["status"] == old8["status"]
              and back8["decided_at"] == old8["decided_at"], err8)
        db8.close()

    print(f"\n✓ 全部 {len(PASS)} 项通过")


if __name__ == '__main__':
    main()
