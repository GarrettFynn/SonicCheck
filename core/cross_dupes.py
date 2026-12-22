#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库重复候选发现（v2.5.0，D-07/D-08/D-09）

只读各在线曲库的状态库，按证据分层发现跨库重复候选：
    hash > signature > fingerprint > weak_name

硬约束：
- 只读 SQLite（core.library_db.read_tracks_for_cross_dup），不读 spectrum、
  不创建/修改任何库、不移动文件、不自动计算全文件 hash/声纹；
- 高置信证据必须来自「上次扫描缓存」且校验版本/大小/mtime：
  * hash: content_hash 非空 + hash_algo == blake2b + hash_size == size
          + hash_mtime ≈ mtime；
  * signature: 通过 deduper._signature_valid 等价保护 + 沿用 _same_signature
    常量（duration±0.3s / DR±0.2 / corr±0.01 / cutoff±50Hz）；
    **绝不按 size/quick_hash 预筛**，按 duration 排序滑动窗口只比跨库对；
  * fingerprint: fp_version == FINGERPRINT_VERSION + fp_size == size
    + fp_mtime ≈ mtime + 非空；有效缓存数超 CROSS_FP_MAX 时跳过全量比对并在
    meta.fp_skipped_reason 说明；复用 fingerprint.candidate_pairs + pair_distance；
- weak_name：规范化 title|artist（缺标签用去质量后缀 stem，排除泛化名），
  时长差 ≤5s 预筛；弱候选独立成组 weak=True，不进高置信并查集、不可处置；
- 磁盘 stat 缺失或 size/mtime 与 tracks 记录不一致 → member.stale=True
  （证据仍标缓存来源，但处置层必须拒绝）；
- 仅合并跨库对（同库不比较）；支持 cancel_check/progress_cb；组数上限
  CROSS_GROUP_MAX（超出 meta.truncated=True）；取消/签名对上限置
  meta.partial=True。

core 模块保持 Qt-free。
"""

import os
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from core import deduper
from core import fingerprint as fp_mod
from core.cockpit import _collect_targets, classify_library_targets
from core.incremental import MTIME_TOL
from core.library_db import LibraryDB
from core.manifest import HASH_ALGO
from core.renamer import strip_quality_suffix

CROSS_FP_MAX = 10000          # 声纹全量比对有效缓存上限（超过则跳过）
CROSS_SIG_PAIR_MAX = 500000   # 内容签名跨库候选对上限（防同质时长爆炸）
CROSS_WEAK_PAIR_MAX = 50000   # 弱同名候选对上限（弱候选默认隐藏）
CROSS_GROUP_MAX = 200         # 展示组数上限
CROSS_LIB_ROWS_MAX = 50000    # v3.0-5：每库读取曲目上限（防御超大库）
CROSS_LIB_MS_MAX = 15000.0    # v3.0-5：每库扫描耗时上限（毫秒）
CACHE_NOTE = "证据基于上次扫描缓存"
EVIDENCE_ORDER = ("hash", "signature", "fingerprint", "weak_name")
HIGH_EVIDENCE = ("hash", "signature", "fingerprint")
_EVIDENCE_RANK = {"hash": 0, "signature": 1, "fingerprint": 2, "weak_name": 3}


@dataclass
class CrossDupMember:
    library_root: str
    library: str
    rel_path: str
    filename: str
    format: str = ""
    size: int = 0
    mtime: float = 0.0
    score: float = 0.0
    is_fake: bool = False
    stale: bool = False
    evidence: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)

    @property
    def path(self) -> str:
        try:
            return str(Path(self.library_root) / self.rel_path)
        except (TypeError, ValueError):
            return ""

    def to_dict(self, **extra) -> dict:
        d = {
            "library_root": self.library_root,
            "library": self.library,
            "rel_path": self.rel_path,
            "filename": self.filename,
            "format": self.format,
            "size": self.size,
            "mtime": self.mtime,
            "score": self.score,
            "is_fake": self.is_fake,
            "stale": self.stale,
            "evidence": list(self.evidence),
            "detail": dict(self.detail),
            "path": self.path,
        }
        d.update(extra)
        return d


@dataclass
class CrossDupGroup:
    label: str
    members: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    weak: bool = False

    @property
    def libraries(self) -> list:
        out = []
        for m in self.members:
            if m.library_root not in out:
                out.append(m.library_root)
        return out

    @property
    def primary_evidence(self) -> str:
        for tok in self.evidence:
            if evidence_kind(tok) in HIGH_EVIDENCE:
                return evidence_kind(tok)
        for tok in self.evidence:
            return evidence_kind(tok)
        return ""


def evidence_kind(token: str) -> str:
    return str(token or "").split(":", 1)[0]


def evidence_rank(token: str) -> int:
    return _EVIDENCE_RANK.get(evidence_kind(token), 99)


def is_high_confidence_evidence(evidence) -> bool:
    """是否含高置信证据（hash/signature/fingerprint）；仅 weak_name 不算"""
    return any(evidence_kind(t) in HIGH_EVIDENCE for t in (evidence or []))


def _norm(text) -> str:
    return "".join(str(text or "").split()).lower()


def _num(value) -> float:
    if isinstance(value, bool) or value is None:
        return 0.0
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    return v if v == v and abs(v) != float("inf") else 0.0


def _sort_evidence(tokens) -> list:
    def key(tok):
        kind = evidence_kind(tok)
        rank = _EVIDENCE_RANK.get(kind, 99)
        if kind == "fingerprint":
            try:
                sim = -float(str(tok).split(":", 1)[1])
            except (IndexError, ValueError):
                sim = 0.0
            return (rank, sim, str(tok))
        return (rank, 0.0, str(tok))
    return sorted({str(t) for t in (tokens or []) if t}, key=key)


class _SigView:
    """给 deduper._signature_valid / _same_signature 用的轻量适配器"""

    def __init__(self, detail: dict):
        self.detail = detail


def _signature_view(metrics: dict):
    if not isinstance(metrics, dict):
        return None
    meta = metrics.get("meta") or {}
    cutoffs = metrics.get("cutoffs") or {}
    if not isinstance(meta, dict):
        meta = {}
    if not isinstance(cutoffs, dict):
        cutoffs = {}
    detail = {
        "meta": {"duration": _num(meta.get("duration", 0))},
        "dr": _num(metrics.get("dr", 0)),
        "correlation": _num(metrics.get("correlation", 0)),
        "cutoffs": {"-60dB": _num(cutoffs.get("-60dB", 0))},
    }
    view = _SigView(detail)
    try:
        if not deduper._signature_valid(view):
            return None
    except Exception:
        return None
    return view


def _hash_valid(row: dict) -> bool:
    hv = row.get("content_hash")
    if not isinstance(hv, str) or not hv.strip():
        return False
    if str(row.get("hash_algo") or "") != HASH_ALGO:
        return False
    try:
        size = int(row.get("size") or 0)
        hash_size = int(row.get("hash_size") or 0)
        mtime = float(row.get("mtime") or 0.0)
        hash_mtime = float(row.get("hash_mtime") or 0.0)
    except (TypeError, ValueError):
        return False
    if hash_size != size:
        return False
    return abs(hash_mtime - mtime) <= MTIME_TOL


def _fp_valid(row: dict) -> bool:
    fp = row.get("fingerprint")
    if not fp or not isinstance(fp, (bytes, bytearray)):
        return False
    try:
        version = int(row.get("fp_version") or 0)
        size = int(row.get("size") or 0)
        fp_size = int(row.get("fp_size") or 0)
        mtime = float(row.get("mtime") or 0.0)
        fp_mtime = float(row.get("fp_mtime") or 0.0)
    except (TypeError, ValueError):
        return False
    if version != fp_mod.FINGERPRINT_VERSION:
        return False
    if fp_size != size:
        return False
    return abs(fp_mtime - mtime) <= MTIME_TOL


def _fmt_of(metrics: dict, filename: str) -> str:
    meta = metrics.get("meta") if isinstance(metrics, dict) else {}
    meta = meta if isinstance(meta, dict) else {}
    fmt = str(meta.get("format", "") or "").strip().lstrip(".")
    if not fmt and "." in filename:
        fmt = filename.rsplit(".", 1)[-1]
    return fmt


def _weak_key(rec: dict) -> str:
    title = str(rec.get("title") or "")
    artist = str(rec.get("artist") or "")
    if title:
        return f"tag:{_norm(title)}|{_norm(artist)}"
    stem = _norm(strip_quality_suffix(rec.get("stem") or ""))
    if not stem or deduper._is_generic_stem(stem):
        return ""
    return f"name:{stem}"


def _build_groups(recs: list, pair_ev: dict, weak_pairs: list,
                  max_groups: int) -> tuple:
    """把高置信并查集边与弱同名边转成 CrossDupGroup 列表。"""
    groups = []
    # 高置信并查集
    if pair_ev:
        parent = list(range(len(recs)))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        member_tokens = {}
        cluster_idxs = {}
        cluster_tokens = {}
        for (i, j), toks in pair_ev.items():
            union(i, j)
            member_tokens.setdefault(i, set()).update(toks)
            member_tokens.setdefault(j, set()).update(toks)
        for (i, j), toks in pair_ev.items():
            root = find(i)
            cluster_idxs.setdefault(root, set()).update((i, j))
            cluster_tokens.setdefault(root, set()).update(toks)
        for root, idxs in cluster_idxs.items():
            idxs = sorted(idxs)
            ms = [recs[i] for i in idxs]
            if len({m["root_key"] for m in ms}) < 2:
                continue
            all_tokens = cluster_tokens.get(root, set())
            # 组证据去重时保留每种证据的最高 fingerprint 相似度，避免刷屏
            kept_fp = None
            for tok in all_tokens:
                if evidence_kind(tok) == "fingerprint":
                    try:
                        sim = float(tok.split(":", 1)[1])
                    except (IndexError, ValueError):
                        sim = 0.0
                    if kept_fp is None or sim > kept_fp[0]:
                        kept_fp = (sim, tok)
            ev_tokens = {t for t in all_tokens
                         if evidence_kind(t) != "fingerprint"}
            if kept_fp is not None:
                ev_tokens.add(kept_fp[1])
            group_ev = _sort_evidence(ev_tokens)
            members = []
            for i in idxs:
                r = recs[i]
                mev = _sort_evidence(member_tokens.get(i, set()))
                members.append(CrossDupMember(
                    library_root=r["library_root"],
                    library=r["library"],
                    rel_path=r["rel_path"],
                    filename=r["filename"],
                    format=r["format"],
                    size=r["size"],
                    mtime=r["mtime"],
                    score=r["score"],
                    is_fake=r["is_fake"],
                    stale=r["stale"],
                    evidence=mev,
                    detail={
                        "title": r["title"], "artist": r["artist"],
                        "album": r["album"], "duration": r["duration"],
                        "dr": r["dr"],
                    },
                ))
            members.sort(key=lambda m: (m.library.casefold(),
                                        m.rel_path.casefold()))
            groups.append(CrossDupGroup(
                label=_group_label(ms), members=members,
                evidence=group_ev, weak=False))

    # 弱同名独立并查集（不进高置信并查集）
    if weak_pairs:
        wparent = list(range(len(recs)))

        def wfind(x):
            while wparent[x] != x:
                wparent[x] = wparent[wparent[x]]
                x = wparent[x]
            return x

        def wunion(a, b):
            ra, rb = wfind(a), wfind(b)
            if ra != rb:
                wparent[rb] = ra

        for i, j in weak_pairs:
            wunion(i, j)
        wclusters = {}
        for i, j in weak_pairs:
            wclusters.setdefault(wfind(i), set()).update((i, j))
        for idxs in wclusters.values():
            idxs = sorted(idxs)
            ms = [recs[i] for i in idxs]
            if len({m["root_key"] for m in ms}) < 2:
                continue
            members = []
            for i in idxs:
                r = recs[i]
                members.append(CrossDupMember(
                    library_root=r["library_root"],
                    library=r["library"],
                    rel_path=r["rel_path"],
                    filename=r["filename"],
                    format=r["format"],
                    size=r["size"],
                    mtime=r["mtime"],
                    score=r["score"],
                    is_fake=r["is_fake"],
                    stale=r["stale"],
                    evidence=["weak_name"],
                    detail={
                        "title": r["title"], "artist": r["artist"],
                        "album": r["album"], "duration": r["duration"],
                        "dr": r["dr"],
                    },
                ))
            members.sort(key=lambda m: (m.library.casefold(),
                                        m.rel_path.casefold()))
            groups.append(CrossDupGroup(
                label=_group_label(ms), members=members,
                evidence=["weak_name"], weak=True))

    # 高置信在前，证据优先级 + 标签排序；弱候选在后
    groups.sort(key=lambda g: (1 if g.weak else 0,
                               evidence_rank(g.evidence[0]) if g.evidence else 99,
                               g.label.casefold()))
    truncated = False
    if max_groups and len(groups) > max_groups:
        groups = groups[:int(max_groups)]
        truncated = True
    return groups, truncated


def _group_label(ms: list) -> str:
    best = max(ms, key=lambda r: (r["score"], bool(r["title"]),
                                  r["rel_path"]))
    title = str(best.get("title") or "").strip()
    artist = str(best.get("artist") or "").strip()
    if title:
        return f"{title} - {artist}" if artist else title
    return strip_quality_suffix(best.get("stem") or "") or best["filename"]


def find_cross_duplicates(targets=None, registry_path=None,
                          extra_roots=None, cancel_check=None,
                          progress_cb=None, max_fp=None,
                          max_sig_pairs=None, max_groups=None,
                          max_rows_per_lib=None,
                          max_ms_per_lib=None) -> tuple:
    """跨库重复候选只读发现。

    targets: 可选 list[dict|tuple]（[{root,name}]）；为 None 时按
             registry_path + extra_roots 自动收集在线曲库。
    progress_cb(stage, done, total): stage ∈ {"read", "fp"}（v3.0-5）。
    返回 (groups, meta)。meta:
      libraries/tracks: 成功读取的在线库数 / 曲目数
      online/offline/unscanned/errors: 范围分类明细
      candidate_pairs, sig_pairs, fp_used, fp_skipped_reason, partial,
      truncated, weak_truncated, skipped_bad_json, stale_members,
      elapsed_ms, cancelled, cache_note, limit_notes
    """
    t0 = time.perf_counter()
    if cancel_check is None:
        cancel_check = lambda: False
    max_fp = CROSS_FP_MAX if max_fp is None else int(max_fp)
    max_sig_pairs = (CROSS_SIG_PAIR_MAX if max_sig_pairs is None
                     else int(max_sig_pairs))
    max_groups = CROSS_GROUP_MAX if max_groups is None else int(max_groups)
    max_rows = (CROSS_LIB_ROWS_MAX if max_rows_per_lib is None
                else int(max_rows_per_lib))
    max_ms = (CROSS_LIB_MS_MAX if max_ms_per_lib is None
              else float(max_ms_per_lib))

    if targets is None:
        raw_entries = _collect_targets(registry_path, extra_roots)
    else:
        raw_entries = []
        for t in targets or []:
            if isinstance(t, dict):
                root = str(t.get("root") or "")
                name = str(t.get("name") or "") or Path(root).name or root
            else:
                try:
                    root = str(t[0] or "")
                    name = str(t[1] or "") or Path(root).name or root
                except (TypeError, IndexError):
                    continue
            if root:
                raw_entries.append((root, name))
    online, offline, unscanned, errors = classify_library_targets(
        raw_entries)

    meta = {
        "libraries": 0,
        "tracks": 0,
        "online": online,
        "offline": offline,
        "unscanned": unscanned,
        "errors": errors,
        "candidate_pairs": 0,
        "sig_pairs": 0,
        "fp_used": 0,
        "fp_skipped_reason": "",
        "skipped_bad_json": 0,
        "stale_members": 0,
        "partial": False,
        "truncated": False,
        "weak_truncated": False,
        "cancelled": False,
        "cache_note": CACHE_NOTE,
        "limit_notes": [],
        "elapsed_ms": 0,
    }

    if cancel_check():
        meta["partial"] = True
        meta["cancelled"] = True
        meta["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        return [], meta

    recs = []
    scanned_libs = []
    total_libs = len(online)
    for idx_lib, entry in enumerate(online):
        if cancel_check():
            meta["partial"] = True
            meta["cancelled"] = True
            break
        lib_deadline = None
        if max_ms > 0:
            lib_deadline = time.perf_counter() + max_ms / 1000.0
        read_limit = max_rows + 1 if max_rows > 0 else None
        try:
            rows, bad = LibraryDB.read_tracks_for_cross_dup(
                entry["root"], with_stats=True, limit=read_limit)
        except sqlite3.Error as exc:
            errors.append({"root": entry["root"], "name": entry["name"],
                           "error": str(exc)})
            continue
        meta["skipped_bad_json"] += int(bad or 0)
        if max_rows > 0 and len(rows) > max_rows:
            rows = rows[:max_rows]
            meta["partial"] = True
            meta["limit_notes"].append(
                f"{entry['name']} 曲目超过每库上限 {max_rows} 首，"
                f"仅扫描前 {max_rows} 首")
        root = entry["root"]
        name = entry["name"]
        root_key = os.path.normcase(os.path.normpath(str(root)))
        before_n = len(recs)
        timed_out = False
        if lib_deadline is not None and time.perf_counter() >= lib_deadline:
            timed_out = True
        for row in ([] if timed_out else rows):
            if cancel_check():
                meta["partial"] = True
                meta["cancelled"] = True
                break
            if (lib_deadline is not None
                    and time.perf_counter() >= lib_deadline):
                timed_out = True
                break
            rel = str(row.get("rel_path") or "")
            if not rel:
                continue
            norm_rel = rel.replace("\\", "/")
            filename = norm_rel.rsplit("/", 1)[-1]
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            metrics = row.get("metrics")
            if not isinstance(metrics, dict):
                metrics = {}
            mmeta = metrics.get("meta")
            mmeta = mmeta if isinstance(mmeta, dict) else {}
            title = str(mmeta.get("title", "") or "")
            artist = str(mmeta.get("artist", "") or "")
            album = str(mmeta.get("album", "") or "")
            duration = _num(mmeta.get("duration", 0))
            dr = _num(metrics.get("dr", 0))
            try:
                size = int(row.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            try:
                mtime = float(row.get("mtime") or 0.0)
            except (TypeError, ValueError):
                mtime = 0.0
            stale = True
            try:
                st = os.stat(os.path.join(str(root), rel))
                if (st.st_size == size
                        and abs(st.st_mtime - mtime) <= MTIME_TOL):
                    stale = False
            except OSError:
                stale = True
            if stale:
                meta["stale_members"] += 1
            sig_view = _signature_view(metrics)
            rec = {
                "library_root": root,
                "library": name,
                "root_key": root_key,
                "rel_path": rel,
                "filename": filename,
                "stem": stem,
                "format": _fmt_of(metrics, filename),
                "size": size,
                "mtime": mtime,
                "score": _num(row.get("score", 0)),
                "is_fake": bool(row.get("is_fake", False)),
                "stale": stale,
                "title": title,
                "artist": artist,
                "album": album,
                "duration": duration,
                "dr": dr,
                "quick_hash": str(row.get("quick_hash") or ""),
                "hash_valid": _hash_valid(row),
                "content_hash": str(row.get("content_hash") or ""),
                "hash_algo": str(row.get("hash_algo") or ""),
                "fp_valid": _fp_valid(row),
                "fingerprint": (bytes(row.get("fingerprint"))
                                if row.get("fingerprint") else b""),
                "sig_view": sig_view,
                "weak_key": "",
            }
            rec["weak_key"] = _weak_key(rec)
            recs.append(rec)
        scanned_libs.append({
            "root": root, "name": name, "tracks": len(recs) - before_n})
        if timed_out:
            meta["partial"] = True
            meta["limit_notes"].append(
                f"{entry['name']} 达到每库耗时上限 {max_ms:g} ms，"
                f"仅扫描前 {len(recs) - before_n} 首")
        if meta["cancelled"]:
            break
        if progress_cb is not None and total_libs:
            try:
                progress_cb("read", idx_lib + 1, total_libs)
            except Exception:
                pass

    meta["libraries"] = len(scanned_libs)
    meta["tracks"] = len(recs)
    meta["online"] = scanned_libs if scanned_libs else online

    pair_ev = {}   # (i,j) -> set(tokens)

    def add_edge(i: int, j: int, token: str) -> None:
        if i == j:
            return
        key = (i, j) if i < j else (j, i)
        pair_ev.setdefault(key, set()).add(token)

    cand_pairs = 0
    if not meta["cancelled"] and len(recs) >= 2:
        # 路 1：内容哈希精确分桶（只取跨库对）
        buckets = {}
        for i, r in enumerate(recs):
            if r["hash_valid"]:
                buckets.setdefault(
                    (r["hash_algo"], r["content_hash"]), []).append(i)
        for idxs in buckets.values():
            if meta["cancelled"] or cancel_check():
                if not meta["cancelled"]:
                    meta["partial"] = True
                    meta["cancelled"] = True
                break
            if len(idxs) < 2:
                continue
            for a in range(len(idxs)):
                i = idxs[a]
                ri = recs[i]
                for b in range(a + 1, len(idxs)):
                    j = idxs[b]
                    if ri["root_key"] == recs[j]["root_key"]:
                        continue
                    cand_pairs += 1
                    add_edge(i, j, "hash")

        # 路 2：内容签名（duration 排序 + ±0.3s 滑动窗口；不按 size/quick_hash 预筛）
        sig_idxs = [i for i, r in enumerate(recs)
                    if r["sig_view"] is not None]
        sig_idxs.sort(key=lambda i: recs[i]["duration"])
        sig_pairs = 0
        stop_sig = False
        for ii in range(len(sig_idxs)):
            if meta["cancelled"] or stop_sig:
                break
            if cancel_check():
                meta["partial"] = True
                meta["cancelled"] = True
                break
            i = sig_idxs[ii]
            a = recs[i]
            for jj in range(ii + 1, len(sig_idxs)):
                if cancel_check():
                    meta["partial"] = True
                    meta["cancelled"] = True
                    stop_sig = True
                    break
                j = sig_idxs[jj]
                b = recs[j]
                if b["duration"] - a["duration"] > deduper.DURATION_TOL:
                    break
                if a["root_key"] == b["root_key"]:
                    continue
                if sig_pairs >= max_sig_pairs:
                    meta["partial"] = True
                    stop_sig = True
                    break
                sig_pairs += 1
                cand_pairs += 1
                try:
                    same = deduper._same_signature(
                        a["sig_view"], b["sig_view"])
                except Exception:
                    same = False
                if same:
                    add_edge(i, j, "signature")
        meta["sig_pairs"] = sig_pairs

        # 路 3：声纹（只复用缓存，受 CROSS_FP_MAX 上限与取消约束）
        if not meta["cancelled"] and not stop_sig:
            fp_idxs = [i for i, r in enumerate(recs) if r["fp_valid"]]
            meta["fp_used"] = len(fp_idxs)
            if len(fp_idxs) > max_fp:
                meta["fp_skipped_reason"] = (
                    f"缓存指纹 {len(fp_idxs)} 条超过上限 {max_fp}，"
                    "已跳过全量声纹比对")
            elif len(fp_idxs) >= 2:
                fp_keys = {}
                fp_map = {}
                for n, i in enumerate(fp_idxs):
                    key = f"k{n}"
                    fp_keys[key] = i
                    fp_map[key] = recs[i]["fingerprint"]
                try:
                    fp_pairs_list = fp_mod.candidate_pairs(fp_map)
                except Exception:
                    fp_pairs_list = []
                total_pairs = len(fp_pairs_list)
                for k, (ka, kb) in enumerate(fp_pairs_list):
                    if cancel_check():
                        meta["partial"] = True
                        meta["cancelled"] = True
                        break
                    i, j = fp_keys.get(ka), fp_keys.get(kb)
                    if i is None or j is None:
                        continue
                    if recs[i]["root_key"] == recs[j]["root_key"]:
                        continue
                    cand_pairs += 1
                    try:
                        dist = fp_mod.pair_distance(
                            recs[i]["fingerprint"],
                            recs[j]["fingerprint"],
                            recs[i]["duration"], recs[j]["duration"])
                    except Exception:
                        dist = 1.0
                    if dist <= fp_mod.MATCH_DISTANCE:
                        sim = max(0.0, min(1.0, 1.0 - dist))
                        add_edge(i, j, f"fingerprint:{sim:.2f}")
                    if progress_cb is not None and total_pairs and (
                            k % 20 == 0 or k + 1 == total_pairs):
                        try:
                            progress_cb("fp", k + 1, total_pairs)
                        except Exception:
                            pass

        # 路 4：弱同名候选（独立，不进高置信并查集）
        if not meta["cancelled"]:
            weak_pairs = []
            weak_cap = CROSS_WEAK_PAIR_MAX
            wbuckets = {}
            for i, r in enumerate(recs):
                if r["weak_key"]:
                    wbuckets.setdefault(r["weak_key"], []).append(i)
            stop_weak = False
            for idxs in wbuckets.values():
                if stop_weak:
                    break
                if cancel_check():
                    meta["partial"] = True
                    meta["cancelled"] = True
                    break
                if len(idxs) < 2:
                    continue
                for a in range(len(idxs)):
                    if stop_weak:
                        break
                    i = idxs[a]
                    for b in range(a + 1, len(idxs)):
                        j = idxs[b]
                        if cancel_check():
                            meta["partial"] = True
                            meta["cancelled"] = True
                            stop_weak = True
                            break
                        if recs[i]["root_key"] == recs[j]["root_key"]:
                            continue
                        if (abs(recs[i]["duration"]
                                - recs[j]["duration"]) > 5.0):
                            continue
                        if len(weak_pairs) >= weak_cap:
                            meta["weak_truncated"] = True
                            stop_weak = True
                            break
                        weak_pairs.append((i, j))
                if stop_weak:
                    break
        else:
            weak_pairs = []
    else:
        weak_pairs = []

    meta["candidate_pairs"] = cand_pairs
    if meta["cancelled"]:
        meta["partial"] = True
    groups, truncated = _build_groups(
        recs, pair_ev, weak_pairs, max_groups)
    meta["truncated"] = truncated
    meta["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    return groups, meta


def verify_pair_hashes(groups, cancel_check=None, progress_cb=None) -> tuple:
    """保留接口（D-09）：v2.5 不自动计算全文件 hash / 声纹，也不回写库。

    后续独立小批将在此实现「对所选候选按需核实 hash/声纹」；当前只返回
    空计划与说明，绝不触碰文件或状态库。
    """
    return [], {
        "implemented": False,
        "note": "v2.5 默认复用上次扫描缓存，不自动计算全文件 hash/声纹",
    }