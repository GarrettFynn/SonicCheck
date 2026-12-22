#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI Provider 能力描述（v3.0-4，D-14/D-15）

只做纯函数能力判断（core 层 Qt-free、无网络请求）：
- provider 类型规范化与预设（OpenAI 兼容 / Ollama 本地）；
- `is_ready(cfg)`：OpenAI 兼容需要 key，Ollama 可不填 key；
- `supports_vision(cfg)`：显式能力字段，缺省按支持视觉兼容旧配置；
- `profile_from_config(cfg)`：给 UI/控制器展示用的只读描述。
"""

from urllib.parse import urlparse

from core.ai_config import (DEFAULT_MODEL, DEFAULT_PROVIDER, OLLAMA_BASE_URL,
                            OLLAMA_DEFAULT_MODEL, PROVIDER_OLLAMA,
                            PROVIDER_OPENAI, normalize_provider)

PROVIDER_LABELS = {
    PROVIDER_OPENAI: "OpenAI 兼容",
    PROVIDER_OLLAMA: "Ollama（本地预设）",
}

PROVIDER_PROFILES = {
    PROVIDER_OPENAI: {
        "type": PROVIDER_OPENAI,
        "label": PROVIDER_LABELS[PROVIDER_OPENAI],
        "requires_key": True,
        "default_base_url": "https://api.openai.com/v1",
        "default_model": DEFAULT_MODEL,
    },
    PROVIDER_OLLAMA: {
        "type": PROVIDER_OLLAMA,
        "label": PROVIDER_LABELS[PROVIDER_OLLAMA],
        "requires_key": False,
        "default_base_url": OLLAMA_BASE_URL,
        "default_model": OLLAMA_DEFAULT_MODEL,
    },
}


def provider_choices() -> list:
    """设置面板下拉候选：[(provider_type, label), ...]"""
    return [(PROVIDER_OPENAI, PROVIDER_LABELS[PROVIDER_OPENAI]),
            (PROVIDER_OLLAMA, PROVIDER_LABELS[PROVIDER_OLLAMA])]


def normalize_provider_type(cfg_or_value) -> str:
    if hasattr(cfg_or_value, "provider_type"):
        return normalize_provider(getattr(cfg_or_value, "provider_type", ""))
    return normalize_provider(cfg_or_value)


def profile_from_config(cfg) -> dict:
    """返回当前配置的 Provider 描述（只读 dict，不含 key/凭据）。"""
    ptype = normalize_provider_type(cfg)
    base = dict(PROVIDER_PROFILES.get(
        ptype, PROVIDER_PROFILES[DEFAULT_PROVIDER]))
    base["configured_type"] = str(
        getattr(cfg, "provider_type", "") or "")
    base["base_url"] = str(getattr(cfg, "base_url", "") or "").strip()
    base["model"] = str(getattr(cfg, "model", "") or "").strip()
    base["vision"] = supports_vision(cfg)
    return base


def supports_vision(cfg) -> bool:
    """显式 capabilities.vision；缺失/损坏时按 True（旧配置兼容）。"""
    caps = getattr(cfg, "capabilities", None)
    if isinstance(caps, dict) and "vision" in caps:
        return bool(caps.get("vision"))
    return True


def is_valid_base_url(base_url) -> bool:
    """只允许 http/https 且带主机名（拒绝 file:// 等本地协议）。"""
    text = str(base_url or "").strip()
    if not text:
        return False
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)


def is_ready(cfg) -> bool:
    """Provider-aware 可用判定：openai_compatible 需 key；ollama 可空 key。"""
    # 兼容旧测试里的鸭子类型桩（只给 ready 布尔值）
    if not hasattr(cfg, "enabled") and hasattr(cfg, "ready"):
        return bool(getattr(cfg, "ready", False))
    if not getattr(cfg, "enabled", False):
        return False
    if not str(getattr(cfg, "base_url", "") or "").strip():
        return False
    if normalize_provider_type(cfg) == PROVIDER_OLLAMA:
        return True
    return bool(str(getattr(cfg, "api_key", "") or "").strip())