#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""变更记账与按批次撤销回归（v2.1 批 0）

覆盖：记账、撤销、重做（撤销的撤销）、冲突跳过（绝不覆盖/绝不删除）、
不可逆动作隔离、去重移动不污染缓存键、变更报告导出与撞名不覆盖。
真实文件操作 + SQLite，不需要 ffmpeg。
运行: python tests/test_journal_undo.py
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


def main():
    from core.change_report import batch_stats, export_batch_report
    from core.deduper import CLEAR_DIR_NAME, MoveOp
    from core.journal import (ACTION_COPY, ACTION_MOVE, ACTION_RENAME,
                              ACTION_UNDO, build_undo_plan, execute_undo,
                              record_ops)
    from core.library_db import LibraryDB
    from core.renamer import KIND_AUDIO, RenameOp

    tmp = Path(tempfile.mkdtemp(prefix="journal_"))
    root = tmp / "music"
    root.mkdir()
    db = LibraryDB(str(root)).open()

    print("1. 改名记账 + 缓存键同步")
    a, b = root / "a.flac", root / "a_真无损.flac"
    a.write_bytes(b"x" * 100)
    db.upsert_track(rel_path="a.flac", size=100, mtime=1.0, quick_hash="h",
                    engine_version=1, analyze_seconds=30, is_fake=False,
                    insufficient=False, score=80.0, fake_reasons=[],
                    metrics={"meta": {"filename": "a.flac"}}, spectrum=b"")
    os.rename(a, b)
    bid = db.begin_batch("rename")
    ok_cnt, fail_cnt = record_ops(
        db, bid, ACTION_RENAME,
        [(RenameOp(str(a), str(b), KIND_AUDIO, "真无损"), True, "")])
    db.end_batch(bid, "成功 1 个")
    check("记账成功 1 条、失败 0 条", ok_cnt == 1 and fail_cnt == 0)
    entries = db.journal_of_batch(bid)
    check("journal 记录源与目标",
          entries[0]["src"] == str(a) and entries[0]["dst"] == str(b))
    check("缓存键随改名同步",
          db.get_track("a_真无损.flac") is not None
          and db.get_track("a.flac") is None)

    print("2. 撤销与重做")
    plan, skipped = build_undo_plan(db, bid)
    check("生成 1 条反向操作且无跳过",
          len(plan) == 1 and not skipped
          and plan[0].src == str(b) and plan[0].dst == str(a))
    undo_bid = db.begin_batch("undo")
    ok, fail, _ = execute_undo(db, bid, undo_bid)
    db.end_batch(undo_bid, "撤销")
    check("撤销成功且文件回到原位",
          ok == 1 and fail == 0 and a.exists() and not b.exists())
    undo_entries = db.journal_of_batch(undo_bid)
    check("撤销条目记入历史并指向原条",
          len(undo_entries) == 1 and undo_entries[0]["action"] == ACTION_UNDO
          and undo_entries[0]["undo_of"] == entries[0]["id"])
    check("原批已无可撤销条目", db.undoable_entries(bid) == [])
    check("缓存键随撤销同步回原路径", db.get_track("a.flac") is not None)

    plan2, _ = build_undo_plan(db, undo_bid)
    check("撤销批次本身可再撤销（= 重做）", len(plan2) == 1)
    undo2 = db.begin_batch("undo")
    ok2, _, _ = execute_undo(db, undo_bid, undo2)
    check("重做后文件再次改名",
          ok2 == 1 and b.exists() and not a.exists())

    print("3. 冲突一律跳过（宁漏勿错）")
    d, e = root / "d.flac", root / "e.flac"
    d.write_bytes(b"d" * 50)
    os.rename(d, e)
    bid2 = db.begin_batch("rename")
    record_ops(db, bid2, ACTION_RENAME,
               [(RenameOp(str(d), str(e), KIND_AUDIO, "真无损"), True, "")])
    placeholder = "占位".encode("utf-8") * 20
    d.write_bytes(placeholder)           # 原位置被占用
    plan3, skipped3 = build_undo_plan(db, bid2)
    check("原位置被占用 → 跳过而非覆盖",
          not plan3 and len(skipped3) == 1 and "占用" in skipped3[0][1])
    undo3 = db.begin_batch("undo")
    ok3, fail3, _ = execute_undo(db, bid2, undo3)
    check("冲突项不执行，占位文件原样保留",
          ok3 == 0 and fail3 == 0 and d.exists() and e.exists()
          and d.read_bytes() == placeholder)

    g, h = root / "g.flac", root / "h.flac"
    g.write_bytes(b"g" * 50)
    os.rename(g, h)
    bid3 = db.begin_batch("rename")
    record_ops(db, bid3, ACTION_RENAME,
               [(RenameOp(str(g), str(h), KIND_AUDIO, "真无损"), True, "")])
    h.unlink()                            # 文件已不在记录位置
    plan4, skipped4 = build_undo_plan(db, bid3)
    check("文件已不在 → 跳过并说明",
          not plan4 and len(skipped4) == 1 and "已不在" in skipped4[0][1])

    print("4. 不可逆动作隔离")
    bid4 = db.begin_batch("playlist")
    record_ops(db, bid4, ACTION_COPY,
               [(RenameOp(str(root / "x"), str(root / "out" / "x"),
                          KIND_AUDIO, ""), True, "")])
    check("复制产出不进撤销计划", db.undoable_entries(bid4) == [])

    print("5. 去重移动不污染缓存键")
    c = root / "c.flac"
    c.write_bytes(b"c" * 60)
    db.upsert_track(rel_path="c.flac", size=60, mtime=1.0, quick_hash="h",
                    engine_version=1, analyze_seconds=30, is_fake=False,
                    insufficient=False, score=80.0, fake_reasons=[],
                    metrics={"meta": {"filename": "c.flac"}}, spectrum=b"")
    clear_dir = root / CLEAR_DIR_NAME
    clear_dir.mkdir()
    dst = clear_dir / "c.flac"
    os.rename(c, dst)
    bid5 = db.begin_batch("dedupe")
    record_ops(db, bid5, ACTION_MOVE,
               [(MoveOp(str(c), str(dst), "audio", "组"), True, "")])
    check("_待清除 不参与扫描 → 缓存键保持原路径",
          db.get_track("c.flac") is not None
          and db.get_track(f"{CLEAR_DIR_NAME}/c.flac") is None)

    print("6. 变更报告")
    stats = batch_stats(db, bid)
    check("统计可算", stats["total"] >= 1 and stats["ok"] >= 1)
    rows, path = export_batch_report(db, bid, str(tmp / "report.md"))
    check("MD 报告生成且含批次信息",
          rows >= 1 and Path(path).exists()
          and "变更报告" in Path(path).read_text(encoding="utf-8"))
    rows2, path2 = export_batch_report(db, bid, str(tmp / "report.md"))
    check("撞名不覆盖已有文件",
          path2 != path and Path(path2).exists() and Path(path).exists())
    _, csv_path = export_batch_report(db, bid, str(tmp / "report.csv"))
    check("CSV 报告生成", Path(csv_path).exists()
          and Path(csv_path).read_text(encoding="utf-8-sig").startswith("批次"))
    _, html_path = export_batch_report(db, bid, str(tmp / "report.html"))
    html_text = Path(html_path).read_text(encoding="utf-8")
    check("HTML 报告自包含", "<table>" in html_text and "http" not in html_text)

    db.close()
    print(f"\n✓ 全部 {len(PASS)} 项通过")


if __name__ == '__main__':
    main()
