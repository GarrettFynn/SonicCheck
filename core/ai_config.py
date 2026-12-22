#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 配置与凭据（DEC-013 批 2）

配置存 `~/.soniccheck/ai_config.json`（core 层保持 Qt-free，不走 QSettings）；
API key 经 DPAPI 加密后落盘，**绝不明文**——加密失败时宁可让 key 存不下，
调用方看到的是「未配置」，也不会把凭据裸写进文件。

协议：只做 OpenAI 兼容的 `/chat/completions`——DeepSeek / 通义 / Kimi /
硅基流动 / 本地 Ollama 都吃这一套，用户自带 API 的诉求用一套协议覆盖。
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from core import dpapi
from core.user_paths import active_config_dir, portable_root

# 兼容旧引用（实际读写走 active_config_dir()：便携模式下随 U 盘走）
CONFIG_PATH = Path.home() / '.soniccheck' / 'ai_config.json'

CONFIG_VERSION = 2
PROVIDER_OPENAI = "openai_compatible"
PROVIDER_OLLAMA = "ollama"
DEFAULT_PROVIDER = PROVIDER_OPENAI

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
OLLAMA_DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_TIMEOUT = 60
DEFAULT_MAX_TOKENS = 200_000     # 单次任务的 token 预算上限（护栏）
DEFAULT_BATCH_SIZE = 25          # 一次请求送多少条（共享系统提示词）

_KEY_FIELD = "api_key_encrypted"
_VAULT_FILENAME = "credential_vault.json"     # portable_vault 同名文件（勿导入 cryptography）


def normalize_provider(value) -> str:
    """规范化 Provider 类型；未知/缺省归为 OpenAI 兼容（v1 兼容）。"""
    if isinstance(value, str):
        s = value.strip().lower()
        if s == PROVIDER_OLLAMA:
            return PROVIDER_OLLAMA
    return PROVIDER_OPENAI


def _normalize_capabilities(value) -> dict:
    """能力字段缺省：旧配置无 capabilities 时默认支持视觉（v1 兼容）。"""
    vision = True
    if isinstance(value, dict) and "vision" in value:
        vision = bool(value.get("vision"))
    return {"vision": vision}


@dataclass
class AIConfig:
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    api_key: str = ""             # 仅内存中明文，落盘走 DPAPI
    timeout: int = DEFAULT_TIMEOUT
    max_tokens: int = DEFAULT_MAX_TOKENS
    batch_size: int = DEFAULT_BATCH_SIZE
    enabled: bool = False
    provider_type: str = DEFAULT_PROVIDER
    capabilities: dict = field(
        default_factory=lambda: {"vision": True})
    config_version: int = CONFIG_VERSION

    @property
    def ready(self) -> bool:
        """Provider-aware 可用判定（与 core.ai_providers.is_ready 一致）"""
        from core.ai_providers import is_ready
        return is_ready(self)


def _resolve_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    return active_config_dir() / 'ai_config.json'


def load(path: Path = None) -> AIConfig:
    """读配置；文件不存在/损坏返回默认配置（未启用）"""
    p = _resolve_path(path)
    try:
        raw = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return AIConfig()
    if not isinstance(raw, dict):
        return AIConfig()
    cfg = AIConfig()
    for field in ("base_url", "model"):
        v = raw.get(field)
        if isinstance(v, str) and v.strip():
            setattr(cfg, field, v.strip())
    for field in ("timeout", "max_tokens", "batch_size"):
        v = raw.get(field)
        if isinstance(v, int) and v > 0:
            setattr(cfg, field, v)
    cfg.enabled = bool(raw.get("enabled"))
    # v1（无版本/旧版）配置：provider_type 缺省 OpenAI 兼容，vision 缺省 True；
    # 在内存中升为当前版本，保存时回写 config_version=2。
    cfg.provider_type = normalize_provider(raw.get("provider_type"))
    cfg.capabilities = _normalize_capabilities(raw.get("capabilities"))
    cfg.config_version = CONFIG_VERSION
    cfg.api_key = dpapi.decrypt(str(raw.get(_KEY_FIELD, "")))
    return cfg


def key_status(cfg_or_path=None) -> str:
    """诊断 AI 凭据可用性（v2.4-1 / v3.0-3，供便携换机与保险箱提示用）。

    返回："ok" / "missing" / "undecryptable" / "vault_locked" / "no_portable"。
    只看原始 JSON 里的 api_key_encrypted 与同目录是否存在凭据保险箱，
    不读明文 key、不导入 cryptography、不写日志。
    """
    if isinstance(cfg_or_path, AIConfig):
        return "ok" if cfg_or_path.api_key else "missing"
    if cfg_or_path is None:
        if not portable_root():
            return "no_portable"
        p = active_config_dir() / 'ai_config.json'
    elif isinstance(cfg_or_path, (str, Path)):
        p = Path(cfg_or_path)
    else:
        return "missing"
    if p.is_dir():
        return "missing"
    vault_present = (p.parent / _VAULT_FILENAME).is_file()
    try:
        raw = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return "vault_locked" if vault_present else "missing"
    if not isinstance(raw, dict):
        return "vault_locked" if vault_present else "missing"
    enc = raw.get(_KEY_FIELD)
    if not isinstance(enc, str) or not enc:
        return "vault_locked" if vault_present else "missing"
    # 先看原始前缀：dpapi.decrypt 对非 dpapi: 字符串原样返回，
    # 不能把旧明文字段误判成解密失败（v3.0 审查 R-16）。
    if enc.startswith("dpapi:"):
        try:
            plain = dpapi.decrypt(enc)
        except Exception:
            plain = ""
        if plain:
            return "ok"
        return "vault_locked" if vault_present else "undecryptable"
    # 非 dpapi: 前缀的非空字符串按旧明文可用（不误报）
    return "ok"


def key_fingerprint(path: Path = None) -> str:
    """当前便携配置里密文 key 的短指纹（只用于本机提示去重，不展示）。

    返回 16 位十六进制；无密文/读不到返回空串。
    """
    if path is None:
        p = active_config_dir() / 'ai_config.json'
    else:
        p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ""
    if not isinstance(raw, dict):
        return ""
    enc = raw.get(_KEY_FIELD)
    if not isinstance(enc, str) or not enc:
        return ""
    h = hashlib.blake2b(
        (portable_root() + "\n" + enc).encode("utf-8"), digest_size=8)
    return h.hexdigest()


def save(cfg: AIConfig, path: Path = None,
         remember_local: bool = True) -> tuple:
    """写配置。返回 (是否落盘成功, 说明)。

    API key 加密失败（DPAPI 不可用）时**不写 key 字段**，并在说明里
    讲清楚——绝不退化成明文。`remember_local=False` 时明确不写/不刷新
    本机 DPAPI 密文字段（仅供保险箱/本次会话使用）。
    """
    p = _resolve_path(path)
    data = asdict(cfg)
    data.pop("api_key", None)
    data["config_version"] = CONFIG_VERSION
    data["provider_type"] = normalize_provider(
        data.get("provider_type", DEFAULT_PROVIDER))
    data["capabilities"] = _normalize_capabilities(data.get("capabilities"))
    note = ""
    if cfg.api_key and remember_local:
        enc = dpapi.encrypt(cfg.api_key)
        if enc is None:
            note = "API key 加密失败（DPAPI 不可用），本次未保存 key"
        else:
            data[_KEY_FIELD] = enc
    else:
        data[_KEY_FIELD] = ""
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                     encoding='utf-8')
    except OSError as exc:
        return False, f"配置写入失败: {exc}"
    return True, note
