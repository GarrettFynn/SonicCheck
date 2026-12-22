#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令面板（P2b-1）：Ctrl+K 唤起的动作搜索与执行浮层。

只读取 ActionRegistry 并调用已登记回调，不直接触碰控制器或业务数据。
支持：实时过滤、↑↓ 选择、Enter 执行、Esc 关闭、禁用原因提示、关闭后
焦点恢复；动作启用态每次绘制/执行前实时判定。
"""

from PyQt6.QtCore import QEvent, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QDialog,
                             QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QStyle,
                             QStyledItemDelegate, QVBoxLayout)

from widgets.action_registry import ActionRegistry, ActionSpec
from widgets.theme import SPACE_MD, SPACE_SM, color, icon

ROLE_ACTION = int(Qt.ItemDataRole.UserRole) + 1


class CommandPaletteDelegate(QStyledItemDelegate):
    """绘制分组标题、动作标题、快捷键与禁用态（不依赖 QSS item）。"""

    @staticmethod
    def _font(base: QFont, pixel_size: int, bold: bool = False) -> QFont:
        font = QFont(base)
        font.setPixelSize(pixel_size)
        font.setBold(bold)
        return font

    @staticmethod
    def _action(index):
        action = index.data(ROLE_ACTION)
        return action if isinstance(action, ActionSpec) else None

    def _show_section(self, index) -> bool:
        action = self._action(index)
        if action is None:
            return False
        if index.row() == 0:
            return True
        prev = self._action(index.sibling(index.row() - 1, 0))
        return prev is None or prev.section != action.section

    def sizeHint(self, option, index) -> QSize:
        if self._action(index) is None:
            return QSize(0, 44)
        return QSize(0, 52 if self._show_section(index) else 36)

    def paint(self, painter: QPainter, option, index) -> None:
        action = self._action(index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect)
        card = rect.adjusted(4, 2, -4, -2)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.setPen(QPen(color("accent_border"), 1))
            painter.setBrush(color("accent_soft"))
            painter.drawRoundedRect(card, 6, 6)
            painter.fillRect(
                QRectF(card.left(), card.top() + 6, 2,
                       max(0.0, card.height() - 12)),
                color("accent_start"))
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("bg_hover"))
            painter.drawRoundedRect(card, 6, 6)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

        inner = card.adjusted(12, 0, -12, 0)
        if action is None:
            painter.setFont(self._font(option.font, 12))
            painter.setPen(color("text_muted"))
            painter.drawText(
                inner, int(Qt.AlignmentFlag.AlignLeft
                           | Qt.AlignmentFlag.AlignVCenter),
                "没有匹配的命令")
            painter.restore()
            return

        enabled = action.is_enabled()
        show_section = self._show_section(index)
        title_top = card.top()
        if show_section:
            painter.setFont(self._font(option.font, 10))
            painter.setPen(color("text_secondary"))
            painter.drawText(
                QRectF(inner.left() + 2, card.top() + 4, inner.width() - 4,
                       16),
                int(Qt.AlignmentFlag.AlignLeft
                    | Qt.AlignmentFlag.AlignVCenter),
                action.section)
            title_top = card.top() + 20

        right_text = ""
        if not enabled:
            right_text = "不可用"
        elif action.shortcut:
            right_text = action.shortcut
        right_font = self._font(option.font, 11)
        right_fm = QFontMetrics(right_font)
        right_width = (right_fm.horizontalAdvance(right_text) + 8
                       if right_text else 0)

        title_font = self._font(option.font, 13)
        title_fm = QFontMetrics(title_font)
        title_width = max(20, int(inner.width() - right_width - 12))
        title = title_fm.elidedText(
            action.title, Qt.TextElideMode.ElideRight, title_width)
        painter.setFont(title_font)
        painter.setPen(color("text_primary" if enabled else "text_disabled"))
        painter.drawText(
            QRectF(inner.left() + 2, title_top, title_width,
                   card.bottom() - title_top - 2),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            title)

        if right_text:
            painter.setFont(right_font)
            right_color = "text_disabled" if not enabled else (
                "text_secondary" if selected else "text_muted")
            painter.setPen(color(right_color))
            painter.drawText(
                QRectF(inner.right() - right_width, title_top, right_width,
                       card.bottom() - title_top - 2),
                int(Qt.AlignmentFlag.AlignRight
                    | Qt.AlignmentFlag.AlignVCenter),
                right_text)
        painter.restore()


class CommandPalette(QDialog):
    """非阻塞模态浮层；动作执行走 ActionSpec.execute()。"""

    action_triggered = pyqtSignal(str)

    def __init__(self, registry: ActionRegistry, parent=None):
        super().__init__(parent)
        self._registry = registry
        self._return_focus = None

        self.setObjectName("CommandPalette")
        self.setWindowTitle("命令面板")
        self.setAccessibleName("命令面板")
        self.setWindowFlags(Qt.WindowType.Dialog
                            | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setFixedSize(560, 544)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.card = QFrame(self)
        self.card.setObjectName("PaletteCard")
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        self.edit_search = QLineEdit(self.card)
        self.edit_search.setObjectName("PaletteSearch")
        self.edit_search.setAccessibleName("命令面板搜索")
        self.edit_search.setPlaceholderText("输入命令或搜索动作…")
        self.edit_search.setClearButtonEnabled(True)
        self.edit_search.setMinimumHeight(38)
        self.edit_search.addAction(
            icon("search", "text_muted", 14),
            QLineEdit.ActionPosition.LeadingPosition)
        self.edit_search.installEventFilter(self)
        self.edit_search.textChanged.connect(self._on_query_changed)
        lay.addWidget(self.edit_search)

        self.list = QListWidget(self.card)
        self.list.setObjectName("PaletteList")
        self.list.setAccessibleName("命令列表")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list.setMouseTracking(True)
        self.list.setUniformItemSizes(False)
        self.list.setItemDelegate(CommandPaletteDelegate(self.list))
        self.list.currentRowChanged.connect(self._on_current_changed)
        self.list.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self.list, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(2, 0, 2, 0)
        foot.setSpacing(SPACE_SM)
        self.lbl_status = QLabel("", self.card)
        self.lbl_status.setObjectName("PaletteStatus")
        self.lbl_status.setMinimumWidth(0)
        self.lbl_hint = QLabel("↑↓ 选择 · Enter 执行 · Esc 关闭", self.card)
        self.lbl_hint.setObjectName("PaletteHint")
        foot.addWidget(self.lbl_status, 1)
        foot.addWidget(self.lbl_hint)
        lay.addLayout(foot)

        self._populate("")

    # ---------------- 打开 / 关闭 / 焦点 ----------------
    def open_palette(self, initial_query: str = "") -> None:
        if self.isVisible():
            self.edit_search.setFocus()
            self.edit_search.selectAll()
            return
        focused = QApplication.focusWidget()
        if focused is not None and (focused is self
                                    or self.isAncestorOf(focused)):
            focused = None
        if focused is None and self.parentWidget() is not None:
            focused = self.parentWidget().focusWidget()
        self._return_focus = focused

        self.edit_search.blockSignals(True)
        self.edit_search.setText(initial_query)
        self.edit_search.blockSignals(False)
        self._populate(initial_query)
        self._center_on_parent()
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit_search.setFocus(Qt.FocusReason.PopupFocusReason)
        self.edit_search.selectAll()

    def _center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        rect = parent.window().frameGeometry()
        x = rect.left() + max(0, (rect.width() - self.width()) // 2)
        y = rect.top() + max(24, (rect.height() - self.height()) // 3)
        self.move(x, y)

    def _restore_focus(self) -> None:
        target = self._return_focus
        self._return_focus = None
        if target is None:
            return
        try:
            owner = target.window()
            if owner is not None and owner is not self:
                owner.activateWindow()
            target.setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:
            pass

    def reject(self) -> None:
        self._restore_focus()
        super().reject()

    def closeEvent(self, event) -> None:
        self._restore_focus()
        super().closeEvent(event)

    # ---------------- 过滤与状态 ----------------
    def _populate(self, query: str = "") -> None:
        self.list.blockSignals(True)
        self.list.clear()
        actions = self._registry.search(query)
        if actions:
            for action in actions:
                item = QListWidgetItem(action.title)
                item.setData(ROLE_ACTION, action)
                item.setFlags(Qt.ItemFlag.ItemIsSelectable
                              | Qt.ItemFlag.ItemIsEnabled)
                if not action.is_enabled():
                    item.setToolTip(action.disabled_hint)
                self.list.addItem(item)
        else:
            item = QListWidgetItem("没有匹配的命令")
            item.setData(ROLE_ACTION, None)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if actions else -1)
        self._on_current_changed(self.list.currentRow())

    def _on_query_changed(self, text: str) -> None:
        self._populate(text)

    @staticmethod
    def _item_action(item):
        if item is None:
            return None
        action = item.data(ROLE_ACTION)
        return action if isinstance(action, ActionSpec) else None

    def _set_status(self, text: str, state: str = "") -> None:
        self.lbl_status.setText(text)
        self.lbl_status.setToolTip(text)
        if self.lbl_status.property("state") != state:
            self.lbl_status.setProperty("state", state)
            style = self.lbl_status.style()
            if style is not None:
                style.unpolish(self.lbl_status)
                style.polish(self.lbl_status)

    def _on_current_changed(self, row: int) -> None:
        action = self._item_action(self.list.item(row))
        if action is not None and not action.is_enabled():
            self._set_status(
                f"{action.title}：{action.disabled_hint}", "warn")
        else:
            self._set_status("", "")

    # ---------------- 选择与执行 ----------------
    def _move_current(self, delta: int) -> None:
        count = self.list.count()
        if count <= 0 or self._item_action(self.list.item(0)) is None:
            return
        row = self.list.currentRow()
        if row < 0:
            row = 0 if delta > 0 else count - 1
        else:
            row = max(0, min(count - 1, row + delta))
        self.list.setCurrentRow(row)
        self.list.scrollToItem(self.list.item(row))

    def activate_current(self) -> bool:
        action = self._item_action(self.list.currentItem())
        if action is None:
            return False
        if not action.is_enabled():
            self._set_status(
                f"{action.title}：{action.disabled_hint}", "warn")
            return False
        self.close()
        self.action_triggered.emit(action.id)
        return action.execute()

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        self.list.setCurrentItem(item)
        self.activate_current()

    # ---------------- 键盘 ----------------
    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit_search and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                self._move_current(1)
                return True
            if key == Qt.Key.Key_Up:
                self._move_current(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.activate_current()
                return True
            if key == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
            return
        if key == Qt.Key.Key_Down:
            self._move_current(1)
            return
        if key == Qt.Key.Key_Up:
            self._move_current(-1)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate_current()
            return
        super().keyPressEvent(event)