#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整理回执聚合、批次/条目级撤销与导出（v2.6.0，Qt-free）

- 回执 = batches + journal（文件操作）+ decision_log（人工决定/撤销/重做）；
- 回执中心不依赖 change_report.batch_stats 的旧口径，自行聚合成功/失败/
  可撤销/已撤销；空批次照常展示；
- 撤销支持整批（entry_ids 为空/None）与条目级（(source, entry_id) 列表）；
  文件条目走 journal.build_undo_plan/execute_undo（扩展 entry_ids），决定
  条目走 decision_log 的 undo/redo（单事务）；冲突/状态已变一律跳过并说明；
- 导出 .md/.csv/.html 单文件，撞名自动加 (n) 不覆盖，CSV 防公式注入；
- 本模块不手写 SQL（全部通过 LibraryDB 方法），保持 Qt-free。
"""

import csv
import html
from dataclasses import dataclass, field
from pathlib import Path

from core import journal as journal_mod
from core.csv_exporter import _esc_formula
from core.decisions import (DECISION_KIND_LABELS, decision_label,
                            decision_summary)
from core.journal import ACTION_UNDO, ACTION_LABELS
from core.library_db import LibraryDB

BATCH_KIND_LABELS = {
    "scan": "扫描入库",
    "rename": "一键重命名",
    "tag_rename": "标签改名",
    "dedupe": "去重清除",
    "quarantine": "隔离区处置（待处理队列）",
    "restore": "还原清除",
    "playlist": "歌单导入",
    "unlock": "格式解锁",
    "tag_write": "写回标签",
    "organize": "目录归整",
    "decide": "人工决定",
    "undo": "撤销",
}

_DECISION_REVERSIBLE_KINDS = {
    "mark_keep", "mark_ignore", "mark_pending",
    "ai_dupkeep_adopt", "ai_dupkeep_ignore", "undo", "redo",
}


@dataclass
class ReceiptEntry:
    source: str                 # "journal" | "decision"
    entry_id: int
    action: str                 # 原始 action/kind
    label: str                  # 展示动作名
    target: str                 # 对象摘要（文件路径/决定对象）
    ok: bool = True
    reversible: bool = True     # 是否具备撤销能力（不代表当前一定可执行）
    undone: bool = False
    reason: str = ""
    details: dict = field(default_factory=dict)

    def token(self) -> tuple:
        return (self.source, int(self.entry_id))


@dataclass
class ReceiptBatch:
    batch_id: int
    kind: str
    started: str
    finished: str
    summary: str
    entries: list = field(default_factory=list)
    undoable_count: int = 0
    undone_count: int = 0

    @property
    def kind_label(self) -> str:
        return BATCH_KIND_LABELS.get(self.kind, self.kind)

    @property
    def is_finished(self) -> bool:
        return bool(self.finished)


def _journal_target(e: dict) -> str:
    src = str(e.get("src") or "")
    dst = str(e.get("dst") or "")
    if src and dst:
        return f"{src} → {dst}"
    return src or dst or "?"


def _journal_entry(e: dict) -> ReceiptEntry:
    action = str(e.get("action") or "")
    ok = bool(e.get("ok"))
    reversible = bool(ok and e.get("reversible"))
    reason = str(e.get("error") or "") if not ok else str(
        e.get("reason") or "")
    return ReceiptEntry(
        source="journal",
        entry_id=int(e["id"]),
        action=action,
        label=ACTION_LABELS.get(action, action or "文件操作"),
        target=_journal_target(e),
        ok=ok,
        reversible=reversible,
        undone=bool(e.get("undone")),
        reason=reason,
        details=dict(e),
    )


def _decision_target(d: dict) -> str:
    rel = str(d.get("rel_path") or "")
    subject = str(d.get("subject") or "")
    if rel:
        return rel
    if d.get("kind", "").startswith("mark_"):
        return f"标记 #{subject}"
    return f"决定对象 {subject}" if subject else "决定对象"


def _decision_entry(d: dict) -> ReceiptEntry:
    kind = str(d.get("kind") or "")
    target = _decision_target(d)
    summary = d.get("note") or decision_summary(d)
    return ReceiptEntry(
        source="decision",
        entry_id=int(d["id"]),
        action=kind,
        label=decision_label(kind),
        target=target,
        ok=True,
        reversible=kind in _DECISION_REVERSIBLE_KINDS,
        undone=bool(d.get("undone")),
        reason=str(summary or ""),
        details={
            "subject": str(d.get("subject") or ""),
            "rel_path": str(d.get("rel_path") or ""),
            "before": d.get("before") or {},
            "after": d.get("after") or {},
            "undo_of": int(d.get("undo_of") or 0),
            "note": str(d.get("note") or ""),
            "ts": str(d.get("ts") or ""),
        },
    )


def receipt_detail(db: LibraryDB, batch_id: int):
    """单批次回执明细（合并 journal + decision_log；无批次返回 None）。"""
    b = db.get_batch(batch_id)
    if b is None:
        return None
    entries = []
    for e in db.journal_of_batch(batch_id):
        entries.append(_journal_entry(e))
    for d in db.list_decisions(batch_id=batch_id):
        entries.append(_decision_entry(d))
    undoable_count = sum(
        1 for e in entries
        if e.ok and e.reversible and not e.undone)
    undone_count = sum(1 for e in entries if e.undone)
    return ReceiptBatch(
        batch_id=int(b["id"]),
        kind=str(b.get("kind") or ""),
        started=str(b.get("started") or ""),
        finished=str(b.get("finished") or ""),
        summary=str(b.get("summary") or ""),
        entries=entries,
        undoable_count=undoable_count,
        undone_count=undone_count,
    )


def list_receipt_batches(db: LibraryDB, limit: int = 100,
                         kind: str = None,
                         undoable_only: bool = False) -> list:
    """批次倒序回执摘要；可按类型/是否仍有可撤销条目筛选。"""
    fetch = int(limit) * 5 if (kind or undoable_only) else int(limit)
    fetch = max(fetch, int(limit), 50)
    out = []
    for b in db.list_batches(limit=fetch):
        detail = receipt_detail(db, int(b["id"]))
        if detail is None:
            continue
        if kind and detail.kind != kind:
            continue
        if undoable_only and detail.undoable_count <= 0:
            continue
        out.append(detail)
        if len(out) >= int(limit):
            break
    return out


def _parse_token(item):
    """把 UI/调用方传入的选中项统一成 (source, entry_id)。"""
    if isinstance(item, ReceiptEntry):
        return item.source, int(item.entry_id)
    if isinstance(item, dict):
        src = str(item.get("source") or "")
        try:
            eid = int(item.get("entry_id", item.get("id", 0)))
        except (TypeError, ValueError):
            return "", 0
        return src, eid
    if isinstance(item, (tuple, list)) and len(item) == 2:
        try:
            return str(item[0]), int(item[1])
        except (TypeError, ValueError):
            return "", 0
    try:
        eid = int(item)
    except (TypeError, ValueError):
        return "", 0
    return "", eid


def _resolve_selection(entries: list, entry_ids):
    """None 表示整批；否则返回 {(source, entry_id)}（未知 id 也保留用于报跳过）。"""
    if not entry_ids:
        return None
    tokens = set()
    journal_ids = {e.entry_id for e in entries if e.source == "journal"}
    decision_ids = {e.entry_id for e in entries if e.source == "decision"}
    for item in entry_ids:
        src, eid = _parse_token(item)
        if src not in ("journal", "decision"):
            # 裸 int：按当前批次归属消歧；两边都有时优先文件条目
            if eid in journal_ids:
                src = "journal"
            elif eid in decision_ids:
                src = "decision"
            else:
                src = "journal"
        tokens.add((src, int(eid)))
    return tokens


def _skip(source: str, entry_id: int, target: str, reason: str) -> dict:
    return {"source": source, "entry_id": int(entry_id or 0),
            "target": str(target or ""), "reason": str(reason or "")}


def _journal_skip_dicts(skipped: list, entries: list) -> list:
    """journal 的 skipped 是 (路径, 原因)；映射回 entry_id（能匹配则匹配）。"""
    out = []
    for item in skipped or []:
        if isinstance(item, dict):
            out.append(item)
            continue
        target, reason = (item + ("", ""))[:2] if isinstance(item, tuple) \
            else (str(item), "")
        eid = 0
        for e in entries:
            if e.source == "journal" and target and (
                    target == e.target
                    or target == str(e.details.get("src") or "")
                    or target == str(e.details.get("dst") or "")):
                eid = e.entry_id
                break
        out.append(_skip("journal", eid, target, reason))
    return out


def _dedupe_skipped(items: list) -> list:
    seen, out = set(), []
    for s in items:
        key = (s.get("source"), s.get("entry_id"),
               s.get("target"), s.get("reason"))
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def build_receipt_undo_plan(db: LibraryDB, batch_id: int,
                            entry_ids: list = None) -> tuple:
    """生成撤销计划：(journal_plan, decision_plan, skipped)。

    - entry_ids 为空/None = 整批；否则元素为 (source, entry_id) 或 ReceiptEntry；
    - journal 部分复用扩展后的 journal.build_undo_plan；
    - decision 部分逐条调用 LibraryDB.decision_undo_check 校验当前状态；
    - skipped 统一为 dict（source/entry_id/target/reason）。
    """
    detail = receipt_detail(db, batch_id)
    if detail is None:
        return [], [], [_skip("", 0, f"批次 #{batch_id}", "批次不存在")]
    entries = detail.entries
    selection = _resolve_selection(entries, entry_ids)
    skipped = []
    decision_plan = []

    if selection is None:
        journal_plan, jskip = journal_mod.build_undo_plan(db, batch_id)
        skipped.extend(_journal_skip_dicts(jskip, entries))
        decisions = db.list_decisions(batch_id=batch_id)
        for d in reversed(decisions):
            eid = int(d["id"])
            if d.get("undone"):
                skipped.append(_skip("decision", eid,
                                     _decision_target(d), "该条目已撤销"))
                continue
            ok, err = db.decision_undo_check(eid)
            if ok:
                decision_plan.append(d)
            else:
                skipped.append(_skip("decision", eid,
                                     _decision_target(d), err))
        return journal_plan, decision_plan, _dedupe_skipped(skipped)

    entry_map = {e.token(): e for e in entries}
    jids = sorted((eid for src, eid in selection if src == "journal"))
    dids = sorted((eid for src, eid in selection if src == "decision"),
                  reverse=True)
    journal_plan = []
    if jids:
        journal_plan, jskip = journal_mod.build_undo_plan(
            db, batch_id, entry_ids=jids)
        skipped.extend(_journal_skip_dicts(jskip, entries))
        planned_ids = {op.journal_id for op in journal_plan}
        skip_ids = {s.get("entry_id") for s in skipped
                    if s.get("source") == "journal"}
        for jid in jids:
            if jid in planned_ids or jid in skip_ids:
                continue
            e = entry_map.get(("journal", jid))
            if e is None:
                skipped.append(_skip("journal", jid, f"条目 #{jid}",
                                     "条目不存"))
            elif e.undone:
                skipped.append(_skip("journal", jid, e.target,
                                     "该条目已撤销"))
            elif not e.ok:
                skipped.append(_skip("journal", jid, e.target,
                                     "原条目失败，不可撤销"))
            elif not e.reversible:
                skipped.append(_skip("journal", jid, e.target,
                                     "不可自动撤销（需人工处理）"))
            else:
                skipped.append(_skip("journal", jid, e.target,
                                     "当前无法撤销（文件冲突或不可逆）"))
    for did in dids:
        e = entry_map.get(("decision", did))
        if e is None:
            skipped.append(_skip("decision", did, f"条目 #{did}",
                                 "条目不存"))
            continue
        if e.undone:
            skipped.append(_skip("decision", did, e.target,
                                 "该条目已撤销"))
            continue
        ok, err = db.decision_undo_check(did)
        if ok:
            row = db.get_decision(did)
            if row is not None:
                decision_plan.append(row)
        else:
            skipped.append(_skip("decision", did, e.target, err))
    return journal_plan, decision_plan, _dedupe_skipped(skipped)


def execute_receipt_undo(db: LibraryDB, batch_id: int,
                         entry_ids: list = None) -> tuple:
    """执行回执撤销，返回 (成功数, 失败数, skipped, undo_batch_id)。

    - 有文件条目 -> begin_batch("undo") 自动备份；纯决定撤销 backup=False；
    - 无可撤销项时不新建批次，返回 undo_batch_id=0；
    - decision 条目中 kind='undo' 的撤销 = 重做（redo_decision_entry）。
    """
    journal_plan, decision_plan, skipped = build_receipt_undo_plan(
        db, batch_id, entry_ids=entry_ids)
    skipped = list(skipped)
    if not journal_plan and not decision_plan:
        return 0, 0, _dedupe_skipped(skipped), 0
    has_files = bool(journal_plan)
    label = "文件操作" if has_files else "决定"
    summary = f"撤销批次 #{batch_id}（{label}）"
    undo_batch_id = db.begin_batch(
        "undo", summary, backup=has_files)
    ok_total = fail_total = 0
    if journal_plan:
        jids = [op.journal_id for op in journal_plan]
        ok, fail, jskip = journal_mod.execute_undo(
            db, batch_id, undo_batch_id, entry_ids=jids)
        ok_total += ok
        fail_total += fail
        skipped.extend(_journal_skip_dicts(jskip, []))
    for d in decision_plan:
        did = int(d["id"])
        try:
            if d.get("kind") == "undo":
                ok, err = db.redo_decision_entry(undo_batch_id, did)
            else:
                ok, err = db.undo_decision_entry(undo_batch_id, did)
        except Exception as exc:
            ok, err = False, f"失败（已回滚）: {exc}"
        if ok:
            ok_total += 1
        elif "已回滚" in (err or "") or "失败" in (err or ""):
            fail_total += 1
            skipped.append(_skip("decision", did, _decision_target(d),
                                 err or "撤销失败"))
        else:
            skipped.append(_skip("decision", did, _decision_target(d),
                                 err or "当前状态已变，已跳过"))
    skipped = _dedupe_skipped(skipped)
    try:
        db.end_batch(
            undo_batch_id,
            f"撤销批次 #{batch_id}：成功 {ok_total}，失败 {fail_total}，"
            f"跳过 {len(skipped)}")
    except Exception:
        pass
    return ok_total, fail_total, skipped, undo_batch_id


_EXPORT_HEADER = ["来源", "序号", "动作", "对象", "结果",
                  "原因或跳过说明", "是否已撤销"]


def _export_rows(detail: ReceiptBatch) -> list:
    rows = []
    for e in detail.entries:
        rows.append([
            "文件" if e.source == "journal" else "决定",
            str(e.entry_id),
            e.label or e.action,
            e.target,
            "成功" if e.ok else "失败",
            e.reason or "",
            "是" if e.undone else "",
        ])
    return rows


def _receipt_header_lines(detail: ReceiptBatch) -> list:
    state = "已收尾" if detail.is_finished else "未收尾"
    return [
        f"批次 #{detail.batch_id}（{detail.kind_label}）",
        f"开始：{detail.started or '—'}　结束：{detail.finished or '未收尾'}",
        f"摘要：{detail.summary or '—'}",
        f"条目 {len(detail.entries)}　可撤销 {detail.undoable_count}"
        f"　已撤销 {detail.undone_count}　状态：{state}",
    ]


def _unique_out_path(out_path: str) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while out.exists():
        out = out.with_name(f"{out.stem} ({n}){out.suffix}")
        n += 1
    return out


def export_receipt(db: LibraryDB, batch_id: int, out_path: str) -> str:
    """导出回执（.md/.csv/.html 自动判别），返回实际写入路径（不覆盖）。"""
    detail = receipt_detail(db, batch_id)
    if detail is None:
        raise ValueError(f"批次 #{batch_id} 不存在")
    out = _unique_out_path(out_path)
    rows = _export_rows(detail)
    header_lines = _receipt_header_lines(detail)
    suffix = out.suffix.lower()
    if suffix == ".csv":
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(_EXPORT_HEADER)
            for r in rows:
                w.writerow([_esc_formula(c) for c in r])
    elif suffix == ".html":
        esc = html.escape
        head = "".join(f"<p>{esc(t)}</p>" for t in header_lines)
        th = "".join(f"<th>{esc(h)}</th>" for h in _EXPORT_HEADER)
        body = []
        for r in rows:
            tds = "".join(f"<td>{esc(str(c))}</td>" for c in r)
            body.append(f"<tr>{tds}</tr>")
        doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>SonicCheck 整理回执 · 批次 #{detail.batch_id}</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;margin:24px;color:#222}}
h1{{font-size:20px}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin-top:12px}}
th,td{{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}}
td{{word-break:break-all}}
</style></head><body>
<h1>SonicCheck 整理回执</h1>
{head}
<table><thead><tr>{th}</tr></thead><tbody>
{''.join(body)}
</tbody></table>
</body></html>
"""
        out.write_text(doc, encoding="utf-8")
    else:
        lines = ["# SonicCheck 整理回执", ""]
        lines += [f"- {t}" for t in header_lines]
        lines += ["", "| " + " | ".join(_EXPORT_HEADER) + " |",
                  "|" + "---|" * len(_EXPORT_HEADER)]
        for r in rows:
            cells = [str(c).replace("|", "\\|").replace("\n", " ")
                     for c in r]
            lines.append("| " + " | ".join(cells) + " |")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)