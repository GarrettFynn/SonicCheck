#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows DPAPI 凭据保护（仅当前 Windows 用户可解）

用途：API key 等敏感凭据落盘加密，**绝不明文写文件**。

与 core/qqmusic_key.py 里的实现同源；故意不合并——QQ 密钥链路有 41 项
回归测试锁定，动它不如新建一个通用模块（AI key 与 QQ 登录态是两类
不同凭据，模块边界清晰更好）。

非 Windows 环境抛 OSError：调用方必须处理，宁可不存也不明文落盘。
"""

import base64
import sys

_PREFIX = 'dpapi:'


def crypt(data: bytes, protect: bool) -> bytes:
    """CryptProtectData / CryptUnprotectData；非 Windows 或失败抛 OSError"""
    if sys.platform != 'win32':
        raise OSError('DPAPI 仅支持 Windows')
    import ctypes
    import ctypes.wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [('cbData', ctypes.wintypes.DWORD),
                    ('pbData', ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), buf)
    blob_out = DATA_BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0,
              ctypes.byref(blob_out)):
        raise OSError('DPAPI 调用失败')
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def encrypt(text: str):
    """明文 → 'dpapi:...' 密文；失败返回 None。

    返回 None 时调用方**不得**改用明文落盘——凭据宁可存不下也不能裸奔。
    """
    if not text:
        return ''
    try:
        enc = crypt(text.encode('utf-8'), protect=True)
        return _PREFIX + base64.b64encode(enc).decode('ascii')
    except OSError:
        return None


def decrypt(stored: str) -> str:
    """密文 → 明文；解密失败（换机器/换用户/损坏）返回 ''（按未配置处理）"""
    if not stored:
        return ''
    if not stored.startswith(_PREFIX):
        return stored
    try:
        raw = base64.b64decode(stored[len(_PREFIX):])
        return crypt(raw, protect=False).decode('utf-8')
    except (OSError, ValueError):
        return ''
