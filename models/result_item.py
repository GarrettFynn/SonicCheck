#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据模型：单首歌曲的分析结果"""

from dataclasses import dataclass, field

STATUS_PENDING = "pending"
STATUS_ANALYZING = "analyzing"
STATUS_DONE = "done"
STATUS_ERROR = "error"
STATUS_CANCELLED = "cancelled"   # v2.0：扫描停止后的未完结行（数据层状态）
STATUS_DRM = "drm"               # v2.2.0 D：受 DRM 保护（不进入分析/评分）


@dataclass
class ResultItem:
    filename: str = ""          # 原文件名（含扩展名）
    stem: str = ""              # 无扩展名
    filepath: str = ""          # 完整路径（绝对路径）
    score: float = 0.0          # 综合评分 0-100
    cutoff_60db: float = 0.0    # -60dB 截止频率
    dr: float = 0.0             # 动态范围
    is_fake: bool = False       # 是否假无损
    fake_reasons: list = field(default_factory=list)  # 假无损原因列表
    status: str = STATUS_PENDING  # pending / analyzing / done / error
    error_message: str = ""     # status == error 时的失败原因
    detail: dict = field(default_factory=dict)  # 完整分析结果（M3 导出 CSV 用）
    # ---- v2.1 批 0：曲库状态库（core/library_db.py）相关 ----
    from_cache: bool = False    # 本行来自缓存复用（未重跑 ffmpeg）
    file_size: int = 0          # 分析/命中时的文件大小（缓存键）
    file_mtime: float = 0.0     # 分析/命中时的修改时间（缓存键）
    quick_hash: str = ""        # 前 1MB + 大小的摘要（mtime 变化时的二次确认）
