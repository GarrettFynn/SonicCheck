# -*- coding: utf-8 -*-
"""传输清单导出（DEC-013 批 3）

清单 = 一份自包含的 JSON：相对路径 / 大小 / 全文件 blake2b hash /
判定 / 评分 / 格式 / 标记快照。清单随介质一起走——目标机器上只要有
「介质 + 清单」，不依赖源曲库与状态库也能校验。

三条纪律：
- path 用相对 POSIX 路径（挂到别的盘符 / 别的机器仍有效）
- hash 带算法前缀（blake2b:），换算法时不误判
- 输出绝不覆盖已有文件（撞名加 (n) 序号），返回实际路径

线程纪律：写库只在主线程。后台线程只做纯计算（collect_manifest），
hash 缓存由调用方在主线程回写——与批 1c 声纹指纹同一套路。

core 模块保持 Qt-free。
"""

import csv
import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from core.csv_exporter import _esc_formula
from core.fsutil import unique_path
from core.incremental import MTIME_TOL
from core.library_db import to_abs

FORMAT_VERSION = 1     # 清单格式版本：版本不符明确报错，不猜
HASH_ALGO = "blake2b"
CHUNK = 1 << 20        # 1MB 一块读，100GB 库不撑内存

VERDICT_TRUE = "true"
VERDICT_FAKE = "fake"
VERDICT_INSUFFICIENT = "insufficient"

VERDICT_LABELS = {
    VERDICT_TRUE: "真无损",
    VERDICT_FAKE: "假无损",
    VERDICT_INSUFFICIENT: "数据不足",
}

CSV_HEADER = ["相对路径", "大小", "hash", "判定", "评分", "格式",
              "采样率", "位深度", "标记"]


class ManifestError(Exception):
    """清单读不出来 / 格式不对（版本不符、结构缺字段）"""


def human_bytes(n: int) -> str:
    """字节数 → 可读文本（报告与日志共用）"""
    v = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if v < 1024.0 or unit == "TB":
            return f"{int(v)} B" if unit == "B" else f"{v:.1f} {unit}"
        v /= 1024.0
    return f"{v:.1f} TB"


def file_hash(path: str, cancel_check=None) -> str:
    """全文件 blake2b 摘要 → "blake2b:<hex>"；读不到或被取消返回 ""。

    全文件而非前 1MB（批 0 的 quick_hash 只做二次确认用）：校验必须
    覆盖全部字节，否则文件尾部损坏查不出来。
    """
    h = hashlib.blake2b(digest_size=16)
    try:
        with open(path, "rb") as f:
            while True:
                if cancel_check is not None and cancel_check():
                    return ""
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                h.update(chunk)
    except OSError:
        return ""
    return f"{HASH_ALGO}:{h.hexdigest()}"


def load_snapshot(db, root: str, rel_paths=None) -> dict:
    """读库取清单所需数据（只读）。

    返回 {"rows": [...], "marks": {rel: [...]}, "cache": {rel: (...)}}。
    后台线程拿这个快照干活——不持库句柄（SQLite 连接不跨线程）。
    """
    rows = db.list_tracks_detail()
    if rel_paths is not None:
        want = set(rel_paths)
        rows = [r for r in rows if r["rel_path"] in want]
    marks: dict = {}
    for m in db.list_marks():
        marks.setdefault(m["rel_path"], []).append({
            "kind": m["kind"],
            "severity": m["severity"],
            "reason": m["reason"],
            "status": m["status"],
        })
    return {"rows": rows, "marks": marks, "cache": db.list_content_hashes()}


def _verdict_of(row: dict) -> str:
    if row.get("is_fake"):
        return VERDICT_FAKE
    if row.get("insufficient"):
        return VERDICT_INSUFFICIENT
    return VERDICT_TRUE


def collect_manifest(snapshot: dict, root: str, progress_cb=None,
                     cancel_check=None, tool_version: str = "") -> tuple:
    """生成清单 + 待回写的 hash 缓存。

    返回 (manifest, fresh)：fresh = {rel: (hash, size, mtime, algo)}，
    由调用方在主线程写回状态库（后台线程不写库）。
    """
    rows = snapshot.get("rows") or []
    marks = snapshot.get("marks") or {}
    cache = snapshot.get("cache") or {}
    files = []
    fresh: dict = {}
    total_bytes = 0
    total = len(rows)

    for i, row in enumerate(rows):
        if cancel_check is not None and cancel_check():
            break
        rel = row["rel_path"]
        try:
            st = os.stat(to_abs(root, rel))
        except OSError:
            continue      # 文件已不在（曲库变了）→ 跳过，不猜
        size = int(st.st_size)
        mtime = round(float(st.st_mtime), 6)

        h = ""
        hit = cache.get(rel)
        if (hit and hit[3] == HASH_ALGO and hit[1] == size
                and abs(hit[2] - mtime) <= MTIME_TOL):
            h = hit[0]    # 缓存命中：大小 + 修改时间 + 算法都对得上
        else:
            h = file_hash(to_abs(root, rel), cancel_check=cancel_check)
            if h:
                fresh[rel] = (h, size, mtime, HASH_ALGO)
        if not h:
            continue      # 读不到就不进清单：没有 hash 的条目无法校验

        files.append({
            "path": rel,
            "size": size,
            "hash": h,
            "verdict": _verdict_of(row),
            "score": round(float(row.get("score") or 0.0), 1),
            "format": row.get("format") or "",
            "sample_rate": row.get("sample_rate"),
            "bit_depth": row.get("bit_depth"),
            "marks": marks.get(rel) or [],
        })
        total_bytes += size
        if progress_cb is not None:
            progress_cb(i + 1, total)

    manifest = {
        "format_version": FORMAT_VERSION,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tool_version": tool_version,
        "root_name": Path(root).name,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "files": files,
    }
    return manifest, fresh


def build_manifest(db, root: str, rel_paths=None, progress_cb=None,
                   cancel_check=None, tool_version: str = "") -> dict:
    """单线程便捷入口：读库 → 生成清单 → 回写 hash 缓存。

    GUI 走后台线程时用 load_snapshot + collect_manifest 两段式，
    以免后台线程写库。
    """
    snapshot = load_snapshot(db, root, rel_paths)
    manifest, fresh = collect_manifest(snapshot, root, progress_cb,
                                       cancel_check, tool_version)
    for rel, (h, size, mtime, algo) in fresh.items():
        try:
            db.set_content_hash(rel, h, size, mtime, algo)
        except sqlite3.Error:
            pass    # 缓存写不进去不影响清单本身（hash 可重算）
    return manifest


def write_manifest(manifest: dict, out_path: str) -> str:
    """写出清单 JSON，返回实际写入路径（撞名不覆盖已有文件）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out = unique_path(out)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    return str(out)


def write_manifest_csv(manifest: dict, out_path: str) -> str:
    """清单的 CSV 副本（方便 Excel 看；校验只用 JSON）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out = unique_path(out)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        for e in manifest.get("files") or []:
            marks = "; ".join(
                f"{m.get('kind', '')}/{m.get('status', '')}"
                for m in e.get("marks") or [])
            w.writerow([
                _esc_formula(e.get("path", "")),
                e.get("size", 0),
                e.get("hash", ""),
                VERDICT_LABELS.get(e.get("verdict", ""), e.get("verdict", "")),
                e.get("score", ""),
                _esc_formula(e.get("format", "")),
                e.get("sample_rate", ""),
                e.get("bit_depth", ""),
                _esc_formula(marks),
            ])
    return str(out)


def read_manifest(path: str) -> dict:
    """读清单并校验 format_version（不符明确报错，不猜）。"""
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(f"清单读取失败: {exc}") from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ManifestError(f"清单不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("清单结构不对：顶层应为对象")
    ver = data.get("format_version")
    if ver != FORMAT_VERSION:
        raise ManifestError(
            f"清单版本不符：本程序支持 {FORMAT_VERSION}，"
            f"清单是 {ver!r}——请用生成该清单的版本重新导出")
    if not isinstance(data.get("files"), list):
        raise ManifestError("清单结构不对：缺少 files 列表")
    return data


def manifest_summary(manifest: dict) -> str:
    """一句话摘要：N 个文件，共 X"""
    return (f"{manifest.get('file_count', 0)} 个文件，"
            f"{human_bytes(int(manifest.get('total_bytes') or 0))}")
