#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capabilities / version 命令（Phase 0）。

``capabilities`` 让 AI 只凭一次调用就知道：有哪些命令、参数范围、输出 schema
标识、退出码与错误码、通道约定与安全红线；``planned`` 列出已规划未实现的命令
及其所属阶段（调用它们会得到 ``E_NOT_IMPLEMENTED``）。

``version`` 与 ``capabilities`` 共用同一份版本上下文，故放在同一模块
（计划书 §9.1 的 commands 清单未给 version 单独文件，落点在此）。
"""

import platform

from cli import args as cli_args
from cli.errors import error_catalog, exit_code_table
from cli.protocol import CLI_SCHEMA_VERSION, ENVELOPE_KEYS


def run_version(ctx, ns=None) -> dict:
    rt = ctx.rt
    return {
        "app_version": rt.app_version,
        "engine_version": rt.engine_version,
        "schema_version": rt.schema_version,
        "cli_schema_version": rt.cli_schema_version,
    }


def _command_entry(name: str, *, output_schema: str, exit_codes: list) -> dict:
    return {
        "name": name,
        "summary": cli_args.COMMAND_BRIEFS[name],
        "phase": 0,
        "read_only": True,
        "writes": False,
        "params": cli_args.COMMAND_PARAMS.get(name, []),
        "output_schema": output_schema,
        "exit_codes": exit_codes,
    }


def run_capabilities(ctx, ns=None) -> dict:
    rt = ctx.rt
    return {
        "cli_schema_version": CLI_SCHEMA_VERSION,
        "app_version": rt.app_version,
        "engine_version": rt.engine_version,
        "schema_version": rt.schema_version,
        "platform": {
            "os": platform.system().lower(),
            "arch": platform.machine().lower(),
            "python": platform.python_version(),
            "supported": ["windows-10/11-x64"],
        },
        "conventions": {
            "envelope_fields": list(ENVELOPE_KEYS),
            "error_fields": ["code", "message", "details", "retryable"],
            "stdout": "仅机器可读结果：单个 JSON 对象（UTF-8 无 BOM）；"
                      "命令执行期间 print / 库日志被重定向到 stderr",
            "stderr": "进度、警告、诊断日志",
            "time": "ISO 8601 带时区",
            "paths": "一律绝对路径",
            "judge_by": "AI 只依据 error.code 与 details 判断，不解析 message",
            "jsonl": "仅 scan（Phase 1）支持事件流；本期命令为非流式",
        },
        "global_params": cli_args.GLOBAL_OPTIONS,
        "commands": [
            _command_entry("capabilities", output_schema="cli.capabilities/1.0",
                           exit_codes=[0, 2]),
            _command_entry("version", output_schema="cli.version/1.0",
                           exit_codes=[0, 2]),
            _command_entry("doctor", output_schema="cli.doctor/1.0",
                           exit_codes=[0, 2, 13]),
        ],
        "planned": [dict(item) for item in cli_args.PLANNED.values()],
        "write_operations": {
            "available": [],
            "planned": ["rename", "organize"],
            "policy": "plan → apply --confirm；全程可撤销；不提供删除命令",
        },
        "exit_codes": exit_code_table(),
        "error_codes": error_catalog(),
        "safety": {
            "read_only_default": True,
            "plan_then_confirm": True,
            "undoable": True,
            "no_delete": True,
            "no_telemetry": True,
            "secrets_never_printed": True,
        },
    }
