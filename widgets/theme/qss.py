#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主题渲染：tokens + QSS 模板 → 字符串 → app.setStyleSheet（纯内存）。

不往 resources/ 写任何渲染产物；打包环境下模板从 sys._MEIPASS 读取。
"""

import sys
from pathlib import Path
from string import Template

from .tokens import TOKENS


def _resource_root() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base)
    return Path(__file__).resolve().parents[2]


def template_path() -> Path:
    return _resource_root() / "resources" / "theme" / "dark.qss.tpl"


def load_template() -> str:
    return template_path().read_text(encoding="utf-8")


def control_asset_url(name: str) -> str:
    """QSS image: url(...) 用的运行时绝对路径（兼容冻结 _MEIPASS 与任意 CWD）。"""
    path = (_resource_root() / "resources" / "controls" / name).resolve()
    return path.as_posix()


def render_qss(overrides: dict | None = None) -> str:
    """把模板渲染成 QSS 字符串；overrides 可覆盖任意 token（测试用）。"""
    data = dict(TOKENS)
    data["check_icon_url"] = f'url("{control_asset_url("check.svg")}")'
    data["radio_icon_url"] = f'url("{control_asset_url("radio-dot.svg")}")'
    if overrides:
        data.update(overrides)
    return Template(load_template()).substitute(data)


def apply_theme(app) -> str:
    """应用 Modern Dark：Fusion + 深色调色板 + 内存渲染 QSS。"""
    from .palette import build_palette
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    qss = render_qss()
    app.setStyleSheet(qss)
    app.setProperty("soniccheck_theme", "modern-dark")
    return qss