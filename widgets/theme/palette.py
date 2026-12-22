#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""token → Qt 颜色 / 调色板。"""

from PyQt6.QtGui import QColor, QPalette

from . import tokens


def color(token: str, alpha: int | None = None) -> QColor:
    """按 token 名取 QColor；`token` 也接受 `#RRGGBB` 字面量。"""
    value = tokens.TOKENS.get(token, token)
    c = QColor(value)
    if not c.isValid():
        raise ValueError(f"未知颜色 token: {token!r}")
    if alpha is not None:
        c.setAlpha(int(alpha))
    return c


def semantic(kind: str) -> QColor:
    """ok / warn / bad / info / muted → 语义 QColor。"""
    return color(tokens.COLOR_TOKENS[kind])


def build_palette() -> QPalette:
    """深色调色板：兜底原生控件与占位符文字，和 QSS 同源。"""
    p = QPalette()
    role = QPalette.ColorRole
    p.setColor(role.Window, color("bg_base"))
    p.setColor(role.WindowText, color("text_primary"))
    p.setColor(role.Base, color("bg_inset"))
    p.setColor(role.AlternateBase, color("bg_card"))
    p.setColor(role.Text, color("text_primary"))
    p.setColor(role.Button, color("bg_raised"))
    p.setColor(role.ButtonText, color("text_primary"))
    p.setColor(role.BrightText, color("text_on_accent"))
    p.setColor(role.Highlight, color("accent_start"))
    p.setColor(role.HighlightedText, color("text_on_accent"))
    p.setColor(role.ToolTipBase, color("bg_card"))
    p.setColor(role.ToolTipText, color("text_primary"))
    p.setColor(role.Link, color("accent_text"))
    p.setColor(role.LinkVisited, color("accent_text"))
    for r in (role.WindowText, role.Text, role.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, r, color("text_disabled"))
    try:
        p.setColor(role.PlaceholderText, color("text_muted"))
    except AttributeError:  # Qt < 5.12
        pass
    return p