#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export 命令（Phase 2B）：把已扫描结果导出成文件（只读库、原子写 --out）。

- 数据源与 report 同一份行口径（状态库 tracks + 磁盘 DRM 行），但不带 report 的
  「分组 / 问题 / 建议」结构；导出的是**全量明细**（include_rows=True）；
- ``--format csv | html | md | json`` 由全局 ``--format`` 传入，默认 json；
- ``--out <路径>`` 必填：四格式都原子写（先写同目录临时文件再 ``os.replace``），
  失败不写 / 不破坏 ``--out``；stdout 仍输出 envelope JSON（data 里不含 out 路径，
  实际路径只在 ``meta.out``，脱敏模式不脱敏该字段）；
- ``--format html`` 复用 ``core.html_report.export_html_report``（含频谱证据卡；
  HTML 里的扫描目录 / 文件名不脱敏，仅根路径按 ``--redact-paths`` 替换）；
- 空库 / 未扫描且无 DRM → ``E_NOTHING_TO_EXPORT``（3），不写文件。
"""

from pathlib import Path


def _csv_text(items, verdict_csv="legacy"):
    import csv
    import io

    from core.csv_exporter import build_csv_rows

    columns, rows = build_csv_rows(items, verdict_csv=verdict_csv)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    # 与 core.csv_exporter.export_csv 相同的 BOM 编码习惯（utf-8-sig）
    return "\ufeff" + buf.getvalue(), len(rows)


def run_export(ctx, ns) -> dict:
    from types import SimpleNamespace

    from cli.commands.report import (_collect_marks, _db_schema_version,
                                     build_report_doc, render_markdown)
    from cli.errors import CliError
    from cli.library import (connect_readonly, db_last_checked, db_path,
                             drm_rows_on_disk, fetch_export_rows, fetch_marks,
                             validate_root)
    from cli.protocol import write_text_atomic
    from cli.rows import count_rows_by_verdict, item_from_drm, row_from_db_row
    from core.html_report import export_html_report
    from core.incremental import item_from_cache
    from core.library_db import to_abs

    root = validate_root(ns.dir)
    ctx.add_redact_root(root)   # 先登记：后续 warning / 错误 details 也走脱敏
    fmt = getattr(ns, "format", "json") or "json"
    verdict_csv_mode = getattr(ns, "verdict_csv", "legacy") or "legacy"
    if fmt != "csv" and getattr(ns, "_verdict_csv_explicit", False):
        raise CliError(
            "E_BAD_ARGS",
            f"--verdict-csv 只适用于 --format csv，当前 --format {fmt}",
            {"param": "--verdict-csv", "format": fmt,
             "value": verdict_csv_mode,
             "choices": ["legacy", "six"]})
    if fmt != "csv":
        verdict_csv_mode = "legacy"
    out_path = getattr(ns, "out", "") or ""
    if not out_path:
        raise CliError(
            "E_BAD_ARGS",
            f"export 必须配合 --out <路径>（--format {fmt} 导出到文件，stdout 只输出 envelope JSON）",
            {"param": "--out", "format": fmt, "command": "export"})

    # 读取（只读连接；tracks 全列含 spectrum，供 html 证据卡 / csv 行重建）
    db_rows = []
    marks_map = {}
    marks = {"by_kind": {}, "by_status": {}}
    db_schema = None
    last_checked = ""
    has_db = False
    conn = connect_readonly(root, ctx)
    if conn is not None:
        try:
            db_rows = fetch_export_rows(conn)
            marks_map = fetch_marks(conn)
            marks = _collect_marks(conn)
            last_checked = db_last_checked(conn)
            db_schema = _db_schema_version(conn)
            has_db = True
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    rows = [row_from_db_row(str(root), row,
                            marks=marks_map.get(row.get("rel_path") or "", []))
            for row in db_rows]
    known = {r.get("rel_path") for r in rows}
    drm_rows = drm_rows_on_disk(root, known, marks_map=marks_map)
    rows.extend(drm_rows)
    rows.sort(key=lambda r: str(r.get("rel_path") or "").lower())

    if not rows:
        raise CliError(
            "E_NOTHING_TO_EXPORT",
            "没有可导出的行（未扫描或状态库为空）；先运行 scan，再 export",
            {"root": str(root), "has_db": has_db, "format": fmt,
             "hint": f"先运行 soniccheck-cli scan \"{root}\"（或 GUI 扫描）生成分析结果"})

    verdict_counts = count_rows_by_verdict(rows)

    if fmt in ("csv", "html"):
        items = [item_from_cache(to_abs(str(root), r["rel_path"]), r)
                 for r in db_rows]
        for r in drm_rows:
            info = SimpleNamespace(ext=r.get("format") or "",
                                   reason=r.get("error") or "受 DRM 保护，未进入分析。")
            items.append(item_from_drm(r.get("path") or "", info))

    rows_exported = 0
    if fmt == "csv":
        body, rows_exported = _csv_text(items, verdict_csv=verdict_csv_mode)
        if ctx.redact_enabled:
            body = ctx.redact(body)
        ctx.out_info = write_text_atomic(out_path, body, what="--out")
    elif fmt == "html":
        import os
        import tempfile

        tmp_name = ""
        try:
            fd, tmp_name = tempfile.mkstemp(prefix=".sc-export-", suffix=".html",
                                            dir=str(Path(out_path).parent))
            os.close(fd)
            rows_exported = int(export_html_report(items, str(root), tmp_name))
            body = Path(tmp_name).read_text(encoding="utf-8")
        except OSError as exc:
            raise CliError(
                "E_PATH_NOT_WRITABLE", f"无法写 HTML 导出：{exc}",
                {"path": str(Path(out_path).resolve()), "os_error": str(exc)})
        finally:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        if ctx.redact_enabled:
            body = ctx.redact(body)
        ctx.out_info = write_text_atomic(out_path, body, what="--out")
    else:
        doc = build_report_doc(
            ctx.rt, root, rows, has_db=has_db, db_file=db_path(root),
            db_schema_version=db_schema, last_checked=last_checked,
            marks=marks, fmt=fmt, top=10, include_rows=True,
            warnings=list(ctx.warnings))
        if ctx.redact_enabled:
            doc = ctx.redact(doc)
        if fmt == "md":
            body = render_markdown(doc)
        else:
            import json
            body = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
        ctx.out_info = write_text_atomic(out_path, body, what="--out")
        rows_exported = len(rows)

    ctx.handled_out = True
    data = {
        "schema": "cli.export/1.0",
        "root": str(root),
        "format": fmt,
        "rows_exported": int(rows_exported),
        "has_db": has_db,
        "verdict_counts": verdict_counts,
        "scope": {"include_rows": True, "top": 10},
        "notes": [
            "导出文件为全量明细（include_rows=True）；实际写入路径见 meta.out",
            "状态库只读打开；--out 原子写；失败不写 / 不破坏原文件",
            "--redact-paths 对导出文件正文同样生效（meta.out 保留实际路径）",
        ],
    }
    ctx.log.info("export: root=%s format=%s rows=%d out=%s",
                 str(root), fmt, data["rows_exported"], out_path)
    return data