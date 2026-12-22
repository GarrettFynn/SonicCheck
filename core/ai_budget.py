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
# 多模态请求里一张图的估算 token（按常见视觉模型粗估，护栏宁高勿低）
ESTIMATE_IMAGE_TOKENS = 800


def estimate_tokens(text: str) -> int:
    """粗估一段文本的 token 数"""
    if not text:
        return 0
    ascii_n = sum(1 for c in text if ord(c) < 128)
    cjk_n = len(text) - ascii_n
    return int(ascii_n / 4 + cjk_n * 0.7) + 1


def estimate_messages(messages: list) -> int:
    """估算整组 messages 的 prompt token（含固定开销与图片估算）

    兼容 OpenAI 兼容的 content 列表：文本部分按 estimate_tokens+4，
    image_url 每张按 ESTIMATE_IMAGE_TOKENS（800）计，不解析图片内容。
    """
    total = 0
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, list):
            total += 4  # 消息级固定开销
            for part in content:
                if isinstance(part, dict):
                    ptype = str(part.get("type", ""))
                    if ptype == "image_url" or "image_url" in part:
                        total += ESTIMATE_IMAGE_TOKENS
                    elif "text" in part:
                        total += estimate_tokens(str(part.get("text", ""))) + 4
                    else:
                        total += 4
                elif isinstance(part, str):
                    total += estimate_tokens(part) + 4
        else:
            total += estimate_tokens(str(content)) + 4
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


def plan_messages_budget(batches: list, limit: int,
                         reply_tokens: int = 0) -> BudgetPlan:
    """按真实 messages（可含图片）估算预算；batches 每项是一组 messages"""
    batches = list(batches or [])
    calls = len(batches)
    prompt = sum(estimate_messages(b) for b in batches)
    return BudgetPlan(items=calls, calls=calls, est_prompt_tokens=prompt,
                      est_reply_tokens=max(0, int(reply_tokens or 0)),
                      limit=limit)


# 发送预览（v3.0-4 / D-15）：只统计载荷形态，**不序列化 cfg/请求头**，
# 预览文本只含数量与估算 token，天然不可能带出 API Key。
_FILENAME_MARKERS = ("文件名=", '"filename":', "filename=")
_TAG_MARKERS = ("标签=", "标签歌名=", "标签歌手=", '"title":', '"artist":',
                "title=", "artist=")


def _payload_texts_and_images(messages) -> tuple:
    texts: list = []
    images = 0
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        content = msg.get("content", "")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    ptype = str(part.get("type", "") or "")
                    if ptype == "image_url" or "image_url" in part:
                        images += 1
                    elif "text" in part:
                        text = str(part.get("text", "") or "")
                        if text.strip():
                            texts.append(text)
                elif isinstance(part, str) and part.strip():
                    texts.append(part)
        else:
            text = str(content or "")
            if text.strip():
                texts.append(text)
    return texts, images


def describe_payload(messages) -> dict:
    """描述一组 messages 将发送什么（不读取/序列化 cfg 或 Authorization）。

    返回：text_items（非空文本段数）、image_items（image_url 张数）、
    est_tokens（与预算同口径的估算）、has_filename / has_tags（实际数据
    是否含文件名、歌名/歌手标签）、text_chars。
    """
    texts, images = _payload_texts_and_images(messages)
    joined = "\n".join(texts)
    has_filename = any(m in joined for m in _FILENAME_MARKERS)
    has_tags = any(m in joined for m in _TAG_MARKERS)
    return {
        "text_items": len(texts),
        "text_chars": len(joined),
        "image_items": images,
        "est_tokens": estimate_messages(messages),
        "has_filename": has_filename,
        "has_tags": has_tags,
    }


def describe_payload_text(messages, summary: str = None) -> str:
    """生成确认框里的统一发送预览文案。

    `summary` 为功能自定义的如实摘要（如「指标行 N 条（含文件名、歌名/
    歌手标签与声学指标）」）；省略时按载荷自动生成。文案只包含数量与
    估算 token，绝不包含消息正文、配置、Authorization 或 API Key。
    """
    info = describe_payload(messages)
    desc = str(summary or "").strip()
    if not desc:
        parts = []
        if info["text_items"]:
            if info["has_filename"] and info["has_tags"]:
                parts.append(
                    f"文本 {info['text_items']} 条（含文件名、歌名/歌手标签）")
            elif info["has_filename"] or info["has_tags"]:
                parts.append(f"文本 {info['text_items']} 条（含文件名/标签）")
            else:
                parts.append(f"文本 {info['text_items']} 条（不含曲目数据）")
        if info["image_items"]:
            parts.append(f"频谱 PNG {info['image_items']} 张")
        desc = " + ".join(parts) or "空消息"
    return (f"将发送：{desc}；约 {info['est_tokens']} token。"
            "不会发送：音频文件、本机绝对路径、API Key。")
