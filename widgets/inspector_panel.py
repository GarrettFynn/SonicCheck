#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""右侧 Inspector（P1 只读 → P2c-1 只读展示接管）。

P2c-1 起 Inspector 承担三类只读展示：
- 详情：选中行的核心证据 + 完整元数据（接管 DetailDialog 展示职责）；
- 对比：重复组的只读指标表 + 双文件叠加频谱（接管 CompareDialog 的
  MODE_COMPARE 展示职责；MODE_DEDUPE 写确认仍保留原对话框）；
- 结果：整库顾问 / 自然语言查询 / 传输校验等只读结果，不再弹模态框。

旧版 DetailDialog / CompareDialog 仍由控制器通过兼容入口按需打开。
"""

from pathlib import Path

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QComboBox,
                             QFormLayout, QFrame, QHBoxLayout, QHeaderView,
                             QLabel, QPlainTextEdit, QPushButton, QScrollArea,
                             QSizePolicy, QStackedWidget, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from models.result_item import STATUS_DONE
from widgets.compare_dialog import METRIC_ROWS
from widgets.result_style import (duration_text, format_text, item_subtitle,
                                  score_value, tone_color, tone_token,
                                  verdict_for, verdict_summary)
from widgets.spectrum_view import SpectrumView
from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS, color, icon
from widgets.ui_kit import Badge, EmptyState, SegmentedControl


def _fmt_size(path: str) -> str:
    try:
        size = Path(path).stat().st_size
    except OSError:
        return "未知"
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.1f} MB"
    return f"{size / 1024:.1f} KB"


def _display_paths(files) -> list[str]:
    """对比表「文件路径」行的显示文本（BL-010，Qt-free 纯函数）。

    - 同组内文件名唯一 → 只显示文件名（与现状一致）；
    - 同组内同名 ≥2 列 → 每个重名列显示「文件名 + 自下而上最少 k 级
      父目录」（k≥1，'/' 连接，不含盘符 / 根锚点）；父目录也同名则
      继续向上取，直到该后缀在同组所有列中唯一；
    - 取到路径顶仍相同（完整路径完全相同）→ 回退只显示文件名。
    完整路径的 tooltip 由调用方另行设置，不受本函数影响。
    """
    full_paths = []
    for f in files:
        try:
            raw = getattr(f, "filepath", "")
        except Exception:
            raw = ""
        full_paths.append(str(raw) if raw else "")
    names = []
    parents = []
    for fp in full_paths:
        p = Path(fp)
        names.append((p.name or fp) if fp else "—")
        parts = [s for s in p.parts if s and s not in (p.anchor, p.drive)]
        parents.append(parts[:-1] if len(parts) > 1 else [])
    counts = {}
    for n in names:
        counts[n] = counts.get(n, 0) + 1
    displays = list(names)
    for n, cnt in counts.items():
        if cnt < 2:
            continue
        idxs = [i for i, x in enumerate(names) if x == n]
        depth = {i: 1 for i in idxs}
        max_depth = {i: len(parents[i]) for i in idxs}
        texts = {}
        while True:
            for i in idxs:
                k = min(depth[i], max_depth[i])
                tail = parents[i][len(parents[i]) - k:] if k > 0 else []
                texts[i] = "/".join(tail + [n])
            dup = [i for i in idxs
                   if sum(1 for j in idxs if texts[j] == texts[i]) > 1]
            if not dup:
                break
            moved = False
            for i in dup:
                if depth[i] < max_depth[i]:
                    depth[i] += 1
                    moved = True
            if not moved:
                break
        for i in idxs:
            if sum(1 for j in idxs if texts[j] == texts[i]) > 1:
                displays[i] = n
            else:
                displays[i] = texts[i]
    return displays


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
    legacy_detail_requested = pyqtSignal(str)
    legacy_compare_requested = pyqtSignal()
    marks_requested = pyqtSignal(str)
    suggestion_review_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InspectorPanel")
        self.setProperty("class", "Card")
        self.setMinimumWidth(224)
        self.setMaximumWidth(320)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Expanding)
        self._item = None
        self._compare_groups = []
        self._result_payload = None
        self._result_action_callback = None
        self._mode = "empty"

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

        self.mode_bar = SegmentedControl(["详情", "对比", "结果"], 0, self)
        self.mode_bar.currentChanged.connect(self._on_mode_clicked)
        self.mode_bar.hide()
        lay.addWidget(self.mode_bar)

        self.stack = QStackedWidget(self)
        self.empty_state = EmptyState(
            "选择一首曲目",
            "单击结果表中的行查看判定、频谱与指标；详情、对比与只读结果都在此展示。",
            "wave", self)
        self.stack.addWidget(self.empty_state)
        self._content = self._build_content()
        self._scroll = self._make_scroll(self._content)
        self.stack.addWidget(self._scroll)
        self._compare_scroll = self._make_scroll(self._build_compare_page())
        self.stack.addWidget(self._compare_scroll)
        self._result_scroll = self._make_scroll(self._build_result_page())
        self.stack.addWidget(self._result_scroll)
        self.stack.setCurrentWidget(self.empty_state)
        lay.addWidget(self.stack, 1)

    def _make_scroll(self, page: QWidget) -> QScrollArea:
        scroll = QScrollArea(self)
        scroll.setObjectName("InspectorScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        scroll.setWidget(page)
        return scroll

    # ---------------- 详情页 ----------------
    def _build_content(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_XS)

        self.lbl_name = QLabel("—", page)
        self.lbl_name.setObjectName("InspectorFilename")
        self.lbl_name.setWordWrap(True)
        self.lbl_name.setMinimumWidth(0)
        self.lbl_name.setSizePolicy(QSizePolicy.Policy.Ignored,
                                    QSizePolicy.Policy.Preferred)
        self.lbl_name.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl_name)

        self.lbl_meta = QLabel("—", page)
        self.lbl_meta.setObjectName("InspectorMeta")
        self.lbl_meta.setWordWrap(True)
        self.lbl_meta.setMinimumWidth(0)
        self.lbl_meta.setSizePolicy(QSizePolicy.Policy.Ignored,
                                    QSizePolicy.Policy.Preferred)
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
        self.lbl_summary.setMinimumWidth(0)
        self.lbl_summary.setSizePolicy(QSizePolicy.Policy.Ignored,
                                       QSizePolicy.Policy.Preferred)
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
        self.lbl_spec_empty.setMinimumWidth(0)
        self.lbl_spec_empty.setSizePolicy(QSizePolicy.Policy.Ignored,
                                          QSizePolicy.Policy.Preferred)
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

        # 完整详情（接管 DetailDialog 的展示字段）
        detail_card = QFrame(page)
        detail_card.setProperty("class", "Inset")
        form = QFormLayout(detail_card)
        form.setContentsMargins(SPACE_SM, SPACE_XS + 2, SPACE_SM,
                                SPACE_XS + 2)
        form.setHorizontalSpacing(SPACE_SM)
        form.setVerticalSpacing(2)
        self.detail_values = {}
        for key, title in (
                ("path", "完整路径"), ("size", "文件大小"),
                ("tag_title", "歌名(标签)"), ("tag_artist", "歌手(标签)"),
                ("format", "格式 / 编码"), ("tech", "采样 / 位深"),
                ("bitrate", "比特率"), ("duration", "时长 / 声道"),
                ("cut40", "-40dB 截止"), ("cut60", "-60dB 截止"),
                ("cut80", "-80dB 截止"), ("cliff", "频谱断崖"),
                ("correlation", "立体声相关"), ("peak", "峰值电平"),
                ("score", "综合评分"), ("verdict", "判定"),
                ("reasons", "判定原因")):
            k = QLabel(title, detail_card)
            k.setProperty("class", "InspectorMeta")
            v = QLabel("—", detail_card)
            v.setProperty("class", "InspectorDetailValue")
            v.setWordWrap(True)
            v.setMinimumWidth(0)
            v.setSizePolicy(QSizePolicy.Policy.Ignored,
                            QSizePolicy.Policy.Preferred)
            v.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(k, v)
            self.detail_values[key] = v
        lay.addWidget(detail_card)

        # P2c-2：写动作入口（只负责带当前曲目打开既有确认对话框；不直接写）
        actions_card = QFrame(page)
        actions_card.setProperty("class", "Inset")
        act_lay = QVBoxLayout(actions_card)
        act_lay.setContentsMargins(SPACE_SM, SPACE_XS + 2, SPACE_SM,
                                   SPACE_XS + 2)
        act_lay.setSpacing(SPACE_XS)
        act_head = QLabel("处置入口（打开后仍需确认）", actions_card)
        act_head.setProperty("class", "InspectorSectionHead")
        act_lay.addWidget(act_head)
        self.btn_open_marks = QPushButton("待处理队列（预填当前曲目）…",
                                          actions_card)
        self.btn_open_marks.setProperty("class", "ghost")
        self.btn_open_marks.setToolTip(
            "打开待处理队列；若当前曲目有待处理标记则预选该行"
            "（保留/忽略/移入隔离区仍需在对话框中确认）")
        self.btn_open_marks.clicked.connect(self._emit_marks_request)
        act_lay.addWidget(self.btn_open_marks)
        self.btn_open_ai_review = QPushButton("AI 建议复核（预填当前组）…",
                                              actions_card)
        self.btn_open_ai_review.setProperty("class", "ghost")
        self.btn_open_ai_review.setToolTip(
            "打开已缓存的 AI 重复组保留建议复核；若当前曲目在建议组中则"
            "预选该组（采用/忽略/撤销仍需在对话框中确认，不自动发请求）")
        self.btn_open_ai_review.clicked.connect(
            self._emit_suggestion_review_request)
        act_lay.addWidget(self.btn_open_ai_review)
        lay.addWidget(actions_card)

        # 兼容入口：旧版详情窗口（默认展示已在 Inspector）
        self.btn_legacy_detail = QPushButton("旧版详情窗口（兼容）", page)
        self.btn_legacy_detail.setProperty("class", "inspectorLink")
        self.btn_legacy_detail.setToolTip(
            "仍打开独立 DetailDialog 窗口（兼容入口；默认单击已在 Inspector 展示，双击为本地播放）")
        self.btn_legacy_detail.clicked.connect(self._emit_legacy_detail)
        lay.addWidget(self.btn_legacy_detail,
                      alignment=Qt.AlignmentFlag.AlignLeft)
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

    # ---------------- 对比页 ----------------
    def _build_compare_page(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_XS)

        self.lbl_compare_hint = QLabel("—", page)
        self.lbl_compare_hint.setProperty("class", "InspectorMeta")
        self.lbl_compare_hint.setWordWrap(True)
        self.lbl_compare_hint.setMinimumWidth(0)
        self.lbl_compare_hint.setSizePolicy(QSizePolicy.Policy.Ignored,
                                            QSizePolicy.Policy.Preferred)
        lay.addWidget(self.lbl_compare_hint)

        self.compare_group_combo = QComboBox(page)
        self.compare_group_combo.setObjectName("InspectorCompareGroup")
        self.compare_group_combo.setToolTip("选择要查看的重复组")
        self.compare_group_combo.currentIndexChanged.connect(
            self._show_compare_group)
        lay.addWidget(self.compare_group_combo)

        self.compare_table = QTableWidget(0, 1, page)
        self.compare_table.setObjectName("InspectorCompareTable")
        self.compare_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers)
        self.compare_table.setSelectionMode(
            QTableWidget.SelectionMode.NoSelection)
        self.compare_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.compare_table.verticalHeader().setVisible(False)
        self.compare_table.setWordWrap(False)
        self.compare_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.compare_table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.compare_table.setVerticalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.compare_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.compare_table.setMinimumHeight(160)
        lay.addWidget(self.compare_table)

        self.compare_spectrum = SpectrumView(page)
        self.compare_spectrum.setMinimumHeight(92)
        self.compare_spectrum.setFixedHeight(92)
        self.compare_spectrum.hide()
        lay.addWidget(self.compare_spectrum)

        self.btn_legacy_compare = QPushButton("旧版对比窗口（兼容）", page)
        self.btn_legacy_compare.setProperty("class", "inspectorLink")
        self.btn_legacy_compare.setToolTip(
            "仍打开独立 CompareDialog 窗口（兼容入口；只读对比默认在 Inspector 展示）")
        self.btn_legacy_compare.clicked.connect(
            lambda: self.legacy_compare_requested.emit())
        lay.addWidget(self.btn_legacy_compare,
                      alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        return page

    def _show_compare_group(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._compare_groups):
            return
        g = self._compare_groups[idx]
        files = list(getattr(g, "items", None) or [])
        self.lbl_compare_hint.setText(
            f"组「{g.label}」共 {len(files)} 个文件，按评分降序"
            + (f"；{g.fp_note}" if getattr(g, "fp_note", "") else ""))
        rows = list(METRIC_ROWS)
        path_displays = _display_paths(files)
        self.compare_table.clear()
        self.compare_table.setRowCount(len(rows))
        self.compare_table.setColumnCount(len(files) + 1)
        labels = ["指标"] + [str(f.filename) for f in files]
        self.compare_table.setHorizontalHeaderLabels(labels)
        for c, label in enumerate(labels):
            hitem = self.compare_table.horizontalHeaderItem(c)
            if hitem is not None:
                hitem.setToolTip(
                    str(getattr(files[c - 1], "filepath", "")) if c > 0
                    else label)
        for r, (name, getter) in enumerate(rows):
            head = QTableWidgetItem(name)
            self.compare_table.setItem(r, 0, head)
            for c, item in enumerate(files, start=1):
                try:
                    val = getter(item)
                except Exception:
                    val = "—"
                if name == "文件路径":
                    full_path = str(getattr(item, "filepath", "") or val)
                    display = path_displays[c - 1]
                else:
                    full_path = str(val)
                    display = str(val)
                cell = QTableWidgetItem(display)
                cell.setToolTip(full_path)
                self.compare_table.setItem(r, c, cell)
        # 窄 Inspector 下按表头/普通单元格算列宽并封顶，路径只放 tooltip；
        # 横向滚动改为像素级，避免整列跳档。
        hdr = self.compare_table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(False)
        fm = self.compare_table.fontMetrics()
        metric_w = max(68, fm.horizontalAdvance(labels[0]) + 24)
        for r in range(len(rows)):
            head = self.compare_table.item(r, 0)
            if head is not None:
                metric_w = max(metric_w, fm.horizontalAdvance(head.text()) + 24)
        self.compare_table.setColumnWidth(0, min(metric_w, 160))
        path_row = next((r for r, (name, _fn) in enumerate(rows)
                         if name == "文件路径"), -1)
        for c in range(1, len(labels)):
            max_w = fm.horizontalAdvance(labels[c]) + 24
            for r in range(len(rows)):
                if r == path_row:
                    continue
                cell = self.compare_table.item(r, c)
                if cell is not None:
                    max_w = max(max_w, fm.horizontalAdvance(cell.text()) + 24)
            self.compare_table.setColumnWidth(c, max(96, min(max_w, 240)))
        self.compare_table.resizeRowsToContents()
        hdr_h = max(hdr.height(), hdr.sizeHint().height())
        rows_h = sum(self.compare_table.rowHeight(r)
                     for r in range(self.compare_table.rowCount()))
        hb = self.compare_table.horizontalScrollBar()
        hbar_h = max(hb.sizeHint().height(), 10)
        frame = self.compare_table.frameWidth() * 2
        self.compare_table.setFixedHeight(
            hdr_h + rows_h + hbar_h + frame + 2)

        if len(files) == 2 and all(
                (getattr(i, "detail", None) or {}).get("spectrum")
                for i in files):
            s0, s1 = files
            d0 = s0.detail or {}
            cut = ((d0.get("cutoffs") or {}).get(
                "-60dB", getattr(s0, "cutoff_60db", 0)) or 0)
            self.compare_spectrum.setVisible(True)
            self.compare_spectrum.set_data(
                d0.get("spectrum", b""),
                cliff_freq=d0.get("cliff_freq", 0), cutoff_60db=cut)
            self.compare_spectrum.set_overlay((s1.detail or {}).get(
                "spectrum", b""))
        else:
            self.compare_spectrum.setVisible(False)
            self.compare_spectrum.set_overlay(b"")

    # ---------------- 结果页 ----------------
    def _build_result_page(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE_XS)

        self.result_title = QLabel("—", page)
        self.result_title.setObjectName("InspectorResultTitle")
        self.result_title.setWordWrap(True)
        self.result_title.setMinimumWidth(0)
        self.result_title.setSizePolicy(QSizePolicy.Policy.Ignored,
                                        QSizePolicy.Policy.Preferred)
        lay.addWidget(self.result_title)

        self.result_text = QLabel("—", page)
        self.result_text.setObjectName("InspectorResultText")
        self.result_text.setWordWrap(True)
        self.result_text.setMinimumWidth(0)
        self.result_text.setSizePolicy(QSizePolicy.Policy.Ignored,
                                       QSizePolicy.Policy.Preferred)
        self.result_text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.result_text)

        self.result_detail = QPlainTextEdit(page)
        self.result_detail.setObjectName("InspectorResultDetail")
        self.result_detail.setReadOnly(True)
        self.result_detail.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.result_detail.setMinimumHeight(220)
        self.result_detail.hide()
        lay.addWidget(self.result_detail)

        self.btn_result_action = QPushButton("", page)
        self.btn_result_action.setProperty("class", "ghost")
        self.btn_result_action.clicked.connect(self._on_result_action)
        self.btn_result_action.hide()
        lay.addWidget(self.btn_result_action,
                      alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        return page

    def _on_result_action(self) -> None:
        cb = self._result_action_callback
        if callable(cb):
            cb()

    # ---------------- 模式切换 ----------------
    def _update_mode_tabs(self) -> None:
        buttons = self.mode_bar.buttons
        if len(buttons) == 3:
            buttons[0].setEnabled(self._item is not None)
            buttons[1].setEnabled(bool(self._compare_groups))
            buttons[2].setEnabled(self._result_payload is not None)
        has_any = (self._item is not None or bool(self._compare_groups)
                   or self._result_payload is not None)
        self.mode_bar.setVisible(has_any)

    def _sync_mode_selection(self) -> None:
        idx = {"detail": 0, "compare": 1, "result": 2}.get(self._mode, -1)
        self.mode_bar.blockSignals(True)
        if idx >= 0:
            self.mode_bar.setCurrentIndex(idx)
        self.mode_bar.blockSignals(False)

    def _activate_mode(self, mode: str) -> None:
        self._mode = mode
        self._update_mode_tabs()
        self._sync_mode_selection()
        if mode == "detail":
            self.stack.setCurrentWidget(self._scroll)
        elif mode == "compare":
            self.stack.setCurrentWidget(self._compare_scroll)
        elif mode == "result":
            self.stack.setCurrentWidget(self._result_scroll)
        else:
            self.stack.setCurrentWidget(self.empty_state)

    def _on_mode_clicked(self, idx: int) -> None:
        if idx == 0 and self._item is not None:
            self._activate_mode("detail")
        elif idx == 1 and self._compare_groups:
            self._activate_mode("compare")
        elif idx == 2 and self._result_payload is not None:
            self._activate_mode("result")
        else:
            self._sync_mode_selection()

    def _emit_legacy_detail(self) -> None:
        if self._item is not None:
            self.legacy_detail_requested.emit(
                str(getattr(self._item, "filepath", "") or ""))

    def _emit_marks_request(self) -> None:
        if self._item is not None:
            self.marks_requested.emit(
                str(getattr(self._item, "filepath", "") or ""))

    def _emit_suggestion_review_request(self) -> None:
        if self._item is not None:
            self.suggestion_review_requested.emit(
                str(getattr(self._item, "filepath", "") or ""))

    # ---------------- 数据 ----------------
    @property
    def current_item(self):
        return self._item

    @property
    def current_mode(self) -> str:
        return self._mode

    @property
    def current_compare_groups(self) -> list:
        return list(self._compare_groups)

    @property
    def current_result(self):
        return self._result_payload

    def clear(self) -> None:
        self._item = None
        self._compare_groups = []
        self._result_payload = None
        self._result_action_callback = None
        self._mode = "empty"
        self.spectrum.set_data(b"")
        self.compare_spectrum.set_data(b"")
        self.compare_spectrum.set_overlay(b"")
        self.compare_spectrum.hide()
        self.compare_group_combo.blockSignals(True)
        self.compare_group_combo.clear()
        self.compare_group_combo.blockSignals(False)
        self.compare_table.setRowCount(0)
        self.compare_table.setColumnCount(1)
        self.result_title.setText("—")
        self.result_text.setText("—")
        self.result_detail.clear()
        self.result_detail.hide()
        self.btn_result_action.hide()
        self.mode_bar.hide()
        self._sync_mode_selection()
        self.stack.setCurrentWidget(self.empty_state)
        self._scroll.verticalScrollBar().setValue(0)
        self._compare_scroll.verticalScrollBar().setValue(0)
        self._result_scroll.verticalScrollBar().setValue(0)

    def clear_selection(self) -> None:
        """列表无选中行时调用：清详情；对比/结果展示保持不被打断。"""
        self._item = None
        if self._mode in ("detail", "empty"):
            self._mode = "empty"
            self._sync_mode_selection()
            self.stack.setCurrentWidget(self.empty_state)
        self._update_mode_tabs()

    def show_detail(self, item) -> None:
        self.set_item(item)

    def focus_detail(self) -> bool:
        """P3：Enter 展开/聚焦 Inspector 详情（无选中曲目时返回 False）。"""
        if self._item is None:
            return False
        if self._mode != "detail":
            self._activate_mode("detail")
        else:
            self.stack.setCurrentWidget(self._scroll)
        self._scroll.setFocus(Qt.FocusReason.ShortcutFocusReason)
        return True

    def set_item(self, item) -> None:
        if item is None:
            self.clear_selection()
            return
        self._item = item
        detail = item.detail or {}
        meta = detail.get("meta") or {}
        cutoffs = detail.get("cutoffs") or {}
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
                               cutoff_60db=cutoff if item.status == STATUS_DONE else 0)
        self.spectrum.set_overlay(b"")
        has_spec = bool(raw_spec)
        self.spectrum.setVisible(has_spec)
        self.lbl_spec_empty.setVisible(not has_spec)
        self.lbl_cutoff.setText(
            f"{cutoff / 1000:.1f} kHz"
            if item.status == STATUS_DONE and cutoff > 0 else "—")
        self.ev_cutoff.setText(
            f"{cutoff / 1000:.1f} kHz"
            if item.status == STATUS_DONE and cutoff > 0 else "—")
        self.ev_dr.setText(f"DR {dr:.1f}"
                           if item.status == STATUS_DONE and dr > 0 else "—")
        self.ev_format.setText(format_text(item))

        tok = tone_token(tone)
        icon_name = "check" if tone == "ok" else (
            "clock" if tone in ("info",) or label in ("等待", "已取消")
            else "alert")
        for lbl in (self.ev_cutoff_icon, self.ev_dr_icon,
                    self.ev_format_icon):
            lbl.setPixmap(icon(icon_name, tok, 14).pixmap(14, 14))

        # 完整详情字段
        def _cut(key):
            try:
                return f"{float(cutoffs.get(key, 0) or 0):.0f} Hz"
            except (TypeError, ValueError):
                return "—"
        br = meta.get("bitrate", 0) or 0
        dur_s = meta.get("duration", 0) or 0
        try:
            dur_text = (f"{int(dur_s // 60)}:{int(dur_s % 60):02d}"
                        if dur_s else "—")
        except (TypeError, ValueError):
            dur_text = "—"
        try:
            corr = f"{float(detail.get('correlation', 0) or 0):.3f}"
        except (TypeError, ValueError):
            corr = "—"
        try:
            peak = f"{float(detail.get('peak', 0) or 0):.2f} dB"
        except (TypeError, ValueError):
            peak = "—"
        try:
            dr_text = f"{float(detail.get('dr', item.dr) or 0):.1f} dB"
        except (TypeError, ValueError):
            dr_text = "—"
        cliff_text = (f"{detail.get('cliff_freq', 0):.0f} Hz 处断崖"
                      if detail.get("cliff") else "无")
        values = {
            "path": str(item.filepath or "—"),
            "size": _fmt_size(str(item.filepath or "")),
            "tag_title": str(meta.get("title") or "—"),
            "tag_artist": str(meta.get("artist") or "—"),
            "format": f"{meta.get('format', '?')} / {meta.get('codec', '?')}",
            "tech": (f"{meta.get('sample_rate', 0)} Hz / "
                     f"{meta.get('bit_depth', 0)} bit"),
            "bitrate": f"{br // 1000} kbps" if br else "—",
            "duration": f"{dur_text} / {meta.get('channels', 0)} 声道",
            "cut40": _cut("-40dB"), "cut60": _cut("-60dB"),
            "cut80": _cut("-80dB"), "cliff": cliff_text,
            "correlation": corr, "peak": peak, "score": str(item.score),
            "verdict": verdict_for(item)[0],
            "reasons": "\n".join(item.fake_reasons) if item.fake_reasons else "—",
        }
        for key, label_w in self.detail_values.items():
            label_w.setText(values.get(key, "—"))
        has_path = bool(str(item.filepath or "").strip())
        self.btn_legacy_detail.setEnabled(has_path)
        self.btn_open_marks.setEnabled(has_path)
        self.btn_open_ai_review.setEnabled(has_path)

        self._activate_mode("detail")
        self._scroll.verticalScrollBar().setValue(0)

    def show_compare(self, groups: list, focus_item=None) -> None:
        self._compare_groups = list(groups or [])
        self.compare_group_combo.blockSignals(True)
        self.compare_group_combo.clear()
        for g in self._compare_groups:
            self.compare_group_combo.addItem(
                f"{getattr(g, 'label', '组')}（{len(getattr(g, 'items', []) or [])} 个）")
        idx = 0
        focus = focus_item if focus_item is not None else self._item
        if focus is not None:
            fp = getattr(focus, "filepath", None)
            for i, g in enumerate(self._compare_groups):
                if any(x is focus or (fp and getattr(x, "filepath", None) == fp)
                       for x in (getattr(g, "items", None) or [])):
                    idx = i
                    break
        if self._compare_groups:
            self.compare_group_combo.setCurrentIndex(idx)
        self.compare_group_combo.blockSignals(False)
        if self._compare_groups:
            self._show_compare_group(idx)
        else:
            self.lbl_compare_hint.setText("当前没有重复组")
            self.compare_table.setRowCount(0)
            self.compare_spectrum.hide()
        self._activate_mode("compare")
        self._compare_scroll.verticalScrollBar().setValue(0)

    def show_result(self, title: str, text: str, details: str = "",
                    tone: str = "info", action_text: str = "",
                    action_callback=None) -> None:
        self.result_title.setText(str(title or "—"))
        self.result_title.setProperty("tone", tone)
        self.result_text.setText(str(text or ""))
        details = str(details or "")
        self.result_detail.setPlainText(details)
        self.result_detail.setVisible(bool(details))
        self._result_action_callback = action_callback
        self.btn_result_action.setText(str(action_text or ""))
        self.btn_result_action.setVisible(bool(action_text))
        self._result_payload = {
            "title": str(title or ""), "text": str(text or ""),
            "details": details, "tone": tone,
            "action_text": str(action_text or ""),
        }
        self._activate_mode("result")
        self._result_scroll.verticalScrollBar().setValue(0)
        style = self.result_title.style()
        if style is not None:
            style.unpolish(self.result_title)
            style.polish(self.result_title)