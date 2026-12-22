#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次变更报告导出（DEC-013 批 0）

把某一批 journal 导出成可留档、可发给别人的文件：.md / .csv / .html
（按扩展名自动选择，HTML 单文件自包含、无外链，与 html_report 同风格）。

报告如实呈现三类条目：成功、失败、已撤销；不可自动撤销的动作（复制产出、
解锁产出）会标出「需人工处理」，不让报告看起来比实际更干净。

core 模块保持 Qt-free。
"""

import csv
import html
from pathlib import Path

from core.csv_exporter import _esc_formula
from core.decisions import decision_label, decision_summary
from core.journal import ACTION_LABELS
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

_CSV_HEADER = ["批次", "时间", "动作", "源路径", "目标路径", "原因",
               "成功", "错误", "可自动撤销", "已撤销"]


def batch_stats(db: LibraryDB, batch_id: int) -> dict:
    """批次统计（UI 预览与报告共用）：journal + decision_log 都计入。"""
    entries = db.journal_of_batch(batch_id)
    decisions = db.list_decisions(batch_id=batch_id)
    return {
        "total": len(entries) + len(decisions),
        "ok": sum(1 for e in entries if e["ok"]) + len(decisions),
        "failed": sum(1 for e in entries if not e["ok"]),
        "reversible": (sum(1 for e in entries if e["reversible"] and e["ok"])
                       + len(decisions)),
        "undone": (sum(1 for e in entries if e["undone"])
                   + sum(1 for d in decisions if d["undone"])),
        "manual": sum(1 for e in entries
                      if e["ok"] and not e["reversible"]),
    }


def _detail_rows(db: LibraryDB, batch_id: int) -> list:
    rows = []
    for e in db.journal_of_batch(batch_id):
        rows.append([
            str(batch_id),
            e["ts"],
            ACTION_LABELS.get(e["action"], e["action"]),
            e["src"],
            e["dst"],
            e["reason"],
            "是" if e["ok"] else "否",
            e["error"],
            "是" if e["reversible"] else "否（需人工处理）",
            "已撤销" if e["undone"] else "",
        ])
    for d in db.list_decisions(batch_id=batch_id):
        rows.append([
            str(batch_id),
            d["ts"],
            decision_label(d["kind"]),
            d["rel_path"],
            d["subject"],
            d["note"] or decision_summary(d),
            "是",
            "",
            "是",
            "已撤销" if d["undone"] else "",
        ])
    return rows


def _header_lines(db: LibraryDB, batch_id: int) -> list:
    b = db.get_batch(batch_id) or {}
    stats = batch_stats(db, batch_id)
    kind = BATCH_KIND_LABELS.get(b.get("kind", ""), b.get("kind", ""))
    return [
        f"批次 #{batch_id}（{kind}）",
        f"开始：{b.get('started', '')}　结束：{b.get('finished', '') or '未收尾'}",
        f"摘要：{b.get('summary', '') or '—'}",
        f"条目 {stats['total']}　成功 {stats['ok']}　失败 {stats['failed']}"
        f"　可自动撤销 {stats['reversible']}　已撤销 {stats['undone']}"
        f"　需人工处理 {stats['manual']}",
    ]


def _export_csv(db: LibraryDB, batch_id: int, out: Path) -> int:
    rows = _detail_rows(db, batch_id)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(_CSV_HEADER)
        for r in rows:
            w.writerow([_esc_formula(c) for c in r])
    return len(rows)


def _export_md(db: LibraryDB, batch_id: int, out: Path) -> int:
    rows = _detail_rows(db, batch_id)
    lines = ["# SonicCheck 变更报告", ""]
    lines += [f"- {t}" for t in _header_lines(db, batch_id)]
    lines += ["", "| " + " | ".join(_CSV_HEADER) + " |",
              "|" + "---|" * len(_CSV_HEADER)]
    for r in rows:
        cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in r]
        lines.append("| " + " | ".join(cells) + " |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)


def _export_html(db: LibraryDB, batch_id: int, out: Path) -> int:
    rows = _detail_rows(db, batch_id)
    esc = html.escape
    head = "".join(f"<p>{esc(t)}</p>" for t in _header_lines(db, batch_id))
    th = "".join(f"<th>{esc(h)}</th>" for h in _CSV_HEADER)
    body = []
    for r in rows:
        tds = "".join(f"<td>{esc(str(c))}</td>" for c in r)
        body.append(f"<tr>{tds}</tr>")
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>SonicCheck 变更报告 · 批次 #{batch_id}</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;margin:24px;color:#222}}
h1{{font-size:20px}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin-top:12px}}
th,td{{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}}
td{{word-break:break-all}}
</style></head><body>
<h1>SonicCheck 变更报告</h1>
{head}
<table><thead><tr>{th}</tr></thead><tbody>
{''.join(body)}
</tbody></table>
</body></html>
"""
    out.write_text(doc, encoding="utf-8")
    return len(rows)


def export_batch_report(db: LibraryDB, batch_id: int, out_path: str) -> tuple:
    """导出指定批次的变更报告，返回 (明细行数, 实际写入路径)。

    扩展名决定格式：.csv / .md / .html（其余按 .md 处理）。
    输出绝不覆盖已有文件——撞名自动加 (n) 序号（AGENTS.md 宁漏勿错），
    因此实际路径可能与传入的不同，调用方须以返回值为准。
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while out.exists():
        out = out.with_name(f"{out.stem} ({n}){out.suffix}")
        n += 1
    suffix = out.suffix.lower()
    if suffix == ".csv":
        rows = _export_csv(db, batch_id, out)
    elif suffix == ".html":
        rows = _export_html(db, batch_id, out)
    else:
        rows = _export_md(db, batch_id, out)
    return rows, str(out)
