#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""report 命令（Phase 1）：从状态库生成确定性报告（只读）。

- 报告内容：范围、参数、六态分布（``verdict_counts``）与两侧聚合分布
  （``verdict_group_counts``：true_side / fake_side，与前者同一行集派生，只挂在
  ``build_report_doc()`` 文档字典上，不进 md / html 正文）、失败 / DRM、重点条目、
  标记统计、版本与证据来源；
  ``--include-rows`` 附全部明细行；``--top N`` 控制各列表条数（0 = 不列）；
- 输出形态：
  - ``--format json``（默认）：报告文档直接进 ``envelope.data``；``--out`` 可另存 JSON；
  - ``--format md`` / ``html``：**必须**配合 ``--out`` 写文件（原子写），
    stdout 仍是 envelope JSON（``meta.out`` 给出路径 / 字节数 / sha256）；
- 未扫描目录（EX-14）：空报告 + warnings，退出码 0；
- 报告不含任何时间戳以外的运行时日志；同一状态库 + 同一参数 → 相同内容
  （仅 ``generated_at`` 与 ``meta.duration_ms`` 变化）。
"""

import html as html_lib
import json
from pathlib import Path

from core.verdicts import VERDICT_KEYS, VERDICT_LABEL_BY_KEY

_HIGHLIGHT_PRIORITY = {
    "fake_lossless": 0, "lossy_transcode": 1, "suspected_upscale": 2,
    "error": 3, "drm": 4,
}


def _priority(row: dict) -> int:
    return _HIGHLIGHT_PRIORITY.get(row.get("verdict") or "", 99)


def _highlight_key(row: dict):
    score = row.get("score")
    return (_priority(row), score is None,
            float(score) if score is not None else 0.0,
            str(row.get("rel_path") or row.get("name") or "").lower())


def _db_schema_version(conn):
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()
        return int(row[0]) if row else None
    except Exception:  # noqa: BLE001 —— 证据字段拿不到就给 null
        return None


def _collect_marks(conn) -> dict:
    by_kind, by_status = {}, {}
    try:
        rows = conn.execute(
            "SELECT kind, status, COUNT(*) AS n FROM marks GROUP BY kind, status"
        ).fetchall()
    except Exception:  # noqa: BLE001
        return {"by_kind": by_kind, "by_status": by_status}
    for r in rows:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + int(r["n"])
        by_status[r["status"]] = by_status.get(r["status"], 0) + int(r["n"])
    return {"by_kind": by_kind, "by_status": by_status}


def build_report_doc(rt, root: Path, rows: list, *, has_db: bool,
                     db_file: Path, db_schema_version, last_checked: str,
                     marks: dict, fmt: str, top: int,
                     include_rows: bool, warnings=None) -> dict:
    """纯函数：行 + 元信息 → 报告文档（json / md / html 共用同一份）。"""
    from cli.protocol import now_iso
    from cli.rows import count_rows_by_verdict
    from core.verdicts import verdict_group_counts

    counts = count_rows_by_verdict(rows)
    group_counts = verdict_group_counts(counts)
    ordered = [row for row in rows if (row.get("verdict") in _HIGHLIGHT_PRIORITY)]
    highlights = sorted(ordered, key=_highlight_key)[:top] if top > 0 else []
    failed_rows = [r for r in rows if r.get("verdict") == "error"][:top] \
        if top > 0 else []
    drm_rows = [r for r in rows if r.get("verdict") == "drm"][:top] \
        if top > 0 else []
    with_marks = sum(1 for r in rows if r.get("marks"))
    marks_pending = int((marks.get("by_status") or {}).get("pending", 0))
    return {
        "report": "soniccheck.report/1.0",
        "generated_at": now_iso(),
        "scope": {"root": str(root), "total": len(rows),
                  "include_rows": bool(include_rows), "top": int(top)},
        "params": {"format": fmt, "include_rows": bool(include_rows),
                   "top": int(top),
                   "highlight_order": "优先级 fake_lossless > lossy_transcode > "
                                      "suspected_upscale > error > drm，同级按评分升序、路径升序"},
        "versions": {"app_version": rt.app_version,
                     "engine_version": rt.engine_version,
                     "schema_version": rt.schema_version,
                     "cli_schema_version": rt.cli_schema_version},
        "evidence": {
            "source": "曲库状态库 <root>/.soniccheck/library.db 的 tracks / marks 表（只读）",
            "db_path": str(db_file) if has_db else "",
            "has_db": bool(has_db),
            "db_schema_version": db_schema_version,
            "engine_version": rt.engine_version,
            "verdict_source": "core.verdicts（六态机器键 verdict_key；与 GUI 同源）",
            "coverage": "已写入状态库的曲目（scan 成功分析的）＋ 每次只读识别到的 DRM 文件；"
                        "分析失败的条目不入库，明细在 scan 的 error.details",
            "last_checked": last_checked or "",
        },
        "verdict_counts": counts,
        "verdict_group_counts": group_counts,
        "summary": {"total": len(rows), "by_verdict": counts,
                    "bad_like": counts.get("fake_lossless", 0)
                    + counts.get("lossy_transcode", 0)
                    + counts.get("suspected_upscale", 0),
                    "tracks_with_marks": with_marks,
                    "marks_pending": marks_pending},
        "highlights": highlights,
        "failed": failed_rows,
        "drm": drm_rows,
        "marks": marks,
        "rows": list(rows) if include_rows else [],
        "warnings": list(warnings or []),
        "notes": [
            "失败条目不会写入状态库；失败明细见 scan 的 error.details（E_PARTIAL_FAILED / E_ALL_FAILED）",
            "DRM 文件不入状态库，query / report 每次从磁盘只读识别（只查扩展名 / 容器盒子，不解码）",
            "全部路径为绝对路径；六态机器键见 verdict_counts 的键",
        ],
    }


# ---------------------------------------------------------------- Markdown
def _md_cell(value) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _md_row_cells(row: dict) -> str:
    reasons = "；".join(row.get("fake_reasons") or [])
    if row.get("verdict") == "drm":
        reasons = row.get("error") or "受 DRM 保护，未进入分析"
    if row.get("verdict") == "error":
        reasons = row.get("error") or "分析失败"
    if row.get("insufficient"):
        reasons = (reasons + "（数据不足）").strip("；") or "数据不足"
    score = row.get("score")
    return "| " + " | ".join(_md_cell(x) for x in (
        row.get("rel_path") or row.get("name"),
        row.get("verdict_label") or row.get("verdict"),
        row.get("verdict"),
        "—" if score is None else f"{float(score):g}",
        row.get("format") or "—",
        row.get("sample_rate") or "—",
        row.get("bit_depth") or "—",
        reasons or row.get("summary") or "—",
    )) + " |"


_MD_TABLE_HEAD = ("| 条目 | 判定 | 机器键 | 评分 | 格式 | 采样率 | 位深 | 依据 |\n"
                  "|---|---|---|---|---|---|---|---|")


def render_markdown(doc: dict) -> str:
    scope = doc["scope"]
    versions = doc["versions"]
    evidence = doc["evidence"]
    lines = [
        "# SonicCheck 曲库报告",
        "",
        f"- 生成时间：{doc['generated_at']}",
        f"- 范围：`{scope['root']}`（状态库内共 {scope['total']} 条记录）",
        f"- 参数：format={doc['params']['format']}，include_rows="
        f"{str(doc['params']['include_rows']).lower()}，top={doc['params']['top']}",
        "",
        "## 版本与证据来源",
        "",
        f"- app_version：{versions['app_version']}",
        f"- engine_version：{versions['engine_version']}（判定口径，冻结）",
        f"- schema_version：{versions['schema_version']}（曲库状态库）",
        f"- cli_schema_version：{versions['cli_schema_version']}",
        f"- 证据来源：{evidence['source']}",
        f"- 状态库：`{evidence['db_path'] or '（不存在）'}`"
        f"（schema={evidence['db_schema_version']}，"
        f"last_checked={evidence['last_checked'] or '—'}）",
        f"- 判定口径：{evidence['verdict_source']}",
        f"- 覆盖范围：{evidence['coverage']}",
        "",
        "## 六态分布",
        "",
        "| 判定 | 机器键 | 数量 |",
        "|---|---|---|",
    ]
    for key, count in doc["verdict_counts"].items():
        label = VERDICT_LABEL_BY_KEY.get(key, key)
        lines.append(f"| {label} | {key} | {count} |")
    lines += [
        "",
        f"合计数：{sum(doc['verdict_counts'].values())}；"
        f"假无损 / 有损转码 / 疑似升频 合计 {doc['summary']['bad_like']} 条；"
        f"带标记 {doc['summary']['tracks_with_marks']} 条，"
        f"待处理标记 {doc['summary']['marks_pending']} 条。",
        "",
        "## 失败 / DRM",
        "",
        f"- 失败（error）：{len(doc['failed'])} 条",
    ]
    for row in doc["failed"]:
        lines.append(f"  - `{row.get('rel_path') or row.get('name')}` — "
                     f"{row.get('error') or '分析失败'}")
    lines.append(f"- DRM 保护：{len(doc['drm'])} 条")
    for row in doc["drm"]:
        lines.append(f"  - `{row.get('rel_path') or row.get('name')}` — "
                     f"{row.get('error') or '受 DRM 保护，未进入分析'}")
    lines += ["", f"## 重点条目（前 {doc['params']['top']} 条）", ""]
    if doc["highlights"]:
        lines += [_MD_TABLE_HEAD]
        lines += [_md_row_cells(row) for row in doc["highlights"]]
    else:
        lines.append("（无假无损 / 有损转码 / 疑似升频 / 失败 / DRM 条目）")
    if doc.get("marks", {}).get("by_kind"):
        lines += ["", "## 标记统计", "", "| 标记 | 数量 |", "|---|---|"]
        for kind, count in sorted(doc["marks"]["by_kind"].items()):
            lines.append(f"| {kind} | {count} |")
    if doc["scope"]["include_rows"]:
        lines += ["", "## 明细（全部行）", "", _MD_TABLE_HEAD]
        lines += [_md_row_cells(row) for row in doc["rows"]]
    if doc.get("warnings"):
        lines += ["", "## 警告", ""]
        lines += [f"- {warn}" for warn in doc["warnings"]]
    lines += ["", "## 说明", ""]
    lines += [f"- {note}" for note in doc["notes"]]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- HTML
def render_html(doc: dict) -> str:
    esc = html_lib.escape
    scope = doc["scope"]
    versions = doc["versions"]
    evidence = doc["evidence"]

    def _table(headers, rows, cells):
        out = ["<table><thead><tr>"]
        out += [f"<th>{esc(h)}</th>" for h in headers]
        out.append("</tr></thead><tbody>")
        for row in rows:
            out.append("<tr>" + "".join(
                f"<td>{esc(str(c))}</td>" for c in cells(row)) + "</tr>")
        out.append("</tbody></table>")
        return "".join(out)

    def _row_cells(row):
        reasons = "；".join(row.get("fake_reasons") or [])
        if row.get("verdict") in ("drm", "error"):
            reasons = row.get("error") or reasons
        score = row.get("score")
        return [row.get("rel_path") or row.get("name"),
                row.get("verdict_label") or row.get("verdict"),
                row.get("verdict"),
                "—" if score is None else f"{float(score):g}",
                row.get("format") or "—",
                row.get("sample_rate") or "—",
                row.get("bit_depth") or "—",
                reasons or row.get("summary") or "—"]

    headers = ["条目", "判定", "机器键", "评分", "格式", "采样率", "位深", "依据"]
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN"><head><meta charset="utf-8">',
        "<title>SonicCheck 曲库报告</title>",
        "<style>body{font-family:system-ui,'Segoe UI','Microsoft YaHei',sans-serif;"
        "margin:24px;color:#1f2328;line-height:1.5}"
        "table{border-collapse:collapse;width:100%;margin:8px 0 16px}"
        "th,td{border:1px solid #d0d7de;padding:4px 8px;text-align:left;"
        "font-size:13px;vertical-align:top}"
        "th{background:#f6f8fa}code{background:#f6f8fa;padding:0 4px}"
        "h1{font-size:22px}h2{font-size:17px;margin-top:24px}</style>",
        "</head><body>",
        "<h1>SonicCheck 曲库报告</h1>",
        f"<p>生成时间：{esc(doc['generated_at'])}<br>"
        f"范围：<code>{esc(scope['root'])}</code>（状态库内共 {scope['total']} 条记录）<br>"
        f"参数：format={esc(doc['params']['format'])}，"
        f"include_rows={str(scope['include_rows']).lower()}，"
        f"top={scope['top']}</p>",
        "<h2>版本与证据来源</h2><ul>",
        f"<li>app_version：{esc(versions['app_version'])}</li>",
        f"<li>engine_version：{esc(str(versions['engine_version']))}（判定口径，冻结）</li>",
        f"<li>schema_version：{esc(str(versions['schema_version']))}（曲库状态库）</li>",
        f"<li>cli_schema_version：{esc(versions['cli_schema_version'])}</li>",
        f"<li>证据来源：{esc(evidence['source'])}</li>",
        f"<li>状态库：<code>{esc(evidence['db_path'] or '（不存在）')}</code>"
        f"（schema={esc(str(evidence['db_schema_version']))}，"
        f"last_checked={esc(evidence['last_checked'] or '—')}）</li>",
        f"<li>判定口径：{esc(evidence['verdict_source'])}</li>",
        f"<li>覆盖范围：{esc(evidence['coverage'])}</li>",
        "</ul>",
        "<h2>六态分布</h2>",
        _table(["判定", "机器键", "数量"],
               list(doc["verdict_counts"].items()),
               lambda kv: [VERDICT_LABEL_BY_KEY.get(kv[0], kv[0]), kv[0], kv[1]]),
        "<h2>失败 / DRM</h2>",
        f"<p>失败（error）：{len(doc['failed'])} 条；DRM 保护：{len(doc['drm'])} 条</p>",
    ]
    if doc["failed"] or doc["drm"]:
        parts.append(_table(headers, doc["failed"] + doc["drm"], _row_cells))
    parts.append(f"<h2>重点条目（前 {scope['top']} 条）</h2>")
    if doc["highlights"]:
        parts.append(_table(headers, doc["highlights"], _row_cells))
    else:
        parts.append("<p>（无假无损 / 有损转码 / 疑似升频 / 失败 / DRM 条目）</p>")
    if doc.get("marks", {}).get("by_kind"):
        parts.append("<h2>标记统计</h2>")
        parts.append(_table(["标记", "数量"],
                            sorted(doc["marks"]["by_kind"].items()),
                            lambda kv: [kv[0], kv[1]]))
    if scope["include_rows"]:
        parts.append("<h2>明细（全部行）</h2>")
        parts.append(_table(headers, doc["rows"], _row_cells))
    parts.append("<h2>说明</h2><ul>")
    parts += [f"<li>{esc(note)}</li>" for note in doc["notes"]]
    parts.append("</ul>")
    if doc.get("warnings"):
        parts.append("<h2>警告</h2><ul>")
        parts += [f"<li>{esc(warn)}</li>" for warn in doc["warnings"]]
        parts.append("</ul>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def collect_report_rows(root, ctx) -> dict:
    """只读读取状态库行 + 磁盘 DRM 行（report / export 共用的同一份行口径）。"""
    from cli.library import (connect_readonly, db_last_checked, db_path,
                             drm_rows_on_disk, fetch_marks, fetch_track_rows)
    from cli.rows import row_from_db_row

    rows = []
    has_db = False
    db_file = db_path(root)
    db_schema = None
    last_checked = ""
    marks = {"by_kind": {}, "by_status": {}}
    conn = connect_readonly(root, ctx)
    if conn is not None:
        try:
            db_rows = fetch_track_rows(conn)
            marks_map = fetch_marks(conn)
            marks = _collect_marks(conn)
            last_checked = db_last_checked(conn)
            db_schema = _db_schema_version(conn)
            has_db = True
            rows = [row_from_db_row(
                str(root), db_row,
                marks=marks_map.get(db_row.get("rel_path") or "", []))
                for db_row in db_rows]
            # DRM 文件不入 tracks：从磁盘补齐，与 scan / query 同口径
            rows.extend(drm_rows_on_disk(root, {r.get("rel_path") for r in rows},
                                         marks_map=marks_map))
            rows.sort(key=lambda r: str(r.get("rel_path") or "").lower())
            if not db_rows:
                ctx.warn("状态库存在但没有曲目记录（可能尚未扫描完成或刚刚重建）；先运行 scan")
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    return {"rows": rows, "has_db": has_db, "db_file": db_file,
            "db_schema": db_schema, "last_checked": last_checked,
            "marks": marks}


def run_report(ctx, ns) -> dict:
    from cli.errors import CliError
    from cli.library import db_path, validate_root
    from cli.protocol import write_text_atomic

    root = validate_root(ns.dir)
    fmt = getattr(ns, "format", "json") or "json"
    out_path = getattr(ns, "out", "") or ""
    include_rows = bool(getattr(ns, "include_rows", False))
    top = int(getattr(ns, "top", 10))
    if fmt in ("md", "html") and not out_path:
        raise CliError(
            "E_BAD_ARGS",
            f"--format {fmt} 必须配合 --out <路径> 写文件（stdout 只输出 envelope JSON）",
            {"param": "--out", "format": fmt})

    collected = collect_report_rows(root, ctx)
    rows = collected["rows"]

    doc = build_report_doc(
        ctx.rt, root, rows, has_db=collected["has_db"],
        db_file=collected["db_file"],
        db_schema_version=collected["db_schema"],
        last_checked=collected["last_checked"], marks=collected["marks"],
        fmt=fmt, top=top, include_rows=include_rows,
        warnings=list(ctx.warnings))
    # --redact-paths：正文（含 --out 的 json / md / html 文件）同样脱敏根路径
    ctx.add_redact_root(root)
    if ctx.redact_enabled:
        doc = ctx.redact(doc)

    if out_path:
        if fmt == "md":
            body = render_markdown(doc)
        elif fmt == "html":
            body = render_html(doc)
        else:
            body = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
        ctx.out_info = write_text_atomic(out_path, body, what="--out")
        ctx.handled_out = True

    ctx.log.info("report: root=%s format=%s rows=%d out=%s",
                 str(root), fmt, len(rows), out_path or "-")
    return doc