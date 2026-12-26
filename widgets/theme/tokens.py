#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark Product 设计 token —— 纯数据，无 Qt 依赖。

单源：QSS 模板（resources/theme/dark.qss.tpl）用 $token 占位；自定义
绘制的控件（频谱、表格前景色等）用 widgets.theme.color(token) 取
QColor。改主题只改本文件与模板，运行时内存渲染，不落盘 resources/。

色值口径沿用任务书「设计 Token」表与视觉原型 #modern。
"""

# ---- 表面 / Surfaces（从深到浅）----
BG_BASE = "#0B0C0F"       # 窗口底
BG_SIDEBAR = "#0E0F13"    # 侧栏 / 顶栏
BG_CARD = "#111318"       # 卡片 / 对话框内容区
BG_INSET = "#0D0F13"      # 内嵌区块（频谱底、输入框、日志）
BG_RAISED = "#13151A"     # 按钮 / 悬停底
BG_HOVER = "#1A1D24"      # 悬停
BG_ACTIVE = "#1D2028"     # 按下 / 激活
BG_SELECTED = "#222533"   # 列表 / 表格选中行
ACCENT_SOFT = "#23243F"   # 强调色选中底

# ---- 线条 / Lines ----
LINE_BORDER = "#262932"        # 卡片 / 控件边框（白 6.5–9% 合成）
LINE_BORDER_STRONG = "#343846"  # 悬停边框
LINE_DIVIDER = "#1D2028"       # 分隔线 / 网格线
ACCENT_BORDER = "#3A3E5C"      # 主按钮 / 默认按钮边框

# ---- 文字 / Text ----
TEXT_PRIMARY = "#E6E7EA"    # 正文（对卡片 15.0:1）
TEXT_SECONDARY = "#9CA0AB"  # 次要文字（对卡片 7.1:1）
TEXT_MUTED = "#8A8FA1"      # 弱提示 / 占位符（v3.1.1 BL-009：对卡片 5.77:1、选中行 4.73:1）
TEXT_DISABLED = "#555A69"
TEXT_ON_ACCENT = "#FFFFFF"

# ---- 强调 / Accent ----
ACCENT_START = "#8B6CFF"    # 靛紫
ACCENT_END = "#4C8EFF"      # 亮蓝
ACCENT_HOVER_START = "#9B80FF"
ACCENT_HOVER_END = "#6AA0FF"
ACCENT_PRESSED_START = "#7B5CF0"
ACCENT_PRESSED_END = "#3F7EEF"
ACCENT_TEXT = "#A99BFF"

# ---- 主按钮（白字）专用渐变 ----
# v3.1.1 BL-009：全局 accent 渐变上白字只有 3.17–3.69:1，低于 4.5:1。
# 主按钮改用同色系更深一档的渐变，白字对两端均 ≥ 4.5:1；全局 accent
# （边框 / 进度条 / 选中描边）保持不变。
BTN_PRIMARY_START = "#6F52E0"          # 白字 5.30:1
BTN_PRIMARY_END = "#3570E0"            # 白字 4.62:1
BTN_PRIMARY_HOVER_START = "#7858E4"    # 白字 4.87:1
BTN_PRIMARY_HOVER_END = "#3871E2"      # 白字 4.54:1
BTN_PRIMARY_PRESSED_START = "#5F4BCE"  # 白字 6.21:1
BTN_PRIMARY_PRESSED_END = "#2A62D0"    # 白字 5.59:1

# ---- 语义 / Semantic（只给判定与状态用；对卡片 ≥ 3:1）----
SEM_OK = "#34D399"      # 通过（对卡片 9.7:1）
SEM_WARN = "#FBBF24"    # 存疑（对卡片 11.1:1）
SEM_BAD = "#F87171"     # 异常（对卡片 6.7:1）
SEM_INFO = "#4C8EFF"
WARN_SOFT_BG = "#2A2414"
WARN_SOFT_BORDER = "#5B4A1F"
# P1：Badge / 语义轻底色（表面混合色，文字仍用上面的语义色）
SEM_OK_SOFT_BG = "#14312A"
SEM_OK_SOFT_BORDER = "#1F5747"
SEM_BAD_SOFT_BG = "#331C20"
SEM_BAD_SOFT_BORDER = "#5C2C31"
SEM_WARN_SOFT_BG = "#322A15"
SEM_WARN_SOFT_BORDER = "#60501F"
SEM_INFO_SOFT_BG = "#15243D"
SEM_INFO_SOFT_BORDER = "#284575"

# ---- 频谱绘制 ----
SPECTRUM_BG = "#0D0F13"
SPECTRUM_CURVE = "#8B6CFF"
SPECTRUM_CURVE2 = "#56B8FF"
SPECTRUM_GRID = "#232630"
SPECTRUM_TEXT = "#8B91A1"
SPECTRUM_CLIFF = "#F87171"
SPECTRUM_CUTOFF = "#FBBF24"

# ---- 滚动条 ----
SCROLL_HANDLE = "#2E323D"
SCROLL_HANDLE_HOVER = "#3D4250"

# ---- 间距（4px 基准）----
SPACING = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
SPACE_XS = SPACING["xs"]
SPACE_SM = SPACING["sm"]
SPACE_MD = SPACING["md"]
SPACE_LG = SPACING["lg"]
SPACE_XL = SPACING["xl"]

# ---- 圆角（px）----
RADIUS = {"card": 12, "control": 8, "small": 6, "pill": 999}
RADIUS_CARD = RADIUS["card"]
RADIUS_CONTROL = RADIUS["control"]
RADIUS_SMALL = RADIUS["small"]

# ---- 字体 ----
FONT_FAMILY = ('"Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", '
               '"Microsoft YaHei", "Segoe UI Symbol", sans-serif')
FONT_MONO = '"Bahnschrift", "Cascadia Mono", "Consolas", monospace'
FONT_SIZE_BODY = "13px"
FONT_SIZE_SECONDARY = "12px"
FONT_SIZE_SMALL = "11px"
FONT_SIZE_TITLE = "15px"
FONT_SIZE_H1 = "20px"
FONT_WEIGHT_SEMIBOLD = "600"

# ---- 动效（QSS 不支持 transition，给 P1 动画用）----
MOTION_FAST = "120ms"
MOTION_NORMAL = "180ms"

ICON_SIZE = 16

# QSS 模板占位符 → 值（string.Template 用 $key 引用）
TOKENS = {
    "bg_base": BG_BASE,
    "bg_sidebar": BG_SIDEBAR,
    "bg_card": BG_CARD,
    "bg_inset": BG_INSET,
    "bg_raised": BG_RAISED,
    "bg_hover": BG_HOVER,
    "bg_active": BG_ACTIVE,
    "bg_selected": BG_SELECTED,
    "accent_soft": ACCENT_SOFT,
    "line_border": LINE_BORDER,
    "line_border_strong": LINE_BORDER_STRONG,
    "line_divider": LINE_DIVIDER,
    "accent_border": ACCENT_BORDER,
    "text_primary": TEXT_PRIMARY,
    "text_secondary": TEXT_SECONDARY,
    "text_muted": TEXT_MUTED,
    "text_disabled": TEXT_DISABLED,
    "text_on_accent": TEXT_ON_ACCENT,
    "accent_start": ACCENT_START,
    "accent_end": ACCENT_END,
    "accent_hover_start": ACCENT_HOVER_START,
    "accent_hover_end": ACCENT_HOVER_END,
    "accent_pressed_start": ACCENT_PRESSED_START,
    "accent_pressed_end": ACCENT_PRESSED_END,
    "accent_text": ACCENT_TEXT,
    "btn_primary_start": BTN_PRIMARY_START,
    "btn_primary_end": BTN_PRIMARY_END,
    "btn_primary_hover_start": BTN_PRIMARY_HOVER_START,
    "btn_primary_hover_end": BTN_PRIMARY_HOVER_END,
    "btn_primary_pressed_start": BTN_PRIMARY_PRESSED_START,
    "btn_primary_pressed_end": BTN_PRIMARY_PRESSED_END,
    "sem_ok": SEM_OK,
    "sem_warn": SEM_WARN,
    "sem_bad": SEM_BAD,
    "sem_info": SEM_INFO,
    "warn_soft_bg": WARN_SOFT_BG,
    "warn_soft_border": WARN_SOFT_BORDER,
    "sem_ok_soft_bg": SEM_OK_SOFT_BG,
    "sem_ok_soft_border": SEM_OK_SOFT_BORDER,
    "sem_bad_soft_bg": SEM_BAD_SOFT_BG,
    "sem_bad_soft_border": SEM_BAD_SOFT_BORDER,
    "sem_warn_soft_bg": SEM_WARN_SOFT_BG,
    "sem_warn_soft_border": SEM_WARN_SOFT_BORDER,
    "sem_info_soft_bg": SEM_INFO_SOFT_BG,
    "sem_info_soft_border": SEM_INFO_SOFT_BORDER,
    "spectrum_bg": SPECTRUM_BG,
    "spectrum_curve": SPECTRUM_CURVE,
    "spectrum_curve2": SPECTRUM_CURVE2,
    "spectrum_grid": SPECTRUM_GRID,
    "spectrum_text": SPECTRUM_TEXT,
    "spectrum_cliff": SPECTRUM_CLIFF,
    "spectrum_cutoff": SPECTRUM_CUTOFF,
    "scroll_handle": SCROLL_HANDLE,
    "scroll_handle_hover": SCROLL_HANDLE_HOVER,
    "space_1": "4px",
    "space_2": "8px",
    "space_3": "12px",
    "space_4": "16px",
    "space_6": "24px",
    "radius_card": "12px",
    "radius_control": "8px",
    "radius_small": "6px",
    "radius_pill": "999px",
    "font_family": FONT_FAMILY,
    "font_mono": FONT_MONO,
    "font_size_body": FONT_SIZE_BODY,
    "font_size_secondary": FONT_SIZE_SECONDARY,
    "font_size_small": FONT_SIZE_SMALL,
    "font_size_title": FONT_SIZE_TITLE,
    "font_size_h1": FONT_SIZE_H1,
    "font_weight_semibold": FONT_WEIGHT_SEMIBOLD,
    "motion_fast": MOTION_FAST,
    "motion_normal": MOTION_NORMAL,
}

# 判定 / 标记语义色（表格 ForegroundRole、频谱、日志等共用）
COLOR_TOKENS = {
    "ok": SEM_OK,
    "warn": SEM_WARN,
    "bad": SEM_BAD,
    "info": SEM_INFO,
    "muted": TEXT_MUTED,
}