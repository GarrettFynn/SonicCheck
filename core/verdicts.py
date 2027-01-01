#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""六态判定口径的 Qt-free 单一实现（BL-001 / DEP-01，v3.2.0）。

只依赖标准库与 `models.result_item` 的状态常量，**不 import PyQt6 / widgets**，
因此 `cli/` 与 `core/` 其他模块可以直接复用。`widgets/result_style.py` 与
`widgets/result_model.py` 从这里再导出同名符号，GUI 侧导入路径、文案与行为不变。

三层口径（详见 `docs/design/VERDICT_STATES.md`）：

1. 引擎层 `is_fake` 二态 —— `core/analyzer.py`，冻结区（DEC-001），本模块只读；
2. 模型层 `StatusKind` 七值 —— `kind_of()`；
3. 展示层 `verdict_for()` 六态（外加 3 个过渡态）—— 标签与 tone。

机器可读键（`verdict_key()` / `VERDICT_KEY_BY_LABEL` / `verdict_counts()`）是
v3.2.0 为 CLI 与导出新增的稳定标识，**不改变**任何 GUI 文案与二态契约。
"""

from enum import Enum

from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED, STATUS_DONE,
                                STATUS_DRM, STATUS_ERROR, STATUS_PENDING)

__all__ = [
    "StatusKind", "kind_of", "verdict_for", "tone_for_item", "score_value",
    "verdict_summary", "verdict_note",
    "VERDICT_KEY_BY_LABEL", "VERDICT_LABEL_BY_KEY", "VERDICT_KEYS",
    "TRANSITIONAL_KEYS", "ALL_VERDICT_KEYS", "verdict_key", "verdict_counts",
    "VERDICT_GROUPS", "VERDICT_GROUP_KEYS", "verdict_group_of",
    "verdict_group_counts", "VERDICT_SORT_KEYS", "VERDICT_SORT_RANK",
    "verdict_sort_rank", "verdict_matches_filter",
    "VERDICT_GROUP_LABELS", "VERDICT_KEY_FILTER_LABELS",
]


class StatusKind(Enum):
    """模型层状态种类（7 值）：4 个结果轴 + 3 个过渡态。"""

    TRUE = "true"
    FAKE = "fake"
    ERROR = "error"
    ANALYZING = "analyzing"
    PENDING = "pending"
    CANCELLED = "cancelled"
    DRM = "drm"


def kind_of(item) -> StatusKind:
    """ResultItem → StatusKind；未知 status 落 PENDING（与 v3.1.0 一致）。"""
    if item.status == STATUS_DONE:
        return StatusKind.FAKE if item.is_fake else StatusKind.TRUE
    if item.status == STATUS_ERROR:
        return StatusKind.ERROR
    if item.status == STATUS_ANALYZING:
        return StatusKind.ANALYZING
    if item.status == STATUS_CANCELLED:
        return StatusKind.CANCELLED
    if item.status == STATUS_DRM:
        return StatusKind.DRM
    return StatusKind.PENDING


def verdict_for(item) -> tuple[str, str]:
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


def tone_for_item(item) -> str:
    return verdict_for(item)[1]


def score_value(item):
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


def verdict_summary(item) -> str:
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


def verdict_note(item) -> tuple[str, str]:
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


# --------------------------------------------------------------------------
# 机器可读键（v3.2.0 新增；CLI / 导出用，GUI 不受影响）
# --------------------------------------------------------------------------

#: 展示标签 → 稳定键。键名与计划书 §6.1 的 `verdict_counts` 示例一致。
VERDICT_KEY_BY_LABEL = {
    "真无损": "true_lossless",
    "疑似升频": "suspected_upscale",
    "假无损": "fake_lossless",
    "有损转码": "lossy_transcode",
    "失败": "error",
    "DRM 保护": "drm",
    "分析中": "analyzing",
    "等待": "pending",
    "已取消": "cancelled",
    "未知": "unknown",
}

#: 稳定键 → 展示标签（`VERDICT_KEY_BY_LABEL` 的逆映射）。
VERDICT_LABEL_BY_KEY = {v: k for k, v in VERDICT_KEY_BY_LABEL.items()}

#: 六态（结果轴）键，顺序固定：计数与输出按此顺序。
VERDICT_KEYS = ("true_lossless", "suspected_upscale", "fake_lossless",
                "lossy_transcode", "error", "drm")

#: 过渡态键（扫描进行中 / 未扫描 / 已取消），不计入六态分布。
TRANSITIONAL_KEYS = ("analyzing", "pending", "cancelled")

#: 全部合法键（含兜底 `unknown`）。
ALL_VERDICT_KEYS = VERDICT_KEYS + TRANSITIONAL_KEYS + ("unknown",)


def verdict_key(item) -> str:
    """ResultItem → 机器可读键；标签不在映射里时返回 `unknown`。"""
    label, _tone = verdict_for(item)
    return VERDICT_KEY_BY_LABEL.get(label, "unknown")


def verdict_counts(items, *, include_transitional: bool = False) -> dict:
    """统计六态（可选含过渡态）数量。

    - 返回的键顺序固定：先 `VERDICT_KEYS`，`include_transitional=True` 时再接
      `TRANSITIONAL_KEYS`；未出现的键也保留为 0，方便 AI 直接读。
    - `include_transitional=False`（默认）时，过渡态行**不计入任何键**；需要
      完整覆盖时传 `include_transitional=True`。
    - 只有真的出现「未知」标签时才追加 `unknown` 键。
    """
    keys = list(VERDICT_KEYS)
    if include_transitional:
        keys += list(TRANSITIONAL_KEYS)
    counts = {k: 0 for k in keys}
    unknown = 0
    for it in items or ():
        key = verdict_key(it)
        if key in counts:
            counts[key] += 1
        elif key == "unknown":
            unknown += 1
    if unknown:
        counts["unknown"] = unknown
    return counts


# --------------------------------------------------------------------------
# 两侧聚合组（BL-008 Step 1；只对 STATUS_DONE 的四态键成立）
# --------------------------------------------------------------------------

#: 两侧聚合组名，顺序固定：true_side → fake_side。
VERDICT_GROUPS = ("true_side", "fake_side")

#: 聚合组 → 所属六态键（仅 done 四态：error / drm / 过渡态 / unknown 不在任一组）。
VERDICT_GROUP_KEYS = {
    "true_side": ("true_lossless", "suspected_upscale"),
    "fake_side": ("fake_lossless", "lossy_transcode"),
}


def verdict_group_of(key: str) -> str:
    """六态机器键 → 聚合组名 ``true_side`` / ``fake_side``；其余返回 ``""``。

    只认 done 四态键：``error`` / ``drm`` / 过渡态 / ``unknown`` 都不属于任一组
    （**不是** ``not is_fake``：DRM / 未完成行不能落进 true_side）。
    """
    for group, keys in VERDICT_GROUP_KEYS.items():
        if key in keys:
            return group
    return ""


def verdict_group_counts(counts: dict) -> dict:
    """六态计数字典 → 两侧聚合计数（键序固定 true_side → fake_side）。

    与 ``verdict_counts`` 同源：``true_side`` = true_lossless + suspected_upscale；
    ``fake_side`` = fake_lossless + lossy_transcode；error / drm / unknown /
    过渡态不进两组；缺失键按 0 计。
    """
    counts = counts or {}
    return {
        group: sum(int(counts.get(k, 0) or 0) for k in keys)
        for group, keys in VERDICT_GROUP_KEYS.items()
    }


# --------------------------------------------------------------------------
# 共享筛选谓词与稳定排序（BL-008 Step 2；GUI 表格 / 导出范围用）
# --------------------------------------------------------------------------

#: 六态展示/排序固定序：六态六键 → 过渡态三键 → 兜底 unknown。
VERDICT_SORT_KEYS = VERDICT_KEYS + TRANSITIONAL_KEYS + ("unknown",)

#: 键 → 稳定排序位次（越小越靠前）。
VERDICT_SORT_RANK = {key: idx for idx, key in enumerate(VERDICT_SORT_KEYS)}


def verdict_sort_rank(item) -> int:
    """ResultItem → 稳定六态排序位次；过渡态排在六态之后，unknown 最后。"""
    return VERDICT_SORT_RANK.get(verdict_key(item), len(VERDICT_SORT_KEYS))


def verdict_matches_filter(item, spec: str) -> bool:
    """共享筛选谓词：``spec`` 为两侧组名或六态键。

    - 组名 ``true_side`` / ``fake_side``：按 ``verdict_key(item)`` 命中对应
      done 四态键；DRM / error / 过渡态 / unknown 不属于任一组（**不是**
      ``not is_fake``）。
    - 六态键（含 error / drm）：按 ``verdict_key(item) == spec`` 精确匹配。
    """
    key = verdict_key(item)
    if spec in VERDICT_GROUP_KEYS:
        return key in VERDICT_GROUP_KEYS[spec]
    return key == spec


#: 两侧聚合筛选入口的显示文案（BL-008 Step 2，表格与导出范围共用）。
VERDICT_GROUP_LABELS = {
    "true_side": "真无损侧（含疑似升频）",
    "fake_side": "假无损侧（含有损转码）",
}

#: 四个精确筛选入口（显示文案, 六态键），表格与导出范围共用。
VERDICT_KEY_FILTER_LABELS = (
    ("true_lossless", "严格真无损"),
    ("suspected_upscale", "疑似升频"),
    ("fake_lossless", "假无损（狭义）"),
    ("lossy_transcode", "有损转码"),
)
