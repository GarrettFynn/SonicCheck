#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时上下文：版本、计时、日志（协议骨架，Phase 0）。保持 Qt-free。

版本号来源（不可各写各的）：

- ``app_version`` 单源是 ``main_window.py`` 的 ``APP_VERSION``；CLI **不得 import**
  ``main_window``（会拉进 PyQt6），因此源码运行时解析该字面量，冻结包没有源码时
  退回内置常量 ``_FALLBACK_APP_VERSION``，并由测试断言两者与单源一致；
- ``engine_version`` 取 ``core.analyzer.ENGINE_VERSION``（判定口径冻结，只读）；
- ``schema_version`` 取 ``core.library_db.SCHEMA_VERSION``；
- ``cli_schema_version`` 是本协议自身的版本，与 ``APP_VERSION`` 解耦。
"""

import logging
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from cli.protocol import CLI_SCHEMA_VERSION, now_iso

# 与 main_window.APP_VERSION 同步；tests/test_ai_cli_protocol.py 断言一致
_FALLBACK_APP_VERSION = "3.2.0"


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resolve_app_version() -> str:
    """解析 ``main_window.py`` 里的 ``APP_VERSION = "x.y.z"``；读不到则用兜底常量。"""
    src = project_root() / "main_window.py"
    try:
        text = src.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_APP_VERSION
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("APP_VERSION"):
            parts = stripped.split('"')
            if len(parts) >= 2 and parts[1]:
                return parts[1]
            break
    return _FALLBACK_APP_VERSION


def engine_version() -> int:
    from core.analyzer import ENGINE_VERSION  # 判定口径，只读
    return int(ENGINE_VERSION)


def schema_version() -> int:
    from core.library_db import SCHEMA_VERSION  # 状态库 schema，只读
    return int(SCHEMA_VERSION)


@dataclass
class Runtime:
    """一次命令执行的时间与版本上下文。"""

    started_at: str = field(default_factory=now_iso)
    _t0: float = field(default_factory=time.monotonic, repr=False)
    app_version: str = field(default_factory=resolve_app_version)
    engine_version: int = field(default_factory=engine_version)
    schema_version: int = field(default_factory=schema_version)
    cli_schema_version: str = CLI_SCHEMA_VERSION

    def duration_ms(self) -> int:
        return int((time.monotonic() - self._t0) * 1000)

    def meta(self) -> dict:
        return {
            "app_version": self.app_version,
            "engine_version": self.engine_version,
            "schema_version": self.schema_version,
            "cli_schema_version": self.cli_schema_version,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms(),
        }


def configure_logging(log_file: str = "", quiet: bool = False) -> logging.Logger:
    """诊断日志只落 stderr 与 ``--log-file``；``--quiet`` 只压 INFO，错误仍可见。"""
    logger = logging.getLogger("soniccheck.cli")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:  # noqa: BLE001 —— 关闭旧 handler 失败不影响本次执行
            pass

    fmt = logging.Formatter("%(levelname)s %(name)s: %(message)s")
    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setLevel(logging.ERROR if quiet else logging.INFO)
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)

    if log_file:
        try:
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
        except OSError as exc:
            from cli.errors import CliError
            raise CliError("E_PATH_NOT_WRITABLE", f"无法写入 --log-file：{log_file}",
                           {"path": log_file, "os_error": str(exc)})
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    return logger
