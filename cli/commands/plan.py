#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan 命令（Phase 3 Step 3 → v3.2.1 BL-005）：生成写操作计划，**只写计划文件**。

- 二级子命令：``plan rename <dir>`` / ``plan organize <dir>`` /
  ``plan dedupe <dir>`` / ``plan tag-write <dir> --edits-json <文件>``；
- 计划构建与落盘全部走 ``core.write_ops``（``plan_rename`` / ``plan_organize`` /
  ``plan_dedupe`` / ``plan_tag_write`` / ``create_plan``），本模块只做参数适配、
  范围过滤与 envelope 组装；
- rename / organize 的范围默认「状态库 ``tracks`` 全部行」；``--verdict`` /
  ``--verdict-group`` / ``--rel-path`` / ``--search`` 与 ``query`` 同口径
  （``--verdict`` 与 ``--verdict-group`` 互斥，同给报 E_BAD_ARGS）；磁盘上已不存在的文件被排除；
- dedupe：重复组与只读 ``duplicates`` 命令**同源**（``cli.dupdetect.discover_dup_groups``），
  已人工决定 keep / ignored 的组不纳入；范围三件套只筛**被清除的候选文件**
  （保留项永远不动）；保留项文件缺失的组整组跳过（不猜）；
- tag-write：范围由 ``--edits-json`` 的编辑清单决定（``cli.tag_edits``），
  不依赖状态库；省略的字段保持原值；
- 未扫描曲库（rename / organize / dedupe）或过滤后为空 → **空计划**：
  ``plan_id: null``、不落计划文件、warning + 退出码 0（EX-14 口径）；
- 安全模式开启时 organize / dedupe / tag-write 直接拒绝（``E_STATE_CONFLICT`` +
  ``safe_mode_blocks_*``，不生成计划）；
- envelope 里的条目一律给相对曲库根的路径（``src_rel`` / ``dst_rel``）。
"""

import os


def _dedupe_draft(ctx, root, filters):
    """dedupe 子命令：同源重复组 → 排除已人工决定的组 → 范围过滤 → 草稿。

    返回 ``(draft, stats)``；安全模式拒绝由 ``write_ops.plan_dedupe`` 抛出
    （空组也拒绝，与 organize 同口径）。
    """
    from cli.commands._write import item_matches_filters
    from cli.dupdetect import discover_dup_groups
    from cli.library import (connect_readonly, fetch_duplicate_decisions,
                             is_decided_state)
    from core import write_ops
    from core.deduper import DupGroup
    from core.library_db import to_rel
    from core.marks import group_key_of

    root_str = str(root)
    conn = connect_readonly(root, ctx)
    if conn is None:
        draft = write_ops.plan_dedupe(root_str, [])
        return draft, {"has_db": False, "scanned": 0, "matched": 0,
                       "missing_on_disk": 0, "groups_total": 0,
                       "groups_planned": 0, "skipped_decided": 0,
                       "skipped_missing_keep": 0, "skipped_no_candidate": 0}
    try:
        found = discover_dup_groups(root, conn)
        decisions = fetch_duplicate_decisions(conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 —— 只读连接关闭失败不影响结果
            pass

    picked, skipped_decided = [], 0
    skipped_missing_keep = skipped_no_candidate = 0
    for g in found["groups"]:
        rels = [to_rel(root_str, it.filepath) for it in g.items]
        if is_decided_state(decisions.get(group_key_of(rels), "none")):
            skipped_decided += 1
            continue
        keep = g.keep
        if keep is None or not os.path.isfile(keep.filepath):
            skipped_missing_keep += 1
            continue
        members = [keep]
        for it in g.clear:
            if not os.path.isfile(it.filepath):
                continue
            rel = to_rel(root_str, it.filepath)
            if item_matches_filters(it, rel, verdicts=filters["verdict"],
                                    verdict_group=filters.get(
                                        "verdict_group", ""),
                                    rel_paths=filters["rel_path"],
                                    search=filters["search"]):
                members.append(it)
        if len(members) < 2:
            skipped_no_candidate += 1
            continue
        picked.append(DupGroup(label=g.label, items=members,
                               keep_override=keep, fp_note=g.fp_note))

    draft = write_ops.plan_dedupe(root_str, picked)
    stats = {"has_db": True, "scanned": int(found["total_tracks"]),
             "matched": len(draft.get("items") or []), "missing_on_disk": 0,
             "groups_total": len(found["groups"]),
             "groups_planned": len(picked), "skipped_decided": skipped_decided,
             "skipped_missing_keep": skipped_missing_keep,
             "skipped_no_candidate": skipped_no_candidate}
    return draft, stats


def _tag_write_draft(root, ns):
    """tag-write 子命令：读 --edits-json → 计划草稿（不依赖状态库）。

    ``has_db`` 如实反映状态库是否存在（tag-write 不读它；未扫描曲库照常出计划）。
    """
    from cli.library import db_path
    from cli.tag_edits import load_tag_edits
    from core import write_ops

    edits = load_tag_edits(str(getattr(ns, "edits_json", "") or ""), root)
    draft = write_ops.plan_tag_write(str(root), edits)
    stats = {"has_db": db_path(root).is_file(), "scanned": len(edits),
             "matched": len(draft.get("items") or []), "missing_on_disk": 0,
             "edits": len(edits)}
    return draft, stats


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
        "verdict_group": str(getattr(ns, "verdict_group", "") or ""),
        "rel_path": list(getattr(ns, "rel_path", None) or []),
        "search": str(getattr(ns, "search", "") or ""),
    }
    ttl_minutes = int(getattr(ns, "ttl_minutes", 1440) or 1440)
    if filters["verdict"] and filters["verdict_group"]:
        raise CliError(
            "E_BAD_ARGS",
            "--verdict 与 --verdict-group 不能同时使用（防止冗余或矛盾过滤）",
            {"param": "--verdict-group", "conflict_with": "--verdict"})

    try:
        if subcommand == "dedupe":
            draft, stats_extra = _dedupe_draft(ctx, root, filters)
            scan_stats = {"has_db": bool(stats_extra.get("has_db")),
                          "scanned": int(stats_extra.get("scanned") or 0),
                          "matched": int(stats_extra.get("matched") or 0),
                          "missing_on_disk": 0}
            if not scan_stats["has_db"]:
                ctx.warn("该曲库尚未扫描（没有状态库）：先运行 scan <dir> 再生成计划；"
                         "本次按空计划处理（exit 0）")
        elif subcommand == "tag-write":
            draft, stats_extra = _tag_write_draft(root, ns)
            scan_stats = {"has_db": bool(stats_extra.get("has_db")),
                          "scanned": int(stats_extra.get("scanned") or 0),
                          "matched": int(stats_extra.get("matched") or 0),
                          "missing_on_disk": 0}
        else:
            items, scan_stats = load_items(
                ctx, root, verdicts=filters["verdict"],
                verdict_group=filters["verdict_group"],
                rel_paths=filters["rel_path"], search=filters["search"])
            stats_extra = {}
            if not scan_stats.get("has_db"):
                ctx.warn("该曲库尚未扫描（没有状态库）：先运行 scan <dir> 再生成计划；"
                         "本次按空计划处理（exit 0）")
            if scan_stats.get("missing_on_disk"):
                ctx.warn(f"{scan_stats['missing_on_disk']} 个状态库条目在磁盘上已不存在，"
                         "已排除出计划（重新 scan 可同步状态库）")
            if subcommand == "rename":
                policy = str(getattr(ns, "policy", "") or "quality")
                draft = write_ops.plan_rename(str(root), items, policy=policy)
            elif subcommand == "organize":
                template = str(getattr(ns, "template", "") or DEFAULT_TEMPLATE)
                draft = write_ops.plan_organize(str(root), items, template=template)
            else:
                raise CliError("E_BAD_ARGS", f"plan 子命令未接线：{subcommand!r}",
                               {"command": "plan", "subcommand": subcommand})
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
    if subcommand == "dedupe":
        notes.append("dedupe 只把非保留项移入 <root>/_待清除/（只移动、不删除）；"
                     "保留项不动；已人工决定 keep / ignored 的重复组不纳入计划")
        notes.append("可 undo 撤销；apply 后另写还原清单（GUI「还原清除」用）")
    if subcommand == "tag-write":
        notes.append("tag-write 为原地改写标签：apply 时先备份到 "
                     "<root>/.soniccheck/tag_backups/batch_<id>/，写后读回校验再原子替换；"
                     "可 undo 撤销（备份缺失时拒绝撤销）")
    if draft.get("safe_mode") and draft.get("kind") == "rename":
        notes.append("安全模式开启：apply 时会复制到 <曲库父>/<曲库名>_安全输出，"
                     "源文件零改动，副本不可自动撤销")
    if skipped:
        notes.append(f"{len(skipped)} 条被跳过（原因见 skipped）")
    if not saved:
        ctx.warn("空计划：没有可执行的条目，未生成计划文件（exit 0）")

    stats = dict(draft.get("stats") or {})
    stats.update(stats_extra)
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