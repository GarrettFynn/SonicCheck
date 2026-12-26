#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan 命令（Phase 1）：只读扫描音频目录并输出结构化结果。

「只读」= 不改音频文件、不改标签、不改目录结构（PRD §7.1 只读零写入率）；
分析结果按 GUI / 旧 ``main.py --scan`` 同一口径写入 ``<dir>/.soniccheck/library.db``
（缓存复用与回写，与 GUI 同源，DEC-013）。

- 默认复用状态库缓存（size + mtime，必要时 quick_hash 二次确认）；``--fresh`` 强制重算；
- DRM 文件只识别、不进入分析（``verdict=drm``）；
- 单文件失败不中断整批：部分失败 → ``E_PARTIAL_FAILED``（6，EX-20），
  全部失败 → ``E_ALL_FAILED``（4，EX-03）；
- ``--format jsonl`` 时输出事件流：started → progress... → result | error（计划书 §6.2）；
- Ctrl+C：已完成条目已落库，``E_INTERRUPTED``（130，EX-15），stdout 仍是完整的
  单个 JSON（或 jsonl 的末行 error）；
- ffmpeg / ffprobe 缺失 → ``E_FFMPEG_MISSING``（13，EX-12），details 给
  ``expected_paths`` + ``hint``，不是裸 traceback。
"""

from pathlib import Path

# failed_items 最多列多少条（完整失败数在 summary.failed / failed_truncated 里）
FAILED_ITEMS_LIMIT = 20


def _require_ffmpeg() -> None:
    """scan 前置检查（EX-12）：ffmpeg / ffprobe 必须可用。"""
    from cli.errors import CliError
    from core import ffmpeg_locator as locator
    missing = []
    expected = []
    for name in ("ffmpeg", "ffprobe"):
        if not locator.find_tool(name):
            missing.append(name)
            expected.extend(locator.candidate_paths(name))
    if missing:
        raise CliError(
            "E_FFMPEG_MISSING",
            f"未找到 {' / '.join(missing)}（内置目录、同包 GUI 目录与 PATH 均不可用）",
            {"missing": missing, "expected_paths": expected,
             "hint": "把 ffmpeg.exe / ffprobe.exe 放到 resources/ffmpeg/；或解压含 GUI 的"
                     "完整发布包（SonicCheckCLI/ 与 SonicCheck.exe 同一目录，自动复用 GUI 的 "
                     "_internal/resources/ffmpeg/）；或加入系统 PATH"})


def _open_db(root: Path, ctx):
    """打开状态库（写缓存）；坏库被既有自愈隔离重建时给 warning（EX-13）。"""
    from core.library_db import DB_DIR_NAME, LibraryDB
    state_dir = root / DB_DIR_NAME
    before = ({p.name for p in state_dir.glob("*.corrupt-*")}
              if state_dir.is_dir() else set())
    db = LibraryDB(str(root)).open()
    after = {p.name for p in state_dir.glob("*.corrupt-*")}
    newly = sorted(after - before)
    if newly:
        ctx.warn("状态库损坏，已按既有自愈隔离重建为空库"
                 f"（原库留存为 {', '.join(newly)}）；本次为重新分析结果")
    return db


def _short_error(exc: Exception, limit: int = 240) -> str:
    """单文件失败原因：压成单行并截断（ffmpeg 的 stderr 可能带多行噪音）。"""
    text = " ".join(str(exc).split())
    if len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return f"{type(exc).__name__}: {text}"


def _work_one(fp: str, seconds: int):
    """单文件分析（工作线程）：取分析前的 stat 作缓存键。"""
    import os

    from core.analyzer import analyze_file
    from core.incremental import quick_hash
    st = os.stat(fp)
    data = analyze_file(fp, seconds)
    return (fp, data, int(st.st_size), round(float(st.st_mtime), 6), quick_hash(fp))


def _report_progress(ctx, done: int, total: int, current: str) -> None:
    """进度事件（仅 jsonl 有 sink 时真正输出；测试可替换本函数注入中断）。"""
    ctx.emit_event({"event": "progress", "command": "scan", "done": done,
                    "total": total, "current": current})


def _marks_map(db) -> dict:
    out = {}
    if db is None:
        return out
    try:
        for m in db.list_marks():
            out.setdefault(m["rel_path"], []).append(
                {"kind": m["kind"], "severity": m["severity"],
                 "status": m["status"]})
    except Exception:  # noqa: BLE001 —— 标记只是附加信息，读不到不影响扫描
        return {}
    return out


def run_scan(ctx, ns) -> dict:
    import os
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from cli.errors import CliError
    from cli.library import validate_root
    from cli.rows import item_from_analysis, item_from_drm, row_from_item
    from core.analyzer import ENGINE_VERSION, ScanCancelled
    from core.drm import inspect_drm
    from core.incremental import (DECISION_REUSE, cache_kwargs, decide,
                                  item_from_cache)
    from core.library_db import to_rel
    from core.scanner import find_audio_files
    from core.verdicts import verdict_counts

    root = validate_root(ns.dir)
    ctx.add_redact_root(root)
    threads = int(getattr(ns, "threads", 8))
    seconds = int(getattr(ns, "seconds", 30))
    fresh = bool(getattr(ns, "fresh", False))
    _require_ffmpeg()

    all_files, skipped_dirs = find_audio_files(str(root))
    if skipped_dirs:
        ctx.warn(f"{skipped_dirs} 个子目录无法访问，已跳过")
    if not all_files:
        raise CliError("E_NO_AUDIO",
                       f"目录（含子目录）中没有受支持的音频文件：{root}",
                       {"root": str(root)})

    drm_entries, files = [], []
    for fp in all_files:
        info = inspect_drm(fp)
        if getattr(info, "is_drm", False):
            drm_entries.append((fp, info))
        else:
            files.append(fp)
    total = len(files) + len(drm_entries)
    ctx.emit_event({"event": "started", "command": "scan", "root": str(root),
                    "total": total, "files": len(files),
                    "drm": len(drm_entries)})

    db = None
    try:
        db = _open_db(root, ctx)
    except Exception as exc:  # noqa: BLE001 —— 库不可用退化为不缓存，不挡扫描
        ctx.warn(f"曲库状态库不可用，本次不读也不写缓存：{exc}")
        db = None

    pairs = []      # [(六态口径对象, 行字典)]
    failed = []
    todo = []
    hit = 0
    analyzed = 0
    batch_id = 0
    marks_map = {}
    try:
        if db is not None and files:
            # scan 只刷新分析缓存（不是文件操作批次），不生成整库 .bak
            batch_id = db.begin_batch("scan", backup=False)
        for fp in files:
            if db is None or fresh:
                todo.append(fp)
                continue
            rel = to_rel(db.root, fp)
            cached_row = db.get_track(rel) if rel else None
            decision, _why, patch = decide(fp, cached_row, ENGINE_VERSION,
                                           seconds)
            if decision == DECISION_REUSE and cached_row:
                item = item_from_cache(fp, cached_row)
                pairs.append((item, row_from_item(
                    item, rel_path=rel, size=cached_row.get("size"),
                    mtime=cached_row.get("mtime"), cached=True)))
                hit += 1
                if rel and patch.get("mtime") is not None:
                    db.touch_track(rel, patch["mtime"])
                continue
            todo.append(fp)

        interrupted = False
        futures = {}
        pool = ThreadPoolExecutor(max_workers=max(1, threads))
        try:
            futures = {pool.submit(_work_one, fp, seconds): fp for fp in todo}
            done = 0
            for fut in as_completed(futures):
                fp = futures[fut]
                try:
                    fp, data, size, mtime, qh = fut.result()
                    analyzed += 1
                    item = item_from_analysis(fp, data)
                    rel = (to_rel(db.root, fp) if db is not None
                           else to_rel(str(root), fp))
                    if db is not None and rel and size > 0:
                        db.upsert_track(
                            rel_path=rel, size=size, mtime=mtime, quick_hash=qh,
                            engine_version=ENGINE_VERSION,
                            analyze_seconds=seconds, **cache_kwargs(data))
                    pairs.append((item, row_from_item(
                        item, rel_path=rel, size=size, mtime=mtime,
                        cached=False)))
                except ScanCancelled:
                    pass
                except Exception as exc:  # noqa: BLE001 —— 单文件失败不中断整批
                    failed.append({"name": Path(fp).name, "path": str(fp),
                                   "error": _short_error(exc)})
                done += 1
                _report_progress(ctx, done, len(todo), Path(fp).name)
        except KeyboardInterrupt:
            interrupted = True
            for fut in futures:
                fut.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
        finally:
            if not interrupted:
                pool.shutdown(wait=True)

        marks_map = _marks_map(db)   # 关库前读 marks，关库后 conn 不可用
        if interrupted:
            raise CliError(
                "E_INTERRUPTED", "扫描被用户中断（Ctrl+C）",
                {"command": "scan", "completed": len(pairs), "total": total,
                 "failed": len(failed), "persisted": db is not None,
                 "hint": "已完成条目已落库，重新 scan 会复用缓存（未指定 --fresh 时）"})
    finally:
        if db is not None:
            try:
                if batch_id:
                    db.end_batch(batch_id,
                                 f"CLI scan：完成 {len(pairs)} 首"
                                 f"（缓存命中 {hit}），失败 {len(failed)} 首")
            except Exception:  # noqa: BLE001 —— 收尾失败不覆盖主结果
                pass
            db.close()

    for fp, info in drm_entries:
        item = item_from_drm(fp, info)
        rel = to_rel(str(root), fp)
        size = mtime = None
        try:
            st = os.stat(fp)
            size, mtime = int(st.st_size), round(float(st.st_mtime), 6)
        except OSError:
            pass
        pairs.append((item, row_from_item(item, rel_path=rel, size=size,
                                          mtime=mtime, cached=False)))
    for _item, row in pairs:
        row["marks"] = marks_map.get(row["rel_path"], [])
    pairs.sort(key=lambda pair: (pair[1]["rel_path"] or pair[1]["name"]).lower())

    rows = [row for _item, row in pairs]
    counts = verdict_counts([item for item, _row in pairs])
    failed_count = len(failed)
    ok_count = len(rows)
    summary = {"total": total, "ok": ok_count, "failed": failed_count,
               "drm": len(drm_entries), "cached": hit, "analyzed": analyzed}

    if failed_count and ok_count == 0:
        raise CliError(
            "E_ALL_FAILED", f"全部 {failed_count} 个文件分析失败",
            {"root": str(root), "total": total, "failed": failed_count,
             "failed_items": failed[:FAILED_ITEMS_LIMIT],
             "failed_truncated": failed_count > FAILED_ITEMS_LIMIT,
             "hint": "运行 doctor 检查 ffmpeg / 权限 / 磁盘；修复后重跑 scan"})

    if failed_count:
        raise CliError(
            "E_PARTIAL_FAILED",
            f"部分文件分析失败（{failed_count}/{total}）",
            {"root": str(root),
             "summary": {"total": total, "ok": ok_count,
                         "failed": failed_count},
             "verdict_counts": counts,
             "failed_items": failed[:FAILED_ITEMS_LIMIT],
             "failed_truncated": failed_count > FAILED_ITEMS_LIMIT,
             "hint": "已完成条目已落库，可用 query / report 读取；"
                     "修完失败原因后重跑 scan，已成功条目复用缓存"})

    ctx.log.info("scan: root=%s total=%d ok=%d drm=%d cached=%d analyzed=%d",
                 str(root), total, ok_count, len(drm_entries), hit, analyzed)
    return {
        "root": str(root),
        "params": {"threads": threads, "seconds": seconds, "fresh": fresh},
        "total": total,
        "summary": summary,
        "verdict_counts": counts,
        "rows": rows,
    }