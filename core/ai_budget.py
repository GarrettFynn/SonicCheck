#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""token 估算与预算护栏（DEC-013 批 2）

省 token 是这个功能存在的理由，所以预算必须**先算后花**：
批量任务执行前给出「将调用 N 次 / 约 M token」，超过上限直接拒绝，
不先斩后奏。

估算是粗的（不引入 tiktoken 依赖）：ASCII 约 4 字符 1 token，
中日韩字符约 0.7 token/字。护栏宁可估高——估高了只是少送几条，
估低了会让用户账单意外。
"""

from dataclasses import dataclass

# 单条指标行的经验值（core/ai_advisor.metric_line 实测约 50~90 token；
# 早先按 150~250 估会让护栏高估 3 倍、无谓少送样本，故按实测校准）
ESTIMATE_PER_ITEM = 90
# 回复侧预留：每条结论约 60 token（verdict + confidence + reason≤60字）
ESTIMATE_REPLY_PER_ITEM = 60


def estimate_tokens(text: str) -> int:
    """粗估一段文本的 token 数"""
    if not text:
        return 0
    ascii_n = sum(1 for c in text if ord(c) < 128)
    cjk_n = len(text) - ascii_n
    return int(ascii_n / 4 + cjk_n * 0.7) + 1


def estimate_messages(messages: list) -> int:
    """估算整组 messages 的 prompt token（含每条消息的固定开销）"""
    total = 0
    for m in messages:
        total += estimate_tokens(str(m.get("content", ""))) + 4
    return total


def plan_batches(count: int, batch_size: int) -> list:
    """把 count 条切成批次，返回每批的条数列表"""
    if count <= 0:
        return []
    size = max(1, int(batch_size))
    return [min(size, count - start) for start in range(0, count, size)]


@dataclass
class BudgetPlan:
    """一次 AI 任务的预算计划（执行前展示给用户）"""
    items: int
    calls: int
    est_prompt_tokens: int
    est_reply_tokens: int
    limit: int

    @property
    def est_total(self) -> int:
        return self.est_prompt_tokens + self.est_reply_tokens

    @property
    def within_limit(self) -> bool:
        return self.est_total <= self.limit

    def describe(self) -> str:
        return (f"将调用 {self.calls} 次，估算约 {self.est_total} token"
                f"（提示 {self.est_prompt_tokens} + 回复 {self.est_reply_tokens}），"
                f"上限 {self.limit}")


def plan_verdict_budget(items: int, batch_size: int, limit: int,
                        system_tokens: int = 400) -> BudgetPlan:
    """灰区裁决的预算计划"""
    batches = plan_batches(items, batch_size)
    calls = len(batches)
    prompt = system_tokens * calls + ESTIMATE_PER_ITEM * items
    reply = ESTIMATE_REPLY_PER_ITEM * items
    return BudgetPlan(items=items, calls=calls, est_prompt_tokens=prompt,
                      est_reply_tokens=reply, limit=limit)


def plan_text_budget(text: str, limit: int, reply_tokens: int = 1200) -> BudgetPlan:
    """单次文本任务（命名建议 / 整库顾问）的预算计划"""
    prompt = estimate_tokens(text) + 400
    return BudgetPlan(items=1, calls=1, est_prompt_tokens=prompt,
                      est_reply_tokens=reply_tokens, limit=limit)
