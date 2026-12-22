#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果判定展示口径（只影响绘制/展示，不改引擎判定与模型 DisplayRole）。

列表 delegate 与 Inspector 共用这里的 label/tone 映射，保证四类判定态
（真无损 / 疑似升频 / 假无损 / 有损转码）颜色一致。
"""

from pathlib import Path

from models.result_item import STATUS_DONE, ResultItem
from widgets.result_model import StatusKind, kind_of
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


def verdict_for(item: ResultItem) -> tuple[str, str]:
    """返回 (展示标签, tone)。tone ∈ ok/warn/bad/info/neutral。"""
    kind = kind_of(item)
    if kind is StatusKind.ERROR:
        return "失败", "bad"
    if kind is StatusKind.DRM:
        return "DRM 保护", "warn"
    if kind is StatusKind.ANALYZING:
        return "分析中", "info"
    if kind is StatusKind.PENDING:
        return "等待", "neutral"
    if kind is StatusKind.CANCELLED:
        return "已取消", "neutral"
    if kind is StatusKind.TRUE:
        detail = item.detail or {}
        if detail.get("upscale_hint"):
            return "疑似升频", "warn"
        return "真无损", "ok"
    if kind is StatusKind.FAKE:
        reasons = " ".join(str(x) for x in (item.fake_reasons or []))
        # 24bit 低 DR 归为「假无损」；频谱截止/断崖归为「有损转码」
        if "24bit" in reasons or "DR仅" in reasons:
            return "假无损", "bad"
        if "截止" in reasons or "截断" in reasons:
            return "有损转码", "bad"
        return "假无损", "bad"
    return "未知", "neutral"


def tone_for_item(item: ResultItem) -> str:
    return verdict_for(item)[1]


def score_value(item: ResultItem):
    """列表/Inspector 展示的评分值；未完成/数据不足返回 None。"""
    if item.status != STATUS_DONE:
        return None
    if (item.detail or {}).get("insufficient"):
        return None
    try:
        score = float(item.score or 0.0)
    except (TypeError, ValueError):
        return None
    if score <= 0:
        return None
    return max(0.0, min(100.0, score))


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


def verdict_summary(item: ResultItem) -> str:
    label, _tone = verdict_for(item)
    detail = item.detail or {}
    if item.status != STATUS_DONE:
        if item.status == "error":
            msg = " ".join(str(item.error_message or "").split())
            if not msg:
                return "分析失败，请检查文件是否损坏。"
            return msg if len(msg) <= 72 else msg[:72].rstrip() + "…"
        if item.status == "drm":
            hint = detail.get("drm_hint", "")
            base = item.error_message or "受 DRM 保护，未进入分析。"
            return (base + (" " + hint if hint else ""))[:96]
        if item.status == "analyzing":
            return "正在分析频谱与动态范围，稍候查看结果。"
        if item.status == "cancelled":
            return "扫描已取消，该曲目未完成分析。"
        return "等待分析。"
    if detail.get("insufficient"):
        return "数据不足（静音或过短），未参与真假判定。"
    if label == "疑似升频":
        return detail.get("upscale_hint") or "采样率/位深与有效带宽不匹配。"
    if label in ("有损转码", "假无损"):
        reasons = list(item.fake_reasons or [])
        if reasons:
            return "；".join(reasons) + "。"
        return "频谱特征与无损文件不符，建议复核。"
    cutoffs = detail.get("cutoffs") or {}
    try:
        cutoff = float(cutoffs.get("-60dB", item.cutoff_60db) or 0)
    except (TypeError, ValueError):
        cutoff = 0.0
    try:
        dr = float(detail.get("dr", item.dr) or 0)
    except (TypeError, ValueError):
        dr = 0.0
    if cutoff > 0:
        return f"频谱延伸至 {cutoff / 1000:.1f} kHz，未见有损截断；动态范围 DR {dr:.1f}。"
    return f"未发现截断或转码痕迹；动态范围 DR {dr:.1f}。"


def verdict_note(item: ResultItem) -> tuple[str, str]:
    """Inspector 提示卡（图标, 文本）；只复述已有证据，不新增结论。"""
    label, tone = verdict_for(item)
    detail = item.detail or {}
    if item.status == "error":
        return "alert", item.error_message or "分析失败，请检查文件是否损坏。"
    if item.status == "drm":
        hint = detail.get("drm_hint", "")
        base = item.error_message or "受 DRM 保护，未进入分析。"
        return "shield", base + (" " + hint if hint else "")
    if item.status == "analyzing":
        return "clock", "正在分析中，结果回填后自动刷新。"
    if item.status in ("pending", "cancelled"):
        return "clock", "等待扫描完成；已取消的行不会参与汇总统计。"
    if detail.get("insufficient"):
        return "alert", "数据不足（静音或过短），未参与真假判定。"
    if tone == "warn" and label == "疑似升频":
        return "alert", detail.get("upscale_hint") or "疑似升频提示，具体以完整详情为准。"
    if tone == "bad":
        reasons = list(item.fake_reasons or [])
        if reasons:
            return "alert", "；".join(reasons)
        return "alert", "频谱特征与无损文件不符。"
    return "check", "频谱连续性正常，未发现截断或转码痕迹。"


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