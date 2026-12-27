#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""show-plan 命令（Phase 3 Step 3）：查看单个计划详情，**只读**。

- 数据源：``core.plan_store.load_plan``（读文件 + 结构 / 摘要校验）；
- 计划不存在 → ``E_PLAN_NOT_FOUND``（10）；``plan_id`` 格式非法 / 文件损坏 / schema 不符 /
  摘要对不上 → ``E_PLAN_INVALID``（13）；
- 已过期 / 已取消 / 已执行 / 已作废的计划**照常展示**（只读命令不因状态报错），
  用 ``effective_state`` + warning 说明；
- 影响清单按 ``--items-limit`` 截断（``total`` 始终给全量）；条目一律给相对曲库根的路径。
"""

def run_show_plan(ctx, ns) -> dict:
    from cli.commands._write import (conflict_dict, item_dict, rel_or_abs,
                                     skip_dict, to_cli_error)
    from cli.library import validate_root
    from core import plan_store

    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))
    plan_id = str(getattr(ns, "plan_id", "") or "")
    items_limit = int(getattr(ns, "items_limit", 500) or 500)
    try:
        record = plan_store.load_plan(str(root), plan_id)
    except plan_store.PlanError as exc:
        raise to_cli_error(exc) from exc

    items = list(record.get("items") or [])
    shown = items[:items_limit]
    state = str(record.get("state") or "")
    expired = bool(record.get("expired"))
    effective = str(record.get("effective_state") or state)

    notes = ["执行：apply <dir> <plan_id> --confirm"
             "（可加 --expect-digest <plan_digest> 锁定这份计划）",
             "items / skipped / conflicts 给的是相对曲库根的路径；"
             "执行以计划文件内的绝对路径为准"]
    if expired:
        ctx.warn(f"计划已过期（expires_at={record.get('expires_at')}）："
                 "apply / cancel-plan 会报 E_PLAN_EXPIRED（10），请重新 plan")
    elif state == plan_store.STATE_APPLIED:
        ctx.warn(f"计划已执行（batch_id={record.get('batch_id')}）："
                 "不可再次 apply；撤销请用 undo <dir> <batch_id>")
    elif state == plan_store.STATE_CANCELLED:
        ctx.warn("计划已取消：不可 apply（文件保留供审计）")
    elif state == plan_store.STATE_CONFLICT:
        ctx.warn("计划已作废（apply 前置校验冲突）：请重新 plan")

    ctx.log.info("show-plan: root=%s plan_id=%s state=%s total=%d shown=%d",
                 str(root), plan_id, effective, len(items), len(shown))
    return {
        "schema": "cli.show-plan/1.0",
        "root": str(root),
        "plan_id": record.get("plan_id"),
        "plan_path_rel": rel_or_abs(
            str(plan_store.plans_dir(str(root)) / f"{plan_id}.json"), root),
        "plan_digest": record.get("plan_digest"),
        "kind": record.get("kind"),
        "params": dict(record.get("params") or {}),
        "state": state,
        "effective_state": effective,
        "expired": expired,
        "created_at": record.get("created_at"),
        "expires_at": record.get("expires_at"),
        "ttl_minutes": record.get("ttl_minutes"),
        "safe_mode": bool(record.get("safe_mode")),
        "safe_mode_source": str(record.get("safe_mode_source") or ""),
        "marks_config": dict(record.get("marks_config") or {}),
        "total": len(items),
        "items_limit": items_limit,
        "items_returned": len(shown),
        "items_truncated": len(items) > len(shown),
        "items": [item_dict(it, root) for it in shown],
        "skipped": [skip_dict(s, root) for s in record.get("skipped") or []],
        "stats": dict(record.get("stats") or {}),
        "batch_id": record.get("batch_id"),
        "applied_at": record.get("applied_at"),
        "cancelled_at": record.get("cancelled_at"),
        "conflict_at": record.get("conflict_at"),
        "conflicts": [conflict_dict(c, root) for c in record.get("conflicts") or []],
        "notes": notes,
    }


__all__ = ["run_show_plan"]
