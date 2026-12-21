#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""频谱概要 PNG 渲染（v2.3.0 E1）

把曲库状态库里存的频谱概要（256 个 float32 dB 值，20Hz–24kHz 对数网格）
画成深色频谱图，供多模态 AI 裁决使用。纯标准库 zlib/struct 编码 PNG，
不引入新依赖；只负责可视化，不参与任何判定口径。

运行测试: python tests/test_ai_extra.py
"""

import math
import struct
import zlib

from core.analyzer import SPECTRUM_POINTS, decode_spectrum_summary, spectrum_grid

DB_MIN, DB_MAX = -100.0, 0.0
_BG = (14, 17, 24)
_GRID = (45, 52, 66)
_FILL = (12, 92, 132)
_TRACE = (0, 220, 255)
_CUTOFF = (255, 205, 40)   # -60dB 截止：黄
_CLIFF = (255, 70, 70)     # 断崖频率：红
# 复用 analyzer 的对数频率网格端点，保证与画图/判定口径一致
_GRID_EDGES = spectrum_grid(SPECTRUM_POINTS)
_F_MIN, _F_MAX = float(_GRID_EDGES[0]), float(_GRID_EDGES[-1])


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def _put_px(rows, width, height, x, y, rgb) -> None:
    if 0 <= x < width and 0 <= y < height:
        off = x * 3
        rows[y][off:off + 3] = bytes(rgb)


def _hline(rows, width, height, y, rgb) -> None:
    if 0 <= y < height:
        rows[y][:] = bytes(rgb) * width


def _vline(rows, width, height, x, rgb) -> None:
    if 0 <= x < width:
        pix = bytes(rgb)
        for y in range(height):
            off = x * 3
            rows[y][off:off + 3] = pix


def _freq_to_x(freq, width) -> int:
    try:
        f = float(freq or 0)
    except (TypeError, ValueError):
        return -1
    if f < _F_MIN or f > _F_MAX or width <= 1:
        return -1
    t = math.log10(f / _F_MIN) / math.log10(_F_MAX / _F_MIN)
    return int(round(max(0.0, min(1.0, t)) * (width - 1)))


def _db_to_y(db, height) -> int:
    v = max(DB_MIN, min(DB_MAX, float(db)))
    t = (DB_MAX - v) / (DB_MAX - DB_MIN)
    return int(round(t * (height - 1)))


def render_spectrum_png(spectrum_bytes: bytes, cliff_freq: float = 0.0,
                        cutoff_60db: float = 0.0,
                        width: int = 512, height: int = 256) -> bytes:
    """把频谱概要字节串渲染成 RGB PNG；空/坏数据也返回合法 PNG。"""
    width = max(8, int(width))
    height = max(8, int(height))
    rows = [bytearray(_BG) * width for _ in range(height)]

    # 1) 背景网格：横向 -100..0 dB 每 20dB；纵向 100Hz / 1kHz / 10kHz
    for db in (0, -20, -40, -60, -80, -100):
        _hline(rows, width, height, _db_to_y(db, height), _GRID)
    for f in (100.0, 1000.0, 10000.0):
        x = _freq_to_x(f, width)
        if x >= 0:
            _vline(rows, width, height, x, _GRID)

    # 2) 频谱曲线（阶梯填充 + 亮色描边）
    try:
        vals = decode_spectrum_summary(spectrum_bytes or b"")
    except (TypeError, ValueError):
        vals = decode_spectrum_summary(b"")
    n = len(vals)
    if n > 0:
        fill_off = bytes(_FILL)
        for x in range(width):
            t = x / (width - 1) if width > 1 else 0.0
            pos = t * (n - 1)
            i0 = int(pos)
            i1 = min(n - 1, i0 + 1)
            frac = pos - i0
            v = float(vals[i0]) * (1.0 - frac) + float(vals[i1]) * frac
            if not math.isfinite(v):
                v = DB_MIN
            y = _db_to_y(v, height)
            for yy in range(y, height):
                off = x * 3
                rows[yy][off:off + 3] = fill_off
            _put_px(rows, width, height, x, y, _TRACE)
            if y - 1 >= 0:
                _put_px(rows, width, height, x, y - 1, _TRACE)

    # 3) 标记线：-60dB 截止（黄）与断崖频率（红），画在曲线之上
    xc = _freq_to_x(cutoff_60db, width)
    if xc >= 0:
        _vline(rows, width, height, xc, _CUTOFF)
        if xc + 1 < width:
            _vline(rows, width, height, xc + 1, _CUTOFF)
    xf = _freq_to_x(cliff_freq, width)
    if xf >= 0:
        _vline(rows, width, height, xf, _CLIFF)
        if xf + 1 < width:
            _vline(rows, width, height, xf + 1, _CLIFF)

    # 4) 编码 PNG（RGB 8bit，无滤波）
    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw.extend(row)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + _chunk(b"IEND", b""))