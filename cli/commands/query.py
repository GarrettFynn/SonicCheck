#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""query 命令（Phase 1）：查询已扫描结果（只读）。

- 数据源：``<dir>/.soniccheck/library.db``（只读打开，不建任何文件）；
- 过滤：``--verdict``（六态机器键，可重复 / 逗号分隔）、``--verdict-group``
  （两侧聚合：true_side / fake_side，与 --verdict 互斥）、``--min-score`` /
  ``--max-score``、``--mark``（标记 kind）、``--search``（相对路径 / 文件名子串）；
- 排序：``path``（默认）/ ``name`` / ``score_desc`` / ``score_asc``；
- 分页：``--limit``（默认 100）/ ``--offset``，返回 ``next_offset``；
- 未扫描目录（EX-14）：空结果 + warnings，退出码 0；
- 状态库损坏（EX-13）：触发既有自愈（隔离重建）并给 warning，返回空结果，退出码 0。
"""

from core.verdicts import VERDICT_KEYS, verdict_group_of


def _empty_filters(ns) -> dict:
    return {
        "verdict": list(getattr(ns, "verdict", None) or []),
        "verdict_group": getattr(ns, "verdict_group", "") or "",
        "min_score": getattr(ns, "min_score", None),
        "max_score": getattr(ns, "max_score", None),
        "mark": getattr(ns, "mark", "") or "",
        "search": getattr(ns, "search", "") or "",
    }


def _matches(row: dict, filters: dict) -> bool:
    verdicts = filters["verdict"]
    if verdicts and row.get("verdict") not in verdicts:
        return False
    group = filters.get("verdict_group") or ""
    if group and verdict_group_of(str(row.get("verdict") or "")) != group:
        return False
    lo, hi = filters["min_score"], filters["max_score"]
    if lo is not None or hi is not None:
        score = row.get("score")
        if score is None:
            return False
        if lo is not None and score < lo:
            return False
        if hi is not None and score > hi:
            return False
    mark = filters["mark"]
    if mark and not any(m.get("kind") == mark for m in (row.get("marks") or [])):
        return False
    needle = filters["search"].strip().lower()
    if needle:
        hay = f"{row.get('rel_path', '')}\n{row.get('name', '')}".lower()
        if needle not in hay:
            return False
    return True


def _sort_rows(rows: list, sort: str) -> list:
    def _path_key(row):
        return (str(row.get("rel_path") or row.get("name") or "").lower(),
                str(row.get("rel_path") or ""))

    if sort == "name":
        return sorted(rows, key=lambda r: (
            str(r.get("name") or "").lower(), _path_key(r)))
    if sort in ("score_desc", "score_asc"):
        sign = -1.0 if sort == "score_desc" else 1.0

        def _score_key(row):
            score = row.get("score")
            return (score is None, sign * float(score or 0.0), _path_key(row))
        return sorted(rows, key=_score_key)
    return sorted(rows, key=_path_key)


def run_query(ctx, ns) -> dict:
    from cli.errors import CliError
    from cli.library import (connect_readonly, drm_rows_on_disk, fetch_marks,
                             fetch_track_rows, validate_root)
    from cli.rows import count_rows_by_verdict, row_from_db_row

    root = validate_root(ns.dir)
    filters = _empty_filters(ns)
    lo, hi = filters["min_score"], filters["max_score"]
    if lo is not None and hi is not None and lo > hi:
        raise CliError("E_BAD_ARGS",
                       f"--min-score（{lo:g}）不能大于 --max-score（{hi:g}）",
                       {"param": "--min-score", "min_score": lo,
                        "max_score": hi})
    if filters["verdict"] and filters["verdict_group"]:
        raise CliError(
            "E_BAD_ARGS",
            "--verdict 与 --verdict-group 不能同时使用（防止冗余或矛盾过滤）",
            {"param": "--verdict-group", "conflict_with": "--verdict"})
    sort = getattr(ns, "sort", "path") or "path"
    limit = int(getattr(ns, "limit", 100))
    offset = int(getattr(ns, "offset", 0))

    base = {
        "root": str(root),
        "filters": filters,
        "sort": sort,
        "limit": limit,
        "offset": offset,
    }
    conn = connect_readonly(root, ctx)
    if conn is None:
        return dict(base, has_db=False, total_tracks=0, matched=0, returned=0,
                    next_offset=None,
                    verdict_counts={key: 0 for key in VERDICT_KEYS},
                    rows=[])
    try:
        db_rows = fetch_track_rows(conn)
        marks_map = fetch_marks(conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    if not db_rows:
        ctx.warn("状态库存在但没有曲目记录（可能尚未扫描完成）；先运行 scan")

    rows = [row_from_db_row(str(root), db_row,
                            marks=marks_map.get(db_row.get("rel_path") or "", []))
            for db_row in db_rows]
    # DRM 文件不入 tracks：从磁盘补齐，保证与 scan 的 verdict_counts.drm 同口径
    known = {row.get("rel_path") for row in rows}
    rows.extend(drm_rows_on_disk(root, known, marks_map=marks_map))
    rows.sort(key=lambda r: str(r.get("rel_path") or "").lower())
    matched = [row for row in rows if _matches(row, filters)]
    matched = _sort_rows(matched, sort)
    counts = count_rows_by_verdict(matched)
    page = matched[offset:offset + limit]
    next_offset = offset + len(page) if offset + len(page) < len(matched) else None

    ctx.log.info("query: root=%s tracks=%d matched=%d returned=%d",
                 str(root), len(rows), len(matched), len(page))
    return dict(base, has_db=True, total_tracks=len(rows), matched=len(matched),
                returned=len(page), next_offset=next_offset,
                verdict_counts=counts, rows=page)