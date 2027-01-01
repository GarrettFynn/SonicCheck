#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI ``advise`` 的可选 LLM 建议层（BL-006 Step 1）。

本模块是纯函数编排：**不读文件、不写文件、不联网**（由调用方注入
``chat_fn`` 或使用 ``core.ai_client.chat``）。边界：

- 出站业务载荷只由聚合计数与静态规则目录生成（白名单字段，见
  ``build_messages``），不序列化 ``advisory[]`` / rows；
- 响应严格解析（``parse_reply``）：类型、长度、数值与 ``usage`` 白名单；
- ``classify_ai_error`` 只依据 ``AIError`` 的结构化元数据分类，不匹配文本；
- 运行期失败返回 ``fallback`` 结构；预检失败返回 ``preflight_error``，由
  CLI 层决定退出码（预检 21 / 运行期 fallback exit 0）。
"""

import json
import math

from core.ai_budget import plan_messages_budget
from core.ai_client import AIError, chat as _default_chat, extract_json
from core.ai_config import (DEFAULT_MAX_TOKENS, PROVIDER_OLLAMA,
                            normalize_provider)
from core.ai_providers import is_valid_base_url

LLM_SCHEMA = "cli.advise.llm/1.0"
PAYLOAD_KIND = "soniccheck.advise_summary"
PAYLOAD_SCHEMA = "1.0"
EVIDENCE_SCOPE = "aggregate_only"
LLM_REPLY_TOKEN_RESERVE = 1200
MAX_SUMMARY_CHARS = 200
MAX_TITLE_CHARS = 60
MAX_DETAIL_CHARS = 200
MAX_SUGGESTIONS = 5
DEFAULT_CONFIDENCE = 0.5
PRIORITIES = ("high", "medium", "low")
_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}

E_LLM_UNAVAILABLE = "E_LLM_UNAVAILABLE"
E_LLM_BUDGET_EXCEEDED = "E_LLM_BUDGET_EXCEEDED"
E_LLM_TRANSIENT = "E_LLM_TRANSIENT"
E_LLM_RESPONSE_INVALID = "E_LLM_RESPONSE_INVALID"

SKIP_NO_DATA = "NO_DATA"
SKIP_NO_RULE_FINDINGS = "NO_RULE_FINDINGS"

SYSTEM_PROMPT = (
    "你是 SonicCheck 的音乐库检查建议助手。用户消息是一段 JSON 聚合摘要，"
    "只包含计数与固定规则说明，不含文件名、路径或逐首数据。\n"
    "请只基于聚合摘要给出整体解释、优先级与整理顺序，并严格只输出一个 "
    "JSON 对象，不要输出 Markdown 围栏或额外文字。\n"
    "JSON 格式：{\"summary\":\"不超过200字的整体建议\","
    "\"suggestions\":[{\"title\":\"不超过60字\","
    "\"detail\":\"不超过200字\",\"priority\":\"high|medium|low\","
    "\"related_rule_ids\":[\"RULE_...\"],\"confidence\":0.0}]}\n"
    "要求：suggestions 为 1 到 5 条；related_rule_ids 只能引用聚合摘要 "
    "rules 中出现的 rule_id；confidence 是 0 到 1 的数值；不得改变判定或"
    "评分，不得声称已执行写操作。"
)


class AdvisoryError(Exception):
    """LLM 响应不可用（解析 / 校验失败），由编排层转为 fallback。"""

    def __init__(self, code: str, reason_code: str, message: str,
                 retryable: bool = True):
        super().__init__(message)
        self.code = code
        self.reason_code = reason_code
        self.message = message
        self.retryable = bool(retryable)


def _nonneg_int(value, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return default
    return value


def _normalize_rules(rules) -> list:
    """把规则目录裁成白名单字段；只保留 count>0 的命中规则。"""
    raw = []
    if isinstance(rules, dict):
        for key, value in rules.items():
            if isinstance(value, dict):
                item = dict(value)
                item.setdefault("rule_id", str(key))
                raw.append(item)
    elif isinstance(rules, (list, tuple)):
        raw = [item for item in rules if isinstance(item, dict)]
    out = []
    for item in raw:
        rule_id = item.get("rule_id")
        if not isinstance(rule_id, str) or not rule_id.strip():
            continue
        count = _nonneg_int(item.get("count", 0), 0)
        if count <= 0:
            continue
        severity = item.get("severity")
        if severity not in PRIORITIES:
            severity = "low"
        title = item.get("title")
        action = item.get("suggested_action")
        out.append({
            "rule_id": rule_id.strip(),
            "severity": severity,
            "title": title if isinstance(title, str) else "",
            "count": count,
            "suggested_action": action if isinstance(action, str) else "",
        })
    return out


def build_messages(rule_summary, rules, unverified_count=0, filters=None) -> list:
    """构造出站 messages：静态 system + 聚合白名单 user JSON。

    只接受聚合计数与静态规则目录；返回两项 ``[system, user]``。
    """
    filters = filters if isinstance(filters, dict) else {}
    min_severity = filters.get("min_severity")
    if min_severity not in PRIORITIES:
        min_severity = "low"
    limit = _nonneg_int(filters.get("limit", 100), 100)
    summary = rule_summary if isinstance(rule_summary, dict) else {}
    by_sev_raw = summary.get("by_severity")
    by_sev_raw = by_sev_raw if isinstance(by_sev_raw, dict) else {}
    by_severity = {key: _nonneg_int(by_sev_raw.get(key, 0), 0)
                   for key in PRIORITIES}
    by_rule_raw = summary.get("by_rule")
    by_rule_raw = by_rule_raw if isinstance(by_rule_raw, dict) else {}
    by_rule = {}
    for key, value in by_rule_raw.items():
        if (isinstance(key, str) and key
                and not isinstance(value, bool)
                and isinstance(value, int) and value >= 0):
            by_rule[key] = value
    payload = {
        "kind": PAYLOAD_KIND,
        "schema": PAYLOAD_SCHEMA,
        "scope": {"min_severity": min_severity, "limit": limit},
        "rule_summary": {
            "total": _nonneg_int(summary.get("total", 0), 0),
            "returned": _nonneg_int(summary.get("returned", 0), 0),
            "by_severity": by_severity,
            "by_rule": by_rule,
        },
        "rules": _normalize_rules(rules),
        "unverified_count": _nonneg_int(unverified_count, 0),
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",
         "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def _schema_error(reason_code: str = "SCHEMA_INVALID",
                  message: str = "LLM 响应结构不符合约定") -> AdvisoryError:
    return AdvisoryError(E_LLM_RESPONSE_INVALID, reason_code, message, True)


def parse_reply(content, allowed_rule_ids) -> dict:
    """严格解析 LLM 回复 → ``{"summary", "suggestions"}``。

    任何不符合约定的响应抛 ``AdvisoryError``（不使用 ``str(任意对象)``）。
    """
    try:
        data = extract_json(content if isinstance(content, str) else "")
    except AIError as exc:
        raise _schema_error("MALFORMED_JSON",
                            "LLM 返回内容不是有效 JSON") from exc
    if not isinstance(data, dict):
        raise _schema_error("MALFORMED_JSON", "LLM 返回内容不是 JSON 对象")

    summary = data.get("summary")
    if not isinstance(summary, str):
        raise _schema_error()
    summary = summary.strip()
    if not summary:
        raise _schema_error()
    summary = summary[:MAX_SUMMARY_CHARS]

    raw_items = data.get("suggestions")
    if not isinstance(raw_items, list):
        raise _schema_error()
    if not raw_items:
        raise _schema_error("EMPTY_SUGGESTIONS", "LLM 未返回可用建议")
    if len(raw_items) > MAX_SUGGESTIONS:
        raise _schema_error()

    allowed = set()
    if isinstance(allowed_rule_ids, str):
        allowed_rule_ids = [allowed_rule_ids]
    for rid in allowed_rule_ids or []:
        if isinstance(rid, str):
            allowed.add(rid)

    parsed = []
    for index, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise _schema_error()
        title = item.get("title")
        if not isinstance(title, str):
            raise _schema_error()
        title = title.strip()
        if not title:
            raise _schema_error()
        title = title[:MAX_TITLE_CHARS]

        detail = item.get("detail")
        if not isinstance(detail, str):
            raise _schema_error()
        detail = detail.strip()[:MAX_DETAIL_CHARS]

        if "priority" in item:
            priority = item.get("priority")
            if not isinstance(priority, str) or priority not in PRIORITIES:
                raise _schema_error()
        else:
            priority = "medium"

        if "related_rule_ids" in item:
            raw_related = item.get("related_rule_ids")
            if not isinstance(raw_related, list):
                raise _schema_error()
            related = []
            for rid in raw_related:
                if not isinstance(rid, str):
                    raise _schema_error()
                if rid in allowed and rid not in related:
                    related.append(rid)
        else:
            related = []

        if "confidence" in item:
            confidence = item.get("confidence")
            if isinstance(confidence, bool) or not isinstance(
                    confidence, (int, float)):
                raise _schema_error()
            if isinstance(confidence, float):
                if not math.isfinite(confidence):
                    raise _schema_error()
                confidence = min(1.0, max(0.0, confidence))
            else:
                confidence = (0.0 if confidence < 0
                              else 1.0 if confidence > 1
                              else float(confidence))
        else:
            confidence = DEFAULT_CONFIDENCE

        parsed.append({
            "priority": priority,
            "title": title,
            "detail": detail,
            "related_rule_ids": related,
            "confidence": confidence,
            "_index": index,
        })

    parsed.sort(key=lambda s: (_PRIORITY_RANK[s["priority"]], s["_index"]))
    suggestions = []
    for idx, item in enumerate(parsed, start=1):
        suggestions.append({
            "id": f"llm_{idx:03d}",
            "source": "llm",
            "priority": item["priority"],
            "title": item["title"],
            "detail": item["detail"],
            "related_rule_ids": item["related_rule_ids"],
            "confidence": item["confidence"],
        })
    return {"summary": summary, "suggestions": suggestions}


def sanitize_usage(usage):
    """只保留三个非负整数 token 计数；任何非法值整体置 None。"""
    if not isinstance(usage, dict):
        return None
    out = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if key not in usage:
            continue
        value = usage.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            return None
        if value < 0:
            return None
        out[key] = value
    return out or None


def _error(code: str, reason_code: str, message: str,
           retryable: bool) -> dict:
    return {"code": code, "reason_code": reason_code,
            "message": message, "retryable": bool(retryable)}


def classify_ai_error(exc) -> dict:
    """把 ``AIError`` / 异常映射为稳定的错误结构（不看 message 文本）。"""
    kind = getattr(exc, "kind", None)
    reason = getattr(exc, "reason_code", None)
    status = getattr(exc, "status_code", None)

    if kind == "timeout" or reason == "TIMEOUT":
        return _error(E_LLM_TRANSIENT, "TIMEOUT", "LLM 请求超时", True)
    if kind == "network" or reason == "NETWORK_ERROR":
        return _error(E_LLM_TRANSIENT, "NETWORK_ERROR",
                      "LLM 网络连接失败", True)
    if kind == "http" or status is not None:
        if isinstance(status, int) and not isinstance(status, bool):
            reason_code = f"HTTP_{status}"
            if status in (408, 425, 429) or 500 <= status <= 599:
                return _error(E_LLM_TRANSIENT, reason_code,
                              f"LLM 服务暂时不可用（HTTP {status}）", True)
            if 300 <= status <= 399:
                return _error(E_LLM_UNAVAILABLE, reason_code,
                              f"LLM 请求被重定向，已拒绝跟随（HTTP {status}）",
                              False)
            return _error(E_LLM_UNAVAILABLE, reason_code,
                          f"LLM 请求被拒绝（HTTP {status}）", False)
        return _error(E_LLM_UNAVAILABLE, "HTTP_ERROR",
                      "LLM HTTP 请求失败", False)
    if kind == "response" or reason in (
            "MALFORMED_JSON", "SCHEMA_INVALID", "EMPTY_SUGGESTIONS"):
        reason_code = (reason if reason in (
            "MALFORMED_JSON", "SCHEMA_INVALID", "EMPTY_SUGGESTIONS")
            else "MALFORMED_JSON")
        return _error(E_LLM_RESPONSE_INVALID, reason_code,
                      "LLM 响应格式无效", True)
    if kind == "config":
        reason_code = reason if isinstance(reason, str) and reason else (
            "LLM_DISABLED")
        return _error(E_LLM_UNAVAILABLE, reason_code, "LLM 配置不可用", False)
    return _error(E_LLM_UNAVAILABLE, "UNKNOWN_ERROR", "LLM 调用失败", False)


def preflight_check(cfg, vault_locked: bool = False):
    """纯函数预检：不可用返回错误结构，可用返回 None。

    ``vault_locked`` 只对 OpenAI 兼容且无其他可用 key 的情况生效；
    Ollama 不需要 key，不因锁定保险箱阻断。
    """
    provider = normalize_provider(getattr(cfg, "provider_type", ""))
    model = getattr(cfg, "model", None) or None
    info = {"provider_type": provider, "model": model}
    if not getattr(cfg, "enabled", False):
        return dict(info, **_error(E_LLM_UNAVAILABLE, "LLM_DISABLED",
                                   "LLM 未启用", False))
    base_url = str(getattr(cfg, "base_url", "") or "").strip()
    if not base_url or not is_valid_base_url(base_url):
        return dict(info, **_error(E_LLM_UNAVAILABLE, "INVALID_BASE_URL",
                                   "LLM Base URL 配置无效", False))
    if provider != PROVIDER_OLLAMA and not str(
            getattr(cfg, "api_key", "") or "").strip():
        if vault_locked:
            return dict(info, **_error(
                E_LLM_UNAVAILABLE, "PORTABLE_VAULT_LOCKED",
                "便携保险箱凭据已锁定；本批 CLI 不支持便携保险箱凭据，"
                "请改用 CLI 可读取的 DPAPI／兼容配置，或改用 Ollama",
                False))
        return dict(info, **_error(E_LLM_UNAVAILABLE, "MISSING_API_KEY",
                                   "缺少 LLM API Key", False))
    return None


def plan_budget(messages, cfg):
    """单次调用预算计划：复用 cfg.max_tokens + 固定回复预留 1200。"""
    limit = getattr(cfg, "max_tokens", None)
    if (isinstance(limit, bool) or not isinstance(limit, int)
            or limit <= 0):
        limit = DEFAULT_MAX_TOKENS
    return plan_messages_budget([messages], limit=limit,
                                reply_tokens=LLM_REPLY_TOKEN_RESERVE)


def budget_dict(plan) -> dict:
    return {
        "calls": 1,
        "est_prompt_tokens": plan.est_prompt_tokens,
        "est_reply_tokens": plan.est_reply_tokens,
        "limit": plan.limit,
        "within_limit": plan.within_limit,
    }


def _skipped_advisory(skip_reason: str) -> dict:
    return {
        "schema": LLM_SCHEMA,
        "status": "skipped",
        "source": "llm",
        "evidence_scope": EVIDENCE_SCOPE,
        "provider_type": None,
        "model": None,
        "reason_code": skip_reason,
        "summary": "",
        "suggestions": [],
        "budget": None,
        "usage": None,
    }


def _fallback_result(provider: str, model, error: dict, budget: dict) -> dict:
    safe_error = {key: error[key] for key in (
        "code", "reason_code", "message", "retryable")}
    advisory = {
        "schema": LLM_SCHEMA,
        "status": "fallback",
        "source": "llm",
        "evidence_scope": EVIDENCE_SCOPE,
        "provider_type": provider,
        "model": model,
        "summary": "",
        "suggestions": [],
        "budget": budget,
        "error": safe_error,
        "usage": None,
    }
    return {"status": "fallback", "llm_advisory": advisory,
            "error": safe_error, "policy_status": "fallback_rule_only"}


def run_llm_advisory(cfg, context, chat_fn=None) -> dict:
    """纯函数编排一次可选 LLM 建议调用（至多 1 次，不自动重试）。

    返回 ``{"status", "llm_advisory", "error", "policy_status"}``：
    - ``skipped``：context 带 ``skip_reason``，不读配置 / 不发请求；
    - ``preflight_error``：预检或预算不通过，由 CLI 转 exit 21；
    - ``fallback``：已发请求后的失败，由 CLI 以 exit 0 返回规则结果；
    - ``ok``：成功解析。
    """
    context = context if isinstance(context, dict) else {}
    skip_reason = context.get("skip_reason")
    if skip_reason in (SKIP_NO_DATA, SKIP_NO_RULE_FINDINGS):
        return {"status": "skipped",
                "llm_advisory": _skipped_advisory(skip_reason),
                "error": None, "policy_status": "skipped"}

    preflight = preflight_check(
        cfg, vault_locked=bool(context.get("vault_locked", False)))
    if preflight is not None:
        return {"status": "preflight_error", "llm_advisory": None,
                "error": preflight, "policy_status": None}

    provider = normalize_provider(getattr(cfg, "provider_type", ""))
    model = getattr(cfg, "model", None) or None

    messages = build_messages(
        context.get("rule_summary") or {},
        context.get("rules") or [],
        context.get("unverified_count", 0),
        context.get("filters") or {},
    )
    plan = plan_budget(messages, cfg)
    budget = budget_dict(plan)
    if not plan.within_limit:
        err = _error(E_LLM_BUDGET_EXCEEDED, "BUDGET_EXCEEDED",
                     "LLM 预算超限，未发送请求", False)
        err.update({"provider_type": provider, "model": model,
                    "budget": budget})
        return {"status": "preflight_error", "llm_advisory": None,
                "error": err, "policy_status": None}

    payload = json.loads(messages[1]["content"])
    allowed_ids = [r["rule_id"] for r in payload.get("rules", [])]
    caller = chat_fn or _default_chat
    try:
        response = caller(cfg, messages,
                          max_tokens=LLM_REPLY_TOKEN_RESERVE,
                          temperature=0.2, allow_redirects=False)
    except AIError as exc:
        return _fallback_result(provider, model, classify_ai_error(exc),
                                budget)

    if not isinstance(response, dict):
        error = _error(E_LLM_RESPONSE_INVALID, "MALFORMED_JSON",
                       "LLM 响应格式无效", True)
        return _fallback_result(provider, model, error, budget)
    content = response.get("content")
    if not isinstance(content, str):
        error = _error(E_LLM_RESPONSE_INVALID, "MALFORMED_JSON",
                       "LLM 响应格式无效", True)
        return _fallback_result(provider, model, error, budget)
    try:
        parsed = parse_reply(content, allowed_ids)
    except AdvisoryError as exc:
        error = _error(exc.code, exc.reason_code, exc.message, exc.retryable)
        return _fallback_result(provider, model, error, budget)

    advisory = {
        "schema": LLM_SCHEMA,
        "status": "ok",
        "source": "llm",
        "evidence_scope": EVIDENCE_SCOPE,
        "provider_type": provider,
        "model": model,
        "summary": parsed["summary"],
        "suggestions": parsed["suggestions"],
        "budget": budget,
        "usage": sanitize_usage(response.get("usage")),
    }
    return {"status": "ok", "llm_advisory": advisory,
            "error": None, "policy_status": "ok"}
