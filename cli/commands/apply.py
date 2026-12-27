#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""apply 命令（Phase 3 Step 3）：校验计划后执行写操作。

零写入顺序与门禁全部在 ``core.write_ops.run_apply``（设计书 §3.6）：
设置 → 读计划 + 状态闸门 → ``--confirm`` / ``--expect-digest`` → 取写锁 →
指纹全量校验 → 开状态库（整库 ``.bak``）→ 执行 → 记账 → 放锁 → 计划置 ``applied``。

本模块只做三件事：

1. 参数适配与曲库根校验（``validate_root``，路径类错误一律 13）；
2. 把服务层结果整理成 ``cli.apply/1.0``（失败条目给相对路径）；
3. ``failed > 0`` → ``E_PARTIAL_FAILED``（6）：``data`` 为 null，失败清单 /
   ``batch_id`` / ``undo_hint`` 全部放 ``error.details``（EX-16 口径，
   已执行的部分**不会**回滚，AI 必须读 ``batch_id`` 再决定是否 ``undo``）。
"""

def run_apply(ctx, ns) -> dict:
    from cli.commands._write import rel_or_abs, to_cli_error
    from cli.errors import CliError
    from cli.library import validate_root
    from core import write_ops
    from core.plan_store import PlanError

    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))
    plan_id = str(getattr(ns, "plan_id", "") or "")
    confirm = bool(getattr(ns, "confirm", False))
    expect_digest = str(getattr(ns, "expect_digest", "") or "")
    safe_override = str(getattr(ns, "safe_mode", "auto") or "auto")

    try:
        result = write_ops.run_apply(str(root), plan_id, confirm=confirm,
                                     expect_digest=expect_digest,
                                     safe_mode_override=safe_override)
    except (write_ops.WriteOpError, PlanError) as exc:
        raise to_cli_error(exc) from exc

    failed_items = [
        {"src_rel": rel_or_abs(f.get("src"), root),
         "dst_rel": rel_or_abs(f.get("dst"), root),
         "error": str(f.get("error") or "")}
        for f in (result.get("failed_items") or [])
    ]
    data = {
        "schema": "cli.apply/1.0",
        "root": str(root),
        "plan_id": result.get("plan_id"),
        "plan_state": result.get("plan_state"),
        "kind": result.get("kind"),
        "batch_id": int(result.get("batch_id") or 0),
        "journal_action": str(result.get("journal_action") or ""),
        "total": int(result.get("total") or 0),
        "applied": int(result.get("applied") or 0),
        "failed": int(result.get("failed") or 0),
        "failed_items": failed_items,
        "failed_truncated": bool(result.get("failed_truncated")),
        "reversible": bool(result.get("reversible")),
        "db_backup": bool(result.get("db_backup", True)),
        "safe_mode": bool(result.get("safe_mode")),
        "safe_mode_source": str(result.get("safe_mode_source") or ""),
        "safe_root": str(result.get("safe_root") or ""),
        "undo_hint": str(result.get("undo_hint") or ""),
        "notes": list(result.get("notes") or []),
    }
    if result.get("journal_error"):
        data["journal_error"] = str(result["journal_error"])

    ctx.log.info("apply: root=%s plan_id=%s batch=%s total=%d applied=%d "
                 "failed=%d safe_mode=%s", str(root), plan_id, data["batch_id"],
                 data["total"], data["applied"], data["failed"],
                 data["safe_mode"])

    if data["failed"] > 0:
        raise CliError(
            "E_PARTIAL_FAILED",
            f"计划 {plan_id} 部分失败：成功 {data['applied']} / 失败 "
            f"{data['failed']}（批次 {data['batch_id']} 已记账，已成功的条目不会回滚）",
            {
                "plan_id": data["plan_id"],
                "plan_state": data["plan_state"],
                "kind": data["kind"],
                "batch_id": data["batch_id"],
                "journal_action": data["journal_action"],
                "total": data["total"],
                "applied": data["applied"],
                "failed": data["failed"],
                "failed_items": failed_items,
                "failed_truncated": data["failed_truncated"],
                "reversible": data["reversible"],
                "db_backup": data["db_backup"],
                "safe_mode": data["safe_mode"],
                "safe_root": data["safe_root"],
                "undo_hint": data["undo_hint"],
                "notes": data["notes"],
                "hint": "已成功的条目已落盘；如需回退用 undo <dir> "
                        f"{data['batch_id']} --confirm（先 --dry-run 预览）",
            })
    return data


__all__ = ["run_apply"]
