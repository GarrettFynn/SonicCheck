#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""undo 命令（Phase 3 Step 3）：按回执批次撤销。

- ``--dry-run``：**只读预览**（``core.write_ops.run_undo(dry_run=True)`` 走只读连接，
  不加锁、不建库、不写任何东西），列出将撤销与将跳过的条目；
- 执行：必须 ``--confirm``（缺失 → ``E_CONFIRM_REQUIRED``=11，零写入）；取写锁后
  调 ``core.receipts.execute_receipt_undo``（经服务层 ``run_undo``）；
- ``--entry <source>:<id>`` 可重复 → 条目级撤销（``source`` ∈ ``journal`` / ``decision``）；
  不给则整批；
- 安全模式开启时**执行被拒绝**（``E_STATE_CONFLICT`` + ``safe_mode_blocks_undo``，
  需显式 ``--safe-mode off``；预览不受限）—— Q-07 已拍板；
- 整批撤销会补齐「已撤销 / 原条目失败 / 不可逆」三类跳过明细（Q-08 已拍板）；
- ``failed > 0`` → ``E_PARTIAL_FAILED``（6），明细放 ``error.details``；只有 skipped → 退出码 0。
"""

_VALID_SOURCES = ("journal", "decision")


def _parse_entries(raw):
    """``--entry`` 列表 → ``[(source, entry_id), ...]``；空 → None（整批）。"""
    from cli.errors import CliError
    out = []
    for token in raw or []:
        text = str(token or "").strip()
        if not text:
            continue
        source, sep, eid = text.partition(":")
        source = source.strip().lower()
        eid = eid.strip()
        if not sep or source not in _VALID_SOURCES or not eid.isdigit():
            raise CliError(
                "E_BAD_ARGS",
                f"--entry 格式应为 <source>:<id>（source ∈ "
                f"{' / '.join(_VALID_SOURCES)}），收到：{text!r}",
                {"entry": text, "valid_sources": list(_VALID_SOURCES)})
        out.append((source, int(eid)))
    return out or None


def _skipped_list(raw) -> list:
    return [
        {"source": str(s.get("source") or ""),
         "entry_id": int(s.get("entry_id") or 0),
         "target": str(s.get("target") or ""),
         "reason": str(s.get("reason") or "")}
        for s in (raw or [])
    ]


def run_undo(ctx, ns) -> dict:
    from cli.commands._write import rel_or_abs, to_cli_error
    from cli.errors import CliError
    from cli.library import validate_root
    from core import write_ops
    from core.plan_store import PlanError

    root = validate_root(ns.dir)
    ctx.add_redact_root(str(root))
    batch_id = getattr(ns, "batch_id", None)
    dry_run = bool(getattr(ns, "dry_run", False))
    confirm = bool(getattr(ns, "confirm", False))
    safe_override = str(getattr(ns, "safe_mode", "auto") or "auto")
    entry_ids = _parse_entries(getattr(ns, "entry", None) or [])
    entry_pairs = [[s, int(i)] for s, i in (entry_ids or [])]

    if not dry_run and not confirm:
        raise CliError(
            "E_CONFIRM_REQUIRED",
            "撤销属于写操作：缺少 --confirm（先 --dry-run 预览）",
            {"batch_id": batch_id, "entry_ids": entry_pairs,
             "hint": "undo <dir> <batch_id> --dry-run 先预览；确认后加 --confirm"})

    try:
        result = write_ops.run_undo(str(root), batch_id, dry_run=dry_run,
                                    entry_ids=entry_ids,
                                    safe_mode_override=safe_override)
    except (write_ops.WriteOpError, PlanError) as exc:
        raise to_cli_error(exc) from exc

    notes = list(result.get("notes") or [])
    if dry_run and confirm:
        notes.append("同时给了 --dry-run 与 --confirm：本次按只读预览执行，未撤销任何条目")

    if dry_run:
        will_undo = []
        for item in result.get("will_undo") or []:
            if str(item.get("source") or "") == "journal":
                will_undo.append({
                    "source": "journal",
                    "entry_id": int(item.get("entry_id") or 0),
                    "src_rel": rel_or_abs(item.get("src"), root),
                    "dst_rel": rel_or_abs(item.get("dst"), root),
                    "action": str(item.get("action") or ""),
                    "reason": str(item.get("reason") or "")})
            else:
                will_undo.append({
                    "source": str(item.get("source") or ""),
                    "entry_id": int(item.get("entry_id") or 0),
                    "kind": str(item.get("kind") or ""),
                    "subject": str(item.get("subject") or ""),
                    "target": str(item.get("target") or "")})
        ctx.log.info("undo --dry-run: root=%s batch=%s will_undo=%d skipped=%d",
                     str(root), result.get("batch_id"), len(will_undo),
                     len(result.get("skipped") or []))
        return {
            "schema": "cli.undo/1.0",
            "root": str(root),
            "batch_id": int(result.get("batch_id") or 0),
            "undo_batch_id": 0,
            "dry_run": True,
            "entry_ids": entry_pairs,
            "kind": str(result.get("kind") or ""),
            "kind_label": str(result.get("kind_label") or ""),
            "total": int(result.get("total") or 0),
            "undoable_count": int(result.get("undoable_count") or 0),
            "undone_count": int(result.get("undone_count") or 0),
            "will_undo": will_undo,
            "skipped": _skipped_list(result.get("skipped")),
            "safe_mode": bool(result.get("safe_mode")),
            "safe_mode_source": str(result.get("safe_mode_source") or ""),
            "notes": notes,
        }

    data = {
        "schema": "cli.undo/1.0",
        "root": str(root),
        "batch_id": int(result.get("batch_id") or 0),
        "undo_batch_id": int(result.get("undo_batch_id") or 0),
        "dry_run": False,
        "entry_ids": entry_pairs,
        "total": int(result.get("total") or 0),
        "ok": int(result.get("ok") or 0),
        "failed": int(result.get("failed") or 0),
        "skipped": _skipped_list(result.get("skipped")),
        "safe_mode": bool(result.get("safe_mode")),
        "safe_mode_source": str(result.get("safe_mode_source") or ""),
        "notes": notes,
    }
    ctx.log.info("undo: root=%s batch=%s undo_batch=%s total=%d ok=%d failed=%d "
                 "skipped=%d", str(root), data["batch_id"],
                 data["undo_batch_id"], data["total"], data["ok"],
                 data["failed"], len(data["skipped"]))
    if data["failed"] > 0:
        raise CliError(
            "E_PARTIAL_FAILED",
            f"批次 {data['batch_id']} 撤销部分失败：成功 {data['ok']} / 失败 "
            f"{data['failed']}（撤销批次 {data['undo_batch_id']} 已记账）",
            {
                "batch_id": data["batch_id"],
                "undo_batch_id": data["undo_batch_id"],
                "total": data["total"],
                "ok": data["ok"],
                "failed": data["failed"],
                "skipped": data["skipped"],
                "entry_ids": entry_pairs,
                "notes": notes,
                "hint": "失败的条目未回退；用 receipts <dir> --batch-id "
                        f"{data['undo_batch_id']} 查看逐条状态",
            })
    return data


__all__ = ["run_undo"]
