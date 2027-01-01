#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 3 写命令共用的 CLI 侧适配（Qt-free，不含任何文件动作）。

职责只有三件：

1. ``to_cli_error``：把 core 的 ``WriteOpError`` / ``PlanError`` 映射成 ``CliError``
   （退出码与 ``retryable`` 一律由 ``cli.errors.ERROR_SPECS`` 决定）；
2. 路径展示：计划条目 / 跳过项 / 冲突项在 envelope 里一律给**相对曲库根**的路径
   （``src_rel`` / ``dst_rel`` / ``path_rel``），越出曲库根才保留绝对路径——计划文件
   本身必须留绝对路径才能执行，stdout 则默认不泄漏用户目录；
3. ``load_items``：状态库 ``tracks`` 行 → 计划构建原语能吃的 ``ResultItem``，
   支持六态 / 相对路径 / 子串三类范围过滤，并**剔除磁盘上已不存在的文件**
   （否则计划在 apply 的指纹校验阶段必然整批冲突）。

写动作本身一律走 ``core.write_ops``（Step 2 服务层），这里不碰任何文件。
"""

import os
from pathlib import Path


def to_cli_error(exc):
    """core 异常 → ``CliError``（未注册的 code 兜底为 ``E_INTERNAL``）。"""
    from cli.errors import ERROR_SPECS, CliError
    if isinstance(exc, CliError):
        return exc
    code = str(getattr(exc, "code", "") or "E_INTERNAL")
    if code not in ERROR_SPECS:
        code = "E_INTERNAL"
    message = str(getattr(exc, "message", "") or exc)
    details = dict(getattr(exc, "details", None) or {})
    return CliError(code, message, details)


def rel_or_abs(path, root) -> str:
    """绝对路径 → 相对曲库根的展示路径；越出根 / 根本身为空时原样返回。"""
    text = str(path or "")
    if not text:
        return ""
    try:
        return str(Path(text).relative_to(Path(str(root))))
    except ValueError:
        return text


def item_dict(item, root) -> dict:
    """计划条目（``{src, dst, kind, reason, src_size, src_mtime}``）→ envelope 条目。"""
    item = item or {}
    return {
        "src_rel": rel_or_abs(item.get("src"), root),
        "dst_rel": rel_or_abs(item.get("dst"), root),
        "kind": str(item.get("kind") or ""),
        "reason": str(item.get("reason") or ""),
        "src_size": item.get("src_size"),
        "src_mtime": item.get("src_mtime"),
    }


def skip_dict(skip, root) -> dict:
    """跳过项（``{path, why}``）→ envelope 条目（``path_rel`` + ``why``）。"""
    skip = skip or {}
    return {
        "path_rel": rel_or_abs(skip.get("path") or skip.get("target"), root),
        "why": str(skip.get("why") or skip.get("reason") or ""),
    }


def conflict_dict(conflict, root) -> dict:
    """apply 前置校验冲突项 → envelope 条目（路径转相对，保留 expected / actual）。"""
    conflict = conflict or {}
    out = {
        "kind": str(conflict.get("kind") or ""),
        "path_rel": rel_or_abs(conflict.get("path"), root),
    }
    if conflict.get("dst"):
        out["dst_rel"] = rel_or_abs(conflict.get("dst"), root)
    for key in ("expected", "actual", "note"):
        if conflict.get(key) not in (None, ""):
            out[key] = conflict.get(key)
    return out


def _norm_rel(text) -> str:
    return str(text or "").strip().replace("/", "\\").rstrip("\\").lower()


def _rel_match(rel_path: str, prefixes) -> bool:
    target = _norm_rel(rel_path)
    for raw in prefixes:
        prefix = _norm_rel(raw)
        if not prefix:
            continue
        if target == prefix or target.startswith(prefix + "\\"):
            return True
    return False


def item_matches_filters(item, rel_path: str, *, verdicts=None,
                         verdict_group: str = "", rel_paths=None,
                         search: str = "") -> bool:
    """范围过滤的统一谓词（``--verdict`` / ``--verdict-group`` / ``--rel-path`` / ``--search``）。

    ``load_items`` 与 ``plan dedupe`` 共用同一份口径：六态用 ``verdict_key``，
    两侧聚合用 ``verdict_group_of``（只认 done 四态键，error / drm / 过渡态 /
    unknown 不属任一组）；相对路径支持精确匹配或目录前缀，子串不区分大小写
    （相对路径 + 文件名）。
    """
    from core.verdicts import verdict_group_of, verdict_key

    prefixes = [p for p in (rel_paths or []) if str(p).strip()]
    if prefixes and not _rel_match(rel_path, prefixes):
        return False
    needle = str(search or "").strip().lower()
    if needle and needle not in f"{rel_path}\n{os.path.basename(rel_path)}".lower():
        return False
    wanted = {str(v) for v in (verdicts or [])}
    group = str(verdict_group or "")
    if wanted or group:
        key = verdict_key(item)
        if wanted and key not in wanted:
            return False
        if group and verdict_group_of(key) != group:
            return False
    return True


def load_items(ctx, root, *, verdicts=None, verdict_group: str = "",
               rel_paths=None, search=""):
    """状态库 ``tracks`` → 计划构建用的 ``ResultItem`` 列表。

    返回 ``(items, stats)``：``stats`` 记 ``has_db`` / ``scanned`` / ``matched`` /
    ``missing_on_disk``。范围过滤口径与 ``query`` 一致（``--verdict`` 机器键、
    ``--verdict-group`` 两侧聚合、``--search`` 相对路径 / 文件名子串）；
    ``--rel-path`` 支持精确路径或目录前缀。

    状态库不存在（未扫描）时返回空列表 + ``has_db=False``，由调用方按
    「空计划 + warning + exit 0」处理（EX-14 口径）。
    """
    from cli.library import connect_readonly, fetch_track_rows
    from core.incremental import item_from_cache
    from core.library_db import to_abs

    root_str = str(root)
    conn = connect_readonly(root, ctx)
    if conn is None:
        return [], {"has_db": False, "scanned": 0, "matched": 0,
                    "missing_on_disk": 0}
    try:
        db_rows = fetch_track_rows(conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 —— 只读连接关闭失败不影响结果
            pass

    items = []
    missing = 0
    for row in db_rows:
        rel = str(row.get("rel_path") or "")
        if not rel:
            continue
        abs_path = to_abs(root_str, rel)
        if not os.path.isfile(abs_path):
            missing += 1
            continue
        item = item_from_cache(abs_path, row)
        if not item_matches_filters(item, rel, verdicts=verdicts,
                                    verdict_group=verdict_group,
                                    rel_paths=rel_paths, search=search):
            continue
        items.append(item)

    stats = {"has_db": True, "scanned": len(db_rows), "matched": len(items),
             "missing_on_disk": missing}
    return items, stats


__all__ = ["to_cli_error", "rel_or_abs", "item_dict", "skip_dict",
           "conflict_dict", "item_matches_filters", "load_items"]
