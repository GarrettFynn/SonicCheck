#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""应用配置目录与便携模式（v2.3.0 C）

默认配置目录：`%USERPROFILE%/.soniccheck/`（本机）。
便携模式：把配置（QSettings INI / AI 配置 / 多曲库注册表）放进
`<曲库根>/.soniccheck/config/`，随 U 盘 / 移动硬盘走；本机只留一个
指针文件 `~/.soniccheck/portable_root.txt`，卸载 U 盘后自动退回本机配置。

测试隔离：设环境变量 `SONICCHECK_CONFIG_DIR` 可整体替换「本机配置目录」
（指针文件也落在这里），不碰真实用户目录。

core 模块保持 Qt-free（只用标准库）。
"""

import json
import os
import shutil
from pathlib import Path

PORTABLE_DIR_NAME = ".soniccheck"
PORTABLE_SUBDIR = "config"
PORTABLE_MARKER = "portable.json"
PORTABLE_POINTER = "portable_root.txt"

# 启用便携模式时从当前生效目录复制到 U 盘的配置文件（目标已存在不覆盖）
_PORTABLE_FILES = ("ai_config.json", "libraries.json", "settings.ini",
                   "credential_vault.json")


def base_config_dir() -> Path:
    """本机配置目录（测试可用 SONICCHECK_CONFIG_DIR 整体隔离）"""
    env = os.environ.get("SONICCHECK_CONFIG_DIR", "").strip()
    if env:
        return Path(env)
    return Path.home() / ".soniccheck"


def normalize_root(root) -> str:
    """曲库根规范化：尽量 resolve（统一大小写/长路径），失败退回 normpath"""
    if not root:
        return ""
    try:
        return str(Path(root).resolve())
    except OSError:
        return os.path.normpath(str(root))


def portable_config_dir(root) -> Path:
    """指定曲库的便携配置目录：<曲库根>/.soniccheck/config/"""
    return Path(normalize_root(root)) / PORTABLE_DIR_NAME / PORTABLE_SUBDIR


def _pointer_file() -> Path:
    return base_config_dir() / PORTABLE_POINTER


def portable_root() -> str:
    """当前生效的便携曲库根；未启用 / 指针失效（U 盘拔了）返回空串"""
    try:
        raw = _pointer_file().read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    if not raw:
        return ""
    root = normalize_root(raw)
    cfg_dir = portable_config_dir(root)
    if (Path(root).is_dir() and cfg_dir.is_dir()
            and (cfg_dir / PORTABLE_MARKER).is_file()):
        return root
    return ""


def active_config_dir() -> Path:
    """当前生效的配置目录：便携目录优先，否则本机目录"""
    root = portable_root()
    if root:
        return portable_config_dir(root)
    return base_config_dir()


def enable_portable(root) -> tuple:
    """对指定曲库启用便携模式。返回 (是否成功, 说明)。

    - 本机配置里的 ai_config / libraries / settings.ini / credential_vault
      若 U 盘上还没有，复制一份过去（不覆盖 U 盘已存在的便携配置）；
    - 写 marker 与本机指针文件；失败不留下半启用状态（指针最后写）。
    """
    if not root:
        return False, "未选择曲库目录，无法启用便携模式"
    root_path = Path(root)
    if not root_path.is_dir():
        return False, f"曲库目录不存在或不可访问：{root}"
    root_norm = normalize_root(root)
    cfg_dir = portable_config_dir(root_norm)
    try:
        cfg_dir.mkdir(parents=True, exist_ok=True)
        src_dir = active_config_dir()
        try:
            same = src_dir.resolve() == cfg_dir.resolve()
        except OSError:
            same = False
        skipped = []
        if not same:
            for name in _PORTABLE_FILES:
                src = src_dir / name
                dst = cfg_dir / name
                if src.is_file() and not dst.exists():
                    shutil.copy2(str(src), str(dst))
                elif src.is_file() and dst.exists():
                    skipped.append(name)
        marker = {"version": 1, "root": root_norm}
        (cfg_dir / PORTABLE_MARKER).write_text(
            json.dumps(marker, ensure_ascii=False, indent=1), encoding="utf-8")
        ptr = _pointer_file()
        ptr.parent.mkdir(parents=True, exist_ok=True)
        ptr.write_text(root_norm, encoding="utf-8")
    except OSError as exc:
        return False, f"便携模式启用失败：{exc}"
    note = f"便携模式已启用，配置目录：{cfg_dir}"
    if "credential_vault.json" in skipped:
        note += ("；U 盘已有凭据保险箱（credential_vault.json），"
                 "未覆盖，请先确认或手动处理")
    return True, note


def disable_portable() -> tuple:
    """关闭便携模式（只删本机指针，U 盘上的配置文件原样保留）"""
    ptr = _pointer_file()
    try:
        if ptr.exists():
            ptr.unlink()
    except OSError as exc:
        return False, f"关闭便携模式失败：{exc}"
    return True, "便携模式已关闭（U 盘里的配置保留，可随时重开）"


def config_location_label() -> str:
    """给界面展示的配置位置说明"""
    root = portable_root()
    if root:
        return f"便携（{root}）：{portable_config_dir(root)}"
    return f"本机：{base_config_dir()}"