#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""线性 SVG 图标（resources/icons/*.svg）→ 可按 token 着色的 QIcon。

Qt 的 QSvgRenderer 不支持 CSS currentColor，这里读取 SVG 文本，把
currentColor 替换为目标颜色后离屏渲染为 pixmap 并缓存。
图标来源与许可证见 resources/icons/ATTRIBUTION.md 与 LICENSE。
"""

import sys
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from .tokens import ICON_SIZE, TOKENS


def _icons_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else Path(__file__).resolve().parents[2]
    return root / "resources" / "icons"


def icon_names() -> list[str]:
    d = _icons_dir()
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.glob("*.svg"))


def _resolve_color(color_token: str) -> str:
    if color_token.startswith("#"):
        return color_token
    return TOKENS[color_token]


@lru_cache(maxsize=256)
def _render_icon(name: str, color_hex: str, size: int, dpr: int) -> QIcon:
    path = _icons_dir() / f"{name}.svg"
    if not path.is_file():
        raise KeyError(f"未知图标: {name}")
    svg = path.read_text(encoding="utf-8").replace("currentColor", color_hex)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = QPixmap(QSize(size * dpr, size * dpr))
    px.fill(Qt.GlobalColor.transparent)
    px.setDevicePixelRatio(float(dpr))
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return QIcon(px)


def icon(name: str, color_token: str = "text_secondary",
         size: int = ICON_SIZE) -> QIcon:
    """取着色图标；color_token 可为 token 名或 #RRGGBB 字面量。"""
    return _render_icon(name, _resolve_color(color_token), int(size), 2)