#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令注册与调度（协议骨架 Phase 0 → Phase 1/2/2B 只读命令 → Phase 3 受控写命令）。

保证：

- stdout 只有机器可读结果：普通命令是单个 JSON envelope；``scan --format jsonl``
  是 JSONL 事件流（started → progress… → 末行 result | error）；
- 命令执行期间把 ``sys.stdout`` 指向 stderr，杜绝第三方 print / 库日志污染 stdout；
- 所有失败都走 envelope（``ok:false`` + ``error.code/message/details/retryable``），
  未预期异常兜底为 ``E_INTERNAL``（退出码 20，traceback 只落 stderr）；
- 退出码由 ``cli.errors.ERROR_SPECS`` 决定，成功恒为 0；
- 已规划未实现的命令返回 ``E_NOT_IMPLEMENTED``（退出码 2），并在 ``capabilities.planned``
  / ``planned_subcommands`` 里单列，不静默假装成功；
- ``--format`` 按命令白名单校验（``cli.args.FORMAT_CHOICES``）；``--out``
  一律原子写（临时文件 + rename）；
- 写命令（``plan`` / ``apply`` / ``undo`` / ``cancel-plan``）自己把曲库根登记进
  ``ctx.redact_roots``，这样**失败路径**（``_fail``）也能按 ``--redact-paths`` 脱敏。
"""

import sys
import traceback
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from cli import args as cli_args
from cli.commands import advise as cmd_advise
from cli.commands import apply as cmd_apply
from cli.commands import cancel_plan as cmd_cancel_plan
from cli.commands import capabilities as cmd_capabilities
from cli.commands import doctor as cmd_doctor
from cli.commands import duplicates as cmd_duplicates
from cli.commands import export as cmd_export
from cli.commands import plan as cmd_plan
from cli.commands import plans as cmd_plans
from cli.commands import query as cmd_query
from cli.commands import receipts as cmd_receipts
from cli.commands import report as cmd_report
from cli.commands import scan as cmd_scan
from cli.commands import sentinel as cmd_sentinel
from cli.commands import show_plan as cmd_show_plan
from cli.commands import undo as cmd_undo
from cli.commands import verify as cmd_verify
from cli.errors import EXIT_OK, CliError
from cli.protocol import (build_envelope, dumps, jsonl_line, redact_paths,
                          render_text, write_out_file, write_stdout)
from cli.runtime import Runtime, configure_logging

COMMANDS: Dict[str, Callable[["Context", Optional[object]], object]] = {
    "capabilities": cmd_capabilities.run_capabilities,
    "version": cmd_capabilities.run_version,
    "doctor": cmd_doctor.run_doctor,
    "scan": cmd_scan.run_scan,
    "query": cmd_query.run_query,
    "report": cmd_report.run_report,
    "duplicates": cmd_duplicates.run_duplicates,
    "receipts": cmd_receipts.run_receipts,
    "advise": cmd_advise.run_advise,
    "verify": cmd_verify.run_verify,
    "sentinel": cmd_sentinel.run_sentinel_cli,
    "export": cmd_export.run_export,
    # Phase 3 受控写命令（plan 走二级子命令）
    "plan": cmd_plan.run_plan,
    "plans": cmd_plans.run_plans,
    "show-plan": cmd_show_plan.run_show_plan,
    "apply": cmd_apply.run_apply,
    "undo": cmd_undo.run_undo,
    "cancel-plan": cmd_cancel_plan.run_cancel_plan,
}


@dataclass
class Context:
    """一次命令执行的上下文：运行时、日志、全局选项、累积 warnings。"""

    rt: Runtime
    log: object
    globals: object
    warnings: list = field(default_factory=list)
    #: JSONL 事件接收器（仅 scan --format jsonl 时设置；其他情况为 None）
    event_sink: Optional[Callable[[dict], None]] = None
    #: 命令自己写了 --out（report 的报告正文）时置 True，_emit 不再覆盖该文件
    handled_out: bool = False
    out_info: Optional[dict] = None
    #: --redact-paths 需要隐藏的根路径（曲库根 / 状态库路径等）
    redact_roots: list = field(default_factory=list)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
        self.log.warning(message)

    def add_redact_root(self, value) -> None:
        text = str(value or "").strip()
        if text and text not in self.redact_roots:
            self.redact_roots.append(text)

    @property
    def redact_enabled(self) -> bool:
        return bool(getattr(self.globals, "redact_paths", False))

    def redact(self, obj):
        """按全局 --redact-paths 脱敏对象中的根路径（未开启时原样返回）。"""
        if not self.redact_enabled or not self.redact_roots:
            return obj
        return redact_paths(obj, self.redact_roots)

    def emit_event(self, event: dict) -> None:
        """输出一条 JSONL 事件（非 jsonl 模式下静默丢弃；按需脱敏）。"""
        if self.event_sink is not None:
            self.event_sink(self.redact(event) if self.redact_enabled else event)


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
                    "planned": [dict(item) for item in cli_args.PLANNED.values()],
                    "planned_subcommands": {name: list(subs) for name, subs
                                            in cli_args.PLANNED_SUBCOMMANDS.items()}}
            return _emit(build_envelope("help", data, meta=rt.meta()),
                         globals_ns, out_stream)

        if not command_token:
            if globals_ns.format not in ("json", "text"):
                raise CliError(
                    "E_BAD_ARGS",
                    f"--format {globals_ns.format} 需要具体子命令（scan / report）",
                    {"format": globals_ns.format, "supported": ["json", "text"]})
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
            # 先解析命令参数（命令之后显式给出的全局选项会覆盖命令之前的值），
            # 再按命令校验 --format / --out 组合
            ns = cli_args.parse_command(command, rest, globals_ns)
            fmt = getattr(ns, "format", "json")
            allowed = cli_args.FORMAT_CHOICES.get(command, ("json", "text"))
            if fmt not in allowed:
                raise CliError(
                    "E_BAD_ARGS",
                    f"命令 {command} 不支持 --format {fmt}",
                    {"format": fmt, "command": command,
                     "supported": list(allowed)})
            if fmt == "jsonl" and (getattr(ns, "out", "") or ""):
                raise CliError(
                    "E_BAD_ARGS",
                    "--format jsonl 不支持 --out（请用管道 / 重定向收集事件流；"
                    "或用 --format json --out 写单个结果文件）",
                    {"format": "jsonl", "param": "--out"})
            log.info("command=%s", command)
            if fmt == "jsonl":
                # scan 事件流：每条事件一行紧凑 JSON，最后一行必须是 result | error
                ctx.event_sink = lambda event: write_stdout(  # noqa: E731
                    out_stream, jsonl_line(event) + "\n")
            data = commands[command](ctx, ns)
            if isinstance(data, dict) and data.get("root"):
                ctx.add_redact_root(data.get("root"))
            warnings = list(ctx.warnings)
            if ctx.redact_enabled:
                data = ctx.redact(data)
                warnings = [ctx.redact(w) for w in warnings]
            if ctx.event_sink is not None:
                ctx.event_sink({"event": "result", "ok": True,
                                "command": command, "data": data,
                                "warnings": warnings,
                                "meta": rt.meta()})
                return EXIT_OK
            return _emit(build_envelope(command, data, meta=rt.meta(),
                                        warnings=warnings),
                         globals_ns, out_stream, ctx=ctx)

        if globals_ns.format not in ("json", "text"):
            raise CliError(
                "E_BAD_ARGS",
                f"--format {globals_ns.format} 仅支持 scan / report",
                {"format": globals_ns.format, "command": command_token,
                 "supported": ["json", "text"]})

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


def _emit(envelope: dict, globals_ns, out_stream, ctx=None) -> int:
    pretty = bool(getattr(globals_ns, "pretty", False))
    out_path = getattr(globals_ns, "out", "") or ""
    text = dumps(envelope, pretty=pretty)
    if out_path and not (ctx is not None and ctx.handled_out):
        envelope["meta"]["out"] = write_out_file(out_path, text + "\n")
        text = dumps(envelope, pretty=pretty)
    elif ctx is not None and ctx.handled_out and ctx.out_info:
        envelope["meta"]["out"] = ctx.out_info
        text = dumps(envelope, pretty=pretty)
    if getattr(globals_ns, "format", "json") == "text":
        write_stdout(out_stream, render_text(envelope) + "\n")
    else:
        write_stdout(out_stream, text + "\n")
    return EXIT_OK


def _fail(err: CliError, command: str, ctx, globals_ns, out_stream,
          rt: Runtime) -> int:
    error = err.to_dict()
    warnings = list(ctx.warnings if ctx else [])
    if ctx is not None and ctx.redact_enabled:
        error = ctx.redact(error)
        warnings = [ctx.redact(w) for w in warnings]
    # scan --format jsonl：失败也要以 JSONL 事件收尾（末行 event=error）
    if ctx is not None and ctx.event_sink is not None and command == "scan":
        payload = {"event": "error", "ok": False, "command": command,
                   "error": error,
                   "warnings": warnings,
                   "meta": rt.meta()}
        try:
            ctx.event_sink(payload)
        except BrokenPipeError:
            pass
        return err.exit_code
    envelope = build_envelope(command, None, ok=False, error=error,
                              warnings=warnings,
                              meta=rt.meta())
    # 失败时只写 stdout：不写 --out 文件（既不把 error envelope 覆盖进用户的
    # report.md 等目标文件，也避免 --out 本身不可写时二次抛错吞掉原始错误）。
    try:
        if getattr(globals_ns, "format", "json") == "text":
            write_stdout(out_stream, render_text(envelope) + "\n")
        else:
            pretty = bool(getattr(globals_ns, "pretty", False))
            write_stdout(out_stream, dumps(envelope, pretty=pretty) + "\n")
    except BrokenPipeError:
        pass
    return err.exit_code