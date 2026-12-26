#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果判定展示口径（只影响绘制/展示，不改引擎判定与模型 DisplayRole）。

列表 delegate 与 Inspector 共用这里的 label/tone 映射，保证四类判定态
（真无损 / 疑似升频 / 假无损 / 有损转码）颜色一致。
"""

from pathlib import Path

from core.verdicts import (score_value, tone_for_item, verdict_for,
                           verdict_note, verdict_summary)
from models.result_item import ResultItem
from widgets.theme import color as token_color

TONE_TOKEN = {
    "ok": "sem_ok",
    "warn": "sem_warn",
    "bad": "sem_bad",
    "info": "sem_info",
    "neutral": "text_muted",
    "accent": "accent_text",
}

_BADGE_TOKEN = {
    "ok": ("sem_ok_soft_bg", "sem_ok_soft_border", "sem_ok"),
    "warn": ("sem_warn_soft_bg", "sem_warn_soft_border", "sem_warn"),
    "bad": ("sem_bad_soft_bg", "sem_bad_soft_border", "sem_bad"),
    "info": ("sem_info_soft_bg", "sem_info_soft_border", "sem_info"),
    "neutral": ("bg_raised", "line_border", "text_secondary"),
    "accent": ("accent_soft", "accent_border", "accent_text"),
}


def tone_token(tone: str) -> str:
    return TONE_TOKEN.get(str(tone or ""), "text_muted")


def tone_color(tone: str):
    return token_color(tone_token(tone))


def badge_colors(tone: str) -> tuple:
    """返回 (背景 QColor, 边框 QColor, 前景 QColor)。"""
    bg, border, fg = _BADGE_TOKEN.get(str(tone or ""),
                                      _BADGE_TOKEN["neutral"])
    return token_color(bg), token_color(border), token_color(fg)


# verdict_for / tone_for_item / score_value 的单一实现在 core/verdicts.py（BL-001）；
# 本模块从那里再导出，导入路径与行为不变。


def item_subtitle(item: ResultItem) -> str:
    """文件名下方的一行元数据：歌手 · 专辑 · 格式/位深/采样率 · 缓存。"""
    meta = (item.detail or {}).get("meta") or {}
    bits = []
    artist = str(meta.get("artist") or "").strip()
    album = str(meta.get("album") or "").strip()
    if artist:
        bits.append(artist)
    if album:
        bits.append(album)
    ext = Path(item.filename or item.filepath or "").suffix.lstrip(".").upper()
    fmt = str(meta.get("format") or ext or "").strip().upper()
    sr = meta.get("sample_rate") or 0
    bd = meta.get("bit_depth") or 0
    if fmt:
        try:
            if sr and bd:
                bits.append(f"{fmt} {int(bd)}/{float(sr) / 1000:g}")
            elif sr:
                bits.append(f"{fmt} {float(sr) / 1000:g}k")
            elif bd:
                bits.append(f"{fmt} {int(bd)}bit")
            else:
                bits.append(fmt)
        except (TypeError, ValueError):
            bits.append(fmt)
    if item.from_cache:
        bits.append("缓存")
    return " · ".join(bits)


def format_text(item: ResultItem) -> str:
    meta = (item.detail or {}).get("meta") or {}
    ext = Path(item.filename or item.filepath or "").suffix.lstrip(".").upper()
    fmt = str(meta.get("format") or ext or "—").strip().upper()
    sr = meta.get("sample_rate") or 0
    bd = meta.get("bit_depth") or 0
    try:
        if sr and bd:
            return f"{fmt} {int(bd)}/{float(sr) / 1000:g}"
        if sr:
            return f"{fmt} {float(sr) / 1000:g}k"
        if bd:
            return f"{fmt} {int(bd)}bit"
    except (TypeError, ValueError):
        pass
    return fmt


def duration_text(item: ResultItem) -> str:
    meta = (item.detail or {}).get("meta") or {}
    try:
        dur = float(meta.get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    if dur <= 0:
        return ""
    total = int(round(dur))
    return f"{total // 60}:{total % 60:02d}"


# verdict_summary / verdict_note 的单一实现在 core/verdicts.py（BL-001）；
# 本模块从那里再导出，导入路径与行为不变。


def mark_summary(rows) -> tuple[str, str]:
    """标记列表 → (展示文本, tone)；与 ResultTableModel 的显示逻辑一致。"""
    rows = list(rows or [])
    if not rows:
        return "", "neutral"
    pending = [r for r in rows if r.get("status") == "pending"]
    labels: list = []
    for r in (pending or rows):
        lb = r.get("kind_label") or r.get("kind", "")
        if lb and lb not in labels:
            labels.append(lb)
    text = " · ".join(labels)
    if not pending:
        text = f"{text}（已处理）"
    top_rank = {"high": 3, "medium": 2, "low": 1}
    top = max((top_rank.get(r.get("severity"), 0) for r in rows), default=0)
    tone = "bad" if top == 3 else ("warn" if top == 2 else
                                   ("info" if top == 1 else "neutral"))
    return text, tone