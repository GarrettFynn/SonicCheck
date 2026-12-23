#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P1 组件集（无内联样式，QSS 归口）。"""

from .badge import BADGE_TONES, Badge
from .card import Card
from .empty_state import EmptyState
from .icon_button import IconButton
from .motion import (MOTION_FAST_MS, MOTION_NORMAL_MS, animations_enabled,
                     fade_in)
from .score_bar import ScoreBar, paint_score_bar, tone_color, tone_for_score
from .segmented import SegmentedControl
from .sparkline import Sparkline, normalize_points, paint_sparkline
from .stat_card import StatCard
from .toast import Toast

__all__ = [
    "Card", "StatCard", "Badge", "BADGE_TONES", "ScoreBar", "paint_score_bar",
    "tone_color", "tone_for_score", "Sparkline", "paint_sparkline",
    "normalize_points", "EmptyState", "Toast", "IconButton",
    "SegmentedControl", "MOTION_FAST_MS", "MOTION_NORMAL_MS",
    "animations_enabled", "fade_in",
]