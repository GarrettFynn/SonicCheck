#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI 兼容客户端（DEC-013 批 2）

只用标准库 urllib——项目不引入 requests/httpx，打包体积与依赖面都不动。
协议固定为 `POST {base_url}/chat/completions`，DeepSeek / 通义 / Kimi /
硅基流动 / 本地 Ollama 都吃这一套。

失败一律抛 AIError（带可读中文原因），由上层决定降级：AI 不可用时
工具必须照常能用，绝不能让「没配 API」挡住扫描与整理。
"""

import errno
import http.client
import json
import socket
import urllib.error
import urllib.request

from core.ai_config import AIConfig, PROVIDER_OLLAMA, normalize_provider
from core.ai_providers import is_valid_base_url


class AIError(Exception):
    """用户可读的 AI 调用失败（可带结构化元数据，供上层分类）。

    ``message`` 文本保持原有口径；``status_code`` / ``kind`` /
    ``reason_code`` 为可选关键字，旧调用方式完全兼容。
    """

    def __init__(self, message, *, status_code=None, kind=None,
                 reason_code=None):
        super().__init__(message)
        self.status_code = status_code
        self.kind = kind
        self.reason_code = reason_code


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """拒绝跟随任何 HTTP 重定向，避免把 Authorization 带去别的主机。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_timeout_reason(reason, _depth: int = 0) -> bool:
    """按异常类型 / cause 判断是否为超时，不匹配错误文本。"""
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return True
    if (isinstance(reason, OSError)
            and getattr(reason, "errno", None) == errno.ETIMEDOUT):
        return True
    if isinstance(reason, BaseException) and _depth < 4:
        cause = (getattr(reason, "__cause__", None)
                 or getattr(reason, "__context__", None))
        if isinstance(cause, BaseException) and cause is not reason:
            return _is_timeout_reason(cause, _depth + 1)
    return False


def chat(cfg: AIConfig, messages: list, max_tokens: int = None,
         temperature: float = 0.2, allow_redirects: bool = True) -> dict:
    """发一次对话请求，返回 {'content': str, 'usage': dict}。

    usage 来自服务端（prompt_tokens / completion_tokens / total_tokens），
    拿不到时为空 dict——预算统计以估算为准、以实测为准更佳。

    Provider 鉴权（v3.0-4）：OpenAI 兼容必须填 key；Ollama 可空 key，
    且不向 Ollama 发送 Authorization（避免把切换前保留的远端 key 泄露给
    本地/自建端点）。仅在 key 非空时附加 Authorization。

    ``allow_redirects`` 默认 True 保持 GUI 既有行为；CLI 传 False 时使用
    不跟随重定向的 opener，3xx 作为 HTTPError 抛出结构化 AIError。
    """
    provider = normalize_provider(getattr(cfg, "provider_type", ""))
    api_key = str(getattr(cfg, "api_key", "") or "").strip()
    base_url = str(getattr(cfg, "base_url", "") or "").strip()
    if provider != PROVIDER_OLLAMA and not api_key:
        raise AIError("请先填写 API Key", kind="config",
                      reason_code="MISSING_API_KEY")
    if not base_url:
        raise AIError("请先填写 Base URL", kind="config",
                      reason_code="INVALID_BASE_URL")
    if not is_valid_base_url(base_url):
        raise AIError("Base URL 只支持 http/https", kind="config",
                      reason_code="INVALID_BASE_URL")
    url = base_url.rstrip('/') + '/chat/completions'
    body = {
        "model": cfg.model,
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens:
        body["max_tokens"] = int(max_tokens)
    headers = {"Content-Type": "application/json"}
    if api_key and provider != PROVIDER_OLLAMA:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers=headers,
        method="POST",
    )
    try:
        if allow_redirects:
            resp_ctx = urllib.request.urlopen(req, timeout=cfg.timeout)
        else:
            opener = urllib.request.build_opener(_NoRedirectHandler())
            resp_ctx = opener.open(req, timeout=cfg.timeout)
        with resp_ctx as resp:
            raw = resp.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode('utf-8', errors='replace')[:300]
        except (OSError, ValueError):
            pass
        raise AIError(f"HTTP {exc.code} {exc.reason}"
                      + (f"：{detail}" if detail else ""),
                      status_code=exc.code, kind="http",
                      reason_code=f"HTTP_{exc.code}") from exc
    except urllib.error.URLError as exc:
        timeout = (_is_timeout_reason(exc.reason)
                   or _is_timeout_reason(getattr(exc, "__cause__", None)))
        raise AIError(f"网络错误：{exc.reason}",
                      kind="timeout" if timeout else "network",
                      reason_code="TIMEOUT" if timeout else "NETWORK_ERROR"
                      ) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise AIError(f"请求失败：{exc}", kind="timeout",
                      reason_code="TIMEOUT") from exc
    except OSError as exc:
        raise AIError(f"请求失败：{exc}", kind="network",
                      reason_code="NETWORK_ERROR") from exc
    except http.client.HTTPException as exc:
        raise AIError(f"请求失败：{exc}", kind="network",
                      reason_code="NETWORK_ERROR") from exc

    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AIError(f"响应不是 JSON：{exc}", kind="response",
                      reason_code="MALFORMED_JSON") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError(f"响应结构异常（缺 choices/message）：{exc}",
                      kind="response", reason_code="SCHEMA_INVALID") from exc
    if not isinstance(content, str):
        raise AIError("响应 content 不是文本", kind="response",
                      reason_code="SCHEMA_INVALID")
    return {"content": content, "usage": data.get("usage") or {}}


def extract_json(content: str):
    """从模型回复里取出 JSON 对象。

    容忍三种常见包裹：纯 JSON、```json 围栏、前后带解释文字。
    解析失败抛 AIError——宁可整批失败也不猜，猜错会污染建议。
    """
    text = (content or "").strip()
    if not text:
        raise AIError("模型返回空内容", kind="response",
                      reason_code="MALFORMED_JSON")
    if text.startswith("```"):
        lines = [ln for ln in text.splitlines()
                 if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    # 退而求其次：截取最外层 {...}
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except ValueError as exc:
            raise AIError(f"模型返回的 JSON 无法解析：{exc}",
                          kind="response",
                          reason_code="MALFORMED_JSON") from exc
    raise AIError("模型返回里找不到 JSON", kind="response",
                  reason_code="MALFORMED_JSON")
