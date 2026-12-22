#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark Product 主题骨架（P0）。

入口：
    from widgets.theme import apply_theme   # main.load_stylesheet(app)
    from widgets.theme import color         # 自定义绘制控件取 QColor
    from widgets.theme import icon          # 线性 SVG 图标（按 token 着色）
"""

from .icons import icon, icon_names
from .palette import build_palette, color, semantic
from .qss import apply_theme, load_template, render_qss, template_path
from .tokens import (RADIUS, RADIUS_CARD, RADIUS_CONTROL, RADIUS_SMALL,
                     SPACING, SPACE_LG, SPACE_MD, SPACE_SM, SPACE_XL,
                     SPACE_XS, TOKENS)

__all__ = [
    "TOKENS", "SPACING", "SPACE_XS", "SPACE_SM", "SPACE_MD", "SPACE_LG",
    "SPACE_XL", "RADIUS", "RADIUS_CARD", "RADIUS_CONTROL", "RADIUS_SMALL",
    "color", "semantic", "build_palette", "render_qss", "apply_theme",
    "load_template", "template_path", "icon", "icon_names",
]