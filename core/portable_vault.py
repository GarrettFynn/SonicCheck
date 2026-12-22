#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携凭据保险箱（v3.0.0 批 10 v3.0-3，D-13 方案 A）

用口令通过 `hashlib.scrypt` 派生密钥，再用 AES-256-GCM 加密 AI API Key，
写入 `<active_config_dir>/credential_vault.json`（便携模式下随 U 盘走）。

安全边界：
- 文件只保存 salt / nonce / 密文，不保存口令、派生密钥或明文 key；
- `cryptography` **只在加密/解密函数内部惰性导入**，模块导入与未安装环境
  必须可用；未安装或 scrypt 不可用时禁用保险箱并提示「未安装加密组件，
  改用换机重填」，绝不退化为明文；
- core 模块保持 Qt-free，不弹任何 UI。
"""

import base64
import hashlib
import json
import os
from pathlib import Path

from core.user_paths import active_config_dir

VAULT_FILENAME = "credential_vault.json"
VAULT_VERSION = 1
KDF_NAME = "scrypt"
KDF_PARAMS = {"n": 32768, "r": 8, "p": 1, "dklen": 32}
SCRYPT_MAXMEM = 64 * 1024 * 1024   # 必须显式 >=64MiB（见任务书 §七）
CIPHER_NAME = "aes-256-gcm"
AAD_TEXT = "soniccheck-vault-v1"
AAD = AAD_TEXT.encode("ascii")
_SALT_LEN = 16
_NONCE_LEN = 12
UNAVAILABLE_MSG = "未安装加密组件，改用换机重填"


class VaultError(Exception):
    """凭据保险箱错误基类（消息中绝不包含口令/key/密文）"""


class VaultUnavailableError(VaultError):
    """加密组件或 scrypt 不可用，保险箱禁用（不降级为明文）"""


class VaultAuthError(VaultError):
    """口令错误或密文被篡改"""


class VaultFormatError(VaultError):
    """保险箱文件缺失、损坏或格式不支持"""


def vault_path(path=None) -> Path:
    """保险箱文件路径（默认位于当前生效配置目录）。"""
    return _vault_path(path)


def _vault_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    return active_config_dir() / VAULT_FILENAME


def _import_aesgcm():
    """惰性导入 cryptography 的 AESGCM；禁止在模块顶层导入。"""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM


def _scrypt_ok() -> bool:
    if not hasattr(hashlib, "scrypt"):
        return False
    try:
        hashlib.scrypt(b"probe", salt=b"\0" * _SALT_LEN,
                       n=KDF_PARAMS["n"], r=KDF_PARAMS["r"],
                       p=KDF_PARAMS["p"], dklen=KDF_PARAMS["dklen"],
                       maxmem=SCRYPT_MAXMEM)
    except (ValueError, AttributeError, TypeError, OSError):
        return False
    return True


def crypto_available() -> bool:
    """加密组件（AES-GCM）与 scrypt 都可用时才返回 True。"""
    try:
        _import_aesgcm()
    except Exception:
        return False
    return _scrypt_ok()


def vault_status(path=None) -> str:
    """保险箱状态："unavailable" / "missing" / "ok" / "corrupt"。"""
    if not crypto_available():
        return "unavailable"
    p = _vault_path(path)
    if not p.is_file():
        return "missing"
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        _parse_vault(raw)
    except (OSError, ValueError, VaultFormatError):
        return "corrupt"
    return "ok"


def _derive_key(password: str, salt: bytes) -> bytes:
    try:
        return hashlib.scrypt(
            password.encode("utf-8"), salt=salt,
            n=KDF_PARAMS["n"], r=KDF_PARAMS["r"], p=KDF_PARAMS["p"],
            dklen=KDF_PARAMS["dklen"], maxmem=SCRYPT_MAXMEM)
    except (ValueError, AttributeError, TypeError, OSError):
        raise VaultUnavailableError(UNAVAILABLE_MSG) from None


def _parse_vault(raw) -> dict:
    """校验并解析保险箱 JSON，返回 {salt, nonce, ciphertext} 字节。"""
    if not isinstance(raw, dict):
        raise VaultFormatError("凭据保险箱格式无效")
    if raw.get("version") != VAULT_VERSION:
        raise VaultFormatError("凭据保险箱版本不支持")
    if raw.get("kdf") != KDF_NAME or raw.get("cipher") != CIPHER_NAME:
        raise VaultFormatError("凭据保险箱算法不支持")
    params = raw.get("kdf_params")
    if not isinstance(params, dict):
        raise VaultFormatError("凭据保险箱参数缺失")
    for k, want in KDF_PARAMS.items():
        if params.get(k) != want:
            raise VaultFormatError("凭据保险箱参数不匹配")
    if raw.get("aad") != AAD_TEXT:
        raise VaultFormatError("凭据保险箱 AAD 不匹配")
    try:
        salt = base64.b64decode(str(params.get("salt", "")), validate=True)
        nonce = base64.b64decode(str(raw.get("nonce", "")), validate=True)
        ciphertext = base64.b64decode(
            str(raw.get("ciphertext", "")), validate=True)
    except Exception:
        raise VaultFormatError("凭据保险箱编码损坏") from None
    if len(salt) != _SALT_LEN or len(nonce) != _NONCE_LEN or not ciphertext:
        raise VaultFormatError("凭据保险箱长度不合法")
    return {"salt": salt, "nonce": nonce, "ciphertext": ciphertext}


def _read_vault(path: Path) -> dict:
    if not path.is_file():
        raise VaultFormatError("凭据保险箱文件不存在")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise VaultFormatError("凭据保险箱文件损坏") from None
    return _parse_vault(raw)


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(str(tmp), str(path))
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def encrypt_key(key: str, password: str, path=None) -> tuple:
    """用口令加密 API key 并写入保险箱，返回 (是否成功, 说明)。

    失败绝不写明文、绝不留下半截文件；说明中不含口令或 key。
    """
    if not isinstance(key, str) or not key:
        return False, "API Key 为空，未写入凭据保险箱"
    if not isinstance(password, str) or not password:
        return False, "口令不能为空"
    if not crypto_available():
        return False, UNAVAILABLE_MSG
    p = _vault_path(path)
    try:
        salt = os.urandom(_SALT_LEN)
        nonce = os.urandom(_NONCE_LEN)
        derived = _derive_key(password, salt)
        aesgcm = _import_aesgcm()(derived)
        ciphertext = aesgcm.encrypt(nonce, key.encode("utf-8"), AAD)
        doc = {
            "version": VAULT_VERSION,
            "kdf": KDF_NAME,
            "kdf_params": {**KDF_PARAMS,
                           "salt": base64.b64encode(salt).decode("ascii")},
            "cipher": CIPHER_NAME,
            "aad": AAD_TEXT,
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        }
        _write_json(p, doc)
    except VaultError as exc:
        return False, str(exc)
    except Exception:
        return False, "凭据保险箱写入失败（未写入明文）"
    return True, "AI 凭据保险箱已更新"


def decrypt_key(password: str, path=None) -> str:
    """用口令解密保险箱并返回 API key；失败抛 Vault* 异常。"""
    if not isinstance(password, str) or not password:
        raise VaultAuthError("口令不能为空")
    if not crypto_available():
        raise VaultUnavailableError(UNAVAILABLE_MSG)
    data = _read_vault(_vault_path(path))
    derived = _derive_key(password, data["salt"])
    try:
        aesgcm = _import_aesgcm()(derived)
        plain = aesgcm.decrypt(data["nonce"], data["ciphertext"], AAD)
    except VaultError:
        raise
    except Exception:
        raise VaultAuthError("口令错误或保险箱已损坏") from None
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        raise VaultFormatError("凭据保险箱内容已损坏") from None


def change_password(old_password: str, new_password: str, path=None) -> tuple:
    """校验旧口令后更换口令（新 salt/nonce 重加密），返回 (是否成功, 说明)。"""
    if not isinstance(new_password, str) or not new_password:
        return False, "新口令不能为空"
    try:
        key = decrypt_key(old_password, path)
    except VaultError as exc:
        return False, str(exc)
    return encrypt_key(key, new_password, path)