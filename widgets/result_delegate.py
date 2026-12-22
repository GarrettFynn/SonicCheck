#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果表 QStyledItemDelegate（P1）：判定徽章、分数条、sparkline、行状态。

性能边界：只绘制，不创建 QWidget、不读盘、不解码频谱；频谱数组由
ResultTableModel 的 SPECTRUM_ROLE 缓存提供。
"""

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate

from widgets.result_model import MARK_ROLE, RESULT_ITEM_ROLE, SPECTRUM_ROLE
from widgets.result_style import (badge_colors, item_subtitle, mark_summary,
                                  score_value, tone_color, verdict_for)
from widgets.theme import color as token_color
from widgets.ui_kit.score_bar import paint_score_bar
from widgets.ui_kit.sparkline import paint_sparkline


def _ui_font(base: QFont, px: int, weight=QFont.Weight.Normal) -> QFont:
    f = QFont(base)
    f.setPixelSize(int(px))
    f.setWeight(weight)
    return f


def _mono_font(base: QFont, px: int,
               weight=QFont.Weight.DemiBold) -> QFont:
    f = QFont(base)
    try:
        f.setFamilies(["Bahnschrift", "Cascadia Mono", "Consolas"])
    except AttributeError:      # pragma: no cover - 旧 Qt 兜底
        f.setFamily("Consolas")
    f.setPixelSize(int(px))
    f.setWeight(weight)
    return f


class ResultItemDelegate(QStyledItemDelegate):
    ROW_HEIGHT = 48
    COL_WIDTHS = {0: 380, 1: 102, 2: 102, 3: 84, 4: 100, 5: 124}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover_row = -1

    # ---------------- hover 状态（由 ResultTable 事件过滤器更新） ----------------
    @property
    def hover_row(self) -> int:
        return self._hover_row

    def set_hover_row(self, row: int) -> None:
        row = int(row)
        if row != self._hover_row:
            self._hover_row = row
            view = self.parent()
            if view is not None and hasattr(view, "viewport"):
                view.viewport().update()

    # ---------------- 尺寸 ----------------
    def sizeHint(self, option, index) -> QSize:
        width = self.COL_WIDTHS.get(index.column(), 96)
        return QSize(width, self.ROW_HEIGHT)

    # ---------------- 绘制 ----------------
    def paint(self, painter: QPainter, option, index) -> None:
        item = index.data(RESULT_ITEM_ROLE)
        if item is None:
            super().paint(painter, option, index)
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = self._hover_row == index.row() or bool(
            option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.fillRect(rect, token_color("bg_selected"))
        elif hovered:
            painter.fillRect(rect, token_color("bg_hover"))
        else:
            painter.fillRect(rect, token_color("bg_card"))
        # 行间细分隔线
        painter.setPen(QPen(token_color("line_divider"), 1))
        painter.drawLine(rect.left() + 10, rect.bottom(),
                         rect.right() - 10, rect.bottom())
        if selected and index.column() == 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(token_color("accent_start"))
            painter.drawRoundedRect(
                QRectF(rect.left() + 3, rect.top() + 9, 3, rect.height() - 18),
                1.5, 1.5)

        col = index.column()
        if col == 0:
            self._paint_file(painter, option, index, item, rect)
        elif col == 1:
            self._paint_score(painter, option, item, rect)
        elif col == 2:
            self._paint_cutoff(painter, option, item, rect)
        elif col == 3:
            self._paint_dr(painter, option, item, rect)
        elif col == 4:
            self._paint_verdict(painter, option, item, rect)
        elif col == 5:
            self._paint_marks(painter, option, index, rect)
        painter.restore()

    # ---------------- 各列 ----------------
    def _paint_file(self, painter, option, index, item, rect) -> None:
        x0 = rect.left() + 12
        x1 = rect.right() - 12
        cy = rect.center().y() + 0.5

        tile = QRectF(x0, cy - 14, 28, 28)
        painter.setPen(QPen(token_color("line_border"), 1))
        painter.setBrush(token_color("accent_soft"))
        painter.drawRoundedRect(tile, 7, 7)
        char = (str(item.filename or item.stem or "?")).strip()[:1]
        char = char.upper() if char.isascii() else char
        tile_font = _ui_font(option.font, 12, QFont.Weight.DemiBold)
        painter.setFont(tile_font)
        painter.setPen(token_color("accent_text"))
        painter.drawText(tile, Qt.AlignmentFlag.AlignCenter, char)

        text_x = tile.right() + 10
        col_w = rect.width()
        spark_w = 0
        # 1280 档列宽较窄时让位给文件名；1440 档显示频谱缩略图
        if col_w >= 280:
            spark_w = int(min(88, max(56, col_w - 250)))
        if spark_w:
            spark_rect = QRectF(x1 - spark_w, cy - 14, spark_w, 28)
            points = index.siblingAtColumn(0).data(SPECTRUM_ROLE)
            line = token_color("spectrum_curve")
            paint_sparkline(
                painter, spark_rect, points, line,
                fill_color=QColor(line.red(), line.green(), line.blue(), 40))
            right_limit = spark_rect.left() - 10
        else:
            right_limit = x1
        avail = max(24.0, right_limit - text_x)

        title_font = _ui_font(option.font, 13, QFont.Weight.Medium)
        painter.setFont(title_font)
        fm_title = QFontMetrics(title_font)
        title = fm_title.elidedText(
            str(item.filename or ""), Qt.TextElideMode.ElideRight,
            int(avail))
        painter.setPen(token_color("text_primary"))
        painter.drawText(QRectF(text_x, rect.top() + 7, avail, 19),
                         Qt.AlignmentFlag.AlignLeft
                         | Qt.AlignmentFlag.AlignVCenter, title)

        sub_font = _ui_font(option.font, 11)
        painter.setFont(sub_font)
        fm_sub = QFontMetrics(sub_font)
        subtitle = item_subtitle(item)
        if subtitle:
            subtitle = fm_sub.elidedText(
                subtitle, Qt.TextElideMode.ElideRight, int(avail))
            painter.setPen(token_color("text_secondary"))
            painter.drawText(QRectF(text_x, rect.top() + 25, avail, 16),
                             Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter, subtitle)

    def _paint_score(self, painter, option, item, rect) -> None:
        x0 = rect.left() + 12
        x1 = rect.right() - 10
        cy = rect.center().y() + 0.5
        value = score_value(item)
        tone = verdict_for(item)[1]
        bar_w = min(42.0, max(28.0, (x1 - x0) - 34.0))
        bar_rect = QRectF(x0, cy - 3, bar_w, 6)
        paint_score_bar(painter, bar_rect, value or 0,
                        tone_color(tone if value is not None else "neutral"))
        font = _mono_font(option.font, 13, QFont.Weight.DemiBold)
        painter.setFont(font)
        text = f"{round(value):d}" if value is not None else "—"
        painter.setPen(token_color("text_primary" if value is not None
                                   else "text_muted"))
        text_rect = QRectF(bar_rect.right() + 6, rect.top(),
                           max(20.0, x1 - (bar_rect.right() + 6)),
                           rect.height())
        painter.drawText(text_rect,
                         Qt.AlignmentFlag.AlignRight
                         | Qt.AlignmentFlag.AlignVCenter, text)

    def _paint_cutoff(self, painter, option, item, rect) -> None:
        done = item.status == "done"
        try:
            cutoff = float(item.cutoff_60db or 0)
        except (TypeError, ValueError):
            cutoff = 0.0
        valid = bool(done and cutoff > 0)
        text = f"{cutoff / 1000:.1f} kHz" if valid else "—"
        painter.setFont(_mono_font(option.font, 12, QFont.Weight.Medium))
        painter.setPen(token_color("text_primary" if valid else "text_muted"))
        painter.drawText(QRectF(rect.left() + 12, rect.top(),
                                rect.width() - 20, rect.height()),
                         Qt.AlignmentFlag.AlignLeft
                         | Qt.AlignmentFlag.AlignVCenter, text)

    def _paint_dr(self, painter, option, item, rect) -> None:
        done = item.status == "done"
        try:
            dr = float(item.dr or 0)
        except (TypeError, ValueError):
            dr = 0.0
        text = f"{dr:.1f} dB" if done and dr > 0 else "—"
        painter.setFont(_mono_font(option.font, 12, QFont.Weight.Medium))
        painter.setPen(token_color("text_primary" if done and dr > 0
                                   else "text_muted"))
        painter.drawText(QRectF(rect.left() + 12, rect.top(),
                                rect.width() - 20, rect.height()),
                         Qt.AlignmentFlag.AlignLeft
                         | Qt.AlignmentFlag.AlignVCenter, text)

    def _paint_verdict(self, painter, option, item, rect) -> None:
        label, tone = verdict_for(item)
        self._draw_pill(painter, option, rect, label, tone,
                        font_px=11, max_width=rect.width() - 20)

    def _paint_marks(self, painter, option, index, rect) -> None:
        rows = index.data(MARK_ROLE) or []
        text, tone = mark_summary(rows)
        if not text:
            painter.setFont(_ui_font(option.font, 12))
            painter.setPen(token_color("text_muted"))
            painter.drawText(QRectF(rect.left() + 12, rect.top(),
                                    rect.width() - 20, rect.height()),
                             Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter, "—")
            return
        self._draw_pill(painter, option, rect, text, tone,
                        font_px=11, max_width=rect.width() - 20)

    def _draw_pill(self, painter, option, rect, text, tone,
                   font_px=11, max_width=100.0) -> None:
        font = _ui_font(option.font, font_px, QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        label = fm.elidedText(str(text), Qt.TextElideMode.ElideRight,
                              max(20, int(max_width - 26)))
        text_w = fm.horizontalAdvance(label)
        width = min(max_width, max(38.0, text_w + 25.0))
        height = 22.0
        pill = QRectF(rect.left() + 12, rect.center().y() - height / 2 + 0.5,
                      width, height)
        bg, border, fg = badge_colors(tone)
        painter.setPen(QPen(border, 1))
        painter.setBrush(bg)
        painter.drawRoundedRect(pill, height / 2, height / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fg)
        painter.drawEllipse(QRectF(pill.left() + 8, pill.center().y() - 2.5,
                                   5, 5))
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(QRectF(pill.left() + 17, pill.top(),
                                pill.width() - 21, pill.height()),
                         Qt.AlignmentFlag.AlignLeft
                         | Qt.AlignmentFlag.AlignVCenter, label)