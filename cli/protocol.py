#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一 envelope 与输出通道（协议骨架，Phase 0）。

envelope 顶层字段（计划书 §6.1，PRD §5.1）::

    schema_version  "1.0"（cli_schema_version，同大版本只增可选字段）
    ok              布尔；失败恒为 false 且 error 非空
    command         本次命令名
    data            成功时的结果；失败时为 null
    warnings        字符串数组；成功也可能非空
    error           {code, message, details, retryable} 或 null
    meta            {app_version, engine_version, schema_version,
                     cli_schema_version, started_at, duration_ms[, out]}

通道约定：stdout 只有机器可读结果（单个 JSON 对象，UTF-8 无 BOM）；
进度 / 警告 / 诊断日志走 stderr 或 ``--log-file``。
"""

import hashlib
import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from cli.errors import CliError

CLI_SCHEMA_VERSION = "1.0"

ENVELOPE_KEYS = ("schema_version", "ok", "command", "data", "warnings",
                 "error", "meta")


def now_iso() -> str:
    """ISO 8601 带时区（本机时区），秒级。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def build_envelope(command: str, data=None, *, ok: bool = True,
                   warnings=None, error: Optional[dict] = None,
                   meta: Optional[dict] = None) -> dict:
    return {
        "schema_version": CLI_SCHEMA_VERSION,
        "ok": bool(ok),
        "command": command,
        "data": data,
        "warnings": list(warnings or []),
        "error": error,
        "meta": dict(meta or {}),
    }


def dumps(envelope: dict, pretty: bool = False) -> str:
    if pretty:
        return json.dumps(envelope, ensure_ascii=False, indent=2)
    return json.dumps(envelope, ensure_ascii=False)


def write_stdout(stream, text: str) -> None:
    """UTF-8 无 BOM 写 stdout。

    优先写 ``stream.buffer`` 的字节，避免 Windows 控制台代码页把中文变成 ``?``；
    没有 buffer（测试里的 StringIO）时退回文本写入。
    """
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        buf.write(text.encode("utf-8"))
        buf.flush()
    else:
        stream.write(text)
        stream.flush()


def jsonl_line(event: dict) -> str:
    """JSONL 事件流的一行（单行、无缩进、UTF-8 中文不转义）。"""
    return json.dumps(event, ensure_ascii=False, separators=(",", ":"))


def render_text(envelope: dict) -> str:
    """``--format text`` 的人类可读渲染（显式例外：stdout 允许非 JSON）。"""
    lines = [f"[{envelope.get('command')}] "
             f"{'OK' if envelope.get('ok') else 'FAILED'}"]
    err = envelope.get("error")
    if isinstance(err, dict):
        lines.append(f"  error: {err.get('code')} {err.get('message')}")
    data = envelope.get("data")
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                lines.append(f"  {key}: {len(value)} 条（--format json 查看明细）")
            else:
                lines.append(f"  {key}: {value}")
    elif data is not None:
        lines.append(f"  data: {data}")
    for warn in envelope.get("warnings") or []:
        lines.append(f"  warning: {warn}")
    return "\n".join(lines)


def write_text_atomic(path, text: str, *, what: str = "--out") -> dict:
    """原子写文件（同目录临时文件 + ``os.replace``），返回 meta.out 三元组。

    EX-15 要求 ``--out`` 原子写：中途失败（Ctrl+C / 磁盘满）不会留下半截文件。
    任何 OSError 一律转成 ``E_PATH_NOT_WRITABLE``（退出码 13）。
    """
    target = Path(path)
    payload = text.encode("utf-8")
    tmp = target.with_name(
        f".{target.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        with open(tmp, "wb") as fh:
            fh.write(payload)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(str(tmp), str(target))
    except OSError as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise CliError("E_PATH_NOT_WRITABLE", f"无法写入 {what}：{path}",
                       {"path": str(target), "os_error": str(exc)})
    return {
        "path": str(target.resolve()),
        "size": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def write_out_file(path: str, text: str) -> dict:
    """把完整 envelope 写入 ``--out``，返回 ``meta.out``（绝对路径 / 字节数 / sha256）。"""
    return write_text_atomic(path, text, what="--out")
