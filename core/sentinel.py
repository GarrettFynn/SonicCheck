#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新歌哨兵（v2.2.0 B，Qt-free，全程只读音频）

职责：
- 配置：监视目录列表 + 曲库根；
- 枚举监视目录下的音频，与状态库 tracks / 哨兵快照对比，找出新增/变化文件；
- 用 core.incremental.decide 判定是否命中分析缓存（命中零 ffmpeg）；
- 新歌写入 marks 表（KIND_NEW_SONG「新歌」，pending 待处理队列），
  支持 dry_run 只扫描不落库不写快照；
- 绝不修改/移动/删除任何音频文件（只读 stat/quick_hash）。

core 模块保持 Qt-free。
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from core.incremental import (DECISION_REUSE, MTIME_TOL, decide,
                              quick_hash)
from core.library_db import LibraryDB, to_rel
from core.marks import KIND_NEW_SONG, SEV_LOW
from core.scanner import find_audio_files

SNAPSHOT_NAME = "sentinel_snapshot.json"
SNAPSHOT_VERSION = 1
DEFAULT_ANALYZE_SECONDS = 30


@dataclass
class SentinelConfig:
    watch_dirs: list
    library_root: str = ""
    analyze_seconds: int = DEFAULT_ANALYZE_SECONDS


@dataclass
class SentinelEntry:
    filepath: str
    rel_path: str
    filename: str
    size: int
    mtime: float
    quick_hash: str
    cached: bool          # 是否命中状态库分析缓存（命中不跑 ffmpeg）
    change: str           # "new" 新增 / "changed" 已有文件被替换或修改


@dataclass
class SentinelReport:
    new_songs: list = field(default_factory=list)
    scanned: int = 0
    skipped_outside: int = 0
    skipped_dirs: int = 0
    enqueued: int = 0
    dry_run: bool = False
    snapshot_path: str = ""

    @property
    def new_count(self) -> int:
        return sum(1 for e in self.new_songs if e.change == "new")

    @property
    def changed_count(self) -> int:
        return sum(1 for e in self.new_songs if e.change == "changed")

    @property
    def cache_hits(self) -> int:
        return sum(1 for e in self.new_songs if e.cached)

    def summary(self) -> str:
        head = "新歌哨兵（dry-run，未落库）" if self.dry_run else "新歌哨兵"
        if not self.new_songs:
            extra = f"，跳过 {self.skipped_outside} 个不在曲库根内的文件" \
                if self.skipped_outside else ""
            return f"{head}：未发现新歌（共检查 {self.scanned} 个音频{extra}）"
        lines = [
            f"{head}：发现 {len(self.new_songs)} 首"
            f"（新增 {self.new_count}，变化 {self.changed_count}；"
            f"缓存命中 {self.cache_hits}），检查 {self.scanned} 个音频"
            + (f"，跳过 {self.skipped_outside} 个不在曲库根内的文件"
               if self.skipped_outside else ""),
        ]
        for e in self.new_songs:
            tag = "新增" if e.change == "new" else "变化"
            cache = "缓存命中（零 ffmpeg）" if e.cached else "未命中缓存"
            lines.append(f"  [{tag}] {e.filename}  {e.size} 字节  {cache}")
        if self.dry_run:
            lines.append("  （dry-run：未写入待处理队列，未更新快照）")
        else:
            lines.append(f"  已写入待处理队列 {self.enqueued} 条"
                         "（「新歌」标记；音频文件未被修改）")
        return "\n".join(lines)


def snapshot_path(root: str) -> Path:
    return Path(root) / ".soniccheck" / SNAPSHOT_NAME


def _load_snapshot(root: str) -> dict:
    p = snapshot_path(root)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        seen = data.get("seen") if isinstance(data, dict) else None
        if isinstance(seen, dict):
            return {str(k): dict(v) for k, v in seen.items()
                    if isinstance(v, dict)}
    except (OSError, ValueError, TypeError):
        pass
    return {}


def _baseline_from_db(db: LibraryDB) -> dict:
    """首次运行（无快照）以状态库 tracks 作为已见基线，避免把整库当新歌"""
    if db is None:
        return {}
    out = {}
    for row in db.list_tracks():
        out[row["rel_path"]] = {
            "size": int(row.get("size", -1)),
            "mtime": float(row.get("mtime", 0.0)),
            "quick_hash": "",
        }
    return out


def _save_snapshot(root: str, seen: dict) -> Path:
    p = snapshot_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": SNAPSHOT_VERSION, "seen": seen}
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1,
                              sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)
    return p


def _same_as_prev(prev: dict, size: int, mtime: float, qh: str) -> bool:
    try:
        if int(prev.get("size", -1)) != int(size):
            return False
        prev_mtime = float(prev.get("mtime", 0.0))
    except (TypeError, ValueError):
        return False
    if abs(mtime - prev_mtime) < MTIME_TOL:
        return True
    prev_qh = str(prev.get("quick_hash") or "")
    # 已知内容哈希且一致：仅 mtime 变了（下载器/同步工具常见）→ 不算变化
    if prev_qh and qh and prev_qh == qh:
        return True
    return False


def run_sentinel(watch_dirs, library_root: str = "", db: LibraryDB = None,
                 dry_run: bool = False,
                 analyze_seconds: int = DEFAULT_ANALYZE_SECONDS) -> SentinelReport:
    """扫描监视目录，识别新增/变化音频并（非 dry-run）写入 marks 与快照。

    watch_dirs 可为单个路径或路径列表；library_root 为空时取 watch_dirs[0]。
    """
    if isinstance(watch_dirs, (str, Path)):
        watch_dirs = [str(watch_dirs)]
    watch_dirs = [str(w) for w in (watch_dirs or []) if str(w).strip()]
    root = str(library_root or (watch_dirs[0] if watch_dirs else ""))
    if not root:
        raise ValueError("缺少曲库根目录")
    root_path = Path(root)

    report = SentinelReport(dry_run=bool(dry_run),
                            snapshot_path=str(snapshot_path(root)))
    if not watch_dirs:
        return report

    opened_db = False
    if db is None:
        db_file = root_path / ".soniccheck" / "library.db"
        if (not dry_run) or db_file.is_file():
            try:
                db = LibraryDB(root).open()
                opened_db = True
            except Exception:
                db = None
    try:
        seen = _load_snapshot(root)
        if not seen:
            seen = _baseline_from_db(db)
        updated = dict(seen)

        candidates = []
        seen_paths = set()
        for wd in watch_dirs:
            files, skipped_dirs = find_audio_files(wd)
            report.skipped_dirs += int(skipped_dirs or 0)
            for fp in files:
                key = str(Path(fp)).lower()
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                candidates.append(fp)

        from core.analyzer import ENGINE_VERSION
        for fp in candidates:
            rel = to_rel(root, fp)
            if not rel:
                report.skipped_outside += 1
                continue
            try:
                st = os.stat(fp)
            except OSError:
                continue
            report.scanned += 1
            size = int(st.st_size)
            mtime = round(float(st.st_mtime), 6)
            prev = seen.get(rel)
            qh = ""
            if prev is None:
                change = "new"
                qh = quick_hash(fp)
            else:
                same = False
                if int(prev.get("size", -1)) == size and \
                        abs(mtime - float(prev.get("mtime", 0.0))) < MTIME_TOL:
                    same = True
                elif int(prev.get("size", -1)) == size:
                    qh = quick_hash(fp)
                    same = _same_as_prev(prev, size, mtime, qh)
                if same:
                    updated[rel] = {"size": size, "mtime": mtime,
                                    "quick_hash": prev.get("quick_hash", "") or qh}
                    continue
                change = "changed"
                if not qh:
                    qh = quick_hash(fp)

            cached = False
            if db is not None:
                row = db.get_track(rel)
                try:
                    decision, _why, _patch = decide(
                        fp, row, ENGINE_VERSION, int(analyze_seconds))
                    cached = decision == DECISION_REUSE
                except Exception:
                    cached = False
            entry = SentinelEntry(
                filepath=fp, rel_path=rel, filename=Path(fp).name,
                size=size, mtime=mtime, quick_hash=qh, cached=cached,
                change=change)
            report.new_songs.append(entry)
            updated[rel] = {"size": size, "mtime": mtime, "quick_hash": qh}

        if not dry_run:
            if db is not None:
                for e in report.new_songs:
                    if e.change == "new":
                        reason = f"新歌哨兵：发现新文件（{e.size} 字节）"
                    else:
                        reason = f"新歌哨兵：检测到文件变化（{e.size} 字节）"
                    db.upsert_mark(
                        e.rel_path, KIND_NEW_SONG, SEV_LOW, reason,
                        group_key="",
                        suggestion="运行扫描完成音质鉴定后，在待处理队列决定保留/忽略")
                    report.enqueued += 1
            _save_snapshot(root, updated)
            report.snapshot_path = str(snapshot_path(root))
        return report
    finally:
        if opened_db and db is not None:
            try:
                db.close()
            except Exception:
                pass


__all__ = [
    "SNAPSHOT_NAME", "SNAPSHOT_VERSION", "DEFAULT_ANALYZE_SECONDS",
    "SentinelConfig", "SentinelEntry", "SentinelReport", "snapshot_path",
    "run_sentinel",
]