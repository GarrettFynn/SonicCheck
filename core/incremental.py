#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""增量扫描：决定一个文件要不要重跑 ffmpeg 分析（DEC-013 批 0）

判定顺序（先便宜后昂贵，宁可多算不可错用）：
1. 无缓存 → 分析
2. 判定口径版本（core.analyzer.ENGINE_VERSION）或分析时长变了 → 分析
   （缓存绑定分析参数，否则改设置后旧结论会以新设置的名义被复用）
3. 文件大小变了 → 分析
4. 大小与修改时间都一致 → 复用（零 IO，秒级）
5. 大小一致但修改时间变了 → 读前 1MB 算 quick_hash 二次确认：
   一致 → 复用并刷新 mtime（下载器/同步工具常无谓地改 mtime）；
   不一致 → 分析

复用命中时从 tracks 行重建 ResultItem——与新分析出的行完全同构，
下游（表格/详情/报告/去重/改名）无需知道它来自缓存。

core 模块保持 Qt-free。
"""

import hashlib
import json
import os
from pathlib import Path

import numpy as np

from core.analyzer import SPECTRUM_POINTS
from models.result_item import STATUS_DONE, ResultItem

HEAD_BYTES = 1 << 20      # quick_hash 只读前 1MB（万首库也不至于卡住）
# 修改时间比较容差：mtime 保留微秒（round 6 位），容差同步收紧。
# 早先 round 到毫秒 + 容差 1ms，会把「同一毫秒内改写、且大小不变」的
# 文件误判为缓存命中——下载器/同步工具批量改写时真实存在。
MTIME_TOL = 1e-6

DECISION_ANALYZE = "analyze"
DECISION_REUSE = "reuse"


def quick_hash(path: str, head_bytes: int = HEAD_BYTES) -> str:
    """前 head_bytes 字节 + 文件大小的 blake2b 摘要；读不到返回 ""。

    只用于「大小没变但 mtime 变了」的二次确认，不做全文件哈希——
    全量哈希的 IO 成本接近重新分析，得不偿失。
    """
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(head_bytes)
    except OSError:
        return ""
    h = hashlib.blake2b(digest_size=16)
    h.update(head)
    h.update(str(size).encode("ascii"))
    return h.hexdigest()


def decide(path: str, cached: dict, engine_version: int,
           analyze_seconds: int) -> tuple:
    """返回 (decision, why, patch)。

    decision：DECISION_ANALYZE / DECISION_REUSE
    why     ：人类可读原因（日志与报告用）
    patch   ：复用时需要回写库的字段（目前只有 mtime 刷新）
    """
    if not cached:
        return DECISION_ANALYZE, "未入库", {}
    if int(cached.get("engine_version", 0)) != int(engine_version):
        return DECISION_ANALYZE, "判定口径版本变化", {}
    if int(cached.get("analyze_seconds", 0)) != int(analyze_seconds):
        return DECISION_ANALYZE, "分析时长设置变化", {}
    try:
        st = os.stat(path)
    except OSError:
        return DECISION_ANALYZE, "文件不可访问", {}

    if int(st.st_size) != int(cached.get("size", -1)):
        return DECISION_ANALYZE, "文件大小变化", {}

    mtime = round(float(st.st_mtime), 6)
    if abs(mtime - float(cached.get("mtime", 0.0))) < MTIME_TOL:
        return DECISION_REUSE, "大小与修改时间命中", {}

    h = quick_hash(path)
    if h and h == (cached.get("quick_hash") or ""):
        return DECISION_REUSE, "内容哈希一致（仅修改时间变化）", {"mtime": mtime}
    return DECISION_ANALYZE, "内容哈希变化", {}


def cache_kwargs(result: dict) -> dict:
    """analyze_file() 的结果 → LibraryDB.upsert_track 的分析字段。

    metrics 去掉 spectrum（BINARY 单独存），其余原样 JSON 化。
    """
    metrics = {k: v for k, v in result.items() if k != "spectrum"}
    return {
        "is_fake": bool(result.get("fake_lossless")),
        "insufficient": bool(result.get("insufficient")),
        "score": float(result.get("score", 0.0)),
        "fake_reasons": list(result.get("fake_reasons") or []),
        "metrics": metrics,
        "spectrum": result.get("spectrum") or b"",
    }


def item_from_cache(abs_path: str, row: dict) -> ResultItem:
    """tracks 行 → ResultItem（与 ScanWorker 新分析出的行同构）。"""
    try:
        detail = json.loads(row.get("metrics") or "{}")
    except (TypeError, ValueError):
        detail = {}
    if not isinstance(detail, dict):
        detail = {}

    spectrum = row.get("spectrum")
    if not spectrum:
        # 历史/异常记录没有频谱：给一条零线，保证详情与报告的下游
        # 解码路径不因缺键而崩（宁可显示平线也不闪退）
        spectrum = np.zeros(SPECTRUM_POINTS, dtype=np.float32).tobytes()
    detail["spectrum"] = spectrum
    detail["filepath"] = abs_path
    detail.setdefault("score", float(row.get("score", 0.0)))

    meta = detail.get("meta") or {}
    cutoffs = detail.get("cutoffs") or {}
    p = Path(abs_path)
    try:
        reasons = json.loads(row.get("fake_reasons") or "[]")
    except (TypeError, ValueError):
        reasons = []
    return ResultItem(
        filename=meta.get("filename") or p.name,
        stem=p.stem,
        filepath=abs_path,
        score=round(float(row.get("score", 0.0)), 1),
        cutoff_60db=float(cutoffs.get("-60dB", 0.0) or 0.0),
        dr=round(float(detail.get("dr", 0.0) or 0.0), 1),
        is_fake=bool(row.get("is_fake")),
        fake_reasons=list(reasons),
        status=STATUS_DONE,
        detail=detail,
    )
