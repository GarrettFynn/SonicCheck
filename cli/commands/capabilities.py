#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capabilities / version 命令（Phase 0 骨架 → Phase 3 写命令接入）。

``capabilities`` 让 AI 只凭一次调用就知道：有哪些命令、参数范围、输出 schema
标识、退出码与错误码、通道约定与安全红线；``planned`` / ``planned_subcommands``
列出已规划未实现的命令与二级子命令（调用它们会得到 ``E_NOT_IMPLEMENTED``）。

Phase 3 起每个命令条目都带统一的写入面字段（``read_only`` / ``writes`` /
``writes_files`` / ``writes_state_db`` / ``writes_plan_file``），``plan`` 额外带
``subcommands``（v3.2.1 BL-005 起 rename / organize / dedupe / tag-write 全部已实现，
``planned_subcommands`` 为空）；``write_operations`` 给出「plan → show-plan →
apply --confirm」的写操作约定与写锁 / 安全模式口径。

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


#: 写命令的写入面（只读命令一律 read_only=True / writes=False）
#: writes        会不会改动磁盘（计划文件 / 状态库 / 业务文件任一）
#: writes_files  会不会改动业务文件（音频 / 歌词 / 目录结构）
#: writes_state_db 会不会写 .soniccheck/library.db（journal / 批次 / 标记）
#: writes_plan_file 会不会写 .soniccheck/ai/plans/*.json
WRITE_SPECS = {
    "plan": {"writes": True, "writes_files": False, "writes_state_db": False,
             "writes_plan_file": True},
    "apply": {"writes": True, "writes_files": True, "writes_state_db": True,
              "writes_plan_file": True},
    "undo": {"writes": True, "writes_files": True, "writes_state_db": True,
             "writes_plan_file": False},
    "cancel-plan": {"writes": True, "writes_files": False,
                    "writes_state_db": False, "writes_plan_file": True},
}


def _command_entry(name: str) -> dict:
    spec = WRITE_SPECS.get(name, {})
    writes = bool(spec.get("writes", False))
    entry = {
        "name": name,
        "summary": cli_args.COMMAND_BRIEFS[name],
        "phase": cli_args.COMMAND_PHASES[name],
        "read_only": not writes,
        "writes": writes,
        "writes_files": bool(spec.get("writes_files", False)),
        # scan / sentinel --write 只刷新或补记状态库（与 GUI 同源），不改音频 / 标签 / 目录结构
        "writes_state_db": bool(spec.get("writes_state_db",
                                        name in ("scan", "sentinel"))),
        "writes_plan_file": bool(spec.get("writes_plan_file", False)),
        "params": cli_args.COMMAND_PARAMS.get(name, []),
        "output_schema": cli_args.COMMAND_OUTPUT_SCHEMAS[name],
        "exit_codes": list(COMMAND_EXIT_CODES[name]),
        "subcommands": cli_args.subcommand_specs(name),
    }
    return entry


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
    "advise": [0, 2, 13, 20, 21],
    "verify": [0, 2, 5, 13, 20],
    "sentinel": [0, 2, 13, 20],
    "export": [0, 2, 3, 13, 20],
    # Phase 3 写命令
    "plan": [0, 2, 12, 13, 20],
    "plans": [0, 2, 13, 20],
    "show-plan": [0, 2, 10, 13, 20],
    "apply": [0, 2, 6, 10, 11, 12, 13, 14, 20, 130],
    # undo 另含 12：安全模式拒绝执行撤销（Q-07 拍板，E_STATE_CONFLICT）
    "undo": [0, 2, 6, 10, 11, 12, 13, 14, 20, 130],
    # cancel-plan 另含 12：计划已执行 / 已作废时拒绝取消（E_STATE_CONFLICT）
    "cancel-plan": [0, 2, 10, 12, 13, 20],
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
            "verdict_groups": "两侧聚合只对已判定（STATUS_DONE）的四态键成立："
                              "true_side = true_lossless + suspected_upscale；"
                              "fake_side = fake_lossless + lossy_transcode；"
                              "error / drm / 过渡态 / unknown 不进任一组；"
                              "verdict_group_counts 只挂在 report 文档字典上"
                              "（report 任意格式的 envelope.data、report --out JSON、"
                              "export --format json 文件），不出现于 md / html 正文、"
                              "export stdout data 与 csv / html 文件；"
                              "--verdict 与 --verdict-group 互斥（query / plan，"
                              "同给报 E_BAD_ARGS，details.param=--verdict-group、"
                              "details.conflict_with=--verdict）",
            "jsonl": "scan 支持 --format jsonl 事件流（started / progress… → "
                     "末行 result 或 error）；其他命令仅 json / text；"
                     "report 另支持 md / html（必须配合 --out）；"
                     "export 取 csv / html / md / json（必须配合 --out）",
            "state_db": "scan 复用并刷新 <dir>/.soniccheck 分析缓存（与 GUI 同源）；"
                        "sentinel 默认 dry-run 只读，仅 --write 时补记「新歌」标记与哨兵快照；"
                        "query / report / duplicates / receipts / advise / verify / export / "
                        "plans / show-plan 只读打开（不建文件、不写库）；"
                        "apply / undo 会写 journal 与整库 .bak；均不改音频 / 标签 / 目录结构"
                        "（apply / undo 执行除外，见 write_ops）",
            "write_ops": "写操作一律 plan → show-plan 复核 → apply --confirm；"
                         "apply 前做设置 / 计划状态 / 确认 / 写锁 / 指纹全量校验，"
                         "任一不过即零写入（计划只会被置为 conflict）；"
                         "undo 执行需 --confirm，--dry-run 为只读预览；"
                         "plan 只写 <dir>/.soniccheck/ai/plans/，不改任何音频；"
                         "dedupe 只把非保留项移动进 <dir>/_待清除/（不删除）；"
                         "tag-write 原地改写标签（先备份到 <dir>/.soniccheck/"
                         "tag_backups/，写后读回校验再原子替换）",
            "lock": "apply / undo 取 <dir>/.soniccheck/write.lock 写锁；"
                    "被占用报 E_LIB_LOCKED（14，retryable=true）；"
                    "doctor 用非破坏性探测报告锁状态（不取锁、不建文件）",
            "safe_mode": "安全模式（用户设置或 --safe-mode on）：rename 复制到 "
                         "<曲库父>/<曲库名>_安全输出，源文件零改动、记 copy、"
                         "不可自动撤销；organize / dedupe / tag-write 与 undo "
                         "执行直接拒绝（12）",
            "exit_codes": "0 成功 / 2 参数 / 3 无音频或无可导出结果 / 4 全部失败 / "
                          "5 校验不一致 / 6 部分失败 / 10 计划或回执批次不存在、"
                          "已过期或已取消 / 11 缺少 --confirm 或摘要不符 / "
                          "12 状态冲突 / 13 路径、计划文件或环境缺失 / 14 曲库被占用 / "
                          "20 内部 / 21 可选 LLM 层预检不可用 / 预算超限"
                          "（运行期失败不触发 21，走规则回退）/ 130 中断",
            "redact_paths": "--redact-paths 把输出里的曲库根路径替换为 <ROOT>"
                            "（data / warnings / error.details / report 与 export 正文 / jsonl 事件；"
                            "meta.out 保留实际路径）",
            "llm_advise": "advise 可选 LLM 建议层：默认关闭（不读配置 / 凭据、不联网、"
                          "llm_advisory=null）；必须同时给 --llm 与 --allow-network 才启用，"
                          "单给任一 → E_BAD_ARGS（2），非法目录 E_PATH_*（13）优先。"
                          "出站业务载荷只含聚合计数 + 静态规则目录；OpenAI 兼容仅按既有协议"
                          "在 Authorization 头携带 key 发往已配置端点，Ollama 不发；"
                          "CLI 显式禁重定向。失败分层：预检不可用 / 预算超限 → 进程 exit 21"
                          "（E_LLM_UNAVAILABLE / E_LLM_BUDGET_EXCEEDED，ok:false、data:null、"
                          "retryable=false）；已发请求后的运行期失败（超时 / 网络 / "
                          "HTTP 3xx·4xx·5xx / 响应非法）→ 进程 exit 0 + "
                          "llm_advisory.status=\"fallback\" + warnings 显式规则回退；"
                          "E_LLM_TRANSIENT / E_LLM_RESPONSE_INVALID 只出现在 "
                          "llm_advisory.error 子对象，不触发进程 exit 21；"
                          "E_LLM_UNAVAILABLE 在预检顶层 error 与运行期子对象两处可用，"
                          "HTTP 401 属运行期。凭据不进入提示词 / 请求 JSON / 输出 / 日志；"
                          "llm_advisory 独立隔离，不进入 advisory[]、不改变判定 / 评分 / "
                          "规则建议；LLM 层不新增写入（既有损坏库自愈不在本批修改）；"
                          "token 估算与 max_tokens 是执行护栏，不是硬费用上限",
        },
        "global_params": cli_args.GLOBAL_OPTIONS,
        "commands": [_command_entry(name) for name in cli_args.IMPLEMENTED],
        "planned": [dict(item) for item in cli_args.PLANNED.values()],
        "planned_subcommands": {name: list(subs) for name, subs
                                in cli_args.PLANNED_SUBCOMMANDS.items()},
        "write_operations": {
            "available": ["rename", "organize", "dedupe", "tag-write"],
            "planned": [],
            "policy": "plan → show-plan → apply --confirm；全程可撤销"
                      "（安全模式副本除外）；不提供删除命令"
                      "（dedupe 只把非保留项移入 <曲库根>/_待清除/，不删除）",
            "commands": {
                "plan": "plan rename|organize|dedupe|tag-write <dir>（只写计划文件；"
                        "tag-write 需 --edits-json <文件>）",
                "apply": "apply <dir> <plan_id> --confirm",
                "undo": "undo <dir> <batch_id> --confirm（--dry-run 预览）",
                "cancel-plan": "cancel-plan <dir> <plan_id>",
            },
            "not_implemented": [],
        },
        "exit_codes": exit_code_table(),
        "error_codes": error_catalog(),
        "safety": {
            "read_only_default": True,
            "plan_then_confirm": True,
            "write_requires_confirm": True,
            "lock_before_write": True,
            "undoable": True,
            "no_delete": True,
            "no_telemetry": True,
            "secrets_never_printed": True,
            "llm_opt_in_network": True,
            "llm_never_writes": True,
            "llm_never_writes_note": "仅 LLM 层不新增写入；既有损坏库自愈不在本批修改",
            "llm_no_verdict_effect": True,
        },
    }
