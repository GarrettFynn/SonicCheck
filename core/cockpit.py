#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱核心（v2.3.0 C）：健康卡聚合 + 跨库查歌

Qt-free。健康卡直接从每个曲库的 `<曲库根>/.soniccheck/library.db`
只读统计；离线/未扫描/损坏都返回可读状态，绝不创建目录、不改任何库。
跨库查歌走 LibraryDB.read_search（SQL 只写在 library_db.py）。
"""

import os
import sqlite3
import time
from pathlib import Path

from core.library_db import LibraryDB
from core.library_registry import list_libraries, normalize_root
from core.query_filters import (apply_filters, matches, normalize_track_row,
                                resolve_limit)

# v3.0-5：跨库查询每库防御上限（行数 / 耗时）。10k 级库远低于上限；
# 超大/异常库达到上限时返回部分结果并在 meta.limit_notes 明示，不静默。
QUERY_MAX_ROWS_PER_LIB = 50000
QUERY_MAX_MS_PER_LIB = 10000.0


def _key(root: str) -> str:
    return os.path.normcase(normalize_root(root)).casefold()


def inspect_library(root, name: str = "", registered: bool = True,
                    current: bool = False) -> dict:
    """单曲库健康卡（只读）"""
    root_norm = normalize_root(root)
    p = Path(root_norm) if root_norm else None
    label = str(name or "").strip() or (p.name if p else root_norm) or root_norm
    row = {
        "root": root_norm,
        "name": label,
        "registered": bool(registered),
        "current": bool(current),
        "online": False,
        "has_db": False,
        "ok": True,
        "tracks": 0,
        "fake": 0,
        "pending": 0,
        "last_checked": "",
        "status": "离线",
        "error": "",
    }
    if not root_norm or p is None or not p.is_dir():
        return row
    row["online"] = True
    health = LibraryDB.read_health(root_norm)
    row.update({
        "has_db": bool(health.get("has_db")),
        "ok": bool(health.get("ok", True)),
        "tracks": int(health.get("tracks", 0)),
        "fake": int(health.get("fake", 0)),
        "pending": int(health.get("pending", 0)),
        "last_checked": str(health.get("last_checked", "") or ""),
        "error": str(health.get("error", "") or ""),
    })
    if not row["has_db"]:
        row["status"] = "未扫描"
    elif not row["ok"]:
        row["status"] = "读取失败"
    else:
        row["status"] = "在线"
    return row


def collect_cockpit(registry_path=None, extra_roots=None,
                    current_root: str = "") -> list:
    """聚合已登记曲库 + 额外目录（当前选中但未登记的库）的健康卡"""
    cur_key = _key(current_root) if current_root else ""
    rows = []
    seen = set()
    for entry in list_libraries(registry_path):
        root = entry["root"]
        k = _key(root)
        if k in seen:
            continue
        seen.add(k)
        rows.append(inspect_library(
            root, entry.get("name", ""), registered=True,
            current=bool(cur_key and k == cur_key)))
    for root in extra_roots or []:
        if not root:
            continue
        root_norm = normalize_root(root)
        k = _key(root_norm)
        if not root_norm or k in seen:
            continue
        seen.add(k)
        label = f"{Path(root_norm).name or root_norm}（当前）"
        rows.append(inspect_library(
            root_norm, label, registered=False,
            current=bool(not cur_key or k == cur_key)))
    # 在线且已扫描的排前面，离线/未扫描排后面；同组保持登记顺序
    order = {"在线": 0, "未扫描": 1, "读取失败": 2, "离线": 3}
    rows.sort(key=lambda r: order.get(r.get("status", ""), 9))
    return rows


def _collect_targets(registry_path=None, extra_roots=None) -> list:
    """注册表 + 额外当前目录去重后的 (root, name) 列表（保持登记顺序）"""
    targets = []
    seen = set()
    for entry in list_libraries(registry_path):
        root = entry["root"]
        k = _key(root)
        if k in seen:
            continue
        seen.add(k)
        targets.append((root, entry.get("name") or Path(root).name or root))
    for root in extra_roots or []:
        if not root:
            continue
        root_norm = normalize_root(root)
        k = _key(root_norm)
        if not root_norm or k in seen:
            continue
        seen.add(k)
        label = f"{Path(root_norm).name or root_norm}（当前）"
        targets.append((root_norm, label))
    return targets


def classify_library_targets(targets) -> tuple:
    """把 [(root, name)] 分类为 (online, offline, unscanned, errors)。

    - 目录不存在 → offline
    - 目录存在但无状态库 → unscanned（与 searched/online 分开，摘要诚实）
    - 有库但读取失败 → errors
    - 在线且读取成功 → online（含曲目数 tracks）
    """
    online, offline, unscanned, errors = [], [], [], []
    for root, name in targets or []:
        if not root:
            continue
        if not Path(root).is_dir():
            offline.append({"root": root, "name": name})
            continue
        health = LibraryDB.read_health(root)
        if not health.get("has_db"):
            unscanned.append({"root": root, "name": name})
            continue
        if not health.get("ok"):
            errors.append({"root": root, "name": name,
                           "error": health.get("error", "读取失败")})
            continue
        online.append({"root": root, "name": name,
                       "tracks": int(health.get("tracks", 0) or 0)})
    return online, offline, unscanned, errors


def list_query_targets(registry_path=None, extra_roots=None) -> tuple:
    """跨库查询/查重范围分类（只读）。返回 (online, offline, unscanned, errors)。"""
    return classify_library_targets(
        _collect_targets(registry_path, extra_roots))


def query_across_libraries_filtered(filters, registry_path=None,
                                    extra_roots=None, cancel_check=None,
                                    progress_cb=None,
                                    max_rows_per_lib=None,
                                    max_ms_per_lib=None) -> dict:
    """按结构化 filters 只读查询所有在线已扫描曲库（v2.5.0 D-06）。

    返回 {filters, results, searched, offline, unscanned, errors,
          truncated, total_tracks, skipped_bad_json, cancelled,
          partial, limit_notes, limit}。
    每首结果带 library / library_root / rel_path / path 等展示字段；
    单库不追加库名，跨库 keyword 可命中曲库名。绝不建库/写库。

    v3.0-5：逐行流式过滤（不把全部曲目常驻内存）；每库受行数上限
    max_rows_per_lib 与耗时上限 max_ms_per_lib 保护，触发时标 partial
    并写 limit_notes；结果命中上限由 resolve_limit 控制在 1..500。
    """
    f = dict(filters) if isinstance(filters, dict) else {}
    max_rows = (QUERY_MAX_ROWS_PER_LIB if max_rows_per_lib is None
                else int(max_rows_per_lib))
    max_ms = (QUERY_MAX_MS_PER_LIB if max_ms_per_lib is None
              else float(max_ms_per_lib))
    lim = resolve_limit(f, None)
    online, offline, unscanned, errors = list_query_targets(
        registry_path, extra_roots)
    searched = []
    hits = []
    skipped_total = 0
    cancelled = False
    partial = False
    truncated = False
    limit_notes = []
    total_libs = len(online)
    for idx, entry in enumerate(online):
        if cancel_check is not None and cancel_check():
            cancelled = True
            partial = True
            break
        lib_deadline = None
        if max_ms > 0:
            lib_deadline = time.perf_counter() + max_ms / 1000.0
        read_limit = max_rows + 1 if max_rows > 0 else None
        try:
            rows, bad = LibraryDB.read_tracks_for_query(
                entry["root"], limit=read_limit, with_stats=True)
        except sqlite3.Error as exc:
            errors.append({"root": entry["root"], "name": entry["name"],
                           "error": str(exc)})
            continue
        skipped_total += int(bad or 0)
        if max_rows > 0 and len(rows) > max_rows:
            rows = rows[:max_rows]
            partial = True
            limit_notes.append(
                f"{entry['name']} 曲目超过每库上限 {max_rows} 首，"
                f"仅扫描前 {max_rows} 首")
        valid = 0
        lib_hits = 0
        timed_out = False
        if lib_deadline is not None and time.perf_counter() >= lib_deadline:
            timed_out = True
        if not timed_out:
            for row in rows:
                if cancel_check is not None and cancel_check():
                    cancelled = True
                    partial = True
                    break
                if (lib_deadline is not None
                        and time.perf_counter() >= lib_deadline):
                    timed_out = True
                    break
                norm = normalize_track_row(
                    row, entry["root"], entry["name"],
                    include_library_in_keyword=True)
                if norm is None:
                    skipped_total += 1
                    continue
                norm["library"] = entry["name"]
                norm["library_root"] = entry["root"]
                valid += 1
                if not matches(norm, f):
                    continue
                lib_hits += 1
                if len(hits) < lim:
                    hits.append(norm)
                else:
                    truncated = True
        if timed_out:
            partial = True
            limit_notes.append(
                f"{entry['name']} 达到每库耗时上限 {max_ms:g} ms，"
                f"仅扫描前 {valid} 首")
        searched.append({
            "root": entry["root"],
            "name": entry["name"],
            "tracks": valid,
            "hits": lib_hits,
        })
        if progress_cb is not None and total_libs:
            try:
                progress_cb(idx + 1, total_libs)
            except Exception:
                pass
        if cancelled:
            break
    return {
        "filters": f,
        "results": hits,
        "searched": searched,
        "offline": offline,
        "unscanned": unscanned,
        "errors": errors,
        "truncated": bool(truncated),
        "total_tracks": sum(int(s.get("tracks") or 0) for s in searched),
        "skipped_bad_json": skipped_total,
        "cancelled": bool(cancelled),
        "partial": bool(partial),
        "limit_notes": limit_notes,
        "limit": lim,
    }


def query_across_libraries(query: str, registry_path=None, extra_roots=None,
                           limit_per_library: int = 50) -> dict:
    """跨库查歌：返回 {query, results, searched, offline, errors}。

    只读；离线库记入 offline，损坏/打不开记入 errors，不抛异常。
    """
    q = (query or "").strip()
    out = {"query": q, "results": [], "searched": [], "offline": [],
           "errors": []}
    if not q:
        return out
    targets = []
    seen = set()
    for entry in list_libraries(registry_path):
        root = entry["root"]
        k = _key(root)
        if k in seen:
            continue
        seen.add(k)
        targets.append((root, entry.get("name") or Path(root).name or root))
    for root in extra_roots or []:
        if not root:
            continue
        root_norm = normalize_root(root)
        k = _key(root_norm)
        if not root_norm or k in seen:
            continue
        seen.add(k)
        label = f"{Path(root_norm).name or root_norm}（当前）"
        targets.append((root_norm, label))

    for root, name in targets:
        if not Path(root).is_dir():
            out["offline"].append({"root": root, "name": name})
            continue
        health = LibraryDB.read_health(root)
        if not health.get("has_db"):
            out["searched"].append({"root": root, "name": name, "hits": 0})
            continue
        if not health.get("ok"):
            out["errors"].append({"root": root, "name": name,
                                  "error": health.get("error", "读取失败")})
            continue
        try:
            hits = LibraryDB.read_search(
                root, q, limit=max(1, int(limit_per_library)))
        except sqlite3.Error as exc:
            out["errors"].append({"root": root, "name": name,
                                  "error": str(exc)})
            continue
        out["searched"].append({"root": root, "name": name,
                                "hits": len(hits)})
        for hit in hits:
            out["results"].append({
                **hit,
                "library": name,
                "library_root": root,
            })
    return out