#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱核心（v2.3.0 C）：健康卡聚合 + 跨库查歌

Qt-free。健康卡直接从每个曲库的 `<曲库根>/.soniccheck/library.db`
只读统计；离线/未扫描/损坏都返回可读状态，绝不创建目录、不改任何库。
跨库查歌走 LibraryDB.read_search（SQL 只写在 library_db.py）。
"""

import os
import sqlite3
from pathlib import Path

from core.library_db import LibraryDB
from core.library_registry import list_libraries, normalize_root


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