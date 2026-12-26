#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令注册与调度（协议骨架，Phase 0）。

保证：

- stdout 只有机器可读结果（单个 JSON 对象）；命令执行期间把 ``sys.stdout``
  指向 stderr，杜绝第三方 print / 库日志污染 stdout；
- 所有失败都走 envelope（``ok:false`` + ``error.code/message/details/retryable``），
  未预期异常兜底为 ``E_INTERNAL``（退出码 20，traceback 只落 stderr）；
- 退出码由 ``cli.errors.ERROR_SPECS`` 决定，成功恒为 0；
- 已规划未实现的命令返回 ``E_NOT_IMPLEMENTED``（退出码 2），
  并在 ``capabilities.planned`` 里单列，不静默假装成功。
"""

import sys
import traceback
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from cli import args as cli_args
from cli.commands import capabilities as cmd_capabilities
from cli.commands import doctor as cmd_doctor
from cli.errors import EXIT_OK, CliError
from cli.protocol import (build_envelope, dumps, render_text, write_out_file,
                          write_stdout)
from cli.runtime import Runtime, configure_logging

COMMANDS: Dict[str, Callable[["Context", Optional[object]], object]] = {
    "capabilities": cmd_capabilities.run_capabilities,
    "version": cmd_capabilities.run_version,
    "doctor": cmd_doctor.run_doctor,
}


@dataclass
class Context:
    """一次命令执行的上下文：运行时、日志、全局选项、累积 warnings。"""

    rt: Runtime
    log: object
    globals: object
    warnings: list = field(default_factory=list)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
        self.log.warning(message)


def main(argv=None, *, commands=None) -> int:
    """CLI 入口；返回退出码。

    ``commands`` 仅供测试注入假命令（验证 stdout 隔离与错误映射）。
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    real_stdout = sys.stdout
    sys.stdout = sys.stderr  # 执行期间任何 print 都落到 stderr
    try:
        table = dict(commands) if commands is not None else COMMANDS
        return _run(argv, real_stdout, table)
    finally:
        sys.stdout = real_stdout


def _run(argv, out_stream, commands) -> int:
    rt = Runtime()
    ctx = None
    globals_ns = None
    command = "cli"  # 解析阶段就失败时，command 只能是协议骨架级
    try:
        globals_ns, command_token, rest = cli_args.split_argv(argv)
        log = configure_logging(globals_ns.log_file, globals_ns.quiet)
        ctx = Context(rt=rt, log=log, globals=globals_ns)

        if globals_ns.help:
            data = {"usage": cli_args.help_text(),
                    "commands": cli_args.command_briefs(),
                    "planned": [dict(item) for item in cli_args.PLANNED.values()]}
            return _emit(build_envelope("help", data, meta=rt.meta()),
                         globals_ns, out_stream)

        if globals_ns.format == "jsonl":
            raise CliError(
                "E_BAD_ARGS",
                "--format jsonl 仅用于 scan 事件流（Phase 1）；本期命令为非流式",
                {"format": "jsonl", "supported": ["json", "text"]})

        if not command_token:
            if globals_ns.version:
                command = "version"
                data = commands["version"](ctx, None)
                return _emit(build_envelope(command, data, meta=rt.meta(),
                                            warnings=ctx.warnings),
                             globals_ns, out_stream)
            raise CliError("E_BAD_ARGS", "缺少子命令",
                           {"usage": cli_args.usage_text(),
                            "available": sorted(commands)})

        if command_token in commands:
            command = command_token
            log.info("command=%s", command)
            ns = cli_args.parse_command(command, rest)
            data = commands[command](ctx, ns)
            return _emit(build_envelope(command, data, meta=rt.meta(),
                                        warnings=ctx.warnings),
                         globals_ns, out_stream)

        if command_token in cli_args.PLANNED:
            info = cli_args.PLANNED[command_token]
            raise CliError(
                "E_NOT_IMPLEMENTED",
                f"命令 {command_token} 计划在 Phase {info['phase']} 实现",
                {"command": command_token, "phase": info["phase"],
                 "summary": info["summary"], "available": sorted(commands)})

        raise CliError("E_BAD_ARGS", f"未知子命令：{command_token}",
                       {"unknown": command_token, "available": sorted(commands),
                        "planned": sorted(cli_args.PLANNED)})

    except CliError as err:
        return _fail(err, command, ctx, globals_ns, out_stream, rt)
    except KeyboardInterrupt:
        return _fail(CliError("E_INTERRUPTED", "已被用户中断（Ctrl+C）"),
                     command, ctx, globals_ns, out_stream, rt)
    except BrokenPipeError:
        return EXIT_OK
    except Exception as exc:  # noqa: BLE001 —— 兜底：stdout 仍要给结构化错误
        detail = traceback.format_exc()
        if ctx is not None:
            ctx.log.error("未预期异常：%s\n%s", exc, detail)
        else:
            sys.stderr.write(detail)
        return _fail(CliError("E_INTERNAL", f"内部错误：{type(exc).__name__}",
                              {"exception": type(exc).__name__}),
                     command, ctx, globals_ns, out_stream, rt)


def _emit(envelope: dict, globals_ns, out_stream) -> int:
    pretty = bool(getattr(globals_ns, "pretty", False))
    out_path = getattr(globals_ns, "out", "") or ""
    text = dumps(envelope, pretty=pretty)
    if out_path:
        envelope["meta"]["out"] = write_out_file(out_path, text + "\n")
        text = dumps(envelope, pretty=pretty)
    if getattr(globals_ns, "format", "json") == "text":
        write_stdout(out_stream, render_text(envelope) + "\n")
    else:
        write_stdout(out_stream, text + "\n")
    return EXIT_OK


def _fail(err: CliError, command: str, ctx, globals_ns, out_stream,
          rt: Runtime) -> int:
    envelope = build_envelope(command, None, ok=False, error=err.to_dict(),
                              warnings=(ctx.warnings if ctx else []),
                              meta=rt.meta())
    try:
        _emit(envelope, globals_ns, out_stream)
    except BrokenPipeError:
        pass
    return err.exit_code
