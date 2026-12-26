#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""duplicates 命令（Phase 2）：只读列出库内重复组与证据。

- 数据源：``<dir>/.soniccheck/library.db``（只读打开，不建 / 不改任何文件）；
- 分组复用 ``core.deduper.find_duplicate_groups``（见 ``cli.dupdetect``），
  声纹 / 全文件哈希线索只读状态库已缓存且当前文件仍匹配的值；
- 过滤：``--min-score``（建议保留项评分下限）、``--include-ignored``
  （默认隐藏已人工处理 keep / ignored 的组）；``--limit`` 截断；
- 未扫描目录（EX-14）：空结果 + warnings，退出码 0；
- 状态库损坏（EX-13）：沿用只读自愈 + warning，空结果，退出码 0。
"""


def _empty_cache_stats() -> dict:
    return {"tracks": 0, "with_fingerprint": 0, "with_hash": 0}


def _keep_row(group: dict):
    for row in group.get("members") or []:
        if row.get("role") == "keep":
            return row
    return None


def run_duplicates(ctx, ns) -> dict:
    from cli.dupdetect import discover_duplicates
    from cli.library import connect_readonly, validate_root

    root = validate_root(ns.dir)
    min_score = getattr(ns, "min_score", None)
    limit = int(getattr(ns, "limit", 50))
    include_ignored = bool(getattr(ns, "include_ignored", False))
    base = {
        "schema": "cli.duplicates/1.0",
        "root": str(root),
        "filters": {"min_score": min_score,
                    "include_ignored": include_ignored},
        "limit": limit,
    }
    conn = connect_readonly(root, ctx)
    if conn is None:
        return dict(base, has_db=False, total_tracks=0, total_groups=0,
                    filtered_groups=0, returned=0, truncated=False,
                    cache=_empty_cache_stats(), groups=[])
    try:
        found = discover_duplicates(root, conn)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    if not found["total_tracks"]:
        ctx.warn("状态库存在但没有曲目记录（可能尚未扫描完成）；先运行 scan")

    discovered = found["groups"]
    total_groups = len(discovered)
    filtered = []
    for group in discovered:
        if not include_ignored and group.get("decided"):
            continue
        if min_score is not None:
            keep = _keep_row(group)
            score = keep.get("score") if keep else None
            if score is None or float(score) < float(min_score):
                continue
        filtered.append(group)
    page = filtered[:limit]
    cache = {"tracks": found["total_tracks"],
             "with_fingerprint": found["stats"].get("with_fingerprint", 0),
             "with_hash": found["stats"].get("with_hash", 0)}
    ctx.log.info("duplicates: root=%s tracks=%d groups=%d filtered=%d returned=%d",
                 str(root), found["total_tracks"], total_groups,
                 len(filtered), len(page))
    return dict(base, has_db=True, total_tracks=found["total_tracks"],
                total_groups=total_groups, filtered_groups=len(filtered),
                fp_groups=found.get("fp_groups", 0),
                returned=len(page), truncated=len(filtered) > len(page),
                cache=cache, groups=page)