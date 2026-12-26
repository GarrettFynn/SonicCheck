#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sentinel 命令（Phase 2B）：新歌哨兵（默认 dry-run 只读）。

- 复用 ``core.sentinel.run_sentinel``：枚举 ``<dir>`` 下的音频，与哨兵快照
  （首次运行以状态库 tracks 为基线）对比，找出新增 / 变化文件；
- 默认 **dry-run**：状态库用 ``connect_readonly`` + ``receipt_db`` 只读挂接，
  不写 marks、不写快照、不建目录、不改音频；
- 显式 ``--write``：写「新歌」标记（待处理队列，pending）并原子写
  ``.soniccheck/sentinel_snapshot.json``；**音频文件零改动**；与 GUI 哨兵一致，
  不写操作批次记录；
- 未扫描库 + dry-run：warning + ``has_db:false``，全部候选按「新增」列出，
  退出码 0（EX-14 口径）。
"""


def run_sentinel_cli(ctx, ns) -> dict:
    from cli.errors import CliError
    from cli.library import (connect_readonly, db_path, receipt_db,
                             validate_root)
    from core.sentinel import run_sentinel, snapshot_path

    root = validate_root(ns.dir)
    write_mode = bool(getattr(ns, "write", False))
    seconds = int(getattr(ns, "seconds", 30))
    dry_run = not write_mode
    ctx.add_redact_root(root)

    had_db = db_path(root).is_file()
    snap = str(snapshot_path(str(root)))

    if dry_run:
        conn = connect_readonly(root, ctx)
        report = None
        try:
            db = receipt_db(conn, root) if conn is not None else None
            report = run_sentinel([str(root)], str(root), db=db,
                                  dry_run=True, analyze_seconds=seconds)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
    else:
        try:
            report = run_sentinel([str(root)], str(root), dry_run=False,
                                  analyze_seconds=seconds)
        except OSError as exc:
            raise CliError(
                "E_PATH_NOT_WRITABLE", f"哨兵快照或标记写入失败：{exc}",
                {"path": str(root), "os_error": str(exc)})

    new_songs = [{
        "rel_path": entry.rel_path,
        "name": entry.filename,
        "size": int(entry.size),
        "mtime": float(entry.mtime),
        "cached": bool(entry.cached),
        "change": entry.change,
    } for entry in report.new_songs]

    notes = [
        "snapshot_path 在 dry-run 下是「将会写入」的快照位置；本次未写任何文件",
        "首次运行（无快照）以状态库 tracks 为已见基线；库也不存在时全部候选按「新增」列出",
    ] if dry_run else [
        "已写入待处理队列（「新歌」标记，pending）；音频文件未被修改",
        "哨兵只写状态库 marks 与哨兵快照，不写操作批次记录（与 GUI 哨兵一致）",
    ]

    data = {
        "schema": "cli.sentinel/1.0",
        "root": str(root),
        "mode": "dry_run" if dry_run else "write",
        "dry_run": dry_run,
        "has_db": had_db,
        "scanned": int(report.scanned),
        "skipped_outside": int(report.skipped_outside),
        "skipped_dirs": int(report.skipped_dirs),
        "new_count": int(report.new_count),
        "changed_count": int(report.changed_count),
        "cache_hits": int(report.cache_hits),
        "enqueued": int(report.enqueued),
        "snapshot_path": report.snapshot_path or snap,
        "new_songs": new_songs,
        "notes": notes,
    }
    ctx.log.info("sentinel: root=%s mode=%s scanned=%d new=%d changed=%d enqueued=%d",
                 str(root), data["mode"], data["scanned"], data["new_count"],
                 data["changed_count"], data["enqueued"])
    return data