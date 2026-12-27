#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doctor 命令（Phase 0）：环境与曲库体检，**只读**。

不写任何业务数据：

- 状态库一律用 sqlite3 只读 URI（``mode=ro``，必要时退回 ``immutable=1``）检查，
  **不调用** ``LibraryDB.open()``——它会建目录、建表并对坏库隔离重建；
- 权限与磁盘只做探测（``os.access`` / ``shutil.disk_usage``）；
- 曲库写锁只做**非破坏性探测**（``core.wlock.probe_write_lock``：读锁文件里的
  持有者诊断 JSON + 判 pid 存活，不取锁、不建文件、不写任何内容）；
- ffmpeg / ffprobe 会试跑 ``-version``，确认「找到」不等于「可用」；
- ``ai_config.json`` 只报告是否存在 / 是否启用，**绝不输出任何凭据**。

曲库路径不存在 / 不是目录 / 不可读属于路径类错误（退出码 13）；
检查项不通过只体现在 ``data.checks[].ok`` 与 ``data.healthy``，命令本身仍成功。
"""

import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from cli.errors import CliError

# 大库跳过 integrity_check，避免体检卡住（仍会读 schema_version 与曲目数）
_INTEGRITY_SIZE_LIMIT = 512 * 1024 * 1024


def _check(name: str, ok: bool, status: str, **extra) -> dict:
    item = {"id": name, "ok": bool(ok), "status": status}
    item.update(extra)
    return item


def _as_int(raw):
    text = "" if raw is None else str(raw).strip()
    return int(text) if text.isdigit() else None


def _probe_tool(name: str, path: str) -> dict:
    """定位 + ``-version`` 试跑。"""
    if not path:
        return _check(name, False, "missing", path="",
                      hint="未找到可执行文件；放到 resources/ffmpeg/ 或加入 PATH")
    tool = Path(path)
    if not tool.is_file():
        return _check(name, False, "missing", path=str(tool),
                      hint="路径存在但不是文件")
    try:
        from core.ffmpeg_locator import hidden_subprocess_kwargs
        proc = subprocess.run(
            [str(tool), "-version"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15,
            **hidden_subprocess_kwargs())
    except Exception as exc:  # noqa: BLE001 —— 体检要把原因报出来，不抛
        return _check(name, False, "unusable", path=str(tool),
                      detail=f"{type(exc).__name__}: {exc}",
                      hint="可执行文件无法试跑，检查权限或依赖")
    if proc.returncode != 0:
        return _check(name, False, "unusable", path=str(tool),
                      detail=f"-version 退出码 {proc.returncode}",
                      hint="可执行文件存在但运行失败")
    first = (proc.stdout or "").splitlines()[:1]
    return _check(name, True, "ok", path=str(tool),
                  version=(first[0].strip() if first else ""))


def _check_config_dir() -> dict:
    """配置目录：存在且可写 → ok；不存在但父目录可写 → absent（可创建，不算失败）；
    存在但不可写 / 父目录也不可写 → 失败。doctor 只探测，**不创建**目录。
    """
    from core.user_paths import base_config_dir
    path = base_config_dir()
    exists = path.is_dir()
    writable = bool(exists and os.access(path, os.W_OK))
    parent = path.parent
    creatable = bool(not exists and parent.is_dir()
                     and os.access(parent, os.W_OK))
    if writable:
        status, ok, hint = "ok", True, ""
    elif exists:
        status, ok, hint = ("read_only", False,
                            "配置目录不可写：检查权限或 SONICCHECK_CONFIG_DIR")
    elif creatable:
        status, ok, hint = ("absent", True,
                            "配置目录尚不存在；首次写设置时创建（doctor 不创建）")
    else:
        status, ok, hint = ("missing", False,
                            "配置目录不存在且父目录不可写："
                            "检查权限或 SONICCHECK_CONFIG_DIR")
    return _check("config_dir", ok, status, path=str(path), exists=exists,
                  writable=writable, creatable=creatable, hint=hint)


def _check_portable() -> dict:
    from core.user_paths import portable_root
    root = portable_root()
    return _check("portable", True, "portable" if root else "local",
                  root=str(root) if root else "",
                  detail=("便携模式：配置随曲库走" if root
                          else "普通模式：配置在用户目录"))


def _check_ai_config() -> dict:
    from core.user_paths import active_config_dir
    path = active_config_dir() / "ai_config.json"
    if not path.is_file():
        return _check("ai_config", True, "absent", path=str(path), enabled=None,
                      detail="未配置可选 LLM；规则建议（Phase 2）不依赖它")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _check("ai_config", False, "unreadable", path=str(path),
                      enabled=None, detail=f"{type(exc).__name__}",
                      hint="ai_config.json 无法解析；只影响可选 LLM 层")
    enabled = data.get("enabled") if isinstance(data, dict) else None
    return _check("ai_config", True, "present", path=str(path),
                  enabled=bool(enabled) if isinstance(enabled, bool) else None,
                  detail="只报告是否启用，不输出任何凭据")


def _validate_root(raw: str):
    """曲库根校验：拒绝 .. 逃逸，路径类问题一律 13（与 Phase 1 命令共用口径）。"""
    from cli.library import validate_root
    return validate_root(raw)


def _inspect_db(db_path: Path) -> dict:
    """只读检查状态库；用 ``immutable=1`` 打开，**绝不创建任何文件**。

    实测：``mode=ro`` 在 WAL 库上会补建 ``-shm`` / ``-wal``（0 字节），与
    「doctor 不写盘」冲突；``immutable=1`` 不加锁、不建文件，代价是忽略 WAL 里
    未 checkpoint 的内容，因此同时报告 sidecar 是否存在与 ``stale_risk``。
    """
    info = {"path": str(db_path), "exists": db_path.is_file()}
    if not info["exists"]:
        info["status"] = "missing"
        return info
    try:
        stat = db_path.stat()
    except OSError as exc:
        info.update(status="unreadable", detail=f"stat 失败：{exc}")
        return info
    info["size"] = stat.st_size
    info["mtime"] = (datetime.fromtimestamp(stat.st_mtime).astimezone()
                     .isoformat(timespec="seconds"))
    if info["size"] == 0:
        info.update(status="uninitialized", detail="文件大小为 0")
        return info

    sidecars = {}
    for suffix in ("-wal", "-shm", "-journal"):
        sidecars[suffix] = db_path.with_name(db_path.name + suffix).is_file()
    wal_bytes = 0
    if sidecars["-wal"]:
        try:
            wal_bytes = db_path.with_name(db_path.name + "-wal").stat().st_size
        except OSError:
            wal_bytes = 0
    info["wal_present"] = sidecars["-wal"]
    info["wal_bytes"] = wal_bytes
    info["shm_present"] = sidecars["-shm"]
    info["journal_present"] = sidecars["-journal"]
    info["stale_risk"] = bool(wal_bytes > 0 or sidecars["-journal"])

    conn = None
    try:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?immutable=1",
                               uri=True, timeout=5)
        integrity = "unavailable"
        if info["size"] <= _INTEGRITY_SIZE_LIMIT:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            integrity = (row[0] if row else "") or "unavailable"
        schema_raw = None
        tracks = None
        try:
            row = conn.execute(
                "SELECT value FROM meta WHERE key='schema_version'").fetchone()
            schema_raw = row[0] if row else None
        except sqlite3.Error:
            pass
        try:
            tracks = conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]
        except sqlite3.Error:
            pass
    except sqlite3.Error as exc:
        info.update(status="unreadable", open_mode="immutable",
                    detail=f"{type(exc).__name__}: {exc}")
        return info
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    info.update(open_mode="immutable", integrity=integrity,
                schema_version=_as_int(schema_raw), tracks=tracks)
    if integrity not in ("ok", "unavailable"):
        info["status"] = "corrupt"
    elif info["schema_version"] is None:
        info["status"] = "uninitialized"
    else:
        info["status"] = "ok"
    return info


def _state_db_check(root: Path, ctx) -> dict:
    from core.library_db import DB_DIR_NAME, DB_FILE_NAME, SCHEMA_VERSION
    db_path = root / DB_DIR_NAME / DB_FILE_NAME
    info = _inspect_db(db_path)
    status = info.pop("status")
    if info.get("stale_risk"):
        ctx.warn(f"状态库存在未 checkpoint 的 WAL / 日志：{db_path}；"
                 "本次为 immutable 只读快照，计数可能滞后")
    if status == "missing":
        ctx.warn(f"状态库不存在：{db_path}（该曲库尚未扫描）")
        return _check("state_db", True, "missing", **info,
                      hint="该曲库尚未扫描；先跑 scan（Phase 1）")
    if status == "uninitialized":
        ctx.warn(f"状态库无 schema_version：{db_path}")
        return _check("state_db", True, "uninitialized", **info,
                      hint="空库或非 SonicCheck 状态库；先备份再由 GUI 重建")
    if status == "ok" and info.get("schema_version") != int(SCHEMA_VERSION):
        ctx.warn(f"状态库 schema {info.get('schema_version')} "
                 f"与当前 {int(SCHEMA_VERSION)} 不一致：{db_path}")
        return _check("state_db", False, "schema_mismatch", **info,
                      hint="状态库 schema 与当前程序不一致；"
                           "先用对应版本打开或备份后重建")
    if status == "ok":
        return _check("state_db", True, "ok", **info)
    ctx.warn(f"状态库异常（{status}）：{db_path}")
    return _check("state_db", False, status, **info,
                  hint="状态库损坏或不可读；先备份 .soniccheck 再让 GUI 打开重建")


def _lock_check(root: Path) -> dict:
    """曲库写锁体检（Phase 3 / DEP-03）：**非破坏性探测**，不取锁、不建文件。

    ``probe_write_lock`` 只读锁文件里的持有者诊断 JSON 并判 pid 是否存活：
    「锁文件在但没有持有者记录」= 空闲（放锁后会清空记录）。占用本身是瞬时状态，
    不算环境不健康（``ok`` 仍为 True），但会给出 ``writes_blocked`` 与 hint。
    """
    from core.wlock import probe_write_lock
    try:
        info = probe_write_lock(str(root))
    except Exception as exc:  # noqa: BLE001 —— 体检要把原因报出来，不抛
        return _check("lock", False, "unavailable",
                      detail=f"{type(exc).__name__}: {exc}",
                      hint="写锁探测失败；apply / undo 可能报 E_PATH_NOT_WRITABLE")
    path = str(info.get("lock_path") or "")
    if not info.get("checked"):
        return _check("lock", False, "unavailable", path=path,
                      detail=str(info.get("error") or ""),
                      hint="写锁不可用（非 Windows）；apply / undo 会报 E_PATH_NOT_WRITABLE")
    holder = info.get("holder") or {}
    if info.get("locked"):
        return _check(
            "lock", True, "held", path=path, locked=True, writes_blocked=True,
            lock_file=bool(info.get("lock_file")), holder=holder,
            hint="曲库正被另一个写操作占用：apply / undo 会报 E_LIB_LOCKED"
                 "（14，retryable=true），稍后重试")
    status = "free" if info.get("lock_file") else "absent"
    return _check("lock", True, status, path=path, locked=False,
                  writes_blocked=False, lock_file=bool(info.get("lock_file")),
                  holder=holder, error=str(info.get("error") or ""),
                  hint="" if not info.get("error")
                  else "锁文件异常但按空闲处理；如写入异常请先备份 .soniccheck")


def _check_library(root: Path, ctx) -> list:
    from core.library_db import DB_DIR_NAME
    checks = []
    soniccheck_dir = root / DB_DIR_NAME
    checks.append(_check("library_root", True, "ok", path=str(root),
                         soniccheck_dir=soniccheck_dir.is_dir()))

    readable = bool(os.access(root, os.R_OK))
    writable = bool(os.access(root, os.W_OK))
    try:
        usage = shutil.disk_usage(root)
        free, total = int(usage.free), int(usage.total)
    except OSError:
        free = total = -1
    checks.append(_check(
        "permissions", readable and writable,
        "ok" if (readable and writable) else "read_only",
        path=str(root), readable=readable, writable=writable,
        disk_free_bytes=free, disk_total_bytes=total,
        hint="" if writable else "曲库不可写：只读命令可用，写操作会失败"))

    checks.append(_state_db_check(root, ctx))
    checks.append(_lock_check(root))
    return checks


def run_doctor(ctx, ns=None) -> dict:
    from core.ffmpeg_locator import find_ffmpeg, find_ffprobe
    raw = getattr(ns, "dir", "") or ""
    root = _validate_root(raw)

    config_check = _check_config_dir()
    if config_check["status"] == "absent":
        ctx.warn(f"配置目录尚不存在：{config_check['path']}（首次写设置时创建）")

    checks = [
        _probe_tool("ffmpeg", find_ffmpeg()),
        _probe_tool("ffprobe", find_ffprobe()),
        config_check,
        _check_portable(),
    ]
    if root is None:
        ctx.warn("未传 --dir：跳过曲库 / 权限 / 状态库检查")
    else:
        checks.extend(_check_library(root, ctx))
    checks.append(_check_ai_config())

    failed = [item["id"] for item in checks if not item["ok"]]
    ctx.log.info("doctor: root=%s checks=%d failed=%d",
                 str(root) if root else "", len(checks), len(failed))
    return {
        "root": str(root) if root else None,
        "healthy": not failed,
        "checks": checks,
        "summary": {"total": len(checks), "ok": len(checks) - len(failed),
                    "failed": len(failed), "failed_ids": failed},
        "read_only": True,
    }
