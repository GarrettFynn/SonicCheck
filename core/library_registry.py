#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多曲库注册表（v2.3.0 C）

存 `active_config_dir()/libraries.json`（默认 `~/.soniccheck/libraries.json`；
便携模式随 U 盘走）。只记「曲库根 + 名称 + 登记/最近打开时间」——
健康数据实时从各库自己的 `<曲库根>/.soniccheck/library.db` 只读统计，
不在注册表里复制一份（避免过期）。

约束：
- 纯 JSON + 标准库，Qt-free；
- 读损坏文件当空表（不抛错、不覆盖用户文件，直到下一次显式登记才重写）；
- 路径规范化（resolve + casefold 去重），不存在的目录在健康卡里标离线；
- 不创建/不修改任何曲库文件（写注册表只写配置目录）。
"""

import json
import os
from datetime import datetime
from pathlib import Path

from core.user_paths import active_config_dir, normalize_root

REGISTRY_NAME = "libraries.json"
REGISTRY_VERSION = 1


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def registry_path(path=None) -> Path:
    if path:
        return Path(path)
    return active_config_dir() / REGISTRY_NAME


def _empty() -> dict:
    return {"version": REGISTRY_VERSION, "libraries": []}


def load_registry(path=None) -> dict:
    """读注册表；不存在/损坏/结构不对返回空表（不抛异常）"""
    p = registry_path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty()
    if not isinstance(raw, dict):
        return _empty()
    libs = raw.get("libraries")
    if not isinstance(libs, list):
        return _empty()
    out = []
    seen = set()
    for item in libs:
        if not isinstance(item, dict) or not item.get("root"):
            continue
        root = normalize_root(item.get("root"))
        if not root:
            continue
        key = os.path.normcase(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        name = str(item.get("name") or "").strip() or Path(root).name or root
        out.append({
            "root": root,
            "name": name,
            "added_at": str(item.get("added_at") or ""),
            "last_opened": str(item.get("last_opened") or ""),
        })
    return {"version": REGISTRY_VERSION, "libraries": out}


def save_registry(data: dict, path=None) -> tuple:
    """写注册表（原子替换：先写 .tmp 再 replace）。返回 (是否成功, 说明)"""
    p = registry_path(path)
    payload = {
        "version": REGISTRY_VERSION,
        "libraries": list((data or {}).get("libraries") or []),
    }
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(str(tmp), str(p))
    except OSError as exc:
        return False, f"曲库注册表写入失败：{exc}"
    return True, ""


def list_libraries(path=None) -> list:
    """全部已登记曲库（最近打开的在前；无 last_opened 的按登记时间）"""
    libs = load_registry(path).get("libraries") or []
    return sorted(
        libs,
        key=lambda e: (e.get("last_opened") or "", e.get("added_at") or ""),
        reverse=True)


def is_registered(root, path=None) -> bool:
    root_norm = normalize_root(root)
    if not root_norm:
        return False
    key = os.path.normcase(root_norm).casefold()
    return any(os.path.normcase(e["root"]).casefold() == key
               for e in list_libraries(path))


def register_library(root, name: str = "", path=None) -> tuple:
    """登记/更新曲库。返回 (是否成功, 说明)。空路径或目录不存在拒绝。"""
    root_norm = normalize_root(root)
    if not root_norm:
        return False, "曲库路径为空"
    if not Path(root_norm).is_dir():
        return False, f"曲库目录不存在或不可访问：{root}"
    data = load_registry(path)
    now = _now()
    key = os.path.normcase(root_norm).casefold()
    found = None
    for entry in data["libraries"]:
        if os.path.normcase(entry["root"]).casefold() == key:
            found = entry
            break
    if found is not None:
        found["last_opened"] = now
        if name:
            found["name"] = str(name).strip()
        elif not found.get("name"):
            found["name"] = Path(root_norm).name or root_norm
    else:
        data["libraries"].append({
            "root": root_norm,
            "name": (str(name).strip() if name
                     else (Path(root_norm).name or root_norm)),
            "added_at": now,
            "last_opened": now,
        })
    ok, note = save_registry(data, path)
    if not ok:
        return False, note
    return True, f"已登记曲库：{Path(root_norm).name or root_norm}"


def unregister_library(root, path=None) -> bool:
    """移除登记（只动注册表，不碰曲库里的状态库与音频文件）"""
    root_norm = normalize_root(root)
    if not root_norm:
        return False
    key = os.path.normcase(root_norm).casefold()
    data = load_registry(path)
    kept = [e for e in data["libraries"]
            if os.path.normcase(e["root"]).casefold() != key]
    if len(kept) == len(data["libraries"]):
        return False
    data["libraries"] = kept
    ok, _note = save_registry(data, path)
    return ok


def touch_library(root, path=None) -> bool:
    """刷新最近打开时间（不新增条目）"""
    root_norm = normalize_root(root)
    if not root_norm:
        return False
    key = os.path.normcase(root_norm).casefold()
    data = load_registry(path)
    hit = False
    for entry in data["libraries"]:
        if os.path.normcase(entry["root"]).casefold() == key:
            entry["last_opened"] = _now()
            hit = True
            break
    if not hit:
        return False
    ok, _note = save_registry(data, path)
    return ok