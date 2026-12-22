#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI 兼容客户端（DEC-013 批 2）

只用标准库 urllib——项目不引入 requests/httpx，打包体积与依赖面都不动。
协议固定为 `POST {base_url}/chat/completions`，DeepSeek / 通义 / Kimi /
硅基流动 / 本地 Ollama 都吃这一套。

失败一律抛 AIError（带可读中文原因），由上层决定降级：AI 不可用时
工具必须照常能用，绝不能让「没配 API」挡住扫描与整理。
"""

import json
import urllib.error
import urllib.request

from core.ai_config import AIConfig, PROVIDER_OLLAMA, normalize_provider
from core.ai_providers import is_valid_base_url


class AIError(Exception):
    """用户可读的 AI 调用失败"""


def chat(cfg: AIConfig, messages: list, max_tokens: int = None,
         temperature: float = 0.2) -> dict:
    """发一次对话请求，返回 {'content': str, 'usage': dict}。

    usage 来自服务端（prompt_tokens / completion_tokens / total_tokens），
    拿不到时为空 dict——预算统计以估算为准、以实测为准更佳。

    Provider 鉴权（v3.0-4）：OpenAI 兼容必须填 key；Ollama 可空 key，
    且不向 Ollama 发送 Authorization（避免把切换前保留的远端 key 泄露给
    本地/自建端点）。仅在 key 非空时附加 Authorization。
    """
    provider = normalize_provider(getattr(cfg, "provider_type", ""))
    api_key = str(getattr(cfg, "api_key", "") or "").strip()
    base_url = str(getattr(cfg, "base_url", "") or "").strip()
    if provider != PROVIDER_OLLAMA and not api_key:
        raise AIError("请先填写 API Key")
    if not base_url:
        raise AIError("请先填写 Base URL")
    if not is_valid_base_url(base_url):
        raise AIError("Base URL 只支持 http/https")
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
        with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
            raw = resp.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode('utf-8', errors='replace')[:300]
        except (OSError, ValueError):
            pass
        raise AIError(f"HTTP {exc.code} {exc.reason}"
                      + (f"：{detail}" if detail else "")) from exc
    except urllib.error.URLError as exc:
        raise AIError(f"网络错误：{exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise AIError(f"请求失败：{exc}") from exc

    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AIError(f"响应不是 JSON：{exc}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError(f"响应结构异常（缺 choices/message）：{exc}") from exc
    if not isinstance(content, str):
        raise AIError("响应 content 不是文本")
    return {"content": content, "usage": data.get("usage") or {}}


def extract_json(content: str):
    """从模型回复里取出 JSON 对象。

    容忍三种常见包裹：纯 JSON、```json 围栏、前后带解释文字。
    解析失败抛 AIError——宁可整批失败也不猜，猜错会污染建议。
    """
    text = (content or "").strip()
    if not text:
        raise AIError("模型返回空内容")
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
            raise AIError(f"模型返回的 JSON 无法解析：{exc}") from exc
    raise AIError("模型返回里找不到 JSON")
