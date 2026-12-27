#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plans 命令（Phase 3 Step 3）：列出计划摘要，**只读**。

- 数据源：``<dir>/.soniccheck/ai/plans/*.json``（``core.plan_store.list_plans``）；
- 默认只列「未过期且仍为 ``created``」的计划；``--all`` 连同 ``applied`` /
  ``cancelled`` / ``conflict`` / 已过期一起列；
- 损坏文件以 ``state="invalid"`` + ``error`` 如实列出（不静默丢弃），并占 ``--limit`` 名额；
- 计划目录不存在（未生成过计划）→ 空列表 + 退出码 0。
"""

def run_plans(ctx, ns) -> dict:
    from cli.commands._write import rel_or_abs, to_cli_error
    from cli.library import validate_root
    from core import plan_store

    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))
    limit = int(getattr(ns, "limit", 50) or 50)
    include_terminal = bool(getattr(ns, "all", False))
    try:
        summaries = plan_store.list_plans(str(root),
                                          include_terminal=include_terminal,
                                          limit=limit)
    except plan_store.PlanError as exc:
        raise to_cli_error(exc) from exc

    plans = []
    for summary in summaries:
        item = dict(summary)
        item["path_rel"] = rel_or_abs(item.pop("path", ""), root)
        item.pop("root", None)  # 计划记录的曲库根与本次一致时不重复输出
        plans.append(item)

    notes = ["默认只列未过期且仍为 created 的计划；--all 连同终态与已过期一起列",
             "计划文件在 <root>/.soniccheck/ai/plans/，apply 前用 show-plan 复核"]
    if not plans:
        notes.append("没有符合条件的计划；用 plan rename|organize <dir> 生成")
    ctx.log.info("plans: root=%s all=%s count=%d", str(root), include_terminal,
                 len(plans))
    return {
        "schema": "cli.plans/1.0",
        "root": str(root),
        "limit": limit,
        "include_terminal": include_terminal,
        "count": len(plans),
        "plans": plans,
        "notes": notes,
    }


__all__ = ["run_plans"]
