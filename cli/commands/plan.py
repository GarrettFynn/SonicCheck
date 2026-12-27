#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan 命令（Phase 3 Step 3）：生成写操作计划，**只写计划文件**。

- 二级子命令：``plan rename <dir>`` / ``plan organize <dir>``（``dedupe`` /
  ``tag-write`` 由 ``cli.args`` 直接报 ``E_NOT_IMPLEMENTED``）；
- 计划构建与落盘全部走 ``core.write_ops``（``plan_rename`` / ``plan_organize`` /
  ``create_plan``），本模块只做参数适配、范围过滤与 envelope 组装；
- 范围默认「状态库 ``tracks`` 全部行」；``--verdict`` / ``--rel-path`` / ``--search``
  与 ``query`` 同口径；磁盘上已不存在的文件被排除（否则 apply 必然整批冲突）；
- 未扫描曲库 / 过滤后为空 → **空计划**：``plan_id: null``、不落计划文件、
  warning + 退出码 0（EX-14 口径）；未扫描时额外 warning 提示先 ``scan``（AC-P3-9）；
- 安全模式开启时 ``plan organize`` 直接拒绝（``E_STATE_CONFLICT`` +
  ``safe_mode_blocks_organize``，不生成计划）；
- envelope 里的条目一律给相对曲库根的路径（``src_rel`` / ``dst_rel``）。
"""


def run_plan(ctx, ns) -> dict:
    from cli.commands._write import (item_dict, load_items, rel_or_abs,
                                     skip_dict, to_cli_error)
    from cli.errors import CliError
    from cli.library import validate_root
    from core import write_ops
    from core.organizer import DEFAULT_TEMPLATE
    from core.plan_store import PlanError

    subcommand = str(getattr(ns, "subcommand", "") or "")
    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))

    filters = {
        "verdict": list(getattr(ns, "verdict", None) or []),
        "rel_path": list(getattr(ns, "rel_path", None) or []),
        "search": str(getattr(ns, "search", "") or ""),
    }
    items, scan_stats = load_items(ctx, root, verdicts=filters["verdict"],
                                   rel_paths=filters["rel_path"],
                                   search=filters["search"])
    if not scan_stats.get("has_db"):
        ctx.warn("该曲库尚未扫描（没有状态库）：先运行 scan <dir> 再生成计划；"
                 "本次按空计划处理（exit 0）")
    if scan_stats.get("missing_on_disk"):
        ctx.warn(f"{scan_stats['missing_on_disk']} 个状态库条目在磁盘上已不存在，"
                 "已排除出计划（重新 scan 可同步状态库）")

    try:
        if subcommand == "rename":
            policy = str(getattr(ns, "policy", "") or "quality")
            draft = write_ops.plan_rename(str(root), items, policy=policy)
        elif subcommand == "organize":
            template = str(getattr(ns, "template", "") or DEFAULT_TEMPLATE)
            draft = write_ops.plan_organize(str(root), items, template=template)
        else:
            raise CliError("E_BAD_ARGS", f"plan 子命令未接线：{subcommand!r}",
                           {"command": "plan", "subcommand": subcommand})
        ttl_minutes = int(getattr(ns, "ttl_minutes", 1440) or 1440)
        created = write_ops.create_plan(str(root), draft, ttl_minutes=ttl_minutes)
    except (write_ops.WriteOpError, PlanError) as exc:
        raise to_cli_error(exc) from exc

    record = created.get("record") or {}
    saved = bool(created.get("saved"))
    plan_items = list(draft.get("items") or [])
    skipped = list(draft.get("skipped") or [])
    notes = ["计划只写 <root>/.soniccheck/ai/plans/，未改动任何音频文件",
             f"复核后执行：apply <dir> {record.get('plan_id') or '<plan_id>'} "
             "--confirm（可加 --expect-digest 锁定计划摘要）"]
    if draft.get("safe_mode") and draft.get("kind") == "rename":
        notes.append("安全模式开启：apply 时会复制到 <曲库父>/<曲库名>_安全输出，"
                     "源文件零改动，副本不可自动撤销")
    if skipped:
        notes.append(f"{len(skipped)} 条被跳过（原因见 skipped）")
    if not saved:
        ctx.warn("空计划：没有可执行的条目，未生成计划文件（exit 0）")

    stats = dict(draft.get("stats") or {})
    stats.update({
        "has_db": bool(scan_stats.get("has_db")),
        "scanned": int(scan_stats.get("scanned") or 0),
        "matched": int(scan_stats.get("matched") or 0),
        "missing_on_disk": int(scan_stats.get("missing_on_disk") or 0),
    })

    ctx.log.info("plan %s: root=%s scanned=%d matched=%d total=%d skipped=%d "
                 "saved=%s plan_id=%s", subcommand, str(root),
                 stats["scanned"], stats["matched"], len(plan_items),
                 len(skipped), saved, created.get("plan_id"))
    return {
        "schema": "cli.plan/1.0",
        "root": str(root),
        "subcommand": subcommand,
        "plan_id": created.get("plan_id"),
        "saved": saved,
        "plan_path_rel": rel_or_abs(created.get("path"), root),
        "plan_digest": record.get("plan_digest") or "",
        "kind": draft.get("kind"),
        "params": dict(draft.get("params") or {}),
        "state": record.get("state") if saved else None,
        "created_at": record.get("created_at"),
        "expires_at": record.get("expires_at"),
        "ttl_minutes": record.get("ttl_minutes"),
        "safe_mode": bool(draft.get("safe_mode")),
        "safe_mode_source": str(draft.get("safe_mode_source") or ""),
        "marks_config": dict(draft.get("marks_config") or {}),
        "settings_source": str(draft.get("settings_source") or ""),
        "settings_path": str(draft.get("settings_path") or ""),
        "settings_error": str(draft.get("settings_error") or ""),
        "filters": filters,
        "total": len(plan_items),
        "items": [item_dict(it, root) for it in plan_items],
        "skipped": [skip_dict(s, root) for s in skipped],
        "stats": stats,
        "notes": notes,
    }


__all__ = ["run_plan"]
