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


def _command_entry(name: str) -> dict:
    return {
        "name": name,
        "summary": cli_args.COMMAND_BRIEFS[name],
        "phase": cli_args.COMMAND_PHASES[name],
        "read_only": True,
        "writes": False,
        # scan / sentinel --write 只刷新或补记状态库（与 GUI 同源），不改音频 / 标签 / 目录结构
        "writes_state_db": name in ("scan", "sentinel"),
        "params": cli_args.COMMAND_PARAMS.get(name, []),
        "output_schema": cli_args.COMMAND_OUTPUT_SCHEMAS[name],
        "exit_codes": list(COMMAND_EXIT_CODES[name]),
    }


#: 各命令可能返回的退出码（成功 0 + 该命令可能触发的错误码对应值）
COMMAND_EXIT_CODES = {
    "capabilities": [0, 2],
    "version": [0, 2],
    "doctor": [0, 2, 13],
    "scan": [0, 2, 3, 4, 6, 13, 20, 130],
    "query": [0, 2, 13, 20],
    "report": [0, 2, 13, 20],
    "duplicates": [0, 2, 13, 20],
    "receipts": [0, 2, 10, 13, 20],
    "advise": [0, 2, 13, 20],
    "verify": [0, 2, 5, 13, 20],
    "sentinel": [0, 2, 13, 20],
    "export": [0, 2, 3, 13, 20],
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
            "jsonl": "scan 支持 --format jsonl 事件流（started / progress… → "
                     "末行 result 或 error）；其他命令仅 json / text；"
                     "report 另支持 md / html（必须配合 --out）；"
                     "export 取 csv / html / md / json（必须配合 --out）",
            "state_db": "scan 复用并刷新 <dir>/.soniccheck 分析缓存（与 GUI 同源）；"
                        "sentinel 默认 dry-run 只读，仅 --write 时补记「新歌」标记与哨兵快照；"
                        "query / report / duplicates / receipts / advise / verify / export 只读打开"
                        "（不建文件、不写库）；均不改音频 / 标签 / 目录结构",
            "exit_codes": "0 成功 / 2 参数 / 3 无音频或无可导出结果 / 4 全部失败 / "
                          "5 校验不一致 / 6 部分失败 / "
                          "10 计划或回执批次不存在 / 13 路径或清单或 ffmpeg / 20 内部 / 130 中断",
            "redact_paths": "--redact-paths 把输出里的曲库根路径替换为 <ROOT>"
                            "（data / warnings / error.details / report 与 export 正文 / jsonl 事件；"
                            "meta.out 保留实际路径）",
        },
        "global_params": cli_args.GLOBAL_OPTIONS,
        "commands": [_command_entry(name) for name in cli_args.IMPLEMENTED],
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
