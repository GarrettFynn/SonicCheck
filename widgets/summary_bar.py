#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部汇总统计区（P1）：四张统计卡 + 兼容 label 文案。

保留 update_stats(total, fake_count, avg_score) / reset() 签名，
外部调用方与控制器无需改动；`label` 属性继续维护旧汇总文案。
"""

from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from widgets.theme import SPACE_SM
from widgets.ui_kit import StatCard

#: BL-008 Step 2 / M-5：顶栏两张侧卡与总曲目的可见可访问口径说明。
SUMMARY_SCOPE_TEXT = "总曲目 = 严格真无损 + 疑似升频 + 假无损侧"


class SummaryBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SummaryBar")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(SPACE_SM)
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_SM)

        # 兼容旧调用/测试读取 label.text()；不占用界面空间
        self.label = QLabel("汇总: 尚未开始扫描", self)
        self.label.hide()

        self.card_total = StatCard("总曲目", "—", "尚未开始扫描",
                                   icon_name="note")
        self.card_fake = StatCard("假无损侧", "—",
                                  "含有损转码",
                                  icon_name="alert")
        self.card_true = StatCard("严格真无损", "—",
                                  "不含升频",
                                  icon_name="shield")
        self.card_avg = StatCard("平均评分", "—", "满分 100",
                                 icon_name="spark")
        self.cards = [self.card_total, self.card_fake,
                      self.card_true, self.card_avg]
        for card in self.cards:
            lay.addWidget(card, 1)
        outer.addLayout(lay)

        # M-5：双卡消歧不能只藏 tooltip——可见口径行 + 可访问说明 + tooltip 同步。
        self.scope_label = QLabel(f"口径：{SUMMARY_SCOPE_TEXT}", self)
        self.scope_label.setObjectName("SummaryScopeLabel")
        self.scope_label.setToolTip(SUMMARY_SCOPE_TEXT)
        self.scope_label.setAccessibleDescription(SUMMARY_SCOPE_TEXT)
        outer.addWidget(self.scope_label)
        for card in (self.card_fake, self.card_true):
            card.setToolTip(SUMMARY_SCOPE_TEXT)
            card.setAccessibleDescription(SUMMARY_SCOPE_TEXT)
        self.card_fake.title_label.setAccessibleDescription(SUMMARY_SCOPE_TEXT)
        self.card_true.title_label.setAccessibleDescription(SUMMARY_SCOPE_TEXT)

    def update_stats(self, total: int, fake_count: int,
                     avg_score: float, true_count: int | None = None,
                     status_text: str = "已扫描完成") -> None:
        caption = status_text or "已扫描完成"
        if total <= 0:  # 防除零
            self.label.setText("汇总: 共 0 首")
            self.card_total.set_value("0", caption)
            self.card_fake.set_value("0", "含有损转码 0.0%")
            self.card_fake.set_accent(False)
            self.card_true.set_value("0", "不含升频 0.0%")
            self.card_avg.set_value("—", "满分 100")
            return
        pct = fake_count / total * 100
        self.label.setText(
            f"汇总: 共 {total} 首 | 假无损 {fake_count} 首 ({pct:.1f}%)"
            f" | 均分 {avg_score:.1f}")
        self.card_total.set_value(str(total), caption)
        self.card_fake.set_value(
            str(fake_count), f"含有损转码 {pct:.1f}%")
        self.card_fake.set_accent(fake_count > 0)
        if true_count is None:
            true_count = max(0, total - fake_count)
        else:
            true_count = max(0, min(total, int(true_count)))
        self.card_true.set_value(
            str(true_count),
            f"不含升频 {true_count / total * 100:.1f}%")
        try:
            avg_text = f"{float(avg_score):.1f}"
        except (TypeError, ValueError):
            avg_text = "—"
        self.card_avg.set_value(avg_text, "满分 100")

    def occupied_height(self) -> int:
        """汇总条当前占用高度（供 Toast 避让）。"""
        return self.height()

    def reset(self) -> None:
        self.label.setText("汇总: 尚未开始扫描")
        self.card_total.set_value("—", "尚未开始扫描")
        self.card_fake.set_value("—", "含有损转码")
        self.card_fake.set_accent(False)
        self.card_true.set_value("—", "不含升频")
        self.card_avg.set_value("—", "满分 100")