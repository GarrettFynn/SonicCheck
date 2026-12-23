#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern Dark P1 验收：ui_kit 组件、结果表 delegate、SummaryBar、Inspector、卡片化。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PyQt6.QtCore import QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QFont, QFontDatabase  # noqa: E402
from PyQt6.QtWidgets import (QAbstractButton, QApplication,  # noqa: E402
                             QHeaderView, QLabel, QToolButton)

from main import load_stylesheet  # noqa: E402
from main_window import MainWindow  # noqa: E402
from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED,  # noqa: E402
                                STATUS_DONE, STATUS_DRM, STATUS_ERROR,
                                STATUS_PENDING, ResultItem)
from widgets.result_delegate import ResultItemDelegate  # noqa: E402
from widgets.result_model import (COLUMNS, RESULT_ITEM_ROLE,  # noqa: E402
                                  SPECTRUM_ROLE)
from widgets.result_style import (badge_colors, score_value,  # noqa: E402
                                  tone_color, verdict_for)
from widgets.result_table import ResultTable  # noqa: E402
from widgets.inspector_panel import InspectorPanel, ScoreRing  # noqa: E402
from widgets.summary_bar import SummaryBar  # noqa: E402
from widgets.theme import TOKENS, render_qss  # noqa: E402
from widgets.ui_kit import (Badge, Card, EmptyState, IconButton,  # noqa: E402
                            ScoreBar, SegmentedControl, Sparkline, StatCard,
                            Toast)

PASS = FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}".rstrip())
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}".rstrip())


def make_item(name: str, status: str = STATUS_DONE, **kwargs) -> ResultItem:
    it = ResultItem(filename=name, stem=Path(name).stem,
                    filepath=f"C:/tmp/{name}", status=status)
    for key, val in kwargs.items():
        setattr(it, key, val)
    return it


def spectrum_bytes() -> bytes:
    vals = np.linspace(-20.0, -74.0, 256).astype("<f4")
    return vals.tobytes()


def contrast(fg_hex: str, bg_hex: str) -> float:
    def lum(hexv: str) -> float:
        c = [int(hexv[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
               for v in c]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    l1, l2 = sorted((lum(fg_hex), lum(bg_hex)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def main() -> int:
    QApplication.setApplicationName("SonicCheck")
    QApplication.setOrganizationName("SonicCheck")
    app = QApplication.instance() or QApplication(sys.argv)
    QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\msyh.ttc")
    app.setFont(QFont("Microsoft YaHei", 9))
    load_stylesheet(app)
    QSettings().clear()

    # 1. ui_kit 九组件
    print("1. ui_kit 组件集")
    card = Card(title="标题", subtitle="副标题", icon_name="wave")
    check("Card 属性 class=Card 且有标题/副标题",
          card.property("class") == "Card"
          and card.title_label.text() == "标题"
          and card.subtitle_label.text() == "副标题")
    badge = Badge("真无损", "ok")
    check("Badge 属性 badge=true tone=ok",
          badge.property("badge") == "true" and badge.tone == "ok")
    badge.set_tone("bogus")
    check("Badge 非法 tone 归 neutral", badge.tone == "neutral")
    stat = StatCard("总曲目", "4", "已扫描完成", icon_name="note")
    stat.set_accent(True)
    stat.set_value("10", "新副标题")
    check("StatCard 值/强调态可更新",
          stat.value_label.text() == "10"
          and stat.sub_label.text() == "新副标题" and stat.accent)
    bar = ScoreBar(75)
    bar.set_value(42, "bad")
    check("ScoreBar value/tone", bar.value == 42.0 and bar.tone == "bad")
    spark = Sparkline(spectrum_bytes())
    check("Sparkline bytes 解码为数据", spark.has_data)
    spark.clear()
    check("Sparkline clear 后无数据", not spark.has_data)
    empty = EmptyState("空态", "说明", "wave")
    empty.set_state("无匹配", "换个词", "search")
    check("EmptyState 文案更新",
          empty.title_label.text() == "无匹配"
          and empty.hint_label.text() == "换个词")
    holder = Card()
    holder.resize(320, 200)
    holder.show()
    app.processEvents()
    toast = Toast(holder)
    toast.show_message("已复制", "ok", 500)
    check("Toast 显示与 tone", toast.isVisible() and toast.tone == "ok"
          and toast.label.text() == "已复制")
    toast.dismiss()
    check("Toast dismiss 隐藏", not toast.isVisible())
    ib = IconButton("play", "播放", 28, 16)
    check("IconButton 固定尺寸/提示",
          isinstance(ib, QToolButton) and ib.width() == 28
          and ib.toolTip() == "播放")
    seg = SegmentedControl(["全部", "假无损", "待处理"], 0)
    got = []
    seg.currentChanged.connect(got.append)
    seg.setCurrentIndex(2)
    check("SegmentedControl 切换与信号",
          seg.currentIndex() == 2 and seg.currentText() == "待处理"
          and got == [2])

    # 2. 判定口径共享 + 对比度
    print("2. 四类判定态与共享颜色")
    it_true = make_item("a.flac", score=95, cutoff_60db=21000, dr=12.0,
                        detail={"cutoffs": {"-60dB": 21000}, "dr": 12.0})
    it_up = make_item("b.flac", score=90, cutoff_60db=18774, dr=8.0,
                      detail={"cutoffs": {"-60dB": 18774}, "dr": 8.0,
                              "upscale_hint": "疑似升频（96000Hz 采样）"})
    it_lossy = make_item("c.flac", is_fake=True, score=60,
                         fake_reasons=["-60dB截止仅 15000Hz"],
                         cutoff_60db=15000,
                         detail={"cutoffs": {"-60dB": 15000}, "dr": 9.0})
    it_fake = make_item("d.flac", is_fake=True, score=58,
                        fake_reasons=["24bit但DR仅2.0dB，疑似有损源升频"],
                        detail={"cutoffs": {"-60dB": 23000}, "dr": 2.0})
    it_err = make_item("e.flac", STATUS_ERROR,
                       error_message="ffmpeg 转码失败: invalid data")
    it_drm = make_item("f.m4p", STATUS_DRM)
    check("真无损 → ok", verdict_for(it_true) == ("真无损", "ok"))
    check("疑似升频 → warn", verdict_for(it_up) == ("疑似升频", "warn"))
    check("有损转码 → bad", verdict_for(it_lossy) == ("有损转码", "bad"))
    check("假无损（24bit 低 DR）→ bad",
          verdict_for(it_fake) == ("假无损", "bad"))
    check("失败 → bad", verdict_for(it_err) == ("失败", "bad"))
    check("DRM → warn", verdict_for(it_drm) == ("DRM 保护", "warn"))
    check("数据不足分数不可用",
          score_value(make_item("g.flac", score=80,
                                detail={"insufficient": True})) is None)
    for tone in ("ok", "warn", "bad", "info"):
        bg, border, fg = badge_colors(tone)
        ratio = contrast("#" + fg.name()[1:], "#" + bg.name()[1:])
        check(f"badge {tone} 文字/软底对比度 ≥ 4.5", ratio >= 4.5,
              f"{ratio:.2f}:1")
    check("tone_color 与 badge 前景同源",
          badge_colors("ok")[2].name() == tone_color("ok").name())

    # 3. 结果表 delegate / 缓存 / 表头 / 空态覆盖
    print("3. 结果表 delegate 与兼容性")
    rt = ResultTable()
    rt.resize(1080, 520)
    rt.show()
    app.processEvents()
    check("列集合未变（6 列）", tuple(COLUMNS) == (
        "文件名", "评分", "截止(-60dB)", "DR(dB)", "状态", "标记"))
    check("仍为 QTableView + model，无 per-row widget",
          rt.table.indexWidget(rt.model.index(0, 0)) is None
          and isinstance(rt.table.itemDelegate(), ResultItemDelegate))
    check("行高 48 / 表头 36",
          rt.table.verticalHeader().defaultSectionSize() == 48
          and rt.table.horizontalHeader().height() == 36)
    rt.add_row(it_up)
    rt.add_row(it_true)
    rt.add_row(it_lossy)
    rt.add_row(it_fake)
    rt.add_row(it_err)
    app.processEvents()
    check("有结果时空态覆盖层隐藏", not rt.empty_state.isVisible())
    check("delegate 未创建 per-row 控件",
          not rt.table.viewport().findChildren(ScoreBar)
          and not rt.table.viewport().findChildren(Sparkline))
    it_spec = make_item("spec.flac", score=88, cutoff_60db=20000, dr=10.0,
                        detail={"cutoffs": {"-60dB": 20000}, "dr": 10.0,
                                "spectrum": spectrum_bytes()})
    rt.add_row(it_spec)
    app.processEvents()
    row_spec = rt.model.row_of_path(it_spec.filepath)
    p1 = rt.model.index(row_spec, 0).data(SPECTRUM_ROLE)
    p2 = rt.model.index(row_spec, 0).data(SPECTRUM_ROLE)
    check("SPECTRUM_ROLE 返回解码数组且命中缓存",
          p1 is not None and p1 is p2 and len(p1) == 256)
    check("旧结果无 spectrum 返回 None",
          rt.model.index(0, 0).data(SPECTRUM_ROLE) is None)
    # 表头状态可保存/恢复
    state = rt.save_header_state()
    hdr = rt.table.horizontalHeader()
    hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
    hdr.resizeSection(1, 233)
    before_w = hdr.sectionSize(1)
    ok_restore = rt.restore_header_state(state)
    check("save_header_state/restore_header_state 兼容",
          ok_restore and hdr.sectionSize(1) != before_w)
    # 全表绘制 smoke（四判定态 + 失败 + DRM）
    rt.add_row(it_drm)
    rt.select_path(it_up.filepath)
    app.processEvents()
    pix = rt.grab()
    check("delegate 绘制 smoke（非空图）", not pix.isNull()
          and pix.width() > 100 and pix.height() > 100)
    # 搜索无结果 → 空态覆盖层
    rt.edit_search.setText("不存在的关键词")
    rt.apply_filter(rt.combo_filter.currentText())
    app.processEvents()
    check("筛选无结果时显示无匹配空态",
          rt.empty_state.isVisible()
          and rt.empty_state.title_label.text() == "没有匹配的曲目")
    rt.edit_search.clear()
    rt.apply_filter(rt.combo_filter.currentText())
    app.processEvents()
    check("清空搜索后空态隐藏", not rt.empty_state.isVisible())
    rt.clear_rows()
    app.processEvents()
    check("清空结果后显示空态且文案恢复",
          rt.empty_state.isVisible()
          and rt.empty_state.title_label.text() == "还没有曲目")
    rt.close()

    # 4. SummaryBar 统计卡
    print("4. SummaryBar 统计卡")
    sb = SummaryBar()
    check("保留 label 且 4 张 StatCard",
          isinstance(sb.label, QLabel) and len(sb.cards) == 4
          and all(isinstance(c, StatCard) for c in sb.cards))
    sb.update_stats(10, 2, 87.3)
    check("update_stats 文案兼容",
          sb.label.text() == "汇总: 共 10 首 | 假无损 2 首 (20.0%) | 均分 87.3",
          sb.label.text())
    check("统计卡数值联动",
          sb.card_total.value_label.text() == "10"
          and sb.card_fake.value_label.text() == "2"
          and sb.card_fake.accent
          and sb.card_true.value_label.text() == "8"
          and sb.card_avg.value_label.text() == "87.3")
    sb.reset()
    check("reset 恢复初始文案与占位",
          sb.label.text() == "汇总: 尚未开始扫描"
          and sb.card_total.value_label.text() == "—"
          and not sb.card_fake.accent)
    sb.update_stats(0, 0, 0)
    check("total=0 防除零文案", sb.label.text() == "汇总: 共 0 首")

    # 5. Inspector 只读 + 与列表同色
    print("5. Inspector 只读版")
    insp = InspectorPanel()
    check("Inspector 初始为空态且模式条隐藏",
          insp.current_item is None and insp.current_mode == "empty"
          and insp.mode_bar.isHidden())
    check("Inspector 详情模式只读（无写动作按钮，仅隐藏的模式条/兼容入口）",
          (insp.set_item(it_true) or True)
          and insp.current_mode == "detail"
          and not insp.btn_legacy_detail.isHidden()
          and not hasattr(insp, "btn_quarantine")
          and not hasattr(insp, "btn_apply"))
    check("Inspector 含 ScoreRing / SpectrumView",
          len(insp.findChildren(ScoreRing)) == 1
          and hasattr(insp.spectrum, "set_data"))
    for item in (it_true, it_up, it_lossy, it_fake, it_err, it_drm):
        insp.set_item(item)
        label, tone = verdict_for(item)
        check(f"Inspector {label} 徽章与列表同源",
              insp.badge.text() == label and insp.badge.tone == tone
              and insp.badge.property("tone") == tone)
    err_txt = insp.lbl_summary.text()
    check("失败摘要截断为可读短句", len(err_txt) <= 80 and err_txt)
    insp.set_item(make_item("old.flac", score=80,
                            detail={"cutoffs": {"-60dB": 19000}, "dr": 9}))
    check("无 spectrum 旧结果可正常降级展示",
          insp.current_item.filename == "old.flac"
          and insp.ev_format.text() == "FLAC")
    for status, label in ((STATUS_PENDING, "等待"),
                          (STATUS_ANALYZING, "分析中"),
                          (STATUS_CANCELLED, "已取消")):
        insp.set_item(make_item("x.flac", status))
        check(f"状态 {status} 徽章为 {label}",
              insp.badge.text() == label)
    insp.clear()
    check("clear 回到空态",
          insp.current_item is None
          and insp.stack.currentWidget() is insp.empty_state)

    # 6. MainWindow 接入：选中行同步 Inspector（不改控制器接线）
    print("6. MainWindow 选中行 → Inspector")
    win = MainWindow()
    win.resize(1280, 800)
    win.show()
    app.processEvents()
    win.result_table.add_row(it_true)
    win.result_table.add_row(it_up)
    win.result_table.select_path(it_true.filepath)
    app.processEvents()
    check("select_path 后 Inspector 展示该行",
          win.inspector.current_item is not None
          and win.inspector.current_item.filename == it_true.filename)
    win.result_table.select_path(it_up.filepath)
    app.processEvents()
    check("切换选中行后 Inspector 同步",
          win.inspector.current_item.filename == it_up.filename)
    win.result_table.update_row_by_path(
        it_up.filepath,
        make_item(it_up.filename, score=0, status=STATUS_ERROR,
                  error_message="bad file"))
    app.processEvents()
    check("当前行 dataChanged 后 Inspector 刷新",
          win.inspector.current_item.status == STATUS_ERROR
          and win.inspector.badge.text() == "失败")
    win.result_table.clear_rows()
    app.processEvents()
    check("清空结果后 Inspector 回到空态",
          win.inspector.current_item is None)
    win.close()
    app.processEvents()

    # 7. 只读面板卡片化 + QSS
    print("7. 只读面板卡片化与 QSS 钩子")
    from widgets.health_panel import HealthPanel
    from widgets.cross_dup_panel import CrossDupPanel
    from widgets.receipt_panel import ReceiptPanel
    for cls, name in ((HealthPanel, "HealthPanel"),
                      (CrossDupPanel, "CrossDupPanel"),
                      (ReceiptPanel, "ReceiptPanel")):
        panel = cls()
        check(f"{name} 卡片化属性",
              panel.property("class") == "CardPanel"
              and panel.testAttribute(
                  Qt.WidgetAttribute.WA_StyledBackground))
        panel.deleteLater()
    qss = render_qss()
    for sel in ('QFrame[class="StatCard"]', 'QLabel[badge="true"]',
                'QTableView[class="resultTable"]',
                'QFrame#InspectorPanel', 'QFrame#SegmentedControl',
                'QScrollArea#InspectorScroll', '[class="CardPanel"]'):
        check(f"QSS 含选择器 {sel}", sel in qss)
    check("Token 新增语义软底 8 项",
          all(k in TOKENS for k in (
              "sem_ok_soft_bg", "sem_ok_soft_border",
              "sem_bad_soft_bg", "sem_bad_soft_border",
              "sem_warn_soft_bg", "sem_warn_soft_border",
              "sem_info_soft_bg", "sem_info_soft_border")))

    QSettings().clear()
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())