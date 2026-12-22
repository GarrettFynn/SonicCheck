#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""右侧只读 Inspector（P1）：展示选中行的判定、评分、频谱与证据。

只读：不提供任何动作按钮，不改判定、不写文件/状态库；双击行仍走既有
DetailDialog 控制器接线（P2 才讨论接管）。
"""

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import (QAbstractScrollArea, QFrame, QHBoxLayout, QLabel,
                             QScrollArea, QSizePolicy, QStackedWidget,
                             QVBoxLayout, QWidget)

from models.result_item import STATUS_DONE
from widgets.result_style import (duration_text, format_text, item_subtitle,
                                  score_value, tone_color, tone_token,
                                  verdict_for, verdict_summary)
from widgets.spectrum_view import SpectrumView
from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS, color, icon
from widgets.ui_kit import Badge, EmptyState


class ScoreRing(QWidget):
    """环形评分（只读展示）；value=None 时显示占位。"""

    def __init__(self, size: int = 68, parent=None):
        super().__init__(parent)
        self._value = None
        self._tone = "neutral"
        self.setFixedSize(size, size)

    @property
    def value(self):
        return self._value

    def set_score(self, value, tone: str = "neutral") -> None:
        try:
            self._value = None if value is None else max(
                0.0, min(100.0, float(value)))
        except (TypeError, ValueError):
            self._value = None
        self._tone = tone
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        size = min(self.width(), self.height())
        pad = 4.0
        ring_rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
        pen_w = 5.0
        track_pen = QPen(color("line_border"), pen_w)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(ring_rect)
        if self._value is not None and self._value > 0:
            arc_pen = QPen(tone_color(self._tone), pen_w)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            span = int(-round(360.0 * (self._value / 100.0) * 16))
            painter.drawArc(ring_rect, 90 * 16, span)
        painter.setPen(color("text_primary" if self._value is not None
                             else "text_muted"))
        value_font = painter.font()
        value_font.setPixelSize(15 if size < 60 else 17)
        value_font.setWeight(value_font.Weight.DemiBold)
        painter.setFont(value_font)
        if self._value is None:
            painter.drawText(QRectF(0, 2, size, size - 16),
                             Qt.AlignmentFlag.AlignCenter, "—")
        else:
            painter.drawText(QRectF(0, 3, size, size - 14),
                             Qt.AlignmentFlag.AlignCenter,
                             str(int(round(self._value))))
        small = painter.font()
        small.setPixelSize(8 if size < 60 else 9)
        small.setWeight(small.Weight.Normal)
        painter.setFont(small)
        painter.setPen(color("text_muted"))
        painter.drawText(QRectF(0, size - 22, size, 12),
                         Qt.AlignmentFlag.AlignCenter, "/100")


class InspectorPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InspectorPanel")
        self.setProperty("class", "Card")
        self.setMinimumWidth(224)
        self.setMaximumWidth(288)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Expanding)
        self._item = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_SM)
        lay.setSpacing(SPACE_XS)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(SPACE_XS)
        head_icon = QLabel(self)
        head_icon.setPixmap(icon("wave", "text_muted", 14).pixmap(14, 14))
        head_icon.setFixedSize(14, 14)
        head.addWidget(head_icon)
        self.lbl_heading = QLabel("证据详情", self)
        self.lbl_heading.setObjectName("InspectorHeading")
        head.addWidget(self.lbl_heading)
        head.addStretch(1)
        lay.addLayout(head)

        self.stack = QStackedWidget(self)
        self.empty_state = EmptyState(
            "选择一首曲目",
            "单击结果表中的行查看判定、频谱与指标；双击仍打开完整详情。",
            "wave", self)
        self.stack.addWidget(self.empty_state)
        self._content = self._build_content()
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("InspectorScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        self._scroll.setWidget(self._content)
        self.stack.addWidget(self._scroll)
        self.stack.setCurrentWidget(self.empty_state)
        lay.addWidget(self.stack, 1)

    # ---------------- 内容区 ----------------
    def _build_content(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_XS)

        self.lbl_name = QLabel("—", page)
        self.lbl_name.setObjectName("InspectorFilename")
        self.lbl_name.setWordWrap(True)
        self.lbl_name.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl_name)

        self.lbl_meta = QLabel("—", page)
        self.lbl_meta.setObjectName("InspectorMeta")
        self.lbl_meta.setWordWrap(True)
        lay.addWidget(self.lbl_meta)

        # 评分卡：环 + 判定徽章 + 摘要
        score_card = QFrame(page)
        score_card.setProperty("class", "Inset")
        sc_lay = QHBoxLayout(score_card)
        sc_lay.setContentsMargins(SPACE_SM, SPACE_XS + 2, SPACE_SM,
                                  SPACE_XS + 2)
        sc_lay.setSpacing(SPACE_SM)
        self.score_ring = ScoreRing(48, score_card)
        sc_lay.addWidget(self.score_ring,
                         alignment=Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(SPACE_XS)
        self.badge = Badge("—", "neutral", score_card)
        self.lbl_verdict = self.badge
        copy.addWidget(self.badge, alignment=Qt.AlignmentFlag.AlignLeft)
        self.lbl_summary = QLabel("—", score_card)
        self.lbl_summary.setObjectName("InspectorSummary")
        self.lbl_summary.setWordWrap(True)
        copy.addWidget(self.lbl_summary)
        sc_lay.addLayout(copy, 1)
        lay.addWidget(score_card)

        # 频谱卡
        spec_card = QFrame(page)
        spec_card.setProperty("class", "Inset")
        spec_lay = QVBoxLayout(spec_card)
        spec_lay.setContentsMargins(SPACE_SM, SPACE_XS + 2, SPACE_SM, SPACE_XS)
        spec_lay.setSpacing(2)
        spec_head = QHBoxLayout()
        spec_head.setContentsMargins(0, 0, 0, 0)
        spec_head.setSpacing(SPACE_SM)
        lbl_spec = QLabel("频谱能量", spec_card)
        lbl_spec.setProperty("class", "InspectorSectionHead")
        spec_head.addWidget(lbl_spec)
        spec_head.addStretch(1)
        self.lbl_cutoff = QLabel("—", spec_card)
        self.lbl_cutoff.setProperty("class", "InspectorMono")
        spec_head.addWidget(self.lbl_cutoff)
        spec_lay.addLayout(spec_head)
        self.spectrum = SpectrumView(spec_card)
        self.spectrum.setMinimumHeight(78)
        self.spectrum.setFixedHeight(78)
        spec_lay.addWidget(self.spectrum)
        self.lbl_spec_empty = QLabel("暂无频谱数据（等待分析或文件无法解码）",
                                     spec_card)
        self.lbl_spec_empty.setProperty("class", "InspectorMeta")
        self.lbl_spec_empty.setWordWrap(True)
        spec_lay.addWidget(self.lbl_spec_empty)
        self.lbl_spec_empty.hide()
        lay.addWidget(spec_card)

        # 三行证据
        self.ev_cutoff_icon, self.ev_cutoff = self._make_evidence(
            page, "频谱截止")
        self.ev_dr_icon, self.ev_dr = self._make_evidence(page, "动态范围")
        self.ev_format_icon, self.ev_format = self._make_evidence(page, "编码信息")
        for widget in (
                self.ev_cutoff_icon.parentWidget(),
                self.ev_dr_icon.parentWidget(),
                self.ev_format_icon.parentWidget()):
            lay.addWidget(widget)

        lay.addStretch(1)
        return page

    def _make_evidence(self, parent, title: str):
        row = QFrame(parent)
        row.setProperty("class", "EvidenceRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(SPACE_SM, 0, SPACE_SM, 0)
        lay.setSpacing(SPACE_SM)
        ic = QLabel(row)
        ic.setFixedSize(14, 14)
        lay.addWidget(ic)
        name = QLabel(title, row)
        name.setProperty("class", "InspectorMeta")
        lay.addWidget(name)
        lay.addStretch(1)
        val = QLabel("—", row)
        val.setProperty("class", "InspectorMono")
        lay.addWidget(val)
        return ic, val

    # ---------------- 数据 ----------------
    @property
    def current_item(self):
        return self._item

    def clear(self) -> None:
        self._item = None
        self.spectrum.set_data(b"")
        self.stack.setCurrentWidget(self.empty_state)
        self._scroll.verticalScrollBar().setValue(0)

    def set_item(self, item) -> None:
        if item is None:
            self.clear()
            return
        self._item = item
        detail = item.detail or {}
        self.lbl_name.setText(str(item.filename or item.stem or "—"))
        self.lbl_name.setToolTip(str(item.filepath or ""))
        meta_bits = [item_subtitle(item)]
        dur = duration_text(item)
        if dur:
            meta_bits.append(dur)
        meta_text = " · ".join(b for b in meta_bits if b)
        self.lbl_meta.setText(meta_text or str(item.filepath or "—"))
        self.lbl_meta.setToolTip(str(item.filepath or ""))

        label, tone = verdict_for(item)
        self.badge.set_text(label, tone)
        self.score_ring.set_score(score_value(item), tone)
        self.lbl_summary.setText(verdict_summary(item))
        self.lbl_summary.setToolTip(str(item.error_message or ""))

        cutoffs = detail.get("cutoffs") or {}
        done = item.status == STATUS_DONE
        try:
            cutoff = float(cutoffs.get("-60dB", item.cutoff_60db) or 0)
        except (TypeError, ValueError):
            cutoff = 0.0
        try:
            dr = float(detail.get("dr", item.dr) or 0)
        except (TypeError, ValueError):
            dr = 0.0
        cliff = detail.get("cliff_freq", 0) if detail.get("cliff") else 0
        raw_spec = detail.get("spectrum", b"")
        self.spectrum.set_data(raw_spec,
                               cliff_freq=cliff,
                               cutoff_60db=cutoff if done else 0)
        self.spectrum.set_overlay(b"")
        has_spec = bool(raw_spec)
        self.spectrum.setVisible(has_spec)
        self.lbl_spec_empty.setVisible(not has_spec)
        self.lbl_cutoff.setText(
            f"{cutoff / 1000:.1f} kHz" if done and cutoff > 0 else "—")
        self.ev_cutoff.setText(
            f"{cutoff / 1000:.1f} kHz" if done and cutoff > 0 else "—")
        self.ev_dr.setText(f"DR {dr:.1f}" if done and dr > 0 else "—")
        self.ev_format.setText(format_text(item))

        tok = tone_token(tone)
        icon_name = "check" if tone == "ok" else (
            "clock" if tone in ("info",) or label in ("等待", "已取消")
            else "alert")
        for lbl in (self.ev_cutoff_icon, self.ev_dr_icon,
                    self.ev_format_icon):
            lbl.setPixmap(icon(icon_name, tok, 14).pixmap(14, 14))

        self.stack.setCurrentWidget(self._scroll)
        self._scroll.verticalScrollBar().setValue(0)