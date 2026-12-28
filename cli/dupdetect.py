#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""库内重复组只读发现（Phase 2 共用：duplicates / advise，Qt-free）。

复用现有库内查重核心 ``core.deduper.find_duplicate_groups``，不改任何判定
口径；与 GUI 的差异只在数据来源——这里从状态库 ``tracks`` 行重建
``ResultItem``，声纹与全文件哈希只读状态库里**已缓存且当前文件仍匹配**
的值，绝不现场采集、不写库：

- 声纹：``fingerprint`` 非空 + ``fp_version == FINGERPRINT_VERSION`` +
  ``fp_size / fp_mtime`` 与当前文件 ``stat`` 一致 → 参与第三路声纹合并；
- 哈希：``content_hash`` 非空 + ``hash_algo == blake2b`` +
  ``hash_size / hash_mtime`` 与当前文件一致 → 作为证据线索（不参与分组）。

每组的 ``evidence[]`` 只写实际成立的线索（标签 / 文件名+签名 / 内容签名 /
声纹 / 全文件哈希），没有任何证据的组不输出（不猜）。
"""

import os
from pathlib import Path

from core import deduper
from core.deduper import (CORR_TOL, CUTOFF_TOL, DR_TOL, DURATION_TOL,
                          find_duplicate_groups)
from core.fingerprint import FINGERPRINT_VERSION, fingerprint_matches
from core.incremental import item_from_cache
from core.library_db import to_abs, to_rel
from core.manifest import HASH_ALGO
from core.marks import group_key_of

MTIME_TOL = 1e-6
MAX_EVIDENCE_PAIRS = 20


def _stat_matches(abs_path: str, size: int, mtime: float) -> bool:
    try:
        st = os.stat(abs_path)
    except OSError:
        return False
    return (int(st.st_size) == int(size)
            and abs(float(st.st_mtime) - float(mtime)) <= 1e-5)


def _valid_caches(db_rows: list, root: str):
    """→ (指纹 {abs: bytes}, 哈希 {abs: (hash, size)}, 统计)。

    只认「缓存列自洽 + 当前文件 stat 仍匹配」的条目；文件不在或已变化即忽略。
    """
    fingerprints, hashes = {}, {}
    fp_rows = hash_rows = 0
    for row in db_rows:
        rel = row.get("rel_path") or ""
        abs_path = to_abs(root, rel)
        try:
            size = int(row.get("size") or 0)
            mtime = float(row.get("mtime") or 0.0)
        except (TypeError, ValueError):
            continue
        if not _stat_matches(abs_path, size, mtime):
            continue
        fp = row.get("fingerprint") or b""
        if isinstance(fp, (bytes, bytearray)) and fp:
            try:
                fp_ok = (int(row.get("fp_version") or 0) == FINGERPRINT_VERSION
                         and int(row.get("fp_size") or 0) == size
                         and abs(float(row.get("fp_mtime") or 0.0) - mtime)
                         <= MTIME_TOL)
            except (TypeError, ValueError):
                fp_ok = False
            if fp_ok:
                fingerprints[abs_path] = bytes(fp)
                fp_rows += 1
        hv = row.get("content_hash")
        if isinstance(hv, str) and hv.strip() \
                and str(row.get("hash_algo") or "") == HASH_ALGO:
            try:
                hash_ok = (int(row.get("hash_size") or 0) == size
                           and abs(float(row.get("hash_mtime") or 0.0) - mtime)
                           <= MTIME_TOL)
            except (TypeError, ValueError):
                hash_ok = False
            if hash_ok:
                hashes[abs_path] = (hv, size)
                hash_rows += 1
    return fingerprints, hashes, {"with_fingerprint": fp_rows,
                                  "with_hash": hash_rows}


def _pair_sims(matches: dict) -> dict:
    """{path: {other: sim}} → 归一化 {(a, b): sim}（a<b）。"""
    out = {}
    for pa, others in (matches or {}).items():
        for pb, sim in (others or {}).items():
            key = (pa, pb) if pa < pb else (pb, pa)
            out[key] = max(float(sim), out.get(key, 0.0))
    return out


def _split_tag(key: str):
    raw = key[4:] if key.startswith("tag:") else key
    title, _, artist = raw.partition("|")
    return title, artist


def _group_evidence(root: str, group, sims: dict, hash_map: dict) -> list:
    items = list(group.items)
    rel_of = {id(i): to_rel(root, i.filepath) for i in items}
    evidence = []

    tag_keys, name_keys = {}, {}
    for item in items:
        key = deduper._tag_key(item)
        bucket = tag_keys if key.startswith("tag:") else name_keys
        bucket.setdefault(key, []).append(rel_of[id(item)])
    for key, rels in sorted(tag_keys.items()):
        if len(rels) >= 2:
            title, artist = _split_tag(key)
            label = " - ".join(x for x in (title, artist) if x) or key
            evidence.append({"kind": "tag",
                             "detail": f"同标签（title+artist）：{label}",
                             "members": sorted(rels)})
    for key, rels in sorted(name_keys.items()):
        if len(rels) >= 2:
            evidence.append({"kind": "filename_signature",
                             "detail": f"规范化文件名相同且内容签名一致：{key[5:]}",
                             "members": sorted(rels)})

    sig_pairs = []
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if deduper._same_signature(a, b):
                sig_pairs.append([rel_of[id(a)], rel_of[id(b)]])
    if sig_pairs:
        evidence.append({
            "kind": "content_signature",
            "detail": f"内容签名一致（时长差≤{DURATION_TOL}s、DR差≤{DR_TOL}、"
                      f"相关差≤{CORR_TOL}、-60dB截止差≤{CUTOFF_TOL}Hz）",
            "pairs": sorted(sig_pairs)[:MAX_EVIDENCE_PAIRS],
            "pair_count": len(sig_pairs),
        })

    fp_pairs = []
    ids = [id(i) for i in items]
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            sim = sims.get((a.filepath, b.filepath))
            if sim is not None:
                fp_pairs.append({"pair": [rel_of[id(a)], rel_of[id(b)]],
                                 "similarity": round(float(sim), 3)})
    if fp_pairs or getattr(group, "fp_note", ""):
        evidence.append({
            "kind": "fingerprint",
            "detail": group.fp_note or "声纹相似",
            "pairs": fp_pairs[:MAX_EVIDENCE_PAIRS],
            "pair_count": len(fp_pairs),
        })

    by_hash = {}
    for item in items:
        hv = hash_map.get(item.filepath)
        if hv:
            by_hash.setdefault(hv[0], []).append(rel_of[id(item)])
    for hv, rels in sorted(by_hash.items()):
        if len(rels) >= 2:
            evidence.append({"kind": "content_hash",
                             "detail": f"全文件 {HASH_ALGO} 一致（{hv[:16]}…）",
                             "value": hv[:16],
                             "members": sorted(rels)})
    return evidence


def discover_dup_groups(root, conn, *, marks_map: dict = None) -> dict:
    """只读发现库内重复组，返回 **DupGroup 对象**（供 ``plan dedupe`` 复用）。

    与 ``discover_duplicates`` **同源**：同样的库行 → ``ResultItem`` 重建、
    同样的指纹缓存判据、同样的 evidence 过滤（无证据的组不返回），
    保证「只读查重看到的组」与「计划里的组」完全一致。
    返回 ``{"groups": [DupGroup], "evidence": {id(g): [...]},
    "rows_by_abs": {abs: row}, "total_tracks": n, "stats": {...}}``。
    """
    from cli.library import fetch_dup_rows, fetch_marks
    from cli.rows import row_from_db_row

    root_str = str(root)
    db_rows = fetch_dup_rows(conn)
    marks_map = marks_map if marks_map is not None else fetch_marks(conn)
    fingerprints, hash_map, stats = _valid_caches(db_rows, root_str)

    items, rows_by_abs = [], {}
    for db_row in db_rows:
        rel = db_row.get("rel_path") or ""
        if not rel:
            continue
        abs_path = to_abs(root_str, rel)
        item = item_from_cache(abs_path, db_row)
        items.append(item)
        row = row_from_db_row(root_str, db_row,
                              marks=marks_map.get(rel, []))
        rows_by_abs[abs_path] = row

    groups, evidence_map = [], {}
    if items:
        durations = {i.filepath: i.detail.get("meta", {}).get("duration", 0)
                     for i in items}
        matches = fingerprint_matches(fingerprints, durations) \
            if fingerprints else {}
        sims = _pair_sims(matches)
        raw_groups = find_duplicate_groups(
            items, fingerprints=fingerprints or None,
            fp_matches=matches if fingerprints else None)
        for g in raw_groups:
            evidence = _group_evidence(root_str, g, sims, hash_map)
            if not evidence:
                continue  # 没有任何证据的组不输出
            groups.append(g)
            evidence_map[id(g)] = evidence
    return {"groups": groups, "evidence": evidence_map,
            "rows_by_abs": rows_by_abs, "total_tracks": len(db_rows),
            "stats": {"tracks": len(db_rows), **stats}}


def discover_duplicates(root, conn, *, marks_map: dict = None,
                        decisions: dict = None) -> dict:
    """只读发现库内重复组。

    返回 ``{"groups": [...], "total_tracks": n, "fp_groups": n, "stats": {...}}``；
    ``groups[]`` 每组：
    ``{group_key, label, keep_rel_path, keep_path, member_count, fp_note,
    evidence[], decision_state, decided, members[]}``；
    ``members[]`` 为标准 23 字段行 + ``role``（keep / candidate）。
    """
    from cli.library import fetch_duplicate_decisions, is_decided_state

    root_str = str(root)
    decisions = decisions if decisions is not None \
        else fetch_duplicate_decisions(conn)
    found = discover_dup_groups(root, conn, marks_map=marks_map)
    rows_by_abs = found["rows_by_abs"]

    groups_out = []
    for g in found["groups"]:
        rels = [to_rel(root_str, i.filepath) for i in g.items]
        key = group_key_of(rels)
        keep_abs = g.keep.filepath if g.keep is not None else ""
        members = []
        for item in g.items:
            row = dict(rows_by_abs.get(item.filepath) or {})
            row["role"] = "keep" if item is g.keep else "candidate"
            members.append(row)
        state = str(decisions.get(key) or "none")
        groups_out.append({
            "group_key": key,
            "label": g.label,
            "keep_rel_path": to_rel(root_str, keep_abs) if keep_abs else "",
            "keep_path": keep_abs,
            "member_count": len(members),
            "fp_note": getattr(g, "fp_note", "") or "",
            "evidence": found["evidence"][id(g)],
            "decision_state": state,
            "decided": is_decided_state(state),
            "members": members,
        })
    groups_out.sort(key=lambda g: (str(g["label"]).lower(), g["group_key"]))
    return {"groups": groups_out, "total_tracks": found["total_tracks"],
            "fp_groups": sum(1 for g in groups_out if g["fp_note"]),
            "stats": found["stats"]}