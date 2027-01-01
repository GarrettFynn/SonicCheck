#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI 错误码与退出码（Phase 0 骨架 + Phase 1 拍板 Q9~Q11）。

- ``error.code`` 稳定：AI 只依据 ``code`` 与 ``details`` 判断，不解析 ``message``；
- 退出码沿用旧 CLI 的 0 / 2 / 3 / 4 / 5，并按计划书 §6.3 扩展 6 / 10–14 / 20 / 21 / 130；
- 每个错误带 ``retryable``（PRD B-11）：AI 据此决定重试 / 改参 / 停手；
- 2026-12-27 拍板（Q9~Q11）：``E_FFMPEG_MISSING``=13、``E_INTERRUPTED``=130、
  新增 ``E_PARTIAL_FAILED``=6（EX-16 / EX-20 共用）；
- 2026-12-27 Phase 3 Step 3：新增 ``E_PLAN_INVALID``=13（计划文件损坏 / schema 不符 /
  摘要对不上；与 ``core.plan_store.PlanInvalidError.code`` 同名，直接映射）。
"""

from typing import Dict, Tuple

EXIT_OK = 0

# code -> (退出码, retryable, 说明)
ERROR_SPECS: Dict[str, Tuple[int, bool, str]] = {
    "E_BAD_ARGS": (2, False, "参数错误：缺必填、数值越界、未知子命令或未知选项"),
    "E_NOT_IMPLEMENTED": (2, False, "命令已规划但本期未实现（见 capabilities.planned）"),
    "E_NO_AUDIO": (3, False, "目录中没有受支持的音频文件"),
    "E_NOTHING_TO_EXPORT": (3, False, "没有可导出的行（未扫描或状态库为空）；先运行 scan"),
    "E_ALL_FAILED": (4, False, "所有文件分析失败"),
    "E_VERIFY_MISMATCH": (5, False, "传输校验不一致"),
    "E_PARTIAL_FAILED": (6, False, "部分失败：部分条目分析 / 执行失败，明细见 error.details"),
    "E_PLAN_NOT_FOUND": (10, False, "计划不存在"),
    "E_PLAN_EXPIRED": (10, False, "计划已过期"),
    "E_PLAN_CANCELLED": (10, False, "计划已取消"),
    "E_BATCH_NOT_FOUND": (10, False, "回执批次不存在（receipts --batch-id）"),
    "E_CONFIRM_REQUIRED": (11, False, "写操作缺少 --confirm"),
    "E_CONFIRM_MISMATCH": (11, False, "确认内容与计划不匹配"),
    "E_STATE_CONFLICT": (12, False, "状态冲突：文件已变化 / 计划失效"),
    "E_PLAN_INVALID": (13, False, "计划文件损坏 / schema 不符 / 摘要对不上 / 状态非法"),
    "E_PATH_NOT_FOUND": (13, False, "路径不存在"),
    "E_PATH_NOT_DIR": (13, False, "路径不是目录"),
    "E_PATH_FORBIDDEN": (13, False, "路径被拒绝（含 .. 逃逸）"),
    "E_PATH_UNREADABLE": (13, False, "路径不可读"),
    "E_PATH_NOT_WRITABLE": (13, False, "路径不可写"),
    "E_FFMPEG_MISSING": (13, False, "ffmpeg / ffprobe 不可用（环境类，退出码 13）"),
    "E_MANIFEST_INVALID": (13, False, "传输清单无法读取或格式 / 版本不符（verify --manifest）"),
    "E_LIB_LOCKED": (14, True, "曲库 / 状态库被占用或锁定"),
    "E_INTERNAL": (20, False, "内部错误（未预期异常，诊断见 stderr）"),
    "E_LLM_UNAVAILABLE": (21, False,
                          "可选 LLM 层不可用（配置 / 请求被拒；不影响只读命令）"),
    "E_LLM_BUDGET_EXCEEDED": (21, False,
                              "LLM 预算超限，未发送请求（预检失败）"),
    "E_LLM_TRANSIENT": (21, True,
                        "LLM 暂时不可用（超时 / 网络 / 可重试 HTTP；运行期回退）"),
    "E_LLM_RESPONSE_INVALID": (21, True,
                               "LLM 响应格式无效（运行期回退）"),
    "E_INTERRUPTED": (130, True, "被用户中断（Ctrl+C）"),
}

EXIT_CODE_MEANINGS: Dict[int, str] = {
    0: "成功",
    2: "参数错误（含未知子命令 / 已规划未实现的命令）",
    3: "目录中没有音频文件 / 没有可导出结果",
    4: "全部分析失败",
    5: "传输校验不一致",
    6: "部分失败（E_PARTIAL_FAILED：部分文件分析失败 / 写操作中途单条失败）",
    10: "计划 / 回执批次不存在、已过期或已取消",
    11: "写操作缺少 --confirm 或确认不匹配",
    12: "状态冲突（文件已变化 / 计划失效）",
    13: "路径 / 权限错误或环境缺失（ffmpeg）",
    14: "曲库 / 状态库被占用",
    20: "内部错误",
    21: "可选 LLM 层预检不可用 / 预算超限（运行期失败不触发 21，走规则回退）",
    130: "被用户中断",
}


class CliError(Exception):
    """结构化 CLI 错误：code 决定退出码与 retryable。"""

    def __init__(self, code: str, message: str = "", details: dict = None):
        if code not in ERROR_SPECS:
            raise KeyError(f"未注册的错误码：{code}")
        self.code = code
        self.message = message or ERROR_SPECS[code][2]
        self.details = dict(details or {})
        super().__init__(f"{code}: {self.message}")

    @property
    def exit_code(self) -> int:
        return ERROR_SPECS[self.code][0]

    @property
    def retryable(self) -> bool:
        return ERROR_SPECS[self.code][1]

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
            "retryable": self.retryable,
        }


def error_catalog() -> list:
    """给 capabilities 用的错误码表。"""
    return [
        {"code": code, "exit_code": spec[0], "retryable": spec[1],
         "description": spec[2]}
        for code, spec in ERROR_SPECS.items()
    ]


def exit_code_table() -> list:
    """给 capabilities 用的退出码表。"""
    return [{"code": code, "meaning": meaning}
            for code, meaning in sorted(EXIT_CODE_MEANINGS.items())]
