#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部汇总统计区（P1）：四张统计卡 + 兼容 label 文案。

保留 update_stats(total, fake_count, avg_score) / reset() 签名，
外部调用方与控制器无需改动；`label` 属性继续维护旧汇总文案。
"""

from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel

from widgets.theme import SPACE_SM
from widgets.ui_kit import StatCard


class SummaryBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SummaryBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_SM)

        # 兼容旧调用/测试读取 label.text()；不占用界面空间
        self.label = QLabel("汇总: 尚未开始扫描", self)
        self.label.hide()

        self.card_total = StatCard("总曲目", "—", "尚未开始扫描",
                                   icon_name="note")
        self.card_fake = StatCard("疑似假无损", "—", "占已扫描曲目 —",
                                  icon_name="alert")
        self.card_true = StatCard("真无损", "—", "占已扫描曲目 —",
                                  icon_name="shield")
        self.card_avg = StatCard("平均评分", "—", "满分 100",
                                 icon_name="spark")
        self.cards = [self.card_total, self.card_fake,
                      self.card_true, self.card_avg]
        for card in self.cards:
            lay.addWidget(card, 1)

    def update_stats(self, total: int, fake_count: int,
                     avg_score: float, true_count: int | None = None,
                     status_text: str = "已扫描完成") -> None:
        caption = status_text or "已扫描完成"
        if total <= 0:  # 防除零
            self.label.setText("汇总: 共 0 首")
            self.card_total.set_value("0", caption)
            self.card_fake.set_value("0", "占已扫描曲目 0.0%")
            self.card_fake.set_accent(False)
            self.card_true.set_value("0", "占已扫描曲目 0.0%")
            self.card_avg.set_value("—", "满分 100")
            return
        pct = fake_count / total * 100
        self.label.setText(
            f"汇总: 共 {total} 首 | 假无损 {fake_count} 首 ({pct:.1f}%)"
            f" | 均分 {avg_score:.1f}")
        self.card_total.set_value(str(total), caption)
        self.card_fake.set_value(str(fake_count),
                                 f"占已扫描曲目 {pct:.1f}%")
        self.card_fake.set_accent(fake_count > 0)
        if true_count is None:
            true_count = max(0, total - fake_count)
        else:
            true_count = max(0, min(total, int(true_count)))
        self.card_true.set_value(
            str(true_count), f"占比 {true_count / total * 100:.1f}%")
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
        self.card_fake.set_value("—", "占已扫描曲目 —")
        self.card_fake.set_accent(False)
        self.card_true.set_value("—", "占已扫描曲目 —")
        self.card_avg.set_value("—", "满分 100")