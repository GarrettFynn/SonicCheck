#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 1 只读命令共用的曲库访问辅助（Qt-free）。

职责只有三件：

1. ``validate_root``：曲库根校验（不存在 / 不是目录 / 不可读 / ``..`` 逃逸
   一律退出码 13），与 ``doctor`` 同口径；
2. ``connect_readonly``：只读打开 ``<root>/.soniccheck/library.db``——
   - 状态库不存在 → 返回 None 并由调用方给 warning（EX-14：空结果 + exit 0）；
   - 有未 checkpoint 的 WAL → 只读连接（``mode=ro``，看得到最新数据）；
   - 否则 ``immutable=1``（不建目录、不建 ``-shm`` / ``-wal``、不加锁）；
   - 打开后发现损坏 → 触发既有自愈（``LibraryDB.open()`` 把坏库改名为
     ``library.db.corrupt-<ts>`` 后重建空库）并给 warning（EX-13）；
3. ``fetch_track_rows`` / ``fetch_marks``：读 tracks / marks 两张表。
"""

import os
import sqlite3
from pathlib import Path


def validate_root(raw: str, *, what: str = "曲库路径"):
    """曲库根校验：拒绝 .. 逃逸，路径类问题一律 13。"""
    from cli.errors import CliError
    if not raw:
        return None
    if ".." in Path(raw).parts:
        raise CliError("E_PATH_FORBIDDEN", f"{what}包含 .. 逃逸", {"path": raw})
    path = Path(raw).expanduser()
    try:
        path = path.resolve(strict=False)
    except OSError:
        path = Path(os.path.abspath(str(path)))
    if not path.exists():
        raise CliError("E_PATH_NOT_FOUND", f"{what}不存在", {"path": str(path)})
    if not path.is_dir():
        raise CliError("E_PATH_NOT_DIR", f"{what}不是目录", {"path": str(path)})
    if not os.access(path, os.R_OK):
        raise CliError("E_PATH_UNREADABLE", f"{what}不可读", {"path": str(path)})
    return path


def db_path(root: Path) -> Path:
    from core.library_db import DB_DIR_NAME, DB_FILE_NAME
    return Path(root) / DB_DIR_NAME / DB_FILE_NAME


def _corrupt_names(root: Path) -> set:
    from core.library_db import DB_DIR_NAME
    state_dir = Path(root) / DB_DIR_NAME
    if not state_dir.is_dir():
        return set()
    return {p.name for p in state_dir.glob("*.corrupt-*")}


def _heal_corrupt_db(root: Path, ctx, reason: str):
    """既有损坏自愈：LibraryDB.open() 隔离重建（只改 .soniccheck，不碰音频）。"""
    from core.library_db import LibraryDB
    before = _corrupt_names(root)
    try:
        db = LibraryDB(str(root)).open()
        db.close()
    except Exception as exc:  # noqa: BLE001 —— 自愈失败也要给出可读 warning
        ctx.warn(f"状态库损坏且自动重建失败：{exc}；请备份 {db_path(root)} 后人工处理")
        return
    new = sorted(_corrupt_names(root) - before)
    kept = f"；原库留存为 {', '.join(new)}" if new else ""
    ctx.warn(f"状态库损坏（{reason}），已隔离重建为空库{kept}；"
             "需要重新运行 scan 才能得到结果")


def connect_readonly(root: Path, ctx) -> sqlite3.Connection:
    """只读打开状态库；库不存在 / 损坏重建后返回 None（调用方按空结果处理）。"""
    from core.library_db import DB_FILE_NAME, LibraryDB
    path = db_path(root)
    if not path.is_file():
        ctx.warn(f"该曲库尚未扫描（未找到状态库 {path}）；先运行 scan")
        return None

    wal = path.with_name(path.name + "-wal")
    wal_bytes = wal.stat().st_size if wal.is_file() else 0
    conn = None
    try:
        if wal_bytes > 0:
            conn = LibraryDB._connect_readonly(path)  # mode=ro，能看到 WAL 内容
            ctx.warn("状态库存在未 checkpoint 的 WAL（可能有 GUI 正在写入）："
                     "本次按只读连接读取，可能包含最新数据")
        else:
            conn = sqlite3.connect(f"{path.resolve().as_uri()}?immutable=1",
                                   uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
        conn.execute("SELECT 1 FROM tracks LIMIT 1").fetchall()
        return conn
    except sqlite3.DatabaseError as exc:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        _heal_corrupt_db(root, ctx, f"{type(exc).__name__}: {exc}")
        return None
    except sqlite3.Error as exc:  # 权限 / IO 等非损坏错误：按不可读处理
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        from cli.errors import CliError
        raise CliError("E_PATH_UNREADABLE", f"状态库无法只读打开：{exc}",
                       {"path": str(path), "db_file": DB_FILE_NAME,
                        "os_error": str(exc)})


def fetch_track_rows(conn: sqlite3.Connection) -> list:
    """读 tracks 表（不取 spectrum / fingerprint / hash 大列），按 rel_path 排序。"""
    rows = conn.execute(
        "SELECT rel_path, size, mtime, quick_hash, engine_version,"
        " analyze_seconds, is_fake, insufficient, score, fake_reasons,"
        " metrics, last_checked FROM tracks ORDER BY rel_path").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        # item_from_cache 需要 JSON 字符串形式的 fake_reasons（tracks 原样）
        out.append(d)
    return out


def fetch_marks(conn: sqlite3.Connection) -> dict:
    """读 marks 表 → {rel_path: [{kind, severity, status}, ...]}（按 id 排序）。"""
    out = {}
    try:
        rows = conn.execute(
            "SELECT rel_path, kind, severity, status FROM marks ORDER BY id"
        ).fetchall()
    except sqlite3.Error:
        return out
    for r in rows:
        out.setdefault(r["rel_path"], []).append(
            {"kind": r["kind"], "severity": r["severity"], "status": r["status"]})
    return out


def db_last_checked(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("SELECT MAX(last_checked) FROM tracks").fetchone()
        return str((row[0] if row else "") or "")
    except sqlite3.Error:
        return ""


def drm_rows_on_disk(root: Path, known_rels, marks_map: dict = None) -> list:
    """磁盘上识别到、但不在状态库 tracks 里的 DRM 文件 → CLI 行（只读，不解码）。

    DRM 文件不进入分析、也不写入 tracks（状态库无对应列）；``scan`` 的
    ``verdict_counts.drm`` 来自对目录的识别，``query`` / ``report`` 要给出
    同一口径，因此在这里按「目录枚举 + 盒子检查」补齐（不读音频内容、不解码）。

    ``marks_map``（``fetch_marks`` 的返回值）非空时，按 rel_path 给 DRM 行
    挂上状态库里的标记（GUI 的 drm_protected 标记就是挂在这些文件上的），
    保证 ``query --mark drm_protected`` 与 ``summary.tracks_with_marks`` 不漏。
    """
    import os

    from cli.rows import item_from_drm, row_from_item
    from core.drm import inspect_drm
    from core.library_db import to_rel
    from core.scanner import find_audio_files

    known = set(known_rels or ())
    marks_index = marks_map or {}
    files, _skipped = find_audio_files(str(root))
    out = []
    for fp in files:
        rel = to_rel(str(root), fp)
        if not rel or rel in known:
            continue
        info = inspect_drm(fp)
        if not getattr(info, "is_drm", False):
            continue
        size = mtime = None
        try:
            st = os.stat(fp)
            size, mtime = int(st.st_size), round(float(st.st_mtime), 6)
        except OSError:
            pass
        row = row_from_item(item_from_drm(fp, info), rel_path=rel,
                            size=size, mtime=mtime, cached=False)
        row["marks"] = list(marks_index.get(rel, []))
        out.append(row)
    out.sort(key=lambda r: (r.get("rel_path") or "").lower())
    return out


def fetch_export_rows(conn: sqlite3.Connection) -> list:
    """export 用：tracks 全列含 ``spectrum``（HTML 证据卡 / 行重建需要；仍只读）。"""
    rows = conn.execute(
        "SELECT rel_path, size, mtime, quick_hash, engine_version,"
        " analyze_seconds, is_fake, insufficient, score, fake_reasons,"
        " metrics, last_checked, spectrum"
        " FROM tracks ORDER BY rel_path").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        spec = d.get("spectrum")
        if spec is not None and not isinstance(spec, bytes):
            try:
                spec = bytes(spec)
            except (TypeError, ValueError):
                spec = b""
        d["spectrum"] = spec or b""
        out.append(d)
    return out


def fetch_dup_rows(conn: sqlite3.Connection) -> list:
    """Phase 2 只读查重：tracks 全列（不取 spectrum），带声纹 / 哈希缓存列。"""
    rows = conn.execute(
        "SELECT rel_path, size, mtime, quick_hash, engine_version,"
        " analyze_seconds, is_fake, insufficient, score, fake_reasons,"
        " metrics, last_checked, fingerprint, fp_size, fp_mtime, fp_version,"
        " content_hash, hash_size, hash_mtime, hash_algo"
        " FROM tracks ORDER BY rel_path").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        fp = d.get("fingerprint")
        if fp is not None and not isinstance(fp, bytes):
            try:
                fp = bytes(fp)
            except (TypeError, ValueError):
                fp = b""
        d["fingerprint"] = fp or b""
        out.append(d)
    return out


def fetch_duplicate_decisions(conn: sqlite3.Connection) -> dict:
    """duplicate 标记的人工决定状态 → {group_key: "none|pending|keep|ignored|mixed"}。

    ``decided`` 由调用方按状态集合判断（见 ``is_decided_state``）。
    读不到 marks 表时返回空 dict（老库 / 极简库按「未建标记」处理）。
    """
    out = {}
    try:
        rows = conn.execute(
            "SELECT group_key, status, COUNT(*) AS n FROM marks"
            " WHERE kind='duplicate' AND group_key<>''"
            " GROUP BY group_key, status").fetchall()
    except sqlite3.Error:
        return out
    states = {}
    for r in rows:
        states.setdefault(str(r["group_key"]), set()).add(str(r["status"]))
    for key, values in states.items():
        if len(values) == 1:
            out[key] = next(iter(values))
        else:
            out[key] = "mixed"
    return out


def is_decided_state(state: str) -> bool:
    """duplicate 组是否已被人工处理（keep / ignored / 含决定项的 mixed）。"""
    return str(state or "none") in ("keep", "ignored", "mixed")


def count_batches(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT COUNT(*) FROM batches").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.Error:
        return 0


def receipt_db(conn: sqlite3.Connection, root: Path):
    """只读挂接 LibraryDB（不调 open / close，不 checkpoint，不写库）。

    ``core.receipts`` 只用到 ``get_batch / list_batches / journal_of_batch /
    list_decisions`` 这些纯读方法；这里只把已打开的只读连接挂到实例上，
    用完由调用方直接关闭 ``conn``。
    """
    from core.library_db import LibraryDB
    db = LibraryDB(str(root))
    db._conn = conn
    return db