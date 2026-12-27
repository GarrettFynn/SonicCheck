#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cancel-plan 命令（Phase 3 Step 3）：把未执行计划置为 ``cancelled``。

- 只改计划文件状态（``core.plan_store.mark_cancelled``），**文件保留**（审计链不丢，
  见设计书 §4 偏差 3）；不动任何音频文件；
- 计划不存在 → ``E_PLAN_NOT_FOUND``（10）；已过期 → ``E_PLAN_EXPIRED``（10）；
  已取消 → ``E_PLAN_CANCELLED``（10）；已执行 / 已作废 → ``E_STATE_CONFLICT``（12）;
  ``plan_id`` 格式非法或文件损坏 → ``E_PLAN_INVALID``（13）。
"""

def run_cancel_plan(ctx, ns) -> dict:
    from cli.commands._write import to_cli_error
    from cli.library import validate_root
    from core import plan_store

    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))
    plan_id = str(getattr(ns, "plan_id", "") or "")
    try:
        record = plan_store.mark_cancelled(str(root), plan_id)
    except plan_store.PlanError as exc:
        raise to_cli_error(exc) from exc

    ctx.log.info("cancel-plan: root=%s plan_id=%s state=%s", str(root),
                 record.get("plan_id"), record.get("state"))
    return {
        "schema": "cli.cancel-plan/1.0",
        "root": str(root),
        "plan_id": record.get("plan_id"),
        "kind": record.get("kind"),
        "state": str(record.get("state") or ""),
        "effective_state": str(record.get("effective_state")
                               or record.get("state") or ""),
        "cancelled_at": record.get("cancelled_at"),
        "plan_digest": record.get("plan_digest"),
        "total": len(record.get("items") or []),
        "notes": ["计划文件保留（state=cancelled），审计链不丢；已取消的计划不可再 apply"],
    }


__all__ = ["run_cancel_plan"]
