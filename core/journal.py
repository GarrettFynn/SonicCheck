#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""变更日志写入与按批次撤销（DEC-013 批 0）

口径：
- 只追加：撤销不删记录，而是写一条反向条目（action=undo, undo_of=原条 id）
  并把原条标 undone——审计链完整，「撤销的撤销」自然就是重做。
- 宁漏勿错（AGENTS.md）：撤销遇到「文件已不在」「原位置被占用」一律跳过
  并说明原因，绝不覆盖、绝不删除任何文件。
- 不可逆动作（安全模式复制、歌单复制、格式解锁产出）如实记账但标
  reversible=0：撤销计划跳过它们，报告里列出需人工处理。

core 模块保持 Qt-free。
"""

import os
from dataclasses import dataclass
from pathlib import Path

from core.deduper import CLEAR_DIR_NAME
from core.library_db import LibraryDB, to_rel

ACTION_RENAME = "rename"          # 一键重命名（加质量标记）
ACTION_TAG_RENAME = "tag_rename"  # 标签改名
ACTION_MOVE = "move"              # 去重清除：移入 _待清除/
ACTION_RESTORE = "restore"        # 还原清除：_待清除/ → 原位
ACTION_COPY = "copy"              # 安全模式改名 / 歌单复制（产出副本）
ACTION_UNLOCK = "unlock"          # 格式解锁产出
ACTION_TAG_WRITE = "tag_write"    # 写回文件标签（v2.2.0 A1，从备份恢复）
ACTION_ORGANIZE = "organize"      # 按模板归整目录（v2.2.0 A2）
ACTION_UNDO = "undo"              # 撤销条目（可再撤销 = 重做）

# 可自动撤销的动作：同一文件系统内的改名/移动，反向操作即还原；
# tag_write 从备份恢复（build_undo_plan/execute_undo 单独处理）
REVERSIBLE_ACTIONS = {ACTION_RENAME, ACTION_TAG_RENAME, ACTION_MOVE,
                      ACTION_RESTORE, ACTION_TAG_WRITE, ACTION_ORGANIZE,
                      ACTION_UNDO}

ACTION_LABELS = {
    ACTION_RENAME: "一键重命名",
    ACTION_TAG_RENAME: "标签改名",
    ACTION_MOVE: "去重清除（移入 _待清除）",
    ACTION_RESTORE: "还原清除",
    ACTION_COPY: "复制产出",
    ACTION_UNLOCK: "格式解锁",
    ACTION_TAG_WRITE: "写回标签",
    ACTION_ORGANIZE: "目录归整",
    ACTION_UNDO: "撤销",
}


@dataclass
class UndoOp:
    journal_id: int
    src: str        # 当前位置（要移走的）
    dst: str        # 还原到的位置
    reason: str
    action: str = "move"  # move=反向改名/移动；tag_write=从备份恢复


def _in_scan_scope(rel: str) -> bool:
    """该相对路径是否在扫描范围内（曲库内且不在 _待清除/）。"""
    if not rel:
        return False
    return CLEAR_DIR_NAME not in rel.split("/")


def sync_track_key(db: LibraryDB, old_abs: str, new_abs: str) -> None:
    """文件改名/移动后同步 tracks 缓存键（否则下次扫描把同一文件当新文件重算）。

    只在两侧都在扫描范围内时同步：改名要同步；去重移入 _待清除/ 与还原
    清除**不能**同步——_待清除 不参与扫描，保留原路径记录反而让「还原后
    仍命中缓存」成立。安全模式产出在曲库外，to_rel 为空，同样不同步。
    """
    old_rel, new_rel = to_rel(db.root, old_abs), to_rel(db.root, new_abs)
    if not (_in_scan_scope(old_rel) and _in_scan_scope(new_rel)):
        return
    db.rename_track(old_rel, new_rel)


def record_ops(db: LibraryDB, batch_id: int, action: str, results: list,
               reversible: bool = None) -> tuple:
    """把 execute_ops() 的 [(op, ok, error)] 逐条落 journal。

    返回 (成功条数, 失败条数)。op 需带 old_path / new_path（renamer.RenameOp
    与 deduper.MoveOp 都满足），reason/group_label 有则取之。
    """
    if reversible is None:
        reversible = action in REVERSIBLE_ACTIONS
    ok_cnt = 0
    fail_cnt = 0
    for op, ok, err in results:
        reason = (getattr(op, "reason", "") or getattr(op, "group_label", "")
                  or "")
        kind = getattr(op, "kind", "")
        if kind:
            reason = f"{reason} [{kind}]" if reason else f"[{kind}]"
        db.append_journal(
            batch_id, action,
            src=str(getattr(op, "old_path", "")),
            dst=str(getattr(op, "new_path", "")),
            reason=reason, ok=bool(ok), error=str(err or ""),
            reversible=bool(reversible))
        if ok:
            ok_cnt += 1
            if reversible:
                sync_track_key(db, str(op.old_path), str(op.new_path))
        else:
            fail_cnt += 1
    return ok_cnt, fail_cnt


def record_one(db: LibraryDB, batch_id: int, action: str, src: str, dst: str,
               reason: str = "", ok: bool = True, error: str = "",
               reversible: bool = False) -> int:
    """单条记账（解锁产出等非计划型动作）"""
    return db.append_journal(batch_id, action, src=src, dst=dst, reason=reason,
                             ok=ok, error=error, reversible=reversible)


def build_undo_plan(db: LibraryDB, batch_id: int,
                    entry_ids: list = None) -> tuple:
    """按 journal 倒序生成反向操作（可选只针对选中条目）。

    entry_ids=None 或空列表 = 整批（旧行为完全不变）。
    返回 (plan, skipped)：skipped 为 (路径, 原因)——文件已不在记录位置、
    原位置已被占用、记录缺路径。冲突项一律跳过，不覆盖不删除。
    """
    plan: list = []
    skipped: list = []
    ids = list(entry_ids) if entry_ids else None
    for e in db.undoable_entries(batch_id, ids):
        if e.get("action") == ACTION_TAG_WRITE:
            orig, backup = e["src"], e["dst"]
            if not orig or not backup:
                skipped.append((orig or backup or "?",
                                "记录缺少路径，无法自动撤销"))
                continue
            if not Path(orig).is_file():
                skipped.append((orig, "文件已不在记录位置"
                                      "（可能已被后续操作移动或手动删除）"))
                continue
            if not Path(backup).is_file():
                skipped.append((orig, "写标签前的备份文件不存在，无法恢复"))
                continue
            from core.tag_writer import parse_post_hash, _sha256_file
            expected = parse_post_hash(e.get("reason", ""))
            if expected and _sha256_file(orig) != expected:
                skipped.append((orig, "文件在写标签后又被修改，撤销会覆盖新内容"))
                continue
            plan.append(UndoOp(int(e["id"]), orig, backup,
                               "撤销 写回标签", action=ACTION_TAG_WRITE))
            continue
        cur, back = e["dst"], e["src"]
        if not cur or not back:
            skipped.append((cur or back or "?",
                            "记录缺少路径，无法自动撤销"))
            continue
        if not Path(cur).exists():
            skipped.append((cur, "文件已不在记录位置"
                                 "（可能已被后续操作移动或手动删除）"))
            continue
        if Path(back).exists():
            skipped.append((cur, f"原位置已被占用: {Path(back).name}"))
            continue
        plan.append(UndoOp(int(e["id"]), cur, back,
                           f"撤销 {ACTION_LABELS.get(e['action'], e['action'])}"))
    return plan, skipped


def execute_undo(db: LibraryDB, batch_id: int, undo_batch_id: int,
                 entry_ids: list = None) -> tuple:
    """执行撤销计划：反向移动 + 写 undo 条目 + 原条标 undone。

    entry_ids=None/空 = 整批；传列表时只撤销选中条目（未选中不动）。
    返回 (成功, 失败, skipped)。单条失败不中断整批（与 execute_ops 同口径）。
    """
    plan, skipped = build_undo_plan(db, batch_id, entry_ids=entry_ids)
    ok_cnt = 0
    fail_cnt = 0
    for op in plan:
        if op.action == ACTION_TAG_WRITE:
            try:
                from core.tag_writer import refresh_track_cache, restore_backup
                restore_backup(op.src, op.dst)
            except Exception as exc:
                fail_cnt += 1
                db.append_journal(undo_batch_id, ACTION_UNDO, src=op.src,
                                  dst=op.dst, reason=op.reason, ok=False,
                                  error=str(exc), reversible=False)
                continue
            ok_cnt += 1
            jid = db.append_journal(undo_batch_id, ACTION_UNDO, src=op.src,
                                    dst=op.dst, reason=op.reason, ok=True,
                                    reversible=False, undo_of=op.journal_id)
            db.mark_undone(op.journal_id, jid)
            try:
                refresh_track_cache(db, op.src)
            except Exception:
                pass
            continue
        try:
            dst = Path(op.dst)
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.rename(op.src, op.dst)
        except OSError as exc:
            fail_cnt += 1
            db.append_journal(undo_batch_id, ACTION_UNDO, src=op.src,
                              dst=op.dst, reason=op.reason, ok=False,
                              error=str(exc), reversible=True)
            continue
        ok_cnt += 1
        jid = db.append_journal(undo_batch_id, ACTION_UNDO, src=op.src,
                                dst=op.dst, reason=op.reason, ok=True,
                                reversible=True, undo_of=op.journal_id)
        db.mark_undone(op.journal_id, jid)
        sync_track_key(db, op.src, op.dst)
    return ok_cnt, fail_cnt, skipped
