#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.6 回执版回归（Qt-free，纯文件 + SQLite）

覆盖：schema 6 / 5→6 迁移前强制备份 / 旧决策迁移与幂等 / 备份失败不迁移 /
迁移事务回滚 / decide 批次 backup=False / 标记决定单事务与撤销重做 /
回执聚合、条目级撤销、restore 快捷补回、导出（后续批次追加）。
运行: python tests/test_receipts.py
"""

import csv
import io
import json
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


def _snap_row(rel: str, status: str = "pending", group_key: str = "gk"):
    return {
        "rel_path": rel, "kind": "duplicate", "group_key": group_key,
        "severity": "high", "reason": "重复", "suggestion": "保留 b.flac",
        "status": status, "created": "2026-01-01T00:00:00",
        "decided_at": "",
    }


def _make_v5_library(root: Path, decision_rows: list,
                     extra_cache: list = None) -> Path:
    """手写一个 schema 5 状态库（只含旧版的关键表 + ai_cache）。"""
    import core.library_db as LDB
    db_file = root / ".soniccheck" / "library.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file))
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
            first_seen TEXT NOT NULL, last_checked TEXT NOT NULL,
            fingerprint BLOB,
            fp_size INTEGER NOT NULL DEFAULT 0,
            fp_mtime REAL NOT NULL DEFAULT 0,
            fp_version INTEGER NOT NULL DEFAULT 0,
            content_hash TEXT NOT NULL DEFAULT '',
            hash_size INTEGER NOT NULL DEFAULT 0,
            hash_mtime REAL NOT NULL DEFAULT 0,
            hash_algo TEXT NOT NULL DEFAULT '');
        CREATE TABLE ai_cache (
            key TEXT PRIMARY KEY, kind TEXT NOT NULL,
            model TEXT NOT NULL DEFAULT '',
            payload TEXT NOT NULL DEFAULT '{}', created TEXT NOT NULL);
        INSERT INTO meta VALUES('schema_version', '5');
        INSERT INTO tracks(rel_path,size,mtime,first_seen,last_checked)
            VALUES('old.flac',100,1.0,'2026-01-01','2026-01-01');
    """)
    for key, model, payload, created in decision_rows:
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        conn.execute(
            "INSERT INTO ai_cache(key,kind,model,payload,created)"
            " VALUES(?,?,?,?,?)",
            (key, LDB.DECISION_KIND, model, payload, created))
    for key, kind, model, payload, created in (extra_cache or []):
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        conn.execute(
            "INSERT INTO ai_cache(key,kind,model,payload,created)"
            " VALUES(?,?,?,?,?)", (key, kind, model, payload, created))
    conn.commit()
    conn.close()
    return db_file


def _legacy_v2(decision="adopted", override="b.flac", keep="b.flac"):
    return {
        "version": 2, "decision": decision,
        "override_keep_rel": override, "keep_filename": keep,
        "suggestion_key": "sug:1", "model": "m1", "confidence": 0.82,
        "reason": "声纹一致", "decided_at": "2026-01-02T03:04:05",
        "marks_snapshot": [_snap_row("a.flac", "pending", "gk_v2")],
        "history": [{
            "decision": "none", "override_keep_rel": "",
            "keep_filename": "",
            "marks_snapshot": [_snap_row("a.flac", "pending", "gk_v2")],
        }],
    }


def _item(root: Path, rel: str, score: float = 80.0):
    from models.result_item import STATUS_DONE, ResultItem
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_bytes(b"audio-" + rel.encode("utf-8"))
    return ResultItem(
        filename=p.name, stem=p.stem, filepath=str(p), score=score,
        is_fake=False, fake_reasons=[], status=STATUS_DONE,
        detail={"meta": {"title": p.stem, "artist": "歌手"},
                "cutoffs": {"-60dB": 20000.0}, "dr": 10.0})


def _group(items, label="重复组"):
    from core.deduper import DupGroup
    return DupGroup(label=label, items=list(items))


def _snap(rows):
    from core.dupkeep_decisions import SNAPSHOT_FIELDS
    return [{k: str(r.get(k) or "") for k in SNAPSHOT_FIELDS} for r in rows]


def main() -> int:
    from core.library_db import (
        LibraryDB, MigrationError, SCHEMA_VERSION, DECISION_KIND)
    from core import decisions as DEC

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)

        # 1. 新库 schema 6
        print("1. 新库 schema 6 与 decision_log 表")
        r_new = base / "new"
        db = LibraryDB(str(r_new)).open()
        check("SCHEMA_VERSION == 6", SCHEMA_VERSION == 6)
        ver = db.conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        check("新库版本写入 6", ver == "6", ver)
        check("decision_log 表存在",
              db.conn.execute(
                  "SELECT 1 FROM sqlite_master WHERE type='table'"
                  " AND name='decision_log'").fetchone() is not None)
        db.close()

        # 2. v5→v6 迁移：备份 + 旧决策迁移 + 损坏保留 + 幂等
        print("2. v5→v6 迁移（备份/旧决策/损坏/幂等）")
        r_mig = base / "mig"
        _make_v5_library(
            r_mig,
            decision_rows=[
                ("dupkeep_decision:gk_v2", "m1", _legacy_v2(),
                 "2026-01-02T03:04:05"),
                ("dupkeep_decision:gk_v1", "", {
                    "version": 1, "decision": "ignored",
                    "override_keep_rel": "", "keep_filename": "",
                    "reason": "旧版忽略",
                }, "2026-01-03T00:00:00"),
                ("dupkeep_decision:gk_broken", "", "{not json",
                 "2026-01-04T00:00:00"),
                ("dupkeep_decision:gk_none", "", {
                    "version": 2, "decision": "none", "history": [],
                    "marks_snapshot": None,
                }, "2026-01-05T00:00:00"),
            ],
            extra_cache=[("verdict:abc", "verdict", "m1",
                          {"verdict": "真"}, "2026-01-01T00:00:00")],
        )
        db = LibraryDB(str(r_mig)).open()
        bak = Path(str(db.db_path) + ".bak")
        check("迁移前生成 .bak", bak.is_file())
        bak_conn = sqlite3.connect(str(bak))
        bak_ver = bak_conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        bak_conn.close()
        check(".bak 是迁移前 v5 库", bak_ver == "5", bak_ver)
        rows = db.list_decisions()
        check("有效旧决策迁移 2 条", len(rows) == 2, len(rows))
        by_subj = {r["subject"]: r for r in rows}
        check("v2 adopted → ai_dupkeep_adopt",
              by_subj["gk_v2"]["kind"] == "ai_dupkeep_adopt")
        check("v2 before_json 带回 marks_snapshot",
              isinstance(by_subj["gk_v2"]["before"].get("marks_snapshot"),
                         list))
        check("v2 after_json 存 override/摘要",
              by_subj["gk_v2"]["after"].get("override_keep_rel") == "b.flac"
              and by_subj["gk_v2"]["after"].get("keep_filename") == "b.flac")
        check("v1 ignored → ai_dupkeep_ignore",
              by_subj["gk_v1"]["kind"] == "ai_dupkeep_ignore")
        check("v1 无快照 before marks_snapshot=None",
              by_subj["gk_v1"]["before"].get("marks_snapshot") is None)
        batches = db.list_batches(limit=10)
        check("迁移项归入一个 decide 批次",
              len(batches) == 1 and batches[0]["kind"] == "decide"
              and "迁移" in (batches[0]["summary"] or ""))
        cache_keys = {r[0] for r in db.conn.execute(
            "SELECT key FROM ai_cache").fetchall()}
        check("已迁移旧键删除、损坏/未知保留、其它缓存保留",
              "dupkeep_decision:gk_v2" not in cache_keys
              and "dupkeep_decision:gk_v1" not in cache_keys
              and "dupkeep_decision:gk_broken" in cache_keys
              and "dupkeep_decision:gk_none" in cache_keys
              and "verdict:abc" in cache_keys)
        check("旧 tracks 数据保留",
              db.get_track("old.flac")["size"] == 100)
        db.close()
        db = LibraryDB(str(r_mig)).open()
        check("重复打开迁移幂等（仍 2 条决定/1 批次）",
              len(db.list_decisions()) == 2 and len(db.list_batches(10)) == 1)
        db.close()

        # 3. 备份失败 → 不迁移、不改 version、不隔离重建
        print("3. 迁移前备份失败中止")
        r_bf = base / "backup_fail"
        _make_v5_library(
            r_bf, decision_rows=[("dupkeep_decision:gk", "", _legacy_v2(),
                                  "2026-01-02T03:04:05")])
        import core.library_db as LDB
        real_copy = LDB.shutil.copy2
        LDB.shutil.copy2 = lambda *a, **k: (_ for _ in ()).throw(
            OSError("磁盘满"))
        try:
            raised = None
            try:
                LibraryDB(str(r_bf)).open()
            except Exception as e:
                raised = e
            check("抛 MigrationError（非 DatabaseError）",
                  isinstance(raised, MigrationError)
                  and not isinstance(raised, sqlite3.DatabaseError),
                  repr(raised))
        finally:
            LDB.shutil.copy2 = real_copy
        conn = sqlite3.connect(str(r_bf / ".soniccheck" / "library.db"))
        v = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        has_dl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='decision_log'").fetchone() is not None
        old_key = conn.execute(
            "SELECT COUNT(*) FROM ai_cache WHERE kind=?",
            (DECISION_KIND,)).fetchone()[0]
        conn.close()
        check("版本仍为 5、未建 decision_log、旧决策仍在",
              v == "5" and not has_dl and old_key == 1)
        corrupts = list((r_bf / ".soniccheck").glob("*.corrupt-*"))
        check("未触发隔离重建", not corrupts, str(corrupts))

        # 4. 迁移事务失败 → 回滚
        print("4. 迁移事务失败回滚")
        r_tx = base / "mig_tx_fail"
        _make_v5_library(
            r_tx, decision_rows=[("dupkeep_decision:gk", "", _legacy_v2(),
                                  "2026-01-02T03:04:05")])
        real_ins = LibraryDB._insert_decision_conn

        def _boom(self, *a, **k):
            raise RuntimeError("注入迁移写入失败")

        LibraryDB._insert_decision_conn = _boom
        try:
            raised = None
            try:
                LibraryDB(str(r_tx)).open()
            except Exception as e:
                raised = e
            check("迁移失败抛 MigrationError",
                  isinstance(raised, MigrationError), repr(raised))
        finally:
            LibraryDB._insert_decision_conn = real_ins
        conn = sqlite3.connect(str(r_tx / ".soniccheck" / "library.db"))
        v = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        has_dl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='decision_log'").fetchone() is not None
        has_batch = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='batches'").fetchone() is not None
        old_key = conn.execute(
            "SELECT COUNT(*) FROM ai_cache WHERE kind=?",
            (DECISION_KIND,)).fetchone()[0]
        conn.close()
        check("迁移失败回滚：版本 5、无新表/批次、旧键仍在",
              v == "5" and not has_dl and not has_batch and old_key == 1)
        check("失败后 .bak 保留", Path(str(r_tx / ".soniccheck" / "library.db")
                                      + ".bak").is_file())

        # 5. decide 批次 backup=False vs 文件批次备份
        print("5. decide 批次不备份；文件批次仍备份")
        r_bk = base / "batch_backup"
        db = LibraryDB(str(r_bk)).open()
        calls = []
        orig_backup = db.backup
        db.backup = lambda strict=False: calls.append(strict)
        b_dec = db.begin_batch("decide", "人工决定", backup=False)
        db.end_batch(b_dec, "done")
        check("decide backup=False 不调用 backup", calls == [], str(calls))
        b_file = db.begin_batch("rename", "改名")
        db.end_batch(b_file, "done")
        check("文件批次默认触发 backup", len(calls) == 1, str(calls))
        db.backup = orig_backup
        db.close()

        # 6. 标记决定：账本+marks 同事务、回滚、撤销/重做、状态变化跳过
        print("6. 标记决定单事务与撤销/重做")
        r_m = base / "marks_log"
        db = LibraryDB(str(r_m)).open()
        m1 = db.upsert_mark("a.flac", "low_score", "low", "低分")
        m2 = db.upsert_mark("b.flac", "low_score", "low", "低分")
        before1 = [m for m in db.list_marks() if m["id"] == m1][0]
        b_m = db.begin_batch("decide", "待处理队列：保留 2 条", backup=False)
        real_insert = db._insert_decision_conn
        state = {"n": 0}

        def _fail_second(*a, **k):
            state["n"] += 1
            if state["n"] >= 2:
                raise RuntimeError("注入第二条失败")
            return real_insert(*a, **k)

        db._insert_decision_conn = _fail_second
        raised = None
        try:
            db.apply_mark_decisions_with_log(b_m, [m1, m2], "keep")
        except Exception as e:
            raised = e
        db._insert_decision_conn = real_insert
        check("第二条写入失败抛异常", raised is not None)
        m1_now = [m for m in db.list_marks() if m["id"] == m1][0]
        m2_now = [m for m in db.list_marks() if m["id"] == m2][0]
        check("整批回滚：两条 marks 仍 pending、账本 0 条",
              m1_now["status"] == "pending" and m2_now["status"] == "pending"
              and db.list_decisions(batch_id=b_m) == [])
        res = db.apply_mark_decisions_with_log(b_m, [m1, m2], "keep")
        check("正常写入 2 条回执并更新 marks",
              res["updated"] == 2 and len(res["entry_ids"]) == 2
              and all(m["status"] == "keep" for m in db.list_marks()))
        d1 = db.get_decision(res["entry_ids"][0])
        check("回执记录 before/after 状态与 decided_at",
              d1["before"]["status"] == "pending"
              and d1["before"]["decided_at"] == before1["decided_at"]
              and d1["after"]["status"] == "keep"
              and d1["after"]["decided_at"])
        db.end_batch(b_m, "待处理队列：保留 2 条")
        # 撤销第一条（单事务）
        b_u = db.begin_batch("undo", "撤销标记", backup=False)
        ok, err = db.undo_decision_entry(b_u, res["entry_ids"][0])
        check("撤销标记决定成功", ok, err)
        m1_now = [m for m in db.list_marks() if m["id"] == m1][0]
        m2_now = [m for m in db.list_marks() if m["id"] == m2][0]
        check("仅第一条恢复旧状态/旧 decided_at，第二条不动",
              m1_now["status"] == "pending"
              and m1_now["decided_at"] == before1["decided_at"]
              and m2_now["status"] == "keep")
        d1u = db.get_decision(res["entry_ids"][0])
        undo_rows = db.list_decisions(batch_id=b_u)
        check("原行 undone=1 并写 undo 行（append-only）",
              d1u["undone"] == 1 and len(undo_rows) == 1
              and undo_rows[0]["kind"] == "undo"
              and undo_rows[0]["undo_of"] == res["entry_ids"][0])
        # 撤销 undo 行 = 重做
        ok2, err2 = db.redo_decision_entry(b_u, undo_rows[0]["id"])
        check("撤销 undo 行=重做成功", ok2, err2)
        m1_now = [m for m in db.list_marks() if m["id"] == m1][0]
        d1r = db.get_decision(res["entry_ids"][0])
        check("重做后 marks 回 keep、原决定恢复有效、写 redo 行",
              m1_now["status"] == "keep" and d1r["undone"] == 0
              and any(r["kind"] == "redo"
                      for r in db.list_decisions(batch_id=b_u)))
        # 状态被后续改变 → 撤销跳过
        db.set_mark_status(m1, "ignored")
        ok3, err3 = db.undo_decision_entry(b_u, res["entry_ids"][0])
        check("状态被后续改变时拒绝撤销并说明",
              not ok3 and "状态" in err3, err3)
        db.end_batch(b_u, "undo")
        db.close()

        # 7. 决策账本：重复保留建议（adopt A → adopt B → undo → ignore → undo）
        print("7. 重复保留决策迁入账本后的覆盖/忽略/撤销")
        from core import dupkeep_decisions as DD
        from core.deduper import CLEAR_DIR_NAME, load_restore_map
        from core.marks import (KIND_DUPLICATE, build_marks, group_key_of,
                                sync_marks)
        r_dk = base / "dupkeep_log"
        r_dk.mkdir()
        a_dk = _item(r_dk, "a.flac", 90.0)
        b_dk = _item(r_dk, "b.flac", 80.0)
        c_dk = _item(r_dk, "c.flac", 70.0)
        g_dk = _group([a_dk, b_dk, c_dk], "组七")
        gk_dk = group_key_of(["a.flac", "b.flac", "c.flac"])
        db = LibraryDB(str(r_dk)).open()
        sync_marks(db, build_marks([a_dk, b_dk, c_dk], str(r_dk),
                                   groups=[g_dk]))
        m0_dk = _snap(db.list_marks(kind=KIND_DUPLICATE))
        sa, _ = DD.build_suggestion(g_dk, str(r_dk), "b.flac", 0.8, "选 b",
                                    cache_key="dupkeep:A", model="mA")
        okA, _ = DD.adopt_suggestion(db, g_dk, sa, str(r_dk))
        m1_dk = _snap(db.list_marks(kind=KIND_DUPLICATE))
        sb, _ = DD.build_suggestion(g_dk, str(r_dk), "c.flac", 0.95, "选 c",
                                    cache_key="dupkeep:B", model="mB")
        okB, _ = DD.adopt_suggestion(db, g_dk, sb, str(r_dk))
        check("adopt A/B 写账本，生效 override=c",
              okA and okB and DD.active_override(db, gk_dk) == "c.flac"
              and DD.load_overrides(db) == {gk_dk: "c.flac"})
        okU1, _ = DD.undo_suggestion(db, gk_dk)
        check("undo B 回到 A：override=b、marks 恢复 m1",
              okU1 and DD.active_override(db, gk_dk) == "b.flac"
              and _snap(db.list_marks(kind=KIND_DUPLICATE)) == m1_dk)
        okI, _ = DD.ignore_suggestion(db, gk_dk, sb)
        check("ignore 不改 effective override",
              okI and DD.active_override(db, gk_dk) == "b.flac"
              and DD.load_overrides(db) == {gk_dk: "b.flac"}
              and DD.load_decision(db, gk_dk)["decision"] == "ignored")
        okU2, _ = DD.undo_suggestion(db, gk_dk)
        check("undo ignore 回 A",
              okU2 and DD.load_decision(db, gk_dk)["decision"] == "adopted"
              and DD.active_override(db, gk_dk) == "b.flac")
        okU3, _ = DD.undo_suggestion(db, gk_dk)
        decU3 = DD.load_decision(db, gk_dk)
        check("再 undo 回到 none 且恢复最初 marks",
              okU3 and decU3["decision"] == "none"
              and DD.active_override(db, gk_dk) == ""
              and _snap(db.list_marks(kind=KIND_DUPLICATE)) == m0_dk)
        db.close()

        # 8. 回执聚合 / 筛选 / change_report 统计与标签
        print("8. 回执聚合、筛选与变更报告口径")
        from core import receipts as R
        from core.change_report import (BATCH_KIND_LABELS as CR_LABELS,
                                        _detail_rows, batch_stats)
        r_agg = base / "agg"
        r_agg.mkdir()
        db = LibraryDB(str(r_agg)).open()
        b1 = db.begin_batch("rename", "改名批次", backup=False)
        db.append_journal(b1, "rename", "/a.flac", "/b.flac",
                          ok=True, reversible=True)
        db.append_journal(b1, "rename", "/c.flac", "/d.flac",
                          ok=False, error="权限不足", reversible=False)
        db.end_batch(b1, "改名批次")
        m_agg = db.upsert_mark("a.flac", "low_score", "low", "低分")
        b2 = db.begin_batch("decide", "待处理队列：保留 1 条", backup=False)
        db.apply_mark_decisions_with_log(b2, [m_agg], "keep")
        db.append_journal(b2, "rename", "=evil.flac", "/safe/target.flac",
                          reason="公式=1+1", ok=True, reversible=True)
        db.end_batch(b2, "待处理队列：保留 1 条")
        b3 = db.begin_batch("rename", "失败批次", backup=False)
        db.append_journal(b3, "rename", "/e.flac", "/f.flac",
                          ok=False, error="=bad", reversible=False)
        db.end_batch(b3, "失败批次")

        det1 = R.receipt_detail(db, b1)
        det2 = R.receipt_detail(db, b2)
        det3 = R.receipt_detail(db, b3)
        check("receipt_detail 合并 journal+decision",
              det2 is not None
              and {e.source for e in det2.entries} == {"journal", "decision"}
              and len(det2.entries) == 2 and det2.undoable_count == 2
              and det2.undone_count == 0)
        check("批次类型中文标签（decide=人工决定）",
              det2.kind_label == "人工决定"
              and CR_LABELS.get("decide") == "人工决定")
        check("不存在批次返回 None", R.receipt_detail(db, 999999) is None)
        all_b = R.list_receipt_batches(db, limit=10)
        check("list_receipt_batches 倒序返回全部批次",
              [b.batch_id for b in all_b] == [b3, b2, b1])
        check("按类型筛选 decide",
              [b.batch_id for b in R.list_receipt_batches(
                  db, limit=10, kind="decide")] == [b2])
        check("仅看可撤销：排除失败批次",
              [b.batch_id for b in R.list_receipt_batches(
                  db, limit=10, undoable_only=True)] == [b2, b1])
        check("det1 可撤销 1 / det3 可撤销 0",
              det1.undoable_count == 1 and det3.undoable_count == 0)
        stats = batch_stats(db, b2)
        check("change_report 统计计入 decision_log",
              stats["total"] == 2 and stats["ok"] == 2
              and stats["failed"] == 0 and stats["reversible"] == 2
              and stats["undone"] == 0, str(stats))
        rows_cr = _detail_rows(db, b2)
        check("change_report 明细含人工决定行与账本摘要",
              len(rows_cr) == 2
              and any(r[2] == "标记保留" and r[5] and r[9] == ""
                      for r in rows_cr), str(rows_cr))

        # 9. 导出：md/csv/html、防覆盖、CSV 公式注入
        print("9. 回执导出（md/csv/html 防覆盖/防公式）")
        outdir = base / "receipt_exports"
        p_md = R.export_receipt(db, b2, str(outdir / "receipt.md"))
        txt_md = Path(p_md).read_text(encoding="utf-8")
        check("md 导出含标题/批次/条目",
              "SonicCheck 整理回执" in txt_md
              and f"批次 #{b2}" in txt_md
              and "待处理队列" in txt_md
              and "人工决定" in txt_md
              and "=evil.flac" in txt_md)
        p_md2 = R.export_receipt(db, b2, str(outdir / "receipt.md"))
        check("撞名不覆盖，自动生成 (1)",
              p_md2 != p_md and "(1)" in Path(p_md2).name
              and Path(p_md2).is_file()
              and Path(p_md).read_text(encoding="utf-8") == txt_md)
        p_csv = R.export_receipt(db, b2, str(outdir / "receipt.csv"))
        csv_rows = list(csv.reader(io.StringIO(
            Path(p_csv).read_text(encoding="utf-8-sig"))))
        check("csv 导出表头与两行明细",
              csv_rows[0] == R._EXPORT_HEADER and len(csv_rows) == 3,
              str(csv_rows))
        check("csv 公式注入单元格加单引号",
              any(str(c).startswith("'=")
                  for row in csv_rows[1:] for c in row), str(csv_rows))
        p_html = R.export_receipt(db, b2, str(outdir / "receipt.html"))
        html_txt = Path(p_html).read_text(encoding="utf-8")
        check("html 单文件自包含无外链",
              html_txt.startswith("<!DOCTYPE html>")
              and "<table>" in html_txt and "http://" not in html_txt
              and "https://" not in html_txt
              and "SonicCheck 整理回执" in html_txt)
        try:
            R.export_receipt(db, 999999, str(outdir / "none.md"))
            raised_missing = False
        except ValueError:
            raised_missing = True
        check("导出不存在批次拒绝", raised_missing)
        db.close()

        # 10. 文件操作条目级撤销 + restore 快捷补回 helper
        print("10. 文件条目级撤销与 restore 补回 helper")
        from core import journal as J
        from app_controllers import FileOpsController
        r_j = base / "entry_undo"
        r_j.mkdir()
        old1, new1 = r_j / "a.flac", r_j / "a_new.flac"
        old2, new2 = r_j / "b.flac", r_j / "b_new.flac"
        new1.write_bytes(b"A")
        new2.write_bytes(b"B")
        db = LibraryDB(str(r_j)).open()
        bj = db.begin_batch("rename", "条目级撤销", backup=False)
        jid1 = db.append_journal(bj, "rename", str(old1), str(new1),
                                 ok=True, reversible=True)
        jid2 = db.append_journal(bj, "rename", str(old2), str(new2),
                                 ok=True, reversible=True)
        db.end_batch(bj, "条目级撤销")
        jp, dp, sk = R.build_receipt_undo_plan(db, bj, [("journal", jid1)])
        check("仅选 1 条 journal 条目的撤销计划",
              len(jp) == 1 and not dp and not sk, str(sk))
        ok, fail, sk, ub = R.execute_receipt_undo(
            db, bj, [("journal", jid1)])
        check("只撤销选中条目：文件 1 回原位，文件 2 不动",
              ok == 1 and fail == 0 and ub > 0
              and old1.exists() and not new1.exists()
              and new2.exists() and not old2.exists(), str(sk))
        check("文件条目撤销批次触发 .bak",
              (r_j / ".soniccheck" / "library.db.bak").is_file())
        detj = R.receipt_detail(db, bj)
        check("撤销后批次详情：1 已撤销 / 1 仍可撤销",
              detj.undone_count == 1 and detj.undoable_count == 1)
        jp2, dp2, sk2 = R.build_receipt_undo_plan(
            db, bj, [("journal", jid1)])
        check("已撤销条目再次选中 → 跳过并说明",
              not jp2 and not dp2
              and any("已撤销" in s["reason"] for s in sk2), str(sk2))
        ok2, fail2, sk2b, ub2 = R.execute_receipt_undo(db, bj, None)
        check("整批撤销剩余条目成功",
              ok2 == 1 and fail2 == 0 and ub2 > 0
              and old2.exists() and not new2.exists(), str(sk2b))
        check("整批撤销后无可撤销项",
              R.receipt_detail(db, bj).undoable_count == 0
              and R.receipt_detail(db, bj).undone_count == 2)

        r_r = base / "restore_side"
        r_r.mkdir()
        (r_r / CLEAR_DIR_NAME).mkdir()
        db_r = LibraryDB(str(r_r)).open()
        b_orig = db_r.begin_batch("restore", "还原清除", backup=False)
        db_r.end_batch(b_orig, "还原清除")
        b_u = db_r.begin_batch("undo", "撤销 restore", backup=False)
        # v3.2.2：undo 行口径与 core/journal.py::execute_undo 一致——
        # src = 撤销前所在位置（原位置 old），dst = 撤销后落点（_待清除 new）
        db_r.append_journal(b_u, J.ACTION_UNDO, src="oldA", dst="newA",
                            ok=True, reversible=True, undo_of=10)
        db_r.append_journal(b_u, J.ACTION_UNDO, src="oldB", dst="newB",
                            ok=True, reversible=True, undo_of=11)
        db_r.append_journal(b_u, J.ACTION_UNDO, src="oldC", dst="newC",
                            ok=False, reversible=False, undo_of=12)
        db_r.append_journal(b_u, "rename", src="oldD", dst="newD",
                            ok=True, reversible=True, undo_of=13)
        db_r.end_batch(b_u, "撤销 restore")

        class _DummyMW:
            _current_folder = str(r_r)
            refreshed = 0

            def _refresh_restore_enabled(self):
                self.refreshed += 1

        mw = _DummyMW()
        ctrl = FileOpsController.__new__(FileOpsController)
        ctrl.mw = mw
        ctrl._finish_undo_side_effects(
            db_r, {"id": b_orig, "kind": "restore"}, b_u,
            selected_journal_ids=[10])
        mp = load_restore_map(str(r_r / CLEAR_DIR_NAME))
        check("restore 条目级撤销只补回选中成功条目",
              mp == {"newA": "oldA"} and mw.refreshed == 1, str(mp))
        ctrl._finish_undo_side_effects(
            db_r, {"id": b_orig, "kind": "restore"}, b_u, None)
        mp = load_restore_map(str(r_r / CLEAR_DIR_NAME))
        check("整批撤销补回全部成功条目（排除失败/非 undo 动作）",
              mp == {"newA": "oldA", "newB": "oldB"}
              and mw.refreshed == 2, str(mp))
        ctrl._finish_undo_side_effects(
            db_r, {"id": bj, "kind": "rename"}, b_u, None)
        check("非 restore 批次不写还原清单但刷新按钮",
              load_restore_map(str(r_r / CLEAR_DIR_NAME))
              == {"newA": "oldA", "newB": "oldB"}
              and mw.refreshed == 3)
        db_r.close()
        db.close()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())