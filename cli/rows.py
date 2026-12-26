#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI 结果行（scan / query / report 共用同一行口径，Qt-free）。

行字段（计划书 §8「每行关键字段」）：

- 文件名 ``name``、相对路径 ``rel_path``、绝对路径 ``path``
- 格式 ``format`` / 采样率 ``sample_rate`` / 位深 ``bit_depth`` / 时长 ``duration_sec``
- 评分 ``score``（0~100；未完成 / 数据不足为 ``null``）
- 六态 ``verdict``（机器键）+ ``verdict_label``（展示标签）+ ``tone``
- 判定原因 ``fake_reasons`` / ``summary`` / ``upscale_hint`` / ``error``
- 标记 ``marks``（来自状态库 marks 表）
- 是否缓存命中 ``cached``

六态口径只从 ``core.verdicts`` 取，不在这里复制任何判定规则。
"""

from pathlib import Path
from types import SimpleNamespace

from core.verdicts import (score_value, verdict_for, verdict_key,
                           verdict_summary)
from models.result_item import STATUS_DRM, STATUS_DONE


def _round(value, digits: int = 1, default: float = 0.0) -> float:
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return default


def item_from_analysis(filepath: str, data: dict):
    """analyze_file() 的结果字典 → 六态口径可吃的对象（status=done）。"""
    cutoffs = (data or {}).get("cutoffs") or {}
    meta = (data or {}).get("meta") or {}
    path = Path(filepath)
    return SimpleNamespace(
        filename=meta.get("filename") or path.name,
        stem=path.stem,
        filepath=str(filepath),
        score=_round((data or {}).get("score", 0.0), 1),
        cutoff_60db=_round(cutoffs.get("-60dB", 0.0), 1),
        dr=_round((data or {}).get("dr", 0.0), 1),
        is_fake=bool((data or {}).get("fake_lossless")),
        fake_reasons=list((data or {}).get("fake_reasons") or []),
        status=STATUS_DONE,
        error_message="",
        detail=data or {},
    )


def item_from_drm(filepath: str, info):
    """DRM 受保护文件 → 六态口径对象（status=drm，与 GUI / 旧 CLI 同口径）。"""
    from core.drm import channel_hint
    path = Path(filepath)
    ext = (getattr(info, "ext", "") or path.suffix).lstrip(".")
    reason = getattr(info, "reason", "") or "受 DRM 保护，未进入分析。"
    return SimpleNamespace(
        filename=path.name,
        stem=path.stem,
        filepath=str(path),
        score=0.0,
        cutoff_60db=0.0,
        dr=0.0,
        is_fake=False,
        fake_reasons=[],
        status=STATUS_DRM,
        error_message=reason,
        detail={
            "drm_reason": reason,
            "drm_hint": channel_hint(),
            "meta": {"filename": path.name, "format": ext.upper()},
        },
    )


def row_from_item(item, *, rel_path: str = "", size=None, mtime=None,
                  cached: bool = False, marks=None) -> dict:
    """ResultItem / SimpleNamespace → CLI 行字典。"""
    detail = getattr(item, "detail", None) or {}
    meta = detail.get("meta") or {}
    path = Path(item.filepath)
    label, tone = verdict_for(item)
    fmt = str(meta.get("format") or "").strip().upper() or \
        path.suffix.lstrip(".").upper()
    duration = meta.get("duration")
    return {
        "name": item.filename or path.name,
        "rel_path": rel_path,
        "path": str(item.filepath),
        "format": fmt,
        "sample_rate": meta.get("sample_rate") or None,
        "bit_depth": meta.get("bit_depth") or None,
        "duration_sec": _round(duration, 2) if duration not in (None, "") else None,
        "size": int(size) if size is not None else None,
        "mtime": float(mtime) if mtime is not None else None,
        "score": score_value(item),
        "verdict": verdict_key(item),
        "verdict_label": label,
        "tone": tone,
        "is_fake": bool(getattr(item, "is_fake", False)),
        "insufficient": bool(detail.get("insufficient")),
        "fake_reasons": list(getattr(item, "fake_reasons", None) or []),
        "cutoff_60db": _round(getattr(item, "cutoff_60db", 0.0), 1),
        "dr": _round(getattr(item, "dr", 0.0), 1),
        "upscale_hint": detail.get("upscale_hint") or "",
        "summary": verdict_summary(item),
        "error": getattr(item, "error_message", "") or "",
        "marks": list(marks or []),
        "cached": bool(cached),
    }


def row_from_db_row(root: str, db_row: dict, *, marks=None) -> dict:
    """tracks 表一行 → CLI 行字典（复用 core.incremental.item_from_cache）。"""
    from core.incremental import item_from_cache
    from core.library_db import to_abs
    rel_path = db_row.get("rel_path") or ""
    abs_path = to_abs(root, rel_path) if rel_path else ""
    item = item_from_cache(abs_path, db_row)
    return row_from_item(item, rel_path=rel_path, size=db_row.get("size"),
                         mtime=db_row.get("mtime"), cached=True, marks=marks)


def count_rows_by_verdict(rows) -> dict:
    """行字典 → 六态计数（键顺序与 core.verdicts.VERDICT_KEYS 一致）。"""
    from core.verdicts import VERDICT_KEYS
    counts = {key: 0 for key in VERDICT_KEYS}
    extra = {}
    for row in rows:
        key = row.get("verdict") or "unknown"
        if key in counts:
            counts[key] += 1
        else:
            extra[key] = extra.get(key, 0) + 1
    counts.update(extra)
    return counts