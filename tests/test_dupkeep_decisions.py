#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.4 重复保留决策核心回归（Qt-free，纯文件 + SQLite）

覆盖：建议校验/同名冲突、决策状态机（采用/忽略/撤销/逐级回退）、
marks 协调与快照恢复、单事务回滚、只读失败、clear_ai_cache 保护、
read_track 只读、决策路径零副作用（无 batch/backup/文件改动）。
运行: python tests/test_dupkeep_decisions.py
"""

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


def _item(root: Path, rel: str, score: float = 80.0, title: str = ""):
    from models.result_item import STATUS_DONE, ResultItem
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_bytes(b"audio-" + rel.encode("utf-8"))
    return ResultItem(
        filename=p.name, stem=p.stem, filepath=str(p), score=score,
        is_fake=False, fake_reasons=[], status=STATUS_DONE,
        detail={"meta": {"title": title or p.stem, "artist": "歌手"},
                "cutoffs": {"-60dB": 20000.0}, "dr": 10.0})


def _group(items, label="重复组"):
    from core.deduper import DupGroup
    return DupGroup(label=label, items=list(items))


def _snap(rows):
    from core.dupkeep_decisions import SNAPSHOT_FIELDS
    return [{k: str(r.get(k) or "") for k in SNAPSHOT_FIELDS} for r in rows]


def _marks_full(db):
    """全部 marks 9 字段 + 原 id（比较"逐字段不变"用）。"""
    out = []
    for r in db.list_marks():
        d = {k: r.get(k) for k in ("id", "rel_path", "kind", "group_key",
                                   "severity", "reason", "suggestion",
                                   "status", "created", "decided_at")}
        out.append(d)
    return out


def main():
    from core import dupkeep_decisions as DD
    from core.deduper import DupGroup
    from core.library_db import LibraryDB, to_rel
    from core.marks import (KIND_DUPLICATE, SEV_HIGH, STATUS_IGNORED,
                            STATUS_KEEP, STATUS_PENDING, build_duplicate_marks,
                            build_marks, group_key_of,
                            reconcile_duplicate_group, sync_marks)

    tmp = Path(tempfile.mkdtemp(prefix="dupkeep_"))

    print("1. 建议映射 / 同名冲突 / 校验")
    r1 = tmp / "c1"
    r1.mkdir()
    a = _item(r1, "a.flac", 90.0)
    b = _item(r1, "b.flac", 80.0)
    g1 = _group([a, b])
    gk1 = group_key_of(["a.flac", "b.flac"])
    sug, err = DD.build_suggestion(g1, str(r1), "a.flac", 0.87, "无损 24bit",
                                   cache_key="dupkeep:abc", model="m-x")
    check("唯一映射 → v2 建议，keep_rel/conflict/members 正确",
          err == "" and sug and sug["version"] == 2
          and sug["group_key"] == gk1 and sug["keep_rel"] == "a.flac"
          and sug["keep_filename"] == "a.flac" and sug["conflict"] is False
          and {m["rel_path"] for m in sug["members"]}
          == {"a.flac", "b.flac"}
          and all("score" in m and "filename" in m
                  for m in sug["members"])
          and sug["confidence"] == 0.87 and sug["reason"] == "无损 24bit"
          and sug["cache_key"] == "dupkeep:abc"
          and sug["model"] == "m-x", str(sug))
    check("keep 不在组成员内 → 拒绝且不构造 payload",
          DD.build_suggestion(g1, str(r1), "zzz.flac", 0.9, "x")
          == (None, "keep 不在组成员内"))
    item, rel, rerr = DD.resolve_keep_member(
        g1, str(r1), {"keep_filename": "b.flac", "keep_rel": ""})
    check("resolve 唯一文件名 → item/rel",
          item is b and rel == "b.flac" and rerr == "")
    item, rel, rerr = DD.resolve_keep_member(
        g1, str(r1), {"keep_filename": "gone.flac", "keep_rel": ""})
    check("resolve 不在当前组 → 可读错误",
          item is None and rel == ""
          and rerr == "建议保留项已不在当前重复组", rerr)
    item, rel, rerr = DD.resolve_keep_member(
        g1, str(r1), {"keep_filename": "a.flac", "keep_rel": "b.flac"})
    check("resolve keep_rel 与文件名不一致 → 拒绝",
          item is None and rerr != "", rerr)

    r_dup = tmp / "c_dup"
    (r_dup / "sub1").mkdir(parents=True)
    (r_dup / "sub2").mkdir(parents=True)
    d1 = _item(r_dup, "sub1/01.flac", 90.0)
    d2 = _item(r_dup, "sub2/01.flac", 80.0)
    gd = _group([d1, d2], "同名")
    sug_c, err_c = DD.build_suggestion(gd, str(r_dup), "01.flac", 0.9, "同名")
    check("同名 >1 → 冲突缓存 keep_rel='' / conflict=True",
          err_c == "" and sug_c and sug_c["conflict"] is True
          and sug_c["keep_rel"] == "" and sug_c["keep_filename"] == "01.flac",
          str(sug_c))
    norm_c, verr_c = DD.validate_suggestion(sug_c, gd, str(r_dup))
    check("冲突缓存校验通过（可展示不可采用）",
          verr_c == "" and norm_c and norm_c["conflict"] is True
          and norm_c["keep_rel"] == "")
    item, rel, rerr = DD.resolve_keep_member(gd, str(r_dup), sug_c)
    check("resolve 同名冲突 → 精确文案",
          item is None and rel == "" and rerr == "同名冲突，需手工处理", rerr)
    item, rel, rerr = DD.resolve_keep_member(
        gd, str(r_dup), {"keep_filename": "01.flac",
                         "keep_rel": "sub2/01.flac"})
    check("keep_rel 可唯一消歧同名成员",
          item is d2 and rel == "sub2/01.flac" and rerr == "")

    db_c = LibraryDB(str(r_dup)).open()
    ok, msg = DD.adopt_suggestion(db_c, gd, sug_c, str(r_dup))
    check("绕过 UI 采用同名冲突建议 → 被拒且不写决策",
          ok is False and "同名冲突" in msg
          and db_c.list_decisions() == [], msg)
    db_c.close()

    # validate 旧版/失效
    db0 = LibraryDB(str(r1)).open()
    legacy = {"version": 1, "label": "重复组", "keep": "a.flac",
              "confidence": 0.9, "reason": "旧"}
    check("validate v1 旧缓存 → legacy",
          DD.validate_suggestion(legacy, g1, str(r1)) == (None, "legacy"))
    bad_key = dict(sug, group_key="deadbeef")
    check("validate group_key 不一致 → stale",
          DD.validate_suggestion(bad_key, g1, str(r1)) == (None, "stale"))
    bad_members = dict(sug, members=[{"filename": "a.flac",
                                      "rel_path": "a.flac"}])
    check("validate 成员集合不一致 → stale",
          DD.validate_suggestion(bad_members, g1, str(r1))
          == (None, "stale"))
    # load_decision 对旧版/非法/损坏返回 None 且不删除
    for tag, payload in (("v1", {"version": 1, "decision": "adopted"}),
                         ("非法字段", {"version": 2, "decision": "oops",
                                      "history": []})):
        key = DD.decision_key("legacy_" + tag)
        db0.set_ai_cache(key, DD.DECISION_KIND, "m", payload)
    check("load_decision 旧版/非法字段 → None 且行保留",
          DD.load_decision(db0, "legacy_v1") is None
          and DD.load_decision(db0, "legacy_非法字段") is None
          and db0.get_ai_cache(DD.decision_key("legacy_v1")) is not None
          and db0.get_ai_cache(DD.decision_key("legacy_非法字段"))
          is not None)
    key_badjson = DD.decision_key("legacy_badjson")
    with db0.conn:
        db0.conn.execute(
            "INSERT INTO ai_cache(key,kind,model,payload,created)"
            " VALUES(?,?,?,?,?)",
            (key_badjson, DD.DECISION_KIND, "m", "{not-json",
             "2026-01-01 00:00:00"))
    check("load_decision JSON 损坏 → None 且行保留",
          DD.load_decision(db0, "legacy_badjson") is None
          and db0.get_ai_cache(key_badjson) is not None)
    db0.close()

    # history 上限 32 / 快照只有 9 字段
    prev = None
    for i in range(35):
        prev = DD.build_decision_payload(
            prev, "adopted", f"k{i}.flac", f"k{i}.flac",
            [{"rel_path": "x.flac", "status": "keep",
              "created": "2026-01-01 00:00:00"}])
    check("history 上限 32（丢最旧）",
          len(prev["history"]) == 32
          and all(set(h["marks_snapshot"][0].keys())
                  == set(DD.SNAPSHOT_FIELDS)
                  for h in prev["history"]))
    check("快照仅 9 字段且不含 id",
          "id" not in prev["marks_snapshot"][0]
          and len(prev["marks_snapshot"][0]) == 9)

    print("2. 采用：写 override / 协调 marks / 保留人工状态 / 清理旧 key")
    r2 = tmp / "c2"
    r2.mkdir()
    a = _item(r2, "a.flac", 90.0)
    b = _item(r2, "b.flac", 80.0)
    c = _item(r2, "c.flac", 70.0)
    g2 = _group([a, b, c], "组二")
    gk2 = group_key_of(["a.flac", "b.flac", "c.flac"])
    db = LibraryDB(str(r2)).open()
    items_all = [a, b, c]
    sync_marks(db, build_marks(items_all, str(r2), groups=[g2]))
    rows0 = {r["rel_path"]: r for r in db.list_marks(kind=KIND_DUPLICATE)}
    check("初始默认保留 a → b/c 两条待处理 duplicate",
          set(rows0) == {"b.flac", "c.flac"}
          and all(r["status"] == "pending" for r in rows0.values()))
    with db.conn:
        db.conn.execute(
            "UPDATE marks SET status=?, decided_at=? WHERE rel_path=?",
            (STATUS_KEEP, "2026-12-20 10:05:00", "b.flac"))
        db.conn.execute(
            "UPDATE marks SET status=?, decided_at=? WHERE rel_path=?",
            (STATUS_IGNORED, "2026-12-20 10:06:00", "c.flac"))
    old_key_id = db.upsert_mark("b.flac", KIND_DUPLICATE, SEV_HIGH,
                                "旧组理由", "old_key_1", "旧建议")
    with db.conn:
        db.conn.execute(
            "UPDATE marks SET status=?, decided_at=? WHERE id=?",
            (STATUS_IGNORED, "2026-12-19 09:00:00", old_key_id))
    before_rows = db.list_marks_by_group(
        gk2, KIND_DUPLICATE, ["a.flac", "b.flac", "c.flac"])
    snapshot_before = _snap(before_rows)
    check("采用前范围包含同组成员旧 key 行（抓入快照）",
          any(r["group_key"] == "old_key_1" and r["rel_path"] == "b.flac"
              for r in snapshot_before)
          and all("id" not in r for r in snapshot_before))

    sug_b, _ = DD.build_suggestion(g2, str(r2), "b.flac", 0.91, "DR 更高",
                                   cache_key="dupkeep:b", model="m1")
    # 注意：组内文件名不重复；建议 keep=b
    ok, msg = DD.adopt_suggestion(db, g2, sug_b, str(r2))
    check("采用成功文案准确",
          ok is True and msg == "已采用：保留 b.flac，重复标记已更新"
                               "（未移动任何文件）", msg)
    dec = DD.load_decision(db, gk2)
    check("决策 payload v2 字段齐全",
          dec and dec["version"] == 2 and dec["decision"] == "adopted"
          and dec["override_keep_rel"] == "b.flac"
          and dec["keep_filename"] == "b.flac"
          and len(dec["history"]) == 1
          and dec["suggestion_key"] == "dupkeep:b"
          and dec["model"] == "m1"
          and dec["confidence"] == 0.91
          and dec["reason"] == "DR 更高"
          and dec["decided_at"], str(dec))
    h0 = dec["history"][0]
    check("history 首项为旧 none 状态且带 9 字段快照",
          h0["decision"] == "none" and h0["override_keep_rel"] == ""
          and h0["keep_filename"] == ""
          and h0["marks_snapshot"] == snapshot_before)
    check("顶层 marks_snapshot 与本次压入快照相同",
          dec["marks_snapshot"] == h0["marks_snapshot"])
    check("active_override 生效，apply_overrides 套用 keep",
          DD.active_override(db, gk2) == "b.flac")
    g2_new = _group([a, b, c], "组二")
    applied = DD.apply_overrides(db, [g2_new])
    check("apply_overrides 返回 1 且 group.keep 为 b",
          applied == 1 and g2_new.keep is b
          and g2_new.keep_override is b)
    now_rows = db.list_marks_by_group(
        gk2, KIND_DUPLICATE, ["a.flac", "b.flac", "c.flac"])
    by_rel = {r["rel_path"]: r for r in now_rows}
    check("新保留项 b 的旧标记删除；只剩 a/c 两条",
          set(by_rel) == {"a.flac", "c.flac"}
          and all(r["group_key"] == gk2 for r in now_rows))
    check("新 clear 成员 a 新建 pending，created 由事务填",
          by_rel["a.flac"]["status"] == "pending"
          and by_rel["a.flac"]["created"] != ""
          and by_rel["a.flac"]["decided_at"] == ""
          and "b.flac" in by_rel["a.flac"]["reason"]
          and "b.flac" in by_rel["a.flac"]["suggestion"])
    check("保留项变化后 c 刷新理由但保留 ignored/created/decided_at",
          by_rel["c.flac"]["status"] == STATUS_IGNORED
          and by_rel["c.flac"]["decided_at"] == "2026-12-20 10:06:00"
          and by_rel["c.flac"]["created"] == rows0["c.flac"]["created"]
          and "b.flac" in by_rel["c.flac"]["reason"]
          and "b.flac" in by_rel["c.flac"]["suggestion"])
    check("旧 group_key 行被清理",
          not any(r["group_key"] == "old_key_1" for r in now_rows))
    check("采用生成 decide 批次并写账本，不写 journal/.bak",
          len(db.list_batches()) == 1
          and db.list_batches()[0]["kind"] == "decide"
          and len(db.list_decisions(
              batch_id=db.list_batches()[0]["id"])) == 1
          and db.conn.execute("SELECT COUNT(*) FROM journal")
          .fetchone()[0] == 0
          and not list(r2.glob("**/*.bak")))

    # 幂等采用
    dec_before = json.dumps(dec, sort_keys=True, ensure_ascii=False)
    marks_before_idem = _marks_full(db)
    ok, msg = DD.adopt_suggestion(db, g2_new, sug_b, str(r2))
    check("重复采用幂等：返回提示、不写库、不压 history",
          ok is True and msg == "已是该组保留项，无需重复采用"
          and json.dumps(DD.load_decision(db, gk2), sort_keys=True,
                         ensure_ascii=False) == dec_before
          and _marks_full(db) == marks_before_idem
          and len(DD.load_decision(db, gk2)["history"]) == 1, msg)

    print("3. 撤销采用：按快照恢复原人工状态与旧 key 行")
    ok, msg = DD.undo_suggestion(db, gk2)
    check("撤销采用成功文案", ok is True and msg == "已撤销上一步决策", msg)
    dec_u = DD.load_decision(db, gk2)
    check("撤销后回到 none / 空 override / history 空",
          dec_u["decision"] == "none" and dec_u["override_keep_rel"] == ""
          and dec_u["keep_filename"] == "" and dec_u["history"] == []
          and dec_u["marks_snapshot"] == snapshot_before
          and DD.active_override(db, gk2) == "")
    restored = _snap(db.list_marks_by_group(
        gk2, KIND_DUPLICATE, ["a.flac", "b.flac", "c.flac"]))
    check("marks 按 9 字段原样恢复（含 keep/ignored、时间与旧 key 行）",
          restored == snapshot_before,
          f"len {len(restored)} vs {len(snapshot_before)}")
    restored_by = {(r["rel_path"], r["group_key"]): r for r in restored}
    check("原有 keep/ignored 记忆未丢",
          restored_by[("b.flac", gk2)]["status"] == STATUS_KEEP
          and restored_by[("c.flac", gk2)]["status"] == STATUS_IGNORED
          and restored_by[("c.flac", gk2)]["decided_at"]
          == "2026-12-20 10:06:00"
          and restored_by[("b.flac", "old_key_1")]["status"]
          == STATUS_IGNORED)
    ok, msg = DD.undo_suggestion(db, gk2)
    check("history 为空再撤销 → 拒绝",
          ok is False and msg == "没有可撤销的决策", msg)

    # 缺快照拒绝（v2.6：直接在 decision_log 写入无快照的采用回执）
    gk_missing = "missing_snap"
    b_missing = db.begin_batch("decide", "缺快照测试", backup=False)
    db.append_decision(
        b_missing, "ai_dupkeep_adopt", gk_missing, "a.flac",
        before={"decision": "none", "override_keep_rel": "",
                "keep_filename": "", "marks_snapshot": None},
        after={"decision": "adopted", "override_keep_rel": "a.flac",
               "keep_filename": "a.flac", "marks_snapshot": None},
        note="测试缺快照")
    db.end_batch(b_missing, "缺快照测试")
    marks_bad_before = _marks_full(db)
    ok, msg = DD.undo_suggestion(db, gk_missing)
    check("当前 adopted 决定缺 marks_snapshot → 拒绝且不改状态",
          ok is False
          and msg == "缺少标记快照，拒绝撤销；请重新运行建议"
          and _marks_full(db) == marks_bad_before
          and DD.load_decision(db, gk_missing)["decision"] == "adopted", msg)

    print("4. 忽略：不改 keep/marks，只改 decision 并压 history")
    r3 = tmp / "c3"
    r3.mkdir()
    a3 = _item(r3, "a.flac", 90.0)
    b3 = _item(r3, "b.flac", 80.0)
    g3 = _group([a3, b3], "组三")
    gk3 = group_key_of(["a.flac", "b.flac"])
    db3 = LibraryDB(str(r3)).open()
    sync_marks(db3, build_marks([a3, b3], str(r3), groups=[g3]))
    sug3, _ = DD.build_suggestion(g3, str(r3), "b.flac", 0.8, "音质更好",
                                  cache_key="dupkeep:g3", model="m3")
    marks3_before = _marks_full(db3)
    ok, msg = DD.ignore_suggestion(db3, gk3, sug3)
    check("忽略成功文案且不改 marks",
          ok is True and msg == "已忽略该组建议（未改动保留项与标记）"
          and _marks_full(db3) == marks3_before, msg)
    dec3 = DD.load_decision(db3, gk3)
    check("忽略后 decision=ignored、override 空、压入旧 none 快照",
          dec3["decision"] == "ignored" and dec3["override_keep_rel"] == ""
          and dec3["keep_filename"] == ""
          and len(dec3["history"]) == 1
          and dec3["history"][0]["decision"] == "none"
          and dec3["history"][0]["marks_snapshot"]
          == _snap(marks3_before)
          and dec3["marks_snapshot"] is None
          and dec3["suggestion_key"] == "dupkeep:g3"
          and dec3["model"] == "m3")
    dec3_before = json.dumps(dec3, sort_keys=True, ensure_ascii=False)
    ok, msg = DD.ignore_suggestion(db3, gk3, sug3)
    check("重复忽略幂等：不加 history、不重写",
          ok is True
          and json.dumps(DD.load_decision(db3, gk3), sort_keys=True,
                         ensure_ascii=False) == dec3_before
          and len(DD.load_decision(db3, gk3)["history"]) == 1, msg)

    print("5. 逐级回退：adopt A → adopt B → undo → undo")
    r4 = tmp / "c4"
    r4.mkdir()
    a4 = _item(r4, "a.flac", 90.0)
    b4 = _item(r4, "b.flac", 80.0)
    c4 = _item(r4, "c.flac", 70.0)
    g4 = _group([a4, b4, c4], "组四")
    gk4 = group_key_of(["a.flac", "b.flac", "c.flac"])
    db4 = LibraryDB(str(r4)).open()
    sync_marks(db4, build_marks([a4, b4, c4], str(r4), groups=[g4]))
    m0 = _snap(db4.list_marks(kind=KIND_DUPLICATE))
    check("初始三条组可生成（实际 2 条 clear 标记）",
          len(m0) == 2)
    sa, _ = DD.build_suggestion(g4, str(r4), "b.flac", 0.7, "选 b",
                                cache_key="dupkeep:A", model="mA")
    okA, msgA = DD.adopt_suggestion(db4, g4, sa, str(r4))
    decA = DD.load_decision(db4, gk4)
    m1 = _snap(db4.list_marks(kind=KIND_DUPLICATE))
    check("采用 A（保留 b）成功",
          okA is True and decA["override_keep_rel"] == "b.flac"
          and len(decA["history"]) == 1)
    sb, _ = DD.build_suggestion(g4, str(r4), "c.flac", 0.95, "选 c",
                                cache_key="dupkeep:B", model="mB")
    okB, msgB = DD.adopt_suggestion(db4, g4, sb, str(r4))
    decB = DD.load_decision(db4, gk4)
    check("采用 B（保留 c）成功，history 两级且每级带快照",
          okB is True and decB["override_keep_rel"] == "c.flac"
          and decB["keep_filename"] == "c.flac"
          and decB["suggestion_key"] == "dupkeep:B"
          and decB["model"] == "mB"
          and len(decB["history"]) == 2
          and decB["history"][0]["decision"] == "none"
          and decB["history"][0]["marks_snapshot"] == m0
          and decB["history"][1]["decision"] == "adopted"
          and decB["history"][1]["override_keep_rel"] == "b.flac"
          and decB["history"][1]["keep_filename"] == "b.flac"
          and decB["history"][1]["marks_snapshot"] == m1
          and decB["marks_snapshot"] == m1)
    okU1, _ = DD.undo_suggestion(db4, gk4)
    decU1 = DD.load_decision(db4, gk4)
    m_after_u1 = _snap(db4.list_marks(kind=KIND_DUPLICATE))
    check("undo 1 回到 A（保留 b）并恢复 A 时标记",
          okU1 is True and decU1["decision"] == "adopted"
          and decU1["override_keep_rel"] == "b.flac"
          and decU1["keep_filename"] == "b.flac"
          and len(decU1["history"]) == 1
          and decU1["marks_snapshot"] == m1
          and m_after_u1 == m1, str(m_after_u1))
    okU2, _ = DD.undo_suggestion(db4, gk4)
    decU2 = DD.load_decision(db4, gk4)
    m_after_u2 = _snap(db4.list_marks(kind=KIND_DUPLICATE))
    check("undo 2 回到 none 并恢复最初标记",
          okU2 is True and decU2["decision"] == "none"
          and decU2["override_keep_rel"] == ""
          and decU2["history"] == []
          and m_after_u2 == m0, str(m_after_u2))

    print("6. 逐级回退：adopt → ignore → undo → undo")
    r5 = tmp / "c5"
    r5.mkdir()
    a5 = _item(r5, "a.flac", 90.0)
    b5 = _item(r5, "b.flac", 80.0)
    c5 = _item(r5, "c.flac", 70.0)
    g5 = _group([a5, b5, c5], "组五")
    gk5 = group_key_of(["a.flac", "b.flac", "c.flac"])
    db5 = LibraryDB(str(r5)).open()
    sync_marks(db5, build_marks([a5, b5, c5], str(r5), groups=[g5]))
    m0_5 = _snap(db5.list_marks(kind=KIND_DUPLICATE))
    s5, _ = DD.build_suggestion(g5, str(r5), "b.flac", 0.8, "选 b",
                                cache_key="dupkeep:5", model="m5")
    ok, _ = DD.adopt_suggestion(db5, g5, s5, str(r5))
    m1_5 = _snap(db5.list_marks(kind=KIND_DUPLICATE))
    top1 = DD.load_decision(db5, gk5)["marks_snapshot"]
    ok_i, _ = DD.ignore_suggestion(db5, gk5, s5)
    dec_i = DD.load_decision(db5, gk5)
    check("采用后忽略：override 保留、marks/top snapshot 不动",
          ok is True and ok_i is True
          and dec_i["decision"] == "ignored"
          and dec_i["override_keep_rel"] == "b.flac"
          and dec_i["marks_snapshot"] == top1
          and len(dec_i["history"]) == 2
          and dec_i["history"][1]["decision"] == "adopted"
          and dec_i["history"][1]["override_keep_rel"] == "b.flac"
          and _snap(db5.list_marks(kind=KIND_DUPLICATE)) == m1_5)
    ok_u1, _ = DD.undo_suggestion(db5, gk5)
    dec_u1 = DD.load_decision(db5, gk5)
    check("undo 忽略 → 仅回退状态，不触碰 marks",
          ok_u1 is True and dec_u1["decision"] == "adopted"
          and dec_u1["override_keep_rel"] == "b.flac"
          and len(dec_u1["history"]) == 1
          and _snap(db5.list_marks(kind=KIND_DUPLICATE)) == m1_5)
    ok_u2, _ = DD.undo_suggestion(db5, gk5)
    dec_u2 = DD.load_decision(db5, gk5)
    check("再 undo 采用 → 恢复最初标记",
          ok_u2 is True and dec_u2["decision"] == "none"
          and _snap(db5.list_marks(kind=KIND_DUPLICATE)) == m0_5)

    print("7. 组变化失效 / apply_overrides 不跨组")
    g4_changed = _group([a4, b4, c4, _item(r4, "d.flac", 60.0)], "组四变")
    gk4b = group_key_of(["a.flac", "b.flac", "c.flac", "d.flac"])
    check("成员变化 → 新 group_key", gk4b != gk4)
    check("旧组 key 决策不影响新组",
          DD.load_decision(db4, gk4b) is None
          and DD.active_override(db4, gk4b) == "")
    g_change = _group([a4, b4, c4, _item(r4, "d.flac", 60.0)], "组四变")
    check("apply_overrides 不应用到新组",
          DD.apply_overrides(db4, [g_change]) == 0
          and g_change.keep_override is None)
    # 用旧建议 K1 对当前新组做复核行 → stale
    old_sug = DD.load_decision(db4, gk4)  # 当前是 none；直接用旧建议字典
    stale_rows = DD.build_review_rows(db4, [sb], [g_change], str(r4))
    check("build_review_rows 组已变化 → stale 不可采用、保留可撤销",
          len(stale_rows) == 1
          and stale_rows[0]["status_key"] == "stale"
          and stale_rows[0]["status"] == "已失效（组已变化）"
          and stale_rows[0]["adoptable"] is False
          and stale_rows[0]["can_undo"] is False, str(stale_rows))
    # 旧组仍有 history 决策时 stale 行可撤销
    db4b = db4
    ok_r, _ = DD.adopt_suggestion(
        db4b, g4, sb, str(r4))
    stale_after = DD.build_review_rows(db4b, [sb], [g_change], str(r4))
    check("旧决策带 history 时 stale 行 can_undo=True",
          ok_r is True and stale_after[0]["status_key"] == "stale"
          and stale_after[0]["can_undo"] is True
          and stale_after[0]["current_keep"] == "c.flac",
          str(stale_after))

    print("8. 组合事务回滚（注入 decision_log 写入异常）")
    r6 = tmp / "c6"
    r6.mkdir()
    a6 = _item(r6, "a.flac", 90.0)
    b6 = _item(r6, "b.flac", 80.0)
    g6 = _group([a6, b6], "组六")
    gk6 = group_key_of(["a.flac", "b.flac"])
    db6 = LibraryDB(str(r6)).open()
    sync_marks(db6, build_marks([a6, b6], str(r6), groups=[g6]))
    s6, _ = DD.build_suggestion(g6, str(r6), "b.flac", 0.8, "选 b",
                                cache_key="dupkeep:6", model="m6")
    marks6_before = _marks_full(db6)
    orig_insert = LibraryDB._insert_decision_conn

    def boom_insert(self, *args, **kwargs):
        raise sqlite3.OperationalError("注入写账本失败")

    LibraryDB._insert_decision_conn = boom_insert
    try:
        ok, msg = DD.adopt_suggestion(db6, g6, s6, str(r6))
    finally:
        LibraryDB._insert_decision_conn = orig_insert
    check("采用中途失败：返回可读错误且整体回滚",
          ok is False and "采用失败" in msg
          and "注入写账本失败" in msg
          and _marks_full(db6) == marks6_before
          and DD.load_decision(db6, gk6) is None, msg)
    # 正常采用后，撤销时注入失败也必须回滚 marks 恢复
    ok, _ = DD.adopt_suggestion(db6, g6, s6, str(r6))
    marks_post = _marks_full(db6)
    dec_post = json.dumps(DD.load_decision(db6, gk6), sort_keys=True,
                          ensure_ascii=False)
    LibraryDB._insert_decision_conn = boom_insert
    try:
        ok_u, msg_u = DD.undo_suggestion(db6, gk6)
    finally:
        LibraryDB._insert_decision_conn = orig_insert
    check("撤销中途失败：marks 与决策整体回滚",
          ok is True and ok_u is False and "撤销失败" in msg_u
          and _marks_full(db6) == marks_post
          and json.dumps(DD.load_decision(db6, gk6), sort_keys=True,
                         ensure_ascii=False) == dec_post, msg_u)

    print("9. 只读连接失败（PRAGMA query_only=ON）")
    r7 = tmp / "c7"
    r7.mkdir()
    a7 = _item(r7, "a.flac", 90.0)
    b7 = _item(r7, "b.flac", 80.0)
    g7 = _group([a7, b7], "组七")
    gk7 = group_key_of(["a.flac", "b.flac"])
    db7 = LibraryDB(str(r7)).open()
    sync_marks(db7, build_marks([a7, b7], str(r7), groups=[g7]))
    s7, _ = DD.build_suggestion(g7, str(r7), "b.flac", 0.8, "选 b",
                                cache_key="dupkeep:7", model="m7")
    marks7_before = _marks_full(db7)
    db7.conn.execute("PRAGMA query_only=ON")
    ok, msg = DD.adopt_suggestion(db7, g7, s7, str(r7))
    check("只读连接采用失败且状态不变",
          ok is False and "采用失败" in msg
          and _marks_full(db7) == marks7_before
          and DD.load_decision(db7, gk7) is None, msg)
    ok, msg = DD.ignore_suggestion(db7, gk7, s7)
    check("只读连接忽略失败且不写状态",
          ok is False and "忽略失败" in msg
          and DD.load_decision(db7, gk7) is None, msg)
    db7.conn.execute("PRAGMA query_only=OFF")
    ok, _ = DD.adopt_suggestion(db7, g7, s7, str(r7))
    marks7_post = _marks_full(db7)
    dec7_post = json.dumps(DD.load_decision(db7, gk7), sort_keys=True,
                           ensure_ascii=False)
    db7.conn.execute("PRAGMA query_only=ON")
    ok_u, msg_u = DD.undo_suggestion(db7, gk7)
    db7.conn.execute("PRAGMA query_only=OFF")
    check("只读连接撤销失败且状态不变",
          ok is True and ok_u is False and "撤销失败" in msg_u
          and _marks_full(db7) == marks7_post
          and json.dumps(DD.load_decision(db7, gk7), sort_keys=True,
                         ensure_ascii=False) == dec7_post, msg_u)

    print("10. clear_ai_cache 清空全部缓存，不误删账本决策")
    db7.set_ai_cache("q:1", "query", "m", {"a": 1})
    db7.set_ai_cache("q:2", "verdict", "m", {"b": 2})
    dec7_before = json.dumps(DD.load_decision(db7, gk7), sort_keys=True,
                             ensure_ascii=False)
    n = db7.clear_ai_cache()
    check("clear_ai_cache 清空全部 ai_cache 行",
          n == 2 and db7.get_ai_cache("q:1") is None
          and db7.get_ai_cache("q:2") is None)
    check("清缓存后账本决策仍在",
          DD.load_decision(db7, gk7) is not None
          and json.dumps(DD.load_decision(db7, gk7), sort_keys=True,
                         ensure_ascii=False) == dec7_before)
    n2 = db7.clear_ai_cache(include_decisions=True)
    check("include_decisions 兼容参数不再影响账本决策",
          n2 == 0 and DD.load_decision(db7, gk7) is not None)
    db7.close()

    print("11. read_track 只读与损坏抛错")
    r8 = tmp / "c8"
    r8.mkdir()
    miss_root = r8 / "不存在"
    check("库不存在返回 None 且不创建 .soniccheck",
          LibraryDB.read_track(str(miss_root), "a.flac") is None
          and not (miss_root / ".soniccheck").exists())
    db8 = LibraryDB(str(r8)).open()
    check("记录不存在返回 None",
          LibraryDB.read_track(str(r8), "nope.flac") is None)
    db8.upsert_track(
        rel_path="x/s.flac", size=11, mtime=1700000000.0,
        quick_hash="h", engine_version=1, analyze_seconds=30,
        is_fake=False, insufficient=False, score=77.0, fake_reasons=[],
        metrics={"meta": {"filename": "s.flac", "title": "只读"},
                 "cutoffs": {"-60dB": 19800.0}, "dr": 9.5},
        spectrum=b"\x00\x01\x02spectrum")
    row = LibraryDB.read_track(str(r8), "x/s.flac")
    check("返回完整单行（metrics 原始 JSON 字符串 + spectrum bytes）",
          isinstance(row, dict) and row["rel_path"] == "x/s.flac"
          and row["score"] == 77.0
          and row["spectrum"] == b"\x00\x01\x02spectrum"
          and isinstance(row["metrics"], str)
          and json.loads(row["metrics"])["dr"] == 9.5, str(row)[:160])
    # 只读连接不改文件
    db_file = r8 / ".soniccheck" / "library.db"
    before_stat = (db_file.stat().st_size, db_file.stat().st_mtime_ns)
    LibraryDB.read_track(str(r8), "x/s.flac")
    check("read_track 不修改库文件",
          (db_file.stat().st_size, db_file.stat().st_mtime_ns)
          == before_stat)
    db8.close()
    # 损坏库
    r_bad = tmp / "c_bad"
    (r_bad / ".soniccheck").mkdir(parents=True)
    (r_bad / ".soniccheck" / "library.db").write_bytes(b"not a database")
    raised = False
    try:
        LibraryDB.read_track(str(r_bad), "a.flac")
    except sqlite3.Error:
        raised = True
    check("SQLite 损坏 → 抛 sqlite3.Error", raised)

    print("12. 决策路径：decide 批次 backup=False，无 .bak/journal，音频不变")
    r9 = tmp / "c9"
    r9.mkdir()
    a9 = _item(r9, "a.flac", 90.0)
    b9 = _item(r9, "b.flac", 80.0)
    g9 = _group([a9, b9], "组九")
    gk9 = group_key_of(["a.flac", "b.flac"])
    db9 = LibraryDB(str(r9)).open()
    sync_marks(db9, build_marks([a9, b9], str(r9), groups=[g9]))
    s9, _ = DD.build_suggestion(g9, str(r9), "b.flac", 0.8, "选 b",
                                cache_key="dupkeep:9", model="m9")
    snap_files = {p.relative_to(r9).as_posix():
                  (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_size)
                  for p in (a9.filepath, b9.filepath)
                  for p in [Path(p)]}
    calls = []
    orig_begin = db9.begin_batch

    def spy_begin(kind, summary="", backup=True):
        calls.append((kind, backup))
        return orig_begin(kind, summary, backup=backup)

    def boom_backup(*args, **kwargs):
        raise AssertionError("决策路径不得触发全库备份")

    db9.begin_batch = spy_begin
    db9.backup = boom_backup
    ok1, _ = DD.adopt_suggestion(db9, g9, s9, str(r9))
    ok2, _ = DD.ignore_suggestion(db9, gk9, s9)
    ok3, _ = DD.undo_suggestion(db9, gk9)
    ok4, _ = DD.undo_suggestion(db9, gk9)
    files_after = {p.relative_to(r9).as_posix():
                   (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_size)
                   for p in (a9.filepath, b9.filepath)
                   for p in [Path(p)]}
    check("采用/忽略/撤销各开 decide 批次且 backup=False、不调 backup",
          calls == [("decide", False)] * 4 and ok1 and ok2 and ok3 and ok4,
          str(calls))
    batches9 = db9.list_batches()
    check("4 个 decide 批次、无 journal/.bak、音频文件不变",
          len(batches9) == 4
          and all(b["kind"] == "decide" for b in batches9)
          and db9.conn.execute("SELECT COUNT(*) FROM journal")
          .fetchone()[0] == 0
          and not list(r9.glob("**/*.bak"))
          and files_after == snap_files)
    db9.close()

    print("13. build_duplicate_marks 回归与 reconcile_duplicate_group")
    r10 = tmp / "c10"
    r10.mkdir()
    a10 = _item(r10, "a.flac", 90.0)
    b10 = _item(r10, "b.flac", 80.0)
    c10 = _item(r10, "c.flac", 70.0)
    g10 = _group([a10, b10, c10], "组十")
    g10.fp_note = "声纹相似 93%"
    dup_only = build_duplicate_marks(g10, str(r10))
    all_marks = build_marks([a10, b10, c10], str(r10), groups=[g10])
    fields = ("rel_path", "kind", "severity", "reason", "group_key",
              "suggestion", "abs_path", "filename")
    check("build_duplicate_marks 与旧 build_marks 输出字段一致",
          [{f: getattr(m, f) for f in fields} for m in dup_only]
          == [{f: getattr(m, f) for f in fields} for m in all_marks]
          and [m.rel_path for m in dup_only] == ["b.flac", "c.flac"]
          and "声纹相似 93%" in dup_only[0].reason
          and dup_only[0].reason == "与「a.flac」重复（声纹相似 93%）")
    db10 = LibraryDB(str(r10)).open()
    sync_marks(db10, build_marks([a10, b10, c10], str(r10), groups=[g10]))
    old_id = db10.upsert_mark("c.flac", KIND_DUPLICATE, SEV_HIGH,
                              "旧", "oldkey", "旧")
    with db10.conn:
        db10.conn.execute(
            "UPDATE marks SET status=?, decided_at=? WHERE rel_path=?",
            (STATUS_IGNORED, "2026-12-20 11:00:00", "c.flac"))
    gk10 = group_key_of(["a.flac", "b.flac", "c.flac"])
    c_created = next(
        r["created"] for r in db10.list_marks_by_group(
            gk10, KIND_DUPLICATE, ["c.flac"])
        if r["rel_path"] == "c.flac" and r["group_key"] == gk10)
    g10.keep_override = b10
    res = reconcile_duplicate_group(db10, g10, str(r10))
    rows10 = [r for r in db10.list_marks(kind=KIND_DUPLICATE)]
    by_rel10 = {r["rel_path"]: r for r in rows10}
    check("reconcile 返回计数并替换为当前 clear 成员",
          set(res) == {"deleted", "inserted", "updated"}
          and res["updated"] == 1 and res["inserted"] == 2
          and set(by_rel10) == {"a.flac", "c.flac"}, str(res))
    check("reconcile 保留同组同 rel 的 status/created/decided_at",
          by_rel10["c.flac"]["status"] == STATUS_IGNORED
          and by_rel10["c.flac"]["created"] == c_created
          and by_rel10["c.flac"]["decided_at"] == "2026-12-20 11:00:00"
          and by_rel10["a.flac"]["status"] == STATUS_PENDING
          and "b.flac" in by_rel10["a.flac"]["reason"])
    check("reconcile 清理旧 key 行",
          not any(r["group_key"] == "oldkey" for r in rows10))
    # delete_mark_for_key / list_dupkeep_decisions 跳过损坏行
    db10.set_ai_cache(DD.decision_key("ok1"), DD.DECISION_KIND, "m",
                      {"version": 2, "decision": "none"})
    with db10.conn:
        db10.conn.execute(
            "INSERT INTO ai_cache(key,kind,model,payload,created)"
            " VALUES(?,?,?,?,?)",
            (DD.decision_key("corrupt"), DD.DECISION_KIND, "m", "{bad",
             "2026-01-01 00:00:00"))
    listed = db10.list_dupkeep_decisions()
    check("list_dupkeep_decisions 解析 dict 并跳过损坏行",
          [r["key"] for r in listed] == [DD.decision_key("ok1")]
          and listed[0]["payload"]["version"] == 2)
    check("delete_mark_for_key 按三元组删除",
          db10.delete_mark_for_key(
              "a.flac", KIND_DUPLICATE, by_rel10["a.flac"]["group_key"])
          == 1
          and db10.delete_mark_for_key(
              "a.flac", KIND_DUPLICATE, by_rel10["a.flac"]["group_key"])
          == 0)
    db10.close()

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()