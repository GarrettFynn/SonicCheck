#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""receipts 命令（Phase 2）：只读查看历史操作回执与批次。

- 数据源：``<dir>/.soniccheck/library.db`` 的 batches / journal / decision_log
  （只读连接挂接到 LibraryDB，不 open / 不 close / 不 checkpoint）；
- 聚合口径复用 ``core.receipts.receipt_detail / list_receipt_batches``；
- 列表模式：``--limit`` 返回批次倒序摘要 + 可撤销状态；
- 明细模式：``--batch-id <id>`` 返回单批次逐条条目与 ``undoable`` 标记
  （安全模式复制类条目 ``reversible=false`` 如实输出）；批次不存在报
  ``E_BATCH_NOT_FOUND``（退出码 10）；
- 未扫描目录（EX-14）：空结果 + warning（明细模式报 ``E_BATCH_NOT_FOUND``）。
"""


def _entry_dict(entry) -> dict:
    ok = bool(entry.ok)
    reversible = bool(entry.reversible)
    undone = bool(entry.undone)
    return {
        "source": entry.source,
        "entry_id": int(entry.entry_id),
        "action": entry.action,
        "label": entry.label,
        "target": entry.target,
        "ok": ok,
        "reversible": reversible,
        "undone": undone,
        "undoable": bool(ok and reversible and not undone),
        "reason": entry.reason or "",
    }


def _batch_dict(detail, *, with_entries: bool = False) -> dict:
    entries = [_entry_dict(e) for e in detail.entries]
    undoable = int(detail.undoable_count)
    out = {
        "batch_id": int(detail.batch_id),
        "kind": detail.kind,
        "kind_label": detail.kind_label,
        "started": detail.started,
        "finished": detail.finished,
        "is_finished": bool(detail.is_finished),
        "summary": detail.summary,
        "entry_count": len(entries),
        "undoable_count": undoable,
        "undone_count": int(detail.undone_count),
        "reversible": bool(undoable > 0),
        "undo_hint": (f"undo {detail.batch_id}（撤销写命令属 Phase 3；"
                      "本命令只读，不改任何文件）") if undoable > 0 else "",
    }
    if with_entries:
        out["entries"] = entries
    return out


def _not_found(batch_id: int, *, has_db: bool) -> Exception:
    from cli.errors import CliError
    return CliError(
        "E_BATCH_NOT_FOUND", f"回执批次 {batch_id} 不存在",
        {"batch_id": int(batch_id), "has_db": bool(has_db),
         "hint": "用 receipts <dir> 查看可用批次 id" if has_db
         else "该曲库尚未扫描（或状态库损坏后已重建），没有历史批次"})


def run_receipts(ctx, ns) -> dict:
    from cli.library import connect_readonly, count_batches, receipt_db, \
        validate_root
    from core.receipts import list_receipt_batches, receipt_detail

    root = validate_root(ns.dir)
    limit = int(getattr(ns, "limit", 20))
    batch_id = getattr(ns, "batch_id", None)
    base = {
        "schema": "cli.receipts/1.0",
        "root": str(root),
    }
    conn = connect_readonly(root, ctx)
    if conn is None:
        if batch_id is not None:
            raise _not_found(batch_id, has_db=False)
        return dict(base, has_db=False, mode="list", limit=limit,
                    total_batches=0, returned=0, truncated=False, batches=[])
    db = receipt_db(conn, root)
    try:
        if batch_id is not None:
            detail = receipt_detail(db, int(batch_id))
            if detail is None:
                raise _not_found(batch_id, has_db=True)
            ctx.log.info("receipts: root=%s batch=%s entries=%d",
                         str(root), batch_id, len(detail.entries))
            return dict(base, has_db=True, mode="detail",
                        batch_id=int(batch_id),
                        batch=_batch_dict(detail, with_entries=True))
        total = count_batches(conn)
        details = list_receipt_batches(db, limit=limit)
        batches = [_batch_dict(d) for d in details]
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    ctx.log.info("receipts: root=%s total=%d returned=%d",
                 str(root), total, len(batches))
    return dict(base, has_db=True, mode="list", limit=limit,
                total_batches=total, returned=len(batches),
                truncated=total > len(batches), batches=batches)