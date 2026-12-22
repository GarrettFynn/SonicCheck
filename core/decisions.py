"""统一决策账本（v2.6，schema 6）的上层读取/写入封装。

- 所有 SQL 都在 ``core/library_db.py``；本模块只组织参数与展示文案，保持 Qt-free。
- ``decision_log`` 是 append-only：撤销写 ``undo`` 行并把原行 ``undone=1``；
  撤销 ``undo`` 行 = 重做（写 ``redo`` 行）。
- ``record_decision`` 只做低层单条追加；上层循环/组合操作必须走
  ``LibraryDB`` 的单连接单事务组合方法，禁止在循环里逐条提交拼事务。
"""
from __future__ import annotations

from .library_db import LibraryDB

DECISION_KIND_LABELS = {
    "mark_keep": "标记保留",
    "mark_ignore": "标记忽略",
    "mark_pending": "标记恢复待处理",
    "ai_dupkeep_adopt": "AI 保留建议采用",
    "ai_dupkeep_ignore": "AI 保留建议忽略",
    "undo": "撤销决定",
    "redo": "重做决定",
}

ORIGINAL_DECISION_KINDS = (
    "mark_keep", "mark_ignore", "mark_pending",
    "ai_dupkeep_adopt", "ai_dupkeep_ignore",
)

MARK_STATUS_TO_KIND = {
    "keep": "mark_keep",
    "ignored": "mark_ignore",
    "pending": "mark_pending",
}


def decision_label(kind: str) -> str:
    return DECISION_KIND_LABELS.get(str(kind or ""), str(kind or "决定"))


def record_decision(db: LibraryDB, batch_id: int, kind: str, subject: str,
                    rel_path: str = "", before: dict = None,
                    after: dict = None, note: str = "") -> int:
    """低层追加一条决定回执（只写 decision_log，不夹带其它状态更新）。"""
    return db.append_decision(
        batch_id, kind, subject, rel_path=rel_path,
        before=before, after=after, note=note)


def decision_entries(db: LibraryDB, batch_id: int = None,
                     subject: str = None) -> list:
    """读回执条目（含 undone/undo_of 与解析后的 before/after）。"""
    return db.list_decisions(batch_id=batch_id, subject=subject)


def effective_dupkeep_override(db: LibraryDB, group_key: str) -> str:
    """该组当前生效的保留项：最新未撤销 ai_dupkeep_adopt 的 override。

    ignore 不改 override；撤销靠前的 adopt 后自动暴露更早的 adopt；没有返回空串。
    """
    return db.effective_dupkeep_override(group_key)


def list_effective_dupkeep_overrides(db: LibraryDB) -> dict:
    """全部组当前生效保留项（group_key → override_keep_rel）。"""
    rows = db.list_decisions(kind="ai_dupkeep_adopt", undone=0)
    out = {}
    for r in rows:
        override = str(r["after"].get("override_keep_rel") or "")
        if override:
            out[str(r["subject"])] = override
    return out


def list_active_decisions(db: LibraryDB, subject: str) -> list:
    """该对象仍有效（未撤销）的原始决定（不含 undo/redo 链记录）。"""
    rows = db.list_decisions(subject=str(subject), undone=0)
    return [r for r in rows if r["kind"] in ORIGINAL_DECISION_KINDS]


def apply_mark_decisions_with_log(db: LibraryDB, batch_id: int,
                                  mark_ids: list, status: str) -> dict:
    """标记决定：写 decision_log + 更新 marks，单连接单事务。"""
    return db.apply_mark_decisions_with_log(batch_id, mark_ids, status)


def apply_mark_decisions_batch(db: LibraryDB, batch_id: int,
                               decisions: list) -> dict:
    """一个 decide 批次内同时写多组标记决定（如 keep + ignore），单事务。"""
    return db.apply_mark_decisions_batch(batch_id, decisions)


def undo_decision_entry(db: LibraryDB, undo_batch_id: int,
                        entry_id: int) -> tuple:
    return db.undo_decision_entry(undo_batch_id, entry_id)


def redo_decision_entry(db: LibraryDB, undo_batch_id: int,
                        entry_id: int) -> tuple:
    return db.redo_decision_entry(undo_batch_id, entry_id)


def decision_summary(row: dict) -> str:
    """把一条 decision_log 行压成可读摘要（回执中心/导出用）。"""
    if not isinstance(row, dict):
        return ""
    kind = str(row.get("kind") or "")
    after = row.get("after") or {}
    before = row.get("before") or {}
    label = decision_label(kind)
    if kind.startswith("mark_"):
        return f"{label} · 标记 #{row.get('subject', '')}"
    if kind == "ai_dupkeep_adopt":
        keep = str(after.get("keep_filename") or
                   after.get("override_keep_rel") or "")
        return f"{label} · 保留 {keep}".rstrip()
    if kind == "ai_dupkeep_ignore":
        return f"{label} · 组 {str(row.get('subject') or '')[:12]}"
    if kind == "undo":
        return f"{label}（对应回执 #{row.get('undo_of', '')}）"
    if kind == "redo":
        return f"{label}（对应回执 #{row.get('undo_of', '')}）"
    # 兜底显示 before → after 关键字段
    return f"{label} · {str(before.get('status') or '')} → {str(after.get('status') or '')}".rstrip(" ·")