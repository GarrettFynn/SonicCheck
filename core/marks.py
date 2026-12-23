#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一标记生成与决策记忆（DEC-013 批 1）

把「重复 / 假无损 / 疑似升频 / 低分」四类问题统一成标记，供人工在待
处理队列里逐条或批量决定。

标记 ≠ 删除：只有人工确认才会把文件移入隔离区（走 journal，可撤销）。

决策记忆：人工判过 keep / ignored 的标记落库，重新扫描只刷新理由与
严重度，不会把它们推回待处理队列——这是「越用越省事」的关键。

口径提醒：标记只是提示，不参与也不影响 DEC-001 冻结的判定与评分。

core 模块保持 Qt-free。
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from core.drm import channel_hint
from core.library_db import LibraryDB, to_abs, to_rel
from models.result_item import STATUS_DONE, STATUS_DRM

KIND_FAKE = "fake_lossless"     # 假无损
KIND_UPSCALE = "upscale"        # 疑似升频
KIND_LOW_SCORE = "low_score"    # 综合评分偏低
KIND_DUPLICATE = "duplicate"    # 重复组的非保留项
KIND_NEW_SONG = "new_song"      # 新歌哨兵发现的新增/变化文件（v2.2.0 B）
KIND_DRM = "drm_protected"      # 受 DRM 保护，需官方 App 播放（v2.2.0 D）

# 每次扫描按当前结果重新生成的文件级标记；重扫后条件已不成立的旧行需清理
FILE_MARK_KINDS = frozenset({KIND_FAKE, KIND_UPSCALE, KIND_LOW_SCORE, KIND_DRM})

SEV_HIGH = "high"
SEV_MEDIUM = "medium"
SEV_LOW = "low"

STATUS_PENDING = "pending"      # 待人工处理
STATUS_KEEP = "keep"            # 人工确认保留（不再提示）
STATUS_IGNORED = "ignored"      # 人工忽略（不再提示）

KIND_LABELS = {
    KIND_FAKE: "假无损",
    KIND_UPSCALE: "疑似升频",
    KIND_LOW_SCORE: "评分偏低",
    KIND_DUPLICATE: "重复",
    KIND_NEW_SONG: "新歌",
    KIND_DRM: "DRM 保护",
}
SEVERITY_LABELS = {SEV_HIGH: "高", SEV_MEDIUM: "中", SEV_LOW: "低"}

# 评分阈值：六维满分 100，CD 无损约 85+、320kbps MP3 约 70 上下、
# 128kbps MP3 约 60 上下——低于 60 视为「音质偏低」值得人工看一眼。
DEFAULT_LOW_SCORE = 60.0


@dataclass
class Mark:
    rel_path: str
    kind: str
    severity: str
    reason: str
    group_key: str = ""
    suggestion: str = ""
    # 以下仅供 UI 展示，不入库
    abs_path: str = ""
    filename: str = ""


def group_key_of(rel_paths: list) -> str:
    """重复组标识：成员相对路径排序后哈希。

    成员变了（新增/移走一个重复）→ key 变 → 重新提示，符合直觉：
    情况变了就不该沿用旧决定。
    """
    joined = "\n".join(sorted(p for p in rel_paths if p))
    return hashlib.blake2b(joined.encode("utf-8"), digest_size=8).hexdigest()


def build_duplicate_marks(group, root: str) -> list:
    """单个重复组的 duplicate 标记（口径与 v2.3.0 build_marks 完全一致）"""
    marks: list = []
    keep = group.keep
    if keep is None:
        return marks
    rels = [to_rel(root, i.filepath) for i in group.items]
    key = group_key_of(rels)
    note = f"（{group.fp_note}）" if getattr(group, "fp_note", "") else ""
    for item in group.clear:
        rel = to_rel(root, item.filepath)
        if not rel:
            continue
        marks.append(Mark(
            rel_path=rel, kind=KIND_DUPLICATE, severity=SEV_HIGH,
            reason=f"与「{keep.filename}」重复{note}",
            group_key=key,
            suggestion=f"建议移入隔离区，保留 {keep.filename}",
            abs_path=item.filepath, filename=item.filename))
    return marks


def build_marks(items: list, root: str, groups: list = None,
                low_score_threshold: float = DEFAULT_LOW_SCORE) -> list:
    """从扫描结果与去重分组生成标记（不落库）。

    items：ResultItem 列表（只处理分析成功的行）
    root ：曲库根（用于把绝对路径转成相对路径）
    groups：core.deduper.find_duplicate_groups() 的结果（可选）
    """
    marks: list = []

    for item in items:
        if getattr(item, "status", "") == STATUS_DRM:
            rel = to_rel(root, item.filepath)
            if not rel:
                continue
            detail = getattr(item, "detail", None) or {}
            reason = (item.error_message
                      or detail.get("drm_reason") or "受 DRM 保护")
            marks.append(Mark(
                rel_path=rel, kind=KIND_DRM, severity=SEV_HIGH,
                reason=reason, suggestion=channel_hint(),
                abs_path=item.filepath, filename=item.filename))
            continue
        if getattr(item, "status", "") != STATUS_DONE:
            continue
        rel = to_rel(root, item.filepath)
        if not rel:
            continue
        detail = getattr(item, "detail", None) or {}
        # 数据不足（静音/过短）的行评分无意义，不标低分
        insufficient = bool(detail.get("insufficient"))

        if item.is_fake:
            marks.append(Mark(
                rel_path=rel, kind=KIND_FAKE, severity=SEV_HIGH,
                reason="；".join(item.fake_reasons) or "判定为假无损",
                suggestion="建议移入隔离区，或重新获取真无损源",
                abs_path=item.filepath, filename=item.filename))
            continue   # 已判假无损，不再叠加低分标记（同一问题不报两次）

        hint = detail.get("upscale_hint") or ""
        if hint:
            marks.append(Mark(
                rel_path=rel, kind=KIND_UPSCALE, severity=SEV_MEDIUM,
                reason=hint,
                suggestion="疑似有损源升频，建议结合频谱核实",
                abs_path=item.filepath, filename=item.filename))
            continue

        if not insufficient and item.score < low_score_threshold:
            marks.append(Mark(
                rel_path=rel, kind=KIND_LOW_SCORE,
                severity=SEV_MEDIUM if item.score < low_score_threshold - 15
                else SEV_LOW,
                reason=f"综合评分 {item.score} 低于阈值 {low_score_threshold:g}",
                suggestion="音质偏低，建议核实来源",
                abs_path=item.filepath, filename=item.filename))

    for g in groups or []:
        marks.extend(build_duplicate_marks(g, root))
    return marks


def reconcile_duplicate_group(db: LibraryDB, group, root: str) -> dict:
    """按当前保留项协调单个重复组的 duplicate 标记（v2.4）。

    先清 scope 内旧组/旧 key duplicate 标记，再写入新行；同组同 rel 的
    既有 status/created/decided_at 原样保留。一次单事务替换，不在循环里
    调用提交型方法。返回 {"deleted", "inserted", "updated"}。
    """
    rels = [to_rel(root, i.filepath) for i in group.items]
    scope_rels = list(dict.fromkeys(r for r in rels if r))
    key = group_key_of(rels)
    existing = db.list_marks_by_group(key, KIND_DUPLICATE, scope_rels)
    preserved = {(r["rel_path"], r["group_key"]): r for r in existing}
    final_rows = []
    updated = 0
    for m in build_duplicate_marks(group, root):
        old = preserved.get((m.rel_path, m.group_key))
        if old is not None:
            updated += 1
        final_rows.append({
            "rel_path": m.rel_path,
            "kind": m.kind,
            "group_key": m.group_key,
            "severity": m.severity,
            "reason": m.reason,
            "suggestion": m.suggestion,
            "status": old["status"] if old is not None else STATUS_PENDING,
            "created": old["created"] if old is not None else "",
            "decided_at": old["decided_at"] if old is not None else "",
        })
    res = db.replace_duplicate_marks(key, scope_rels, final_rows)
    return {"deleted": int(res.get("deleted", 0)),
            "inserted": int(res.get("inserted", 0)),
            "updated": updated}


def sync_marks(db: LibraryDB, marks: list) -> dict:
    """把标记同步进状态库。已人工决定的标记只刷新理由，不改状态。

    返回 {"new": 新增, "refreshed": 刷新待处理, "kept_decided": 已决定保留原状}
    """
    existing = {(m["rel_path"], m["kind"], m["group_key"]): m["status"]
                for m in db.list_marks()}
    stats = {"new": 0, "refreshed": 0, "kept_decided": 0}
    for m in marks:
        key = (m.rel_path, m.kind, m.group_key)
        before = existing.get(key)
        db.upsert_mark(m.rel_path, m.kind, m.severity, m.reason,
                       m.group_key, m.suggestion)
        if before is None:
            stats["new"] += 1
        elif before != STATUS_PENDING:
            stats["kept_decided"] += 1
        else:
            stats["refreshed"] += 1
    return stats


def prune_stale_file_marks(db: LibraryDB, items: list, marks: list) -> int:
    """清理当前已完成/DRM 结果中已不再成立的旧文件级标记。

    只处理当前结果中 status 为 done/drm 的轨道，且只动文件级标记
    （假无损/疑似升频/低分/DRM），不动重复组、新歌哨兵标记或其他曲目。
    条件仍成立时保留原状态（决策记忆由 sync_marks 负责）。
    """
    scope_rels = set()
    for item in items:
        if getattr(item, "status", "") not in (STATUS_DONE, STATUS_DRM):
            continue
        rel = to_rel(db.root, item.filepath)
        if rel:
            scope_rels.add(rel)
    if not scope_rels:
        return 0
    active = {(m.rel_path, m.kind, m.group_key) for m in marks
              if m.kind in FILE_MARK_KINDS and not m.group_key}
    removed = 0
    for row in db.list_marks():
        if row["rel_path"] not in scope_rels:
            continue
        if row["kind"] not in FILE_MARK_KINDS or row["group_key"]:
            continue
        if (row["rel_path"], row["kind"], row["group_key"]) in active:
            continue
        removed += db.delete_mark_for_key(
            row["rel_path"], row["kind"], row["group_key"])
    return removed


def pending_marks(db: LibraryDB) -> list:
    """待处理队列（按严重度排序）"""
    return db.list_marks(status=STATUS_PENDING)


def decide_marks(db: LibraryDB, mark_ids: list, status: str) -> int:
    """批量人工决定，返回改动的条数。status 必须是 keep/ignored/pending。

    注意：不要与 core.incremental.decide（增量判定）同名——控制器两个都
    要用，同名导入会互相覆盖（批 1 接线时实测踩过，巡检抓到的）。
    """
    if status not in (STATUS_KEEP, STATUS_IGNORED, STATUS_PENDING):
        raise ValueError(f"未知标记状态: {status}")
    n = 0
    for mid in mark_ids:
        db.set_mark_status(mid, status)
        n += 1
    return n


def dismiss_marks_of(db: LibraryDB, abs_paths: list) -> int:
    """文件被移入隔离区后清掉它的标记（撤销回来重新扫描会重新生成）"""
    n = 0
    for p in abs_paths:
        rel = to_rel(db.root, p)
        if rel:
            n += db.delete_marks_of(rel)
    return n


def enrich(db: LibraryDB, rows: list) -> list:
    """给库里的标记行补上绝对路径与文件名（UI 展示用，不改库）

    绝对路径必须 resolve：扫描器返回的是 resolve 后的路径（core/scanner.py），
    而 db.root 是用户选的原路径——临时目录/8.3 短名等场景下两者字符串不同，
    不 resolve 会让标记匹配不到表格行（批 1 冒烟实测踩过）。
    """
    out = []
    for r in rows:
        d = dict(r)
        abs_path = to_abs(db.root, d["rel_path"])
        try:
            abs_path = str(Path(abs_path).resolve())
        except OSError:
            pass
        d["abs_path"] = abs_path
        d["filename"] = Path(abs_path).name
        d["kind_label"] = KIND_LABELS.get(d["kind"], d["kind"])
        d["severity_label"] = SEVERITY_LABELS.get(d["severity"], d["severity"])
        out.append(d)
    return out
