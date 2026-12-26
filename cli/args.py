#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参数解析与范围校验（协议骨架，Phase 0）。

argparse 默认出错会直接 ``exit(2)`` 并把 usage 打到 stderr；这里改成抛
``CliError('E_BAD_ARGS')``，由 ``cli.app`` 统一输出 envelope（stdout 仍是 JSON），
满足 PRD EX-01「失败显式化、不静默」。

全局选项可出现在子命令前后；子命令自身的参数只交给该子命令的解析器，
未知选项一律 ``E_BAD_ARGS``（不猜、不忽略）。
"""

import argparse
from typing import Dict, List, Tuple

from cli.errors import CliError

PROG = "soniccheck-cli"

# 供 capabilities 输出的全局参数表（与 build_global_parser 保持一致）
GLOBAL_OPTIONS: List[dict] = [
    {"name": "--format", "type": "string", "default": "json",
     "choices": ["json", "text", "jsonl"],
     "description": "输出格式；jsonl 仅用于 scan 事件流（Phase 1），本期命令为非流式"},
    {"name": "--pretty", "type": "flag", "default": False,
     "description": "美化 JSON（只影响缩进，不改变字段）"},
    {"name": "--out", "type": "path", "default": "",
     "description": "把完整 envelope JSON 写入文件；stdout 仍返回 envelope，"
                    "并在 meta.out 给出绝对路径 / 字节数 / sha256"},
    {"name": "--log-file", "type": "path", "default": "",
     "description": "诊断日志额外落文件（stderr 之外）"},
    {"name": "--quiet", "type": "flag", "default": False,
     "description": "抑制 stderr 进度与 INFO，不抑制错误"},
    {"name": "--version", "type": "flag", "default": False,
     "description": "等同 version 命令"},
    {"name": "-h/--help", "type": "flag", "default": False,
     "description": "输出 help envelope（JSON）"},
]

IMPLEMENTED = ("capabilities", "version", "doctor")

COMMAND_BRIEFS: Dict[str, str] = {
    "capabilities": "能力发现：命令、参数范围、schema 标识、退出码与错误码、安全红线",
    "version": "返回 app / engine / schema / cli_schema 四个版本号",
    "doctor": "环境与曲库体检（只读，不写任何业务数据）",
}

# 子命令参数表：既是解析器的来源，也是 capabilities 的来源
COMMAND_PARAMS: Dict[str, List[dict]] = {
    "capabilities": [],
    "version": [],
    "doctor": [
        {"name": "--dir", "type": "path", "required": False, "default": "",
         "description": "曲库根目录；省略时只做环境检查并给 warning，"
                        "不跳过任何已声明检查项之外的静默通过"},
    ],
}


# 已规划未实现的命令：capabilities.planned 与 E_NOT_IMPLEMENTED 共用同一份表。
# phase 取计划书 §十 的批次；verify / sentinel 在 §5.2 归入第一阶段命令面，
# 但 §十 未给明确批次，这里标 "1-2" 并在 summary 里说明。
PLANNED: Dict[str, dict] = {
    "scan": {"name": "scan", "phase": "1",
             "summary": "只读扫描曲库并输出结构化结果（--format jsonl 为事件流）"},
    "query": {"name": "query", "phase": "1",
              "summary": "查询已扫描结果（六态 / 评分 / 标记 / 搜索过滤 + 分页）"},
    "report": {"name": "report", "phase": "1",
               "summary": "生成确定性报告（JSON / Markdown / HTML）"},
    "duplicates": {"name": "duplicates", "phase": "2",
                   "summary": "只读列出重复组与声纹 / 哈希线索"},
    "receipts": {"name": "receipts", "phase": "2",
                 "summary": "只读查看历史操作回执与批次"},
    "advise": {"name": "advise", "phase": "2",
               "summary": "规则化建议（带 rule_id / evidence / source）"},
    "export": {"name": "export", "phase": "2",
               "summary": "统一导出 CSV / HTML / Markdown / JSON"},
    "verify": {"name": "verify", "phase": "1-2",
               "summary": "传输校验的结构化差异（计划书 §5.2 归入第一阶段命令面，实施批次待定）"},
    "sentinel": {"name": "sentinel", "phase": "1-2",
                 "summary": "哨兵检查，默认 dry-run（计划书 §5.2 归入第一阶段命令面，实施批次待定）"},
    "plan": {"name": "plan", "phase": "3",
             "summary": "生成写操作计划（rename / organize），只写计划文件"},
    "plans": {"name": "plans", "phase": "3", "summary": "查看未过期计划"},
    "show-plan": {"name": "show-plan", "phase": "3",
                  "summary": "查看计划详情与影响清单"},
    "apply": {"name": "apply", "phase": "3",
              "summary": "校验计划后执行，必须 --confirm"},
    "undo": {"name": "undo", "phase": "3", "summary": "按批次撤销"},
    "cancel-plan": {"name": "cancel-plan", "phase": "3",
                    "summary": "取消未执行计划"},
}


class _Parser(argparse.ArgumentParser):
    """把 argparse 的退出路径换成结构化错误。"""

    def error(self, message):  # noqa: D401 —— argparse 覆盖
        raise CliError("E_BAD_ARGS", message,
                       {"usage": self.format_usage().strip(), "prog": self.prog})

    def exit(self, status=0, message=None):
        raise CliError("E_BAD_ARGS", (message or "参数解析提前退出").strip(),
                       {"status": status, "prog": self.prog})


def build_global_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog=PROG, add_help=False, allow_abbrev=False)
    parser.add_argument("--format", choices=("json", "text", "jsonl"),
                        default="json")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--out", default="")
    parser.add_argument("--log-file", dest="log_file", default="")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("-h", "--help", dest="help", action="store_true")
    return parser


def build_command_parser(command: str) -> argparse.ArgumentParser:
    parser = _Parser(prog=f"{PROG} {command}", add_help=False,
                     allow_abbrev=False)
    for spec in COMMAND_PARAMS.get(command, []):
        if spec["type"] == "flag":
            parser.add_argument(spec["name"], action="store_true",
                                default=spec.get("default", False))
        else:
            parser.add_argument(spec["name"], default=spec.get("default", ""),
                                metavar=spec["type"].upper())
    return parser


def split_argv(argv: List[str]) -> Tuple[argparse.Namespace, str, List[str]]:
    """拆成（全局选项, 子命令, 子命令参数）。

    第一个非选项 token 是子命令；它之前出现的未知选项直接 ``E_BAD_ARGS``；
    它之后的 token 交给子命令解析器（含未知选项判定）。
    """
    parser = build_global_parser()
    globals_ns, extras = parser.parse_known_args(list(argv))
    for index, token in enumerate(extras):
        if token.startswith("-"):
            raise CliError("E_BAD_ARGS", f"未知全局选项：{token}",
                           {"option": token,
                            "usage": parser.format_usage().strip()})
        return globals_ns, token, extras[index + 1:]
    return globals_ns, "", []


def parse_command(command: str, rest: List[str]) -> argparse.Namespace:
    parser = build_command_parser(command)
    ns, unknown = parser.parse_known_args(list(rest))
    if unknown:
        raise CliError("E_BAD_ARGS", f"未知参数：{' '.join(unknown)}",
                       {"unknown": list(unknown), "command": command,
                        "usage": parser.format_usage().strip()})
    return ns


def usage_text() -> str:
    return (build_global_parser().format_usage().strip()
            + "\n子命令：" + "、".join(IMPLEMENTED))


def help_text() -> str:
    lines = [build_global_parser().format_help().strip(), "", "子命令："]
    for name in IMPLEMENTED:
        lines.append(f"  {name}  {COMMAND_BRIEFS[name]}")
    return "\n".join(lines)


def command_briefs() -> List[dict]:
    return [{"name": name, "summary": COMMAND_BRIEFS[name]}
            for name in IMPLEMENTED]
