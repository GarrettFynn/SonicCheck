#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BL-008 六态契约共享 golden fixture（Step 1 起供 core / CLI / GUI / CSV / HTML 共用）。

两层素材，全部无外部依赖（不需要 ffmpeg、不触网、不读写真实曲库）：

1. ``build_items()``：``ResultItem`` 序列，覆盖
   - 六态主定义：true_lossless / suspected_upscale / fake_lossless /
     lossy_transcode / error / drm；
   - 三种过渡态：analyzing / pending / cancelled；
   - 关键优先级：``24bit 低 DR + 截止`` 同时出现 → fake_lossless（24bit/DR仅 优先）；
   - 未知状态字符串降级 → pending（与 v3.1.0 一致）。
   ``unknown`` 不是 ResultItem 可达态（只有未知标签映射），以 ``build_rows()``
   里的行字典覆盖。

2. ``build_library(root)``：在 ``root`` 下落一个确定性的最小曲库
   （假文件 + 直接写 ``.soniccheck/library.db``，固定 mtime / 零频谱），
   tracks 里有 5 条 done（true_lossless / fake_lossless / lossy_transcode /
   suspected_upscale / 24bit+截止双原因），磁盘另有 1 个 DRM 文件
   ``locked.m4p``（与 scan 同口径，不进 tracks，由 CLI 磁盘识别补行）。
   返回 ``info`` 字典带期望计数与排序后的 rel_path，供 CLI / CSV / HTML 断言。

口径提醒：两侧聚合只对 ``STATUS_DONE`` 的四态键成立——
``true_side`` = true_lossless + suspected_upscale；
``fake_side`` = fake_lossless + lossy_transcode；
error / drm / 过渡态 / unknown 不进任一组（不得写成 ``not is_fake``）。
"""

from __future__ import annotations

import os
from pathlib import Path

from core.verdicts import VERDICT_KEYS
from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED,
                                STATUS_DONE, STATUS_DRM, STATUS_ERROR,
                                STATUS_PENDING, ResultItem)

#: 期望的两侧聚合定义（独立于实现写死，作为 oracle；Step 1 起 core 须与之一致）
EXPECTED_GROUP_KEYS = {
    "true_side": ("true_lossless", "suspected_upscale"),
    "fake_side": ("fake_lossless", "lossy_transcode"),
}

#: 固定 mtime，保证行里的 mtime / size 可复现
FIXED_MTIME = 1700000000.0

#: tracks 里 5 条 done 素材（rel_path, 构造参数, 期望机器键）
#: metrics 字段按 core/analyzer.analyze_file() 的真实输出形状给出（CSV / HTML 复用）
DONE_SPECS = [
    ("01_true_lossless.flac", {
        "is_fake": False, "fake_reasons": [], "score": 98.0,
        "cutoff_60db": 22000.0, "dr": 20.0,
        "correlation": 0.412,
        "cutoffs": {"-40dB": 23000.0, "-60dB": 22000.0, "-80dB": 21500.0},
        "meta": {"filename": "01_true_lossless.flac", "format": "FLAC",
                 "codec": "flac", "bitrate": 0,
                 "sample_rate": 48000, "bit_depth": 16, "duration": 2.0},
    }, "true_lossless"),
    ("02_fake_lossless.flac", {
        "is_fake": True,
        "fake_reasons": ["24bit但DR仅3.2dB，疑似有损源升频"],
        "score": 40.0, "cutoff_60db": 21000.0, "dr": 3.2,
        "correlation": 0.933,
        "cutoffs": {"-40dB": 21500.0, "-60dB": 21000.0, "-80dB": 20500.0},
        "meta": {"filename": "02_fake_lossless.flac", "format": "FLAC",
                 "codec": "flac", "bitrate": 0,
                 "sample_rate": 48000, "bit_depth": 24, "duration": 2.0},
    }, "fake_lossless"),
    ("03_lossy_transcode.mp3", {
        "is_fake": True,
        "fake_reasons": ["-60dB截止仅 15000Hz"],
        "score": 55.0, "cutoff_60db": 15000.0, "dr": 8.0,
        "correlation": 0.875,
        "cutoffs": {"-40dB": 16000.0, "-60dB": 15000.0, "-80dB": 14500.0},
        "meta": {"filename": "03_lossy_transcode.mp3", "format": "MP3",
                 "codec": "mp3", "bitrate": 32000,
                 "sample_rate": 44100, "bit_depth": None, "duration": 2.0},
    }, "lossy_transcode"),
    ("04_suspected_upscale.flac", {
        "is_fake": False, "fake_reasons": [], "score": 70.0,
        "cutoff_60db": 18000.0, "dr": 12.0,
        "correlation": 0.510,
        "cutoffs": {"-40dB": 19000.0, "-60dB": 18000.0, "-80dB": 17500.0},
        "upscale_hint": "采样率 96k 但截止 18k",
        "meta": {"filename": "04_suspected_upscale.flac", "format": "FLAC",
                 "codec": "flac", "bitrate": 0,
                 "sample_rate": 96000, "bit_depth": 24, "duration": 2.0},
    }, "suspected_upscale"),
    # 24bit/DR仅 与 截止 同时出现 → 必须落 fake_lossless（24bit 优先于截止）
    ("06_priority_24bit_cutoff.flac", {
        "is_fake": True,
        "fake_reasons": ["24bit但DR仅3.2dB，疑似有损源升频",
                         "-60dB截止仅 15000Hz"],
        "score": 35.0, "cutoff_60db": 15000.0, "dr": 3.2,
        "correlation": 0.902,
        "cutoffs": {"-40dB": 16000.0, "-60dB": 15000.0, "-80dB": 14500.0},
        "meta": {"filename": "06_priority_24bit_cutoff.flac", "format": "FLAC",
                 "codec": "flac", "bitrate": 0,
                 "sample_rate": 48000, "bit_depth": 24, "duration": 2.0},
    }, "fake_lossless"),
]

#: 磁盘 DRM 文件（不进 tracks）
DRM_FILENAME = "locked.m4p"
DRM_BYTES = b"\x00\x00\x00\x18ftypM4P " + b"\x00" * 64

#: 非 done / 过渡态的 ResultItem 素材（name, kwargs, 期望机器键）
OTHER_ITEM_SPECS = [
    ("07_error.flac",
     {"status": STATUS_ERROR, "error_message": "boom"}, "error"),
    ("08_drm.m4p", {"status": STATUS_DRM}, "drm"),
    ("09_analyzing.flac", {"status": STATUS_ANALYZING}, "analyzing"),
    ("10_pending.flac", {"status": STATUS_PENDING}, "pending"),
    ("11_cancelled.flac", {"status": STATUS_CANCELLED}, "cancelled"),
    ("12_weird_status.flac", {"status": "weird"}, "pending"),
]


def _fake_file_bytes(name: str) -> bytes:
    """确定性假文件内容（长度随文件名固定，只用于 size 字段）。"""
    return (f"golden:{name}\n".encode("utf-8") * 8)


def _make_item(spec: dict) -> ResultItem:
    # detail 与 build_library() 的 metrics 同形（含 cutoffs/dr/correlation/
    # fake_lossless/fake_reasons/score），供 GUI CSV / HTML 导出回归直接使用。
    detail = {
        "meta": dict(spec["meta"]),
        "cutoffs": dict(spec["cutoffs"]),
        "dr": spec["dr"],
        "correlation": spec["correlation"],
        "fake_lossless": spec["is_fake"],
        "fake_reasons": list(spec["fake_reasons"]),
        "score": spec["score"],
    }
    if spec.get("upscale_hint"):
        detail["upscale_hint"] = spec["upscale_hint"]
    return ResultItem(
        filename=spec["meta"]["filename"],
        stem=Path(spec["meta"]["filename"]).stem,
        filepath="",  # 调用方按需填写；判定只看 status / is_fake / reasons / detail
        score=spec["score"],
        cutoff_60db=spec["cutoff_60db"],
        dr=spec["dr"],
        is_fake=spec["is_fake"],
        fake_reasons=list(spec["fake_reasons"]),
        status=STATUS_DONE,
        detail=detail,
    )


def build_items() -> list:
    """返回 ``[(name, ResultItem, expected_verdict_key), ...]``（覆盖六态 + 过渡态 + 优先级）。"""
    out = []
    for rel_path, spec, key in DONE_SPECS:
        out.append((rel_path, _make_item(spec), key))
    for name, kwargs, key in OTHER_ITEM_SPECS:
        out.append((name, ResultItem(filename=name, stem=Path(name).stem,
                                     filepath="", **kwargs), key))
    return out


def build_rows() -> list:
    """CLI 行字典素材：六态键（含 unknown）与过渡态各一行，供计数类断言。"""
    rows = [
        {"name": "r_true.flac", "rel_path": "r_true.flac",
         "verdict": "true_lossless"},
        {"name": "r_upscale.flac", "rel_path": "r_upscale.flac",
         "verdict": "suspected_upscale"},
        {"name": "r_fake.flac", "rel_path": "r_fake.flac",
         "verdict": "fake_lossless"},
        {"name": "r_lossy.mp3", "rel_path": "r_lossy.mp3",
         "verdict": "lossy_transcode"},
        {"name": "r_error.flac", "rel_path": "r_error.flac",
         "verdict": "error"},
        {"name": "r_drm.m4p", "rel_path": "r_drm.m4p", "verdict": "drm"},
        # unknown 不是 ResultItem 可达态：未知标签映射 / 外部行才会出现
        {"name": "r_unknown.flac", "rel_path": "r_unknown.flac",
         "verdict": "unknown"},
        {"name": "r_analyzing.flac", "rel_path": "r_analyzing.flac",
         "verdict": "analyzing"},
        {"name": "r_pending.flac", "rel_path": "r_pending.flac",
         "verdict": "pending"},
        {"name": "r_cancelled.flac", "rel_path": "r_cancelled.flac",
         "verdict": "cancelled"},
    ]
    return rows


#: build_rows() 的六态计数（固定键序；unknown / 过渡态只作为 extra 追加，另见下）
ROWS_SIX_COUNTS = {
    "true_lossless": 1, "lossy_transcode": 1, "suspected_upscale": 1,
    "fake_lossless": 1, "error": 1, "drm": 1,
}
#: build_rows() 的过渡态计数
ROWS_TRANSITIONAL_COUNTS = {"analyzing": 1, "pending": 1, "cancelled": 1}
#: build_rows() 的两侧聚合（error / drm / unknown / 过渡态不进任一组）
ROWS_GROUP_COUNTS = {"true_side": 2, "fake_side": 2}

#: build_library() 的期望值（CLI 可见行 = 5 条 done + 1 条 DRM 磁盘行）
LIB_VERDICT_COUNTS = {
    "true_lossless": 1, "lossy_transcode": 1, "suspected_upscale": 1,
    "fake_lossless": 2, "error": 0, "drm": 1,
}
LIB_GROUP_COUNTS = {"true_side": 2, "fake_side": 3}
LIB_REL_PATHS = sorted([s[0] for s in DONE_SPECS] + [DRM_FILENAME],
                       key=str.lower)


def build_library(root) -> dict:
    """在 ``root`` 落一个确定性最小曲库（无 ffmpeg），返回期望信息字典。"""
    from core.library_db import LibraryDB

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for rel_path, spec, _key in DONE_SPECS:
        path = root / rel_path
        path.write_bytes(_fake_file_bytes(rel_path))
        os.utime(path, (FIXED_MTIME, FIXED_MTIME))
    drm_path = root / DRM_FILENAME
    drm_path.write_bytes(DRM_BYTES)
    os.utime(drm_path, (FIXED_MTIME, FIXED_MTIME))

    db = LibraryDB(str(root)).open()
    try:
        for rel_path, spec, _key in DONE_SPECS:
            path = root / rel_path
            st = path.stat()
            metrics = {
                "meta": dict(spec["meta"]),
                "cutoffs": dict(spec["cutoffs"]),
                "dr": spec["dr"],
                "correlation": spec["correlation"],
                "fake_lossless": spec["is_fake"],
                "fake_reasons": list(spec["fake_reasons"]),
                "score": spec["score"],
            }
            if spec.get("upscale_hint"):
                metrics["upscale_hint"] = spec["upscale_hint"]
            db.upsert_track(
                rel_path=rel_path, size=int(st.st_size),
                mtime=round(float(FIXED_MTIME), 6), quick_hash="",
                engine_version=1, analyze_seconds=5,
                is_fake=spec["is_fake"], insufficient=False,
                score=spec["score"], fake_reasons=list(spec["fake_reasons"]),
                metrics=metrics, spectrum=b"")
    finally:
        db.close()
    return {
        "root": root,
        "done_specs": DONE_SPECS,
        "verdict_counts": dict(LIB_VERDICT_COUNTS),
        "verdict_group_counts": dict(LIB_GROUP_COUNTS),
        "rel_paths": list(LIB_REL_PATHS),
        "groups": {k: tuple(v) for k, v in EXPECTED_GROUP_KEYS.items()},
        "keys": tuple(VERDICT_KEYS),
    }


if __name__ == "__main__":  # 自检：只打印，不写盘
    from core import verdicts as cv
    for name, item, key in build_items():
        got = cv.verdict_key(item)
        assert got == key, f"{name}: got {got} want {key}"
    print(f"golden items ok: {len(build_items())}；groups(独立 oracle)={EXPECTED_GROUP_KEYS}")
