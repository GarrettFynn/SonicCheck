#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重复组「AI 保留建议」决策状态机（v2.6，Qt-free）

v2.6 起决策不再写 ai_cache，改存统一决策账本 `decision_log`（schema 6）：
- 每次采用/忽略追加一条 `ai_dupkeep_adopt` / `ai_dupkeep_ignore`；
- `before_json` 保存操作前状态与完整 9 字段 marks 快照（撤销恢复用）；
- `after_json` 保存新状态、建议元信息、摘要与重做所需 marks_rows；
- 撤销由 LibraryDB 单事务写反向 `undo` 行并恢复 marks；`undo` 行可再撤销=重做。

建议缓存（AI 原始回复）仍走 ai_cache(kind='dupkeep')，与决策账本分离。
所有写库都走 LibraryDB 的单连接单事务组合方法；本模块不直接拼 SQL、
不移动/改名/删除任何音频文件。
"""

import copy
import sqlite3
from collections import Counter
from datetime import datetime

from core import decisions as decision_log
from core.marks import (KIND_DUPLICATE, build_duplicate_marks, group_key_of)
from core.library_db import to_rel

DECISION_KIND = "dupkeep_decision"
DECISION_KEY_PREFIX = "dupkeep_decision:"
DECISION_VERSION = 2
SUGGESTION_VERSION = 2
HISTORY_LIMIT = 32

SNAPSHOT_FIELDS = ("rel_path", "kind", "group_key", "severity", "reason",
                   "suggestion", "status", "created", "decided_at")
STATUS_TEXT = {
    "pending": "待决定",
    "adopted": "已采用",
    "ignored": "已忽略",
    "stale": "已失效（组已变化）",
    "conflict": "同名冲突，需手工处理",
    "legacy": "旧缓存（不可采用）",
}
_DECISIONS = ("adopted", "ignored", "none")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def decision_key(group_key: str) -> str:
    return f"{DECISION_KEY_PREFIX}{group_key}"


def _copy_snapshot(rows):
    """只保留 9 个业务字段（不含自增 id），保持原顺序。"""
    if rows is None:
        return None
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        out.append({
            "rel_path": str(r.get("rel_path") or ""),
            "kind": str(r.get("kind") or "duplicate"),
            "group_key": str(r.get("group_key") or ""),
            "severity": str(r.get("severity") or "medium"),
            "reason": str(r.get("reason") or ""),
            "suggestion": str(r.get("suggestion") or ""),
            "status": str(r.get("status") or "pending"),
            "created": str(r.get("created") or ""),
            "decided_at": str(r.get("decided_at") or ""),
        })
    return out


def _member_infos(group, root: str) -> list:
    """当前组成员信息（按 group.items 原顺序）"""
    infos = []
    for item in list(getattr(group, "items", None) or []):
        rel = to_rel(root, getattr(item, "filepath", ""))
        fn = str(getattr(item, "filename", "")
                 or getattr(item, "filepath", "").replace("\\", "/")
                 .rsplit("/", 1)[-1])
        try:
            score = float(getattr(item, "score", 0.0) or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        infos.append({"item": item, "filename": fn, "rel_path": rel,
                      "score": score})
    return infos


def _group_key_for_group(group, root: str) -> str:
    return group_key_of([i["rel_path"] for i in _member_infos(group, root)])


def _normalize_decision_payload(payload):
    """校验并归一化决策 payload；非法/版本过旧返回 None（不删除原行）。"""
    if not isinstance(payload, dict):
        return None
    if payload.get("version") != DECISION_VERSION:
        return None
    dec = payload.get("decision")
    if dec not in _DECISIONS:
        return None
    d = copy.deepcopy(payload)
    for key in ("override_keep_rel", "keep_filename"):
        if key in d and not isinstance(d.get(key), str):
            return None
        d.setdefault(key, "")
    hist = d.get("history", [])
    if not isinstance(hist, list):
        return None
    for h in hist:
        if not isinstance(h, dict):
            return None
        if h.get("decision") not in _DECISIONS:
            return None
        for key in ("override_keep_rel", "keep_filename"):
            if key in h and not isinstance(h.get(key), str):
                return None
        if ("marks_snapshot" in h and h.get("marks_snapshot") is not None
                and not isinstance(h.get("marks_snapshot"), list)):
            return None
    if ("marks_snapshot" in d and d.get("marks_snapshot") is not None
            and not isinstance(d.get("marks_snapshot"), list)):
        return None
    d.setdefault("marks_snapshot", None)
    for key in ("suggestion_key", "model", "reason", "decided_at"):
        if key in d and not isinstance(d.get(key), str):
            return None
        d.setdefault(key, "")
    if "confidence" in d:
        c = d.get("confidence")
        if isinstance(c, bool) or not isinstance(c, (int, float)):
            return None
    else:
        d["confidence"] = 0.0
    return d


def _normalize_history_state(row: dict) -> dict:
    b = row.get("before") if isinstance(row.get("before"), dict) else {}
    decision = str(b.get("decision") or "none")
    if decision not in _DECISIONS:
        decision = "none"
    snap = b.get("marks_snapshot")
    return {
        "decision": decision,
        "override_keep_rel": str(b.get("override_keep_rel") or ""),
        "keep_filename": str(b.get("keep_filename") or ""),
        "marks_snapshot": _copy_snapshot(snap) if isinstance(snap, list) else None,
    }


def load_decision(db, group_key: str):
    """从 decision_log 重建当前决策视图（兼容 v2 字段结构）。

    - decision / override：由仍有效（undone=0）的原始决定重建；effective override
      取最新未撤销 adopt（ignore 不改变 override）；
    - history：仍有效的原始决定各自的 before 状态（逐级撤销栈）；
    - marks_snapshot：最近一条有效账本事件 after 中的当前快照（用于展示/恢复）。
    无任何账本记录返回 None。
    """
    try:
        rows = db.list_decisions(subject=str(group_key))
    except sqlite3.Error:
        raise
    if not rows:
        return None
    active = [r for r in rows
              if r["kind"] in ("ai_dupkeep_adopt", "ai_dupkeep_ignore")
              and not int(r["undone"])]
    active_events = [r for r in rows if not int(r["undone"])]
    latest_event = active_events[-1] if active_events else rows[-1]
    if active:
        last = active[-1]
        decision = ("adopted" if last["kind"] == "ai_dupkeep_adopt"
                    else "ignored")
        override = decision_log.effective_dupkeep_override(db, group_key)
        adopt_active = [r for r in active
                        if r["kind"] == "ai_dupkeep_adopt"]
        src = adopt_active[-1] if adopt_active else last
        keep_filename = str((src.get("after") or {}).get("keep_filename") or "")
    else:
        after = latest_event.get("after") if isinstance(
            latest_event.get("after"), dict) else {}
        decision = str(after.get("decision") or "none")
        if decision not in _DECISIONS:
            decision = "none"
        override = decision_log.effective_dupkeep_override(db, group_key)
        keep_filename = str(after.get("keep_filename") or "")
    history = [_normalize_history_state(r)
               for r in active[-HISTORY_LIMIT:]]
    ev_after = latest_event.get("after") if isinstance(
        latest_event.get("after"), dict) else {}
    top = ev_after.get("marks_snapshot")
    top_snapshot = _copy_snapshot(top) if isinstance(top, list) else None
    meta_src = ev_after if any(
        k in ev_after for k in ("suggestion_key", "model", "reason",
                                "confidence", "decided_at")) else (
        active[-1].get("after") if active else {})
    if not isinstance(meta_src, dict):
        meta_src = {}
    try:
        conf = float(meta_src.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    return {
        "version": DECISION_VERSION,
        "decision": decision,
        "override_keep_rel": override,
        "keep_filename": keep_filename,
        "history": history,
        "marks_snapshot": top_snapshot,
        "suggestion_key": str(meta_src.get("suggestion_key") or ""),
        "model": str(meta_src.get("model") or ""),
        "confidence": conf,
        "reason": str(meta_src.get("reason") or ""),
        "decided_at": str(meta_src.get("decided_at")
                          or latest_event.get("ts") or ""),
    }


def active_override(db, group_key: str) -> str:
    """该组当前生效（最新未撤销 adopt）的保留项相对路径；没有返回空串。"""
    return decision_log.effective_dupkeep_override(db, group_key)


def load_overrides(db) -> dict:
    """全部生效中的 override：{group_key: keep_rel}（ignore 不改 override）。"""
    return decision_log.list_effective_dupkeep_overrides(db)


def apply_overrides(db, groups: list) -> int:
    """把生效决策套到当前组上（仅当 override 仍在当前组内）；返回应用组数。"""
    overrides = load_overrides(db)
    applied = 0
    for group in groups or []:
        infos = _member_infos(group, getattr(db, "root", ""))
        key = group_key_of([i["rel_path"] for i in infos])
        keep_rel = overrides.get(key)
        if not keep_rel:
            continue
        match = next((i for i in infos if i["rel_path"] == keep_rel), None)
        if match is None:
            continue
        group.keep_override = match["item"]
        applied += 1
    return applied


def resolve_keep_member(group, root: str, suggestion: dict):
    """在当前组内解析建议保留项，返回 (item|None, rel|"", error|"")。"""
    infos = _member_infos(group, root)
    rel_map = {i["rel_path"]: i for i in infos if i["rel_path"]}
    counts = Counter(i["filename"] for i in infos)
    has_dup_names = any(c > 1 for c in counts.values())
    sug = suggestion if isinstance(suggestion, dict) else {}
    krel = str(sug.get("keep_rel") or "")
    kfn = str(sug.get("keep_filename") or "")
    # 1) 组内同名且无法由 keep_rel 唯一消歧 → 冲突
    if has_dup_names and not (krel and krel in rel_map):
        return None, "", "同名冲突，需手工处理"
    # 2) 有 keep_rel：必须在成员 rel 集合内，且文件名一致
    if krel:
        info = rel_map.get(krel)
        if info is None:
            return None, "", "建议保留项已不在当前重复组"
        if kfn and info["filename"] != kfn:
            return None, "", "建议保留项的文件名不匹配"
        return info["item"], krel, ""
    # 3) 无 keep_rel：按 keep_filename 精确匹配
    if not kfn:
        return None, "", "建议保留项已不在当前重复组"
    matches = [i for i in infos if i["filename"] == kfn]
    if not matches:
        return None, "", "建议保留项已不在当前重复组"
    if len(matches) > 1:
        return None, "", "同名冲突，需手工处理"
    return matches[0]["item"], matches[0]["rel_path"], ""


def build_suggestion(group, root: str, keep_filename: str, confidence: float,
                     reason: str, cache_key: str = "",
                     model: str = ""):
    """AI 回复 → 建议缓存 v2 payload（可缓存；同名冲突 keep_rel=""）。"""
    infos = _member_infos(group, root)
    key = group_key_of([i["rel_path"] for i in infos])
    names = [i["filename"] for i in infos]
    keep_filename = str(keep_filename or "")
    if keep_filename not in names:
        return None, "keep 不在组成员内"
    members = [{"filename": i["filename"], "rel_path": i["rel_path"],
                "score": float(i["score"])} for i in infos
               if i["rel_path"]]
    try:
        conf = float(confidence)
    except (TypeError, ValueError):
        conf = 0.0
    payload = {
        "version": SUGGESTION_VERSION,
        "group_key": key,
        "label": str(getattr(group, "label", "") or ""),
        "keep_filename": keep_filename,
        "keep_rel": "",
        "members": members,
        "confidence": conf,
        "reason": str(reason or ""),
        "conflict": False,
        "cache_key": str(cache_key or ""),
        "model": str(model or ""),
    }
    hits = [i for i in infos if i["filename"] == keep_filename]
    if len(hits) > 1:
        payload["conflict"] = True
        return payload, ""
    payload["keep_rel"] = hits[0]["rel_path"]
    return payload, ""


def validate_suggestion(suggestion, group, root: str):
    """归一化/校验建议缓存 v2。

    返回 (normalized_payload|None, error_code|"")：
    error_code: "legacy" 旧版/损坏；"stale" 组变了/失效/不可采纳。
    同名冲突本身是有效可展示缓存（conflict=True），返回规范化 payload。
    """
    if not isinstance(suggestion, dict):
        return None, "legacy"
    if suggestion.get("version") != SUGGESTION_VERSION:
        return None, "legacy"
    infos = _member_infos(group, root)
    cur_key = group_key_of([i["rel_path"] for i in infos])
    if str(suggestion.get("group_key") or "") != cur_key:
        return None, "stale"
    raw_members = suggestion.get("members")
    if not isinstance(raw_members, list):
        return None, "stale"
    cur_map = {i["rel_path"]: i for i in infos if i["rel_path"]}
    raw_rels = []
    norm_members = []
    for m in raw_members:
        if not isinstance(m, dict):
            return None, "stale"
        rel = str(m.get("rel_path") or "")
        if not rel:
            return None, "stale"
        raw_rels.append(rel)
        info = cur_map.get(rel)
        fn = str(m.get("filename") or (info["filename"] if info else ""))
        try:
            score = float(m.get("score", 0.0) or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        norm_members.append({"filename": fn, "rel_path": rel, "score": score})
    if len(raw_rels) != len(set(raw_rels)) \
            or set(raw_rels) != set(cur_map.keys()):
        return None, "stale"
    kfn = str(suggestion.get("keep_filename") or "")
    krel = str(suggestion.get("keep_rel") or "")
    if not kfn:
        return None, "stale"
    conflict = bool(suggestion.get("conflict", False))
    names = [i["filename"] for i in infos]
    if conflict:
        if krel:
            return None, "stale"
        if names.count(kfn) < 2:
            # 当前组已不冲突 → 旧缓存失效，重算
            return None, "stale"
    else:
        if krel:
            if krel not in cur_map or cur_map[krel]["filename"] != kfn:
                return None, "stale"
        else:
            hits = [i for i in infos if i["filename"] == kfn]
            if len(hits) != 1:
                return None, "stale"
            krel = hits[0]["rel_path"]
    try:
        conf = float(suggestion.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    norm = {
        "version": SUGGESTION_VERSION,
        "group_key": cur_key,
        "label": str(suggestion.get("label")
                     or getattr(group, "label", "") or ""),
        "keep_filename": kfn,
        "keep_rel": krel,
        "members": norm_members,
        "confidence": conf,
        "reason": str(suggestion.get("reason") or ""),
        "conflict": conflict,
        "cache_key": str(suggestion.get("cache_key") or ""),
        "model": str(suggestion.get("model") or ""),
    }
    return norm, ""


def _snapshot_rels(dec) -> list:
    """旧决策顶层快照与 history 各项快照中出现过的全部 rel_path。"""
    out = []
    if not isinstance(dec, dict):
        return out
    snaps = [dec.get("marks_snapshot")]
    for h in dec.get("history") or []:
        if isinstance(h, dict):
            snaps.append(h.get("marks_snapshot"))
    for snap in snaps:
        if isinstance(snap, list):
            for r in snap:
                if isinstance(r, dict) and r.get("rel_path"):
                    out.append(str(r["rel_path"]))
    return list(dict.fromkeys(out))


def _merge_rels(*lists) -> list:
    out = []
    for seq in lists:
        for p in seq or []:
            if p and str(p) not in out:
                out.append(str(p))
    return out


def build_decision_payload(prev, decision: str, override_keep_rel: str = "",
                           keep_filename: str = "", marks_snapshot: list = None,
                           suggestion: dict = None, *,
                           top_snapshot="__keep__", decided_at: str = None) -> dict:
    """构造 v2 决策 payload：压入旧状态（含快照）、更新元信息与时间。

    marks_snapshot 为本次操作前抓到的范围快照：写入 history 新项；adopted
    时同时作为顶层 marks_snapshot，ignored 时顶层保留 prev 原值。
    """
    if decision not in _DECISIONS:
        raise ValueError(f"未知决策: {decision}")
    prev = _normalize_decision_payload(prev) if prev else None
    snap = _copy_snapshot(marks_snapshot) if marks_snapshot is not None \
        else None
    hist = copy.deepcopy(prev.get("history") or []) if prev else []
    hist.append({
        "decision": prev.get("decision", "none") if prev else "none",
        "override_keep_rel": prev.get("override_keep_rel", "")
        if prev else "",
        "keep_filename": prev.get("keep_filename", "") if prev else "",
        "marks_snapshot": copy.deepcopy(snap),
    })
    hist = hist[-HISTORY_LIMIT:]
    if top_snapshot == "__keep__":
        if decision == "adopted":
            top = copy.deepcopy(snap)
        else:
            top = copy.deepcopy(prev.get("marks_snapshot")) if prev else None
    else:
        top = _copy_snapshot(top_snapshot) if isinstance(
            top_snapshot, list) else None
    sug = suggestion if isinstance(suggestion, dict) else {}
    prev_sug_key = str(prev.get("suggestion_key") or "") if prev else ""
    sug_key = str(sug.get("cache_key") or sug.get("suggestion_key") or "")
    model = str(sug.get("model") or (prev.get("model", "") if prev else ""))
    if "confidence" in sug and sug.get("confidence") is not None:
        try:
            conf = float(sug.get("confidence"))
        except (TypeError, ValueError):
            conf = 0.0
    else:
        conf = float(prev.get("confidence", 0.0) or 0.0) if prev else 0.0
    reason = str(sug.get("reason")) if ("reason" in sug) else str(
        prev.get("reason", "") if prev else "")
    return {
        "version": DECISION_VERSION,
        "decision": decision,
        "override_keep_rel": str(override_keep_rel or ""),
        "keep_filename": str(keep_filename or ""),
        "history": hist,
        "marks_snapshot": copy.deepcopy(top),
        "suggestion_key": sug_key or prev_sug_key,
        "model": model,
        "confidence": conf,
        "reason": reason,
        "decided_at": decided_at or _now(),
    }


def _prev_state(prev, marks_snapshot: list) -> dict:
    """把操作前视图整理成 before_json（撤销恢复依赖 marks_snapshot）。"""
    prev = prev or {}
    return {
        "decision": str(prev.get("decision") or "none"),
        "override_keep_rel": str(prev.get("override_keep_rel") or ""),
        "keep_filename": str(prev.get("keep_filename") or ""),
        "marks_snapshot": _copy_snapshot(marks_snapshot)
        if isinstance(marks_snapshot, list) else None,
        "suggestion_key": str(prev.get("suggestion_key") or ""),
        "model": str(prev.get("model") or ""),
        "confidence": float(prev.get("confidence", 0.0) or 0.0),
        "reason": str(prev.get("reason") or ""),
        "decided_at": str(prev.get("decided_at") or ""),
    }


def adopt_suggestion(db, group, suggestion: dict, root: str):
    """采用建议：校验 → 开 decide 批次(backup=False) → 单事务换 marks+记账本。"""
    if not isinstance(suggestion, dict) or \
            suggestion.get("version") != SUGGESTION_VERSION:
        return False, "旧版或无效建议，不可采用；请重新运行建议"
    norm, err = validate_suggestion(suggestion, group, root)
    if norm is None:
        if err == "legacy":
            return False, "旧版或无效建议，不可采用；请重新运行建议"
        return False, "建议已失效或与当前重复组不一致，请重新运行建议"
    if norm.get("conflict"):
        return False, "同名冲突，需手工处理"
    keep_item, keep_rel, rerr = resolve_keep_member(group, root, norm)
    if keep_item is None or not keep_rel:
        return False, rerr or "建议保留项已不在当前重复组"
    gk = norm["group_key"]
    prev = load_decision(db, gk)
    cur = prev if prev else {
        "decision": "none", "override_keep_rel": "", "keep_filename": "",
        "history": [], "marks_snapshot": None,
    }
    if cur.get("decision") == "adopted" \
            and cur.get("override_keep_rel") == keep_rel:
        return True, "已是该组保留项，无需重复采用"
    cur_rels = [i["rel_path"] for i in _member_infos(group, root)
                if i["rel_path"]]
    scope_rels = _merge_rels(cur_rels, _snapshot_rels(prev))
    try:
        existing = db.list_marks_by_group(gk, KIND_DUPLICATE, scope_rels)
    except sqlite3.Error as exc:
        return False, f"采用失败：{exc}"
    snapshot_before = _copy_snapshot(existing)
    old_override = getattr(group, "keep_override", None)
    group.keep_override = keep_item
    specs = build_duplicate_marks(group, root)
    existing_same = {(r["rel_path"], r["group_key"]): r for r in existing}
    mark_rows = []
    for m in specs:
        old = existing_same.get((m.rel_path, m.group_key))
        mark_rows.append({
            "rel_path": m.rel_path,
            "kind": m.kind,
            "group_key": m.group_key,
            "severity": m.severity,
            "reason": m.reason,
            "suggestion": m.suggestion,
            "status": old["status"] if old is not None else "pending",
            "created": old["created"] if old is not None else "",
            "decided_at": old["decided_at"] if old is not None else "",
        })
    before = _prev_state(prev, snapshot_before)
    sug_key = str(norm.get("cache_key") or
                  (prev.get("suggestion_key") if prev else "") or "")
    model = str(norm.get("model") or
                (prev.get("model") if prev else "") or "")
    try:
        conf = float(norm.get("confidence")
                     if norm.get("confidence") is not None
                     else (prev.get("confidence", 0.0) if prev else 0.0))
    except (TypeError, ValueError):
        conf = 0.0
    reason = str(norm.get("reason")
                 if "reason" in norm
                 else (prev.get("reason", "") if prev else ""))
    after = {
        "decision": "adopted",
        "override_keep_rel": keep_rel,
        "keep_filename": keep_item.filename,
        "marks_snapshot": copy.deepcopy(snapshot_before),
        "marks_rows": copy.deepcopy(mark_rows),
        "marks_scope_rels": list(scope_rels),
        "suggestion_key": sug_key,
        "model": model,
        "confidence": conf,
        "reason": reason,
        "decided_at": _now(),
    }
    summary = f"AI 保留建议：采用（保留 {keep_item.filename}）"
    try:
        batch_id = db.begin_batch("decide", summary, backup=False)
    except Exception as exc:
        group.keep_override = old_override
        return False, f"采用失败：{exc}"
    try:
        db.apply_dupkeep_adopt_with_log(
            batch_id, gk, before, after, gk, scope_rels, mark_rows)
    except Exception as exc:
        group.keep_override = old_override
        try:
            db.end_batch(batch_id, f"采用失败：{exc}")
        except Exception:
            pass
        return False, f"采用失败：{exc}"
    try:
        db.end_batch(batch_id, f"已采用：保留 {keep_item.filename}"
                               "（未移动任何文件）")
    except Exception:
        pass
    return True, (f"已采用：保留 {keep_item.filename}，"
                  "重复标记已更新（未移动任何文件）")


def ignore_suggestion(db, group_key: str, suggestion: dict = None):
    """忽略建议：decide 批次(backup=False) 写 ai_dupkeep_ignore；不动 marks。"""
    try:
        prev = load_decision(db, group_key)
    except sqlite3.Error as exc:
        return False, f"忽略失败：{exc}"
    if prev and prev.get("decision") == "ignored":
        return True, "已忽略该组建议（未改动保留项与标记）"
    sug_rels = []
    if isinstance(suggestion, dict):
        for m in suggestion.get("members") or []:
            if isinstance(m, dict) and m.get("rel_path"):
                sug_rels.append(str(m["rel_path"]))
    scope_rels = _merge_rels(sug_rels, _snapshot_rels(prev))
    try:
        existing = db.list_marks_by_group(
            group_key, KIND_DUPLICATE, scope_rels if scope_rels else None)
    except sqlite3.Error as exc:
        return False, f"忽略失败：{exc}"
    snapshot_now = _copy_snapshot(existing)
    old_override = str(prev.get("override_keep_rel") or "") if prev else ""
    old_keep_fn = str(prev.get("keep_filename") or "") if prev else ""
    top = copy.deepcopy(prev.get("marks_snapshot")) if prev else None
    before = _prev_state(prev, snapshot_now)
    sug = suggestion if isinstance(suggestion, dict) else {}
    sug_key = str(sug.get("cache_key") or sug.get("suggestion_key") or
                  (prev.get("suggestion_key") if prev else "") or "")
    model = str(sug.get("model") or
                (prev.get("model") if prev else "") or "")
    if "confidence" in sug and sug.get("confidence") is not None:
        try:
            conf = float(sug.get("confidence"))
        except (TypeError, ValueError):
            conf = 0.0
    else:
        conf = float(prev.get("confidence", 0.0) or 0.0) if prev else 0.0
    reason = str(sug.get("reason")) if ("reason" in sug) else str(
        prev.get("reason", "") if prev else "")
    after = {
        "decision": "ignored",
        "override_keep_rel": old_override,
        "keep_filename": old_keep_fn,
        "marks_snapshot": _copy_snapshot(top) if isinstance(top, list) else None,
        "suggestion_key": sug_key,
        "model": model,
        "confidence": conf,
        "reason": reason,
        "decided_at": _now(),
    }
    summary = f"AI 保留建议：忽略（组 {group_key[:8]}）"
    try:
        batch_id = db.begin_batch("decide", summary, backup=False)
    except Exception as exc:
        return False, f"忽略失败：{exc}"
    try:
        db.apply_dupkeep_ignore_with_log(
            batch_id, group_key, before, after)
    except Exception as exc:
        try:
            db.end_batch(batch_id, f"忽略失败：{exc}")
        except Exception:
            pass
        return False, f"忽略失败：{exc}"
    try:
        db.end_batch(batch_id, "已忽略该组建议（未改动保留项与标记）")
    except Exception:
        pass
    return True, "已忽略该组建议（未改动保留项与标记）"


def undo_suggestion(db, group_key: str):
    """撤销该组最近一条有效原始决定（decide 批次 backup=False）。

    采用：按 before_json.marks_snapshot 单事务恢复 marks；忽略：只回退状态。
    状态被后续改变/缺快照由 LibraryDB 校验并给出原因。
    """
    try:
        active = decision_log.list_active_decisions(db, group_key)
    except sqlite3.Error as exc:
        return False, f"撤销失败：{exc}"
    if not active:
        return False, "没有可撤销的决策"
    entry = active[-1]
    try:
        ok, err = db.decision_undo_check(entry["id"])
    except sqlite3.Error as exc:
        return False, f"撤销失败：{exc}"
    if not ok:
        if "缺少标记快照" in (err or ""):
            return False, "缺少标记快照，拒绝撤销；请重新运行建议"
        return False, err or "没有可撤销的决策"
    summary = f"AI 保留建议：撤销（组 {group_key[:8]}）"
    try:
        batch_id = db.begin_batch("decide", summary, backup=False)
    except Exception as exc:
        return False, f"撤销失败：{exc}"
    try:
        ok2, err2 = db.undo_decision_entry(batch_id, entry["id"])
    except Exception as exc:
        ok2, err2 = False, str(exc)
    if not ok2:
        try:
            db.end_batch(batch_id, f"撤销失败：{err2}")
        except Exception:
            pass
        return False, f"撤销失败：{err2}"
    try:
        db.end_batch(batch_id, "已撤销上一步决策")
    except Exception:
        pass
    return True, "已撤销上一步决策"


def _members_text(infos: list) -> str:
    if not infos:
        return ""
    names = [i.get("filename") or "" for i in infos]
    counts = Counter(names)
    parts = []
    for i in infos:
        fn = i.get("filename") or ""
        rel = i.get("rel_path") or ""
        if counts[fn] > 1 and rel:
            parts.append(rel)
        else:
            parts.append(fn)
    return " / ".join(parts)


def build_review_rows(db, suggestions: list, groups: list, root: str) -> list:
    """建议 + 当前组 + 决策 → 复核对话框行（纯内存计算，重新校验当前组）。"""
    groups_by_key = {}
    for g in groups or []:
        groups_by_key[_group_key_for_group(g, root)] = g
    rows = []
    for sug in suggestions or []:
        if not isinstance(sug, dict):
            continue
        gk = str(sug.get("group_key") or "")
        group = groups_by_key.get(gk) if gk else None
        dec = None
        if gk:
            try:
                dec = load_decision(db, gk)
            except sqlite3.Error:
                dec = None
        status_key = "pending"
        adoptable = False
        norm = None
        if group is None:
            # 旧缓存（无 group_key/version）或组已变化
            if sug.get("version") != SUGGESTION_VERSION or not gk:
                status_key = "legacy"
            else:
                status_key = "stale"
            raw_members = sug.get("members") if isinstance(
                sug.get("members"), list) else []
            m_infos = [{"filename": str(m.get("filename") or ""),
                        "rel_path": str(m.get("rel_path") or "")}
                       for m in raw_members if isinstance(m, dict)]
            label = str(sug.get("label") or "")
            keep_fn = str(sug.get("keep_filename") or sug.get("keep") or "")
            conf = sug.get("confidence", 0.0)
            try:
                conf = float(conf or 0.0)
            except (TypeError, ValueError):
                conf = 0.0
            reason = str(sug.get("reason") or "")
            conflict = bool(sug.get("conflict"))
            keep_display = keep_fn or "—"
            if conflict:
                keep_display = f"{keep_fn}（同名冲突）"
            cur_keep = "—"
            if dec:
                if dec.get("override_keep_rel"):
                    cur_keep = str(dec["override_keep_rel"]).replace(
                        "\\", "/").rsplit("/", 1)[-1]
                elif dec.get("keep_filename"):
                    cur_keep = str(dec["keep_filename"])
            rows.append({
                "group_key": gk,
                "label": label,
                "members_text": _members_text(m_infos),
                "keep_display": keep_display,
                "confidence": conf,
                "reason": reason,
                "current_keep": cur_keep,
                "status": STATUS_TEXT[status_key],
                "status_key": status_key,
                "adoptable": False,
                "can_undo": bool(dec and dec.get("history")),
            })
            continue
        # 当前组存在：重新校验缓存/建议
        infos = _member_infos(group, root)
        norm, verr = validate_suggestion(sug, group, root)
        if norm is None:
            status_key = "legacy" if verr == "legacy" else "stale"
            raw_members = sug.get("members") if isinstance(
                sug.get("members"), list) else []
            m_infos = [{"filename": str(m.get("filename") or ""),
                        "rel_path": str(m.get("rel_path") or "")}
                       for m in raw_members if isinstance(m, dict)] or [
                {"filename": i["filename"], "rel_path": i["rel_path"]}
                for i in infos]
        else:
            m_infos = [{"filename": m["filename"],
                        "rel_path": m["rel_path"]}
                       for m in norm["members"]]
        keep_fn = (norm or {}).get("keep_filename") or str(
            sug.get("keep_filename") or sug.get("keep") or "")
        conflict = bool((norm or {}).get("conflict")
                        if norm is not None else sug.get("conflict"))
        keep_display = keep_fn or "—"
        if conflict:
            keep_display = f"{keep_fn}（同名冲突）"
        rel_map = {i["rel_path"]: i["filename"] for i in infos if i["rel_path"]}
        cur_keep = ""
        if dec and dec.get("override_keep_rel") in rel_map:
            cur_keep = rel_map[dec["override_keep_rel"]]
        elif group.keep is not None:
            cur_keep = str(getattr(group.keep, "filename", "") or "")
        if not cur_keep:
            cur_keep = "—"
        if norm is None:
            adoptable = False
        elif conflict:
            status_key = "conflict"
            adoptable = False
        else:
            adoptable = True
            target = str(norm.get("keep_rel") or "")
            if dec and dec.get("decision") == "adopted" \
                    and dec.get("override_keep_rel") == target:
                status_key = "adopted"
            elif dec and dec.get("decision") == "ignored":
                status_key = "ignored"
            else:
                status_key = "pending"
        try:
            conf = float((norm or sug).get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError):
            conf = 0.0
        rows.append({
            "group_key": gk or _group_key_for_group(group, root),
            "label": str((norm or {}).get("label")
                         or sug.get("label")
                         or getattr(group, "label", "") or ""),
            "members_text": _members_text(m_infos),
            "keep_display": keep_display,
            "confidence": conf,
            "reason": str((norm or {}).get("reason")
                          or sug.get("reason") or ""),
            "current_keep": cur_keep,
            "status": STATUS_TEXT[status_key],
            "status_key": status_key,
            "adoptable": adoptable,
            "can_undo": bool(dec and dec.get("history")),
        })
    return rows