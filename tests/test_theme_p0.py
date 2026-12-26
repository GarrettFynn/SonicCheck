#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P0 主题骨架门禁（offscreen）

覆盖：token 表与对比度、QSS 内存渲染（无落盘）、main.load_stylesheet 签名、
内联 setStyleSheet 清零、spectrum_view / result_model 取色归一、图标体系
（20–30 枚线性 SVG + MIT 登记 + QIcon 封装）。
运行: python tests/test_theme_p0.py
"""

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def f(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2])


def contrast(fg: str, bg: str) -> float:
    a, b = _lum(fg), _lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def main():
    from widgets.theme import (TOKENS, apply_theme, color, icon, icon_names,
                               render_qss)
    from widgets.theme import tokens as T

    print("1. Token 表（任务书口径）")
    expect = {
        "bg_base": "#0B0C0F", "bg_sidebar": "#0E0F13", "bg_card": "#111318",
        "bg_inset": "#0D0F13", "bg_raised": "#13151A",
        "text_primary": "#E6E7EA", "text_secondary": "#9CA0AB",
        "text_muted": "#8A8FA1",
        "accent_start": "#8B6CFF", "accent_end": "#4C8EFF",
        "sem_ok": "#34D399", "sem_warn": "#FBBF24", "sem_bad": "#F87171",
    }
    for key, val in expect.items():
        check(f"token {key} = {val}", TOKENS.get(key) == val, TOKENS.get(key))
    check("间距 4px 基准 4/8/12/16/24",
          (T.SPACE_XS, T.SPACE_SM, T.SPACE_MD, T.SPACE_LG, T.SPACE_XL)
          == (4, 8, 12, 16, 24))
    check("圆角 12 / 8 / 6",
          (T.RADIUS_CARD, T.RADIUS_CONTROL, T.RADIUS_SMALL) == (12, 8, 6))
    check("字体 正文13 / 次要12 / 标签11 / 标题15 / H1 20",
          (TOKENS["font_size_body"], TOKENS["font_size_secondary"],
           TOKENS["font_size_small"], TOKENS["font_size_title"],
           TOKENS["font_size_h1"])
          == ("13px", "12px", "11px", "15px", "20px"))

    print("2. 对比度（WCAG 2.x）")
    surfaces = ("bg_base", "bg_sidebar", "bg_card", "bg_inset")
    for txt in ("text_primary", "text_secondary"):
        for surf in surfaces:
            r = contrast(TOKENS[txt], TOKENS[surf])
            check(f"{txt} / {surf} ≥ 4.5:1", r >= 4.5, f"{r:.2f}:1")
    for sem in ("sem_ok", "sem_warn", "sem_bad"):
        for surf in ("bg_card", "bg_base"):
            r = contrast(TOKENS[sem], TOKENS[surf])
            check(f"{sem} / {surf} ≥ 3:1", r >= 3.0, f"{r:.2f}:1")

    print("2b. BL-009 弱提示与主按钮白字对比度防回退（v3.1.1）")
    for surf in ("bg_card", "bg_inset", "bg_base", "bg_selected"):
        r = contrast(TOKENS["text_muted"], TOKENS[surf])
        check(f"text_muted / {surf} ≥ 4.5:1", r >= 4.5, f"{r:.2f}:1")
    for key in ("btn_primary_start", "btn_primary_end",
                "btn_primary_hover_start", "btn_primary_hover_end",
                "btn_primary_pressed_start", "btn_primary_pressed_end"):
        check(f"token {key} 已注册", key in TOKENS, TOKENS.get(key))
        r = contrast(TOKENS["text_on_accent"], TOKENS[key])
        check(f"text_on_accent / {key} ≥ 4.5:1", r >= 4.5, f"{r:.2f}:1")
    tpl = (ROOT / "resources" / "theme" / "dark.qss.tpl").read_text(
        encoding="utf-8")
    white_blocks = [b for b in tpl.split("}") if "color: $text_on_accent" in b]
    check("白字按钮块全部改用主按钮专用渐变",
          len(white_blocks) == 2
          and all("$btn_primary_start" in b for b in white_blocks),
          f"{len(white_blocks)} 块")
    qss_btn = render_qss()
    check("渲染 QSS 含主按钮渐变色值",
          TOKENS["btn_primary_start"] in qss_btn
          and TOKENS["btn_primary_end"] in qss_btn
          and TOKENS["text_muted"] in qss_btn)

    print("3. QSS 内存渲染（不写 resources/）")
    qss = render_qss()
    check("渲染结果非空且无残留占位符", len(qss) > 2000 and "$" not in qss,
          f"{len(qss)} chars")
    for sel in ("QPushButton", "#StartButton", "#HeaderBar", "#LeftPanel",
                "#DropArea", "#SummaryBar", "#LogView", "#WorkbenchSidePanel",
                "#PageTitle", "#SubHeading", "#MutedHint", "#WarnLabel",
                "#RenameWarn", "QTableView", "QHeaderView::section",
                "QTabBar::tab:selected", "QProgressBar::chunk"):
        check(f"QSS 含选择器 {sel}", sel in qss)
    check("render_qss 支持 token 覆盖",
          "#123456" in render_qss({"accent_start": "#123456"}))
    theme_dir = ROOT / "resources" / "theme"
    check("resources/theme 只读模板（无渲染 .qss 落盘）",
          sorted(p.name for p in theme_dir.iterdir()) == ["dark.qss.tpl"],
          str([p.name for p in theme_dir.iterdir()]))

    print("4. main.load_stylesheet(app) 签名与生效")
    import inspect
    import main as entry
    check("main.load_stylesheet 存在且只有一个参数 app",
          callable(getattr(entry, "load_stylesheet", None))
          and list(inspect.signature(entry.load_stylesheet).parameters)
          == ["app"])
    entry.load_stylesheet(app)
    check("apply 后 app.styleSheet() == render_qss()",
          app.styleSheet() == render_qss())
    check("apply_theme 返回同源 QSS", apply_theme(app) == qss)
    check("主题标记 modern-dark 已写入 app 属性",
          app.property("soniccheck_theme") == "modern-dark")

    print("5. 内联 setStyleSheet 清零（主题模块除外）")
    hits = []
    for path in sorted((ROOT / "widgets").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("widgets/theme/"):
            continue
        src = path.read_text(encoding="utf-8")
        if ".setStyleSheet(" in src:
            hits.append(rel)
    check("widgets/ 业务模块无 setStyleSheet 调用", not hits, str(hits))
    wb_src = (ROOT / "widgets/workbench_window.py").read_text(encoding="utf-8")
    check("workbench_window 5 处样式改为 objectName",
          wb_src.count('setObjectName("PageTitle")') == 1
          and wb_src.count('setObjectName("SubHeading")') == 2
          and wb_src.count('setObjectName("MutedHint")') == 2)
    tg_src = (ROOT / "widgets/tag_write_dialog.py").read_text(encoding="utf-8")
    check("tag_write_dialog 2 处样式改为 objectName",
          tg_src.count('setObjectName("MutedHint")') == 1
          and tg_src.count('setObjectName("WarnLabel")') == 1)
    og_src = (ROOT / "widgets/organize_dialog.py").read_text(encoding="utf-8")
    check("organize_dialog 1 处样式改为 WarnLabel",
          og_src.count('setObjectName("WarnLabel")') == 1)

    print("6. 硬编码色改读 token（频谱 6 + 背景 1；表格/对话框同源）")
    from widgets import spectrum_view as sv
    for name, tok in (("COLOR_CURVE", "spectrum_curve"),
                      ("COLOR_CURVE2", "spectrum_curve2"),
                      ("COLOR_GRID", "spectrum_grid"),
                      ("COLOR_TEXT", "spectrum_text"),
                      ("COLOR_CLIFF", "spectrum_cliff"),
                      ("COLOR_CUTOFF", "spectrum_cutoff"),
                      ("COLOR_BG", "spectrum_bg")):
        check(f"spectrum {name} = token {tok}",
              getattr(sv, name).name().lower()
              == color(tok).name().lower(),
              getattr(sv, name).name())
    sv_src = (ROOT / "widgets" / "spectrum_view.py").read_text(encoding="utf-8")
    check("spectrum_view 无字面量 QColor(#...)",
          'QColor("#' not in sv_src and "QColor('#" not in sv_src)
    from widgets import result_model as rm
    for const, tok in (("COLOR_TRUE", "sem_ok"), ("COLOR_FAKE", "sem_bad"),
                       ("COLOR_ERROR", "sem_bad"), ("COLOR_DRM", "sem_warn"),
                       ("COLOR_GRAY", "text_muted"),
                       ("COLOR_MARK_HIGH", "sem_bad"),
                       ("COLOR_MARK_MEDIUM", "sem_warn"),
                       ("COLOR_MARK_LOW", "text_muted")):
        check(f"result_model {const} = token {tok}",
              getattr(rm, const).name().lower()
              == color(tok).name().lower())

    print("7. 图标体系（20–30 枚线性 SVG，MIT，登记来源）")
    names = icon_names()
    check("图标数量 20–30", 20 <= len(names) <= 30, f"{len(names)} 枚")
    check("图标含 wave/grid/folder/play/refresh/stop",
          {"wave", "grid", "folder", "play", "refresh", "stop"}
          <= set(names))
    bad_svg = []
    for n in names:
        p = ROOT / "resources" / "icons" / f"{n}.svg"
        try:
            root = ET.parse(p).getroot()
            if (root.attrib.get("viewBox") != "0 0 24 24"
                    or 'stroke="currentColor"' not in p.read_text(
                        encoding="utf-8")
                    or not root.attrib.get("stroke-width")):
                bad_svg.append(n)
        except ET.ParseError:
            bad_svg.append(n)
    check("全部 SVG 合法 24×24 + currentColor + 描边宽度",
          not bad_svg, str(bad_svg))
    attr = (ROOT / "resources" / "icons" / "ATTRIBUTION.md").read_text(
        encoding="utf-8")
    lic = (ROOT / "resources" / "icons" / "LICENSE").read_text(
        encoding="utf-8")
    check("ATTRIBUTION 登记来源与 MIT", "来源登记" in attr and "MIT" in attr)
    check("LICENSE 为 MIT 全文",
          "MIT License" in lic and "Permission is hereby granted" in lic)
    ic = icon("wave", "sem_ok", 16)
    check("icon() 返回非空 QIcon", not ic.isNull())
    try:
        icon("__missing__")
        ok = False
    except KeyError:
        ok = True
    check("未知图标抛 KeyError", ok)

    print("8. 页面 / 对话框关键 objectName 接入 QSS")
    from PyQt6.QtWidgets import QLabel, QWidget
    from widgets.workbench_window import WorkbenchWindow
    wb = WorkbenchWindow()
    try:
        labels = wb.findChildren(QLabel)
        check("WorkbenchWindow 有 PageTitle/SubHeading/MutedHint",
              any(l.objectName() == "PageTitle" for l in labels)
              and sum(1 for l in labels
                      if l.objectName() == "SubHeading") == 2
              and sum(1 for l in labels
                      if l.objectName() == "MutedHint") == 2)
        check("WorkbenchWindow 无内联 styleSheet",
              all(not w.styleSheet() for w in wb.findChildren(QWidget)))
    finally:
        wb.close()

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()