#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库重复候选只读面板（v3.0.0 批 10，v3.0-1 自 CrossDupDialog 抽离）

纯视图：只展示 core.cross_dupes 的结果并发信号，自身不访问文件系统、
不写任何状态库。逐库处置由控制器执行。
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QHeaderView, QLabel,
                             QMessageBox, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget)

from core.cross_dupes import CACHE_NOTE, evidence_kind, \
    is_high_confidence_evidence
from widgets.theme import SPACE_MD, SPACE_SM, SPACE_XS

DUP_HEADERS = ["曲库", "歌名", "歌手", "格式", "时长", "证据", "路径"]
EVIDENCE_LABELS = {
    "hash": "哈希一致",
    "signature": "内容签名一致",
    "fingerprint": "声纹相似",
    "weak_name": "同名弱候选（仅参考）",
}
STALE_NOTE = "文件已变化，请重新扫描"


def evidence_label(token: str) -> str:
    """证据 token → 中文标签（fingerprint 附带相似度）"""
    tok = str(token or "")
    kind = evidence_kind(tok)
    if kind == "fingerprint":
        try:
            sim = float(tok.split(":", 1)[1])
            return f"声纹相似 {sim:.2f}"
        except (IndexError, ValueError):
            return EVIDENCE_LABELS["fingerprint"]
    return EVIDENCE_LABELS.get(kind, tok)


def _fmt_duration(value) -> str:
    try:
        sec = float(value or 0)
    except (TypeError, ValueError):
        sec = 0.0
    if sec <= 0:
        return "—"
    total = int(round(sec))
    return f"{total // 60}:{total % 60:02d}"


def _group_view(g) -> dict:
    if isinstance(g, dict):
        return {
            "label": str(g.get("label") or ""),
            "members": list(g.get("members") or []),
            "evidence": list(g.get("evidence") or []),
            "weak": bool(g.get("weak")),
        }
    return {
        "label": str(getattr(g, "label", "") or ""),
        "members": list(getattr(g, "members", []) or []),
        "evidence": list(getattr(g, "evidence", []) or []),
        "weak": bool(getattr(g, "weak", False)),
    }


def _member_view(m, group_weak: bool, group_evidence: list) -> dict:
    if hasattr(m, "to_dict"):
        d = m.to_dict()
    elif isinstance(m, dict):
        d = dict(m)
    else:
        d = {}
    d["group_weak"] = bool(group_weak)
    d["group_evidence"] = list(group_evidence)
    return d


class CrossDupPanel(QWidget):
    """跨库重复候选：高置信默认展示；弱同名默认隐藏且禁止处置。"""

    scan_requested = pyqtSignal()
    cancel_scan_requested = pyqtSignal()
    open_library_requested = pyqtSignal(str)
    quarantine_requested = pyqtSignal(list)   # [member dict]
    close_requested = pyqtSignal()            # 仅嵌入对话框时显示关闭按钮

    def __init__(self, parent=None, with_close: bool = False):
        super().__init__(parent)
        self.setProperty("class", "CardPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._groups = []
        self._meta = {}
        self._scanning = False
        self._build_ui(with_close=with_close)

    # ---------------- UI ----------------
    def _build_ui(self, with_close: bool = False) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE_MD, SPACE_MD, SPACE_MD, SPACE_MD)
        lay.setSpacing(SPACE_SM)

        self.summary_label = QLabel(
            "尚未扫描。点击「扫描候选」只读检查在线已扫描曲库的状态库；"
            "不修改任何文件，不自动计算全量 hash / 声纹。", self)
        self.summary_label.setProperty("class", "PanelSummary")
        self.summary_label.setWordWrap(True)
        lay.addWidget(self.summary_label)

        self.cache_note_label = QLabel(
            f"{CACHE_NOTE}（只读；弱同名仅参考，默认隐藏）", self)
        self.cache_note_label.setProperty("class", "MutedNote")
        self.cache_note_label.setWordWrap(True)
        lay.addWidget(self.cache_note_label)

        self.tree = QTreeWidget(self)
        self.tree.setColumnCount(len(DUP_HEADERS))
        self.tree.setHeaderLabels(DUP_HEADERS)
        self.tree.setSelectionMode(
            QTreeWidget.SelectionMode.SingleSelection)
        self.tree.setSelectionBehavior(
            QTreeWidget.SelectionBehavior.SelectRows)
        self.tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        self.tree.setAlternatingRowColors(True)
        hdr = self.tree.header()
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 3, 4, 5):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.tree, 1)

        self.btn_scan = QPushButton("扫描候选", self)
        self.btn_scan.setToolTip(
            "只读检查在线已扫描曲库的状态库缓存，按 hash / 内容签名 / 声纹 / "
            "弱同名分层发现跨库重复候选；不写库、不移动文件。")
        self.btn_cancel = QPushButton("取消扫描", self)
        self.btn_cancel.setEnabled(False)
        self.btn_open_lib = QPushButton("打开所在库", self)
        self.btn_open_lib.setToolTip(
            "切换到所选成员所属曲库（会清空当前结果；模态入口会先关闭本窗口）")
        self.btn_detail = QPushButton("查看详情", self)
        self.btn_quarantine = QPushButton("在该库移入隔离区…", self)
        self.btn_quarantine.setToolTip(
            "仅高置信、非 stale 的成员可处置；按所属曲库逐一确认，"
            "切库并移入该库的 _待清除/（不删除，可在该库撤销）")
        for b in (self.btn_scan, self.btn_cancel, self.btn_open_lib,
                  self.btn_detail, self.btn_quarantine):
            b.setProperty("class", "toolbar")
        row1 = QHBoxLayout()
        row1.setSpacing(SPACE_XS)
        for b in (self.btn_scan, self.btn_cancel, self.btn_open_lib,
                  self.btn_detail):
            row1.addWidget(b)
        row1.addStretch(1)
        lay.addLayout(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(SPACE_XS)
        row2.addWidget(self.btn_quarantine)
        row2.addStretch(1)
        self.chk_weak = QCheckBox("显示弱同名候选（仅参考）", self)
        self.chk_weak.setToolTip(
            "弱同名只表示歌名/文件名相同，内容未经验证；默认隐藏，"
            "即使显示也不可处置")
        row2.addWidget(self.chk_weak)
        self.btn_close = None
        if with_close:
            self.btn_close = QPushButton("关闭", self)
            self.btn_close.setProperty("class", "toolbar")
            self.btn_close.clicked.connect(self.close_requested.emit)
            row2.addWidget(self.btn_close)
        lay.addLayout(row2)

        self.btn_scan.clicked.connect(self.scan_requested.emit)
        self.btn_cancel.clicked.connect(self.cancel_scan_requested.emit)
        self.btn_open_lib.clicked.connect(self._emit_open_library)
        self.btn_detail.clicked.connect(self._show_detail)
        self.btn_quarantine.clicked.connect(self._emit_quarantine)
        self.chk_weak.toggled.connect(self._on_weak_toggled)
        self.tree.currentItemChanged.connect(self._on_selection_changed)
        self._update_buttons()

    # ---------------- 外部状态 ----------------
    def set_scanning(self, scanning: bool) -> None:
        self._scanning = bool(scanning)
        if self._scanning:
            self.summary_label.setText(
                "正在扫描跨库重复候选（只读检查状态库缓存，不改动任何文件）…")
        self._update_buttons()

    def set_notice(self, text: str) -> None:
        """显示可读提示（扫描失败/取消等），不清空已有列表"""
        self.summary_label.setText(str(text or ""))
        self._update_buttons()

    def set_progress(self, text: str) -> None:
        """扫描中的阶段/进度提示（v3.0-5；不改树与按钮状态）。"""
        if self._scanning:
            self.summary_label.setText(str(text or ""))

    def set_results(self, groups, meta=None) -> None:
        """填充分组树（groups 来自 core.cross_dupes.find_cross_duplicates）"""
        self._groups = list(groups or [])
        self._meta = dict(meta or {})
        self.tree.blockSignals(True)
        self.tree.clear()
        high_n = 0
        weak_n = 0
        for g in self._groups:
            gv = _group_view(g)
            weak = gv["weak"]
            if weak:
                weak_n += 1
            else:
                high_n += 1
            members = gv["members"]
            libs = []
            for m in members:
                mv = _member_view(m, weak, gv["evidence"])
                root = str(mv.get("library_root") or "")
                if root and root not in libs:
                    libs.append(root)
            top = QTreeWidgetItem([
                f"{gv['label']}（{len(members)} 首 / {len(libs)} 库）",
                "", "", "", "",
                "、".join(evidence_label(t) for t in gv["evidence"]) or "—",
                "",
            ])
            top.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "group", "weak": weak,
                "evidence": list(gv["evidence"]), "label": gv["label"],
            })
            tip = "弱同名候选，仅参考，禁止处置" if weak else "高置信跨库重复候选"
            top.setToolTip(0, tip)
            self.tree.addTopLevelItem(top)
            for m in members:
                mv = _member_view(m, weak, gv["evidence"])
                detail = mv.get("detail") or {}
                title = str(detail.get("title") or "").strip() \
                    or str(mv.get("filename") or mv.get("rel_path") or "")
                dur = _fmt_duration(detail.get("duration"))
                ev_text = "、".join(
                    evidence_label(t) for t in (mv.get("evidence") or [])) \
                    or "—"
                if mv.get("stale"):
                    ev_text += f"；{STALE_NOTE}"
                child = QTreeWidgetItem([
                    str(mv.get("library") or ""),
                    title,
                    str(detail.get("artist") or ""),
                    str(mv.get("format") or ""),
                    dur,
                    ev_text,
                    str(mv.get("rel_path") or ""),
                ])
                child.setData(0, Qt.ItemDataRole.UserRole, mv)
                child.setToolTip(6, str(mv.get("path") or ""))
                if mv.get("stale"):
                    child.setToolTip(5, STALE_NOTE)
                top.addChild(child)
            top.setExpanded(True)
        self.tree.blockSignals(False)
        self._apply_weak_visibility()
        self._update_summary(high_n, weak_n)
        self.tree.clearSelection()
        self._update_buttons()

    def _update_summary(self, high_n: int, weak_n: int) -> None:
        meta = self._meta
        online = list(meta.get("online") or [])
        offline = list(meta.get("offline") or [])
        unscanned = list(meta.get("unscanned") or [])
        errors = list(meta.get("errors") or [])
        tracks = int(meta.get("tracks") or 0)
        if not tracks:
            tracks = sum(int(x.get("tracks") or 0) for x in online
                         if isinstance(x, dict))
        n_online = len(online) or int(meta.get("libraries") or 0)
        parts = [
            f"跨库重复候选：高置信 {high_n} 组，弱同名 {weak_n} 组"
            "（默认隐藏，仅参考）",
            f"已扫描 {n_online} 个在线库 / {tracks} 首",
            f"离线 {len(offline)}",
            f"未扫描 {len(unscanned)}",
            f"读取失败 {len(errors)}",
        ]
        text = "；".join(parts) + f"。{meta.get('cache_note') or CACHE_NOTE}"
        text += "（只读，未改动任何文件）"
        if meta.get("truncated"):
            text += "；候选组数超过上限，仅显示前若干组"
        if meta.get("weak_truncated"):
            text += "；弱同名候选过多，已截断"
        if meta.get("partial"):
            notes = [str(x) for x in (meta.get("limit_notes") or []) if x]
            if notes:
                text += "；部分结果：" + "；".join(notes)
            elif meta.get("cancelled"):
                text += "；部分结果（扫描已取消）"
            else:
                text += "；部分结果（达到比较上限）"
        if meta.get("fp_skipped_reason"):
            text += f"；{meta['fp_skipped_reason']}"
        stale_n = int(meta.get("stale_members") or 0)
        if stale_n:
            text += f"；{stale_n} 个成员文件已变化，请重新扫描（禁止处置）"
        self.summary_label.setText(text)
        tips = []
        for o in offline:
            tips.append(f"离线：{o.get('name', '')}（{o.get('root', '')}）")
        for u in unscanned:
            tips.append(f"未扫描（不参与）：{u.get('name', '')}"
                        f"（{u.get('root', '')}）")
        for e in errors:
            tips.append(f"读取失败：{e.get('name', '')}：{e.get('error', '')}")
        self.summary_label.setToolTip("\n".join(tips))
        self.cache_note_label.setText(
            f"{meta.get('cache_note') or CACHE_NOTE}（只读；"
            "弱同名仅参考，默认隐藏）")

    # ---------------- 交互 ----------------
    def _on_weak_toggled(self, _checked: bool) -> None:
        self._apply_weak_visibility()
        if not (self.selected_member() and self._selected_item_visible()):
            self.tree.clearSelection()
        self._update_buttons()

    def _apply_weak_visibility(self) -> None:
        show = self.chk_weak.isChecked()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            data = top.data(0, Qt.ItemDataRole.UserRole) or {}
            top.setHidden(bool(data.get("weak")) and not show)

    def _on_selection_changed(self, *_args) -> None:
        self._update_buttons()

    def _selected_item_visible(self) -> bool:
        it = self.tree.currentItem()
        if it is None:
            return False
        top = it if it.parent() is None else it.parent()
        return not top.isHidden()

    def _update_buttons(self) -> None:
        member = self.selected_member()
        self.btn_scan.setEnabled(not self._scanning)
        self.btn_cancel.setEnabled(self._scanning)
        self.btn_open_lib.setEnabled(bool(member) and not self._scanning)
        self.btn_detail.setEnabled(bool(member) and not self._scanning)
        self.btn_quarantine.setEnabled(
            (not self._scanning) and self.is_actionable(member))

    @staticmethod
    def is_actionable(member) -> bool:
        if not isinstance(member, dict):
            return False
        if member.get("group_weak") or member.get("stale"):
            return False
        if not (member.get("library_root") and member.get("rel_path")):
            return False
        return is_high_confidence_evidence(member.get("evidence"))

    def selected_member(self):
        it = self.tree.currentItem()
        if it is None or it.parent() is None:
            return None
        if not self._selected_item_visible():
            return None
        data = it.data(0, Qt.ItemDataRole.UserRole)
        return dict(data) if isinstance(data, dict) else None

    # ---------------- 信号发射 ----------------
    def _emit_open_library(self) -> None:
        m = self.selected_member()
        if m and m.get("library_root"):
            self.open_library_requested.emit(str(m["library_root"]))

    def _emit_quarantine(self) -> None:
        m = self.selected_member()
        if self.is_actionable(m):
            self.quarantine_requested.emit([dict(m)])

    def _show_detail(self) -> None:
        m = self.selected_member()
        if not m:
            return
        detail = m.get("detail") or {}
        ev = "、".join(evidence_label(t) for t in (m.get("evidence") or []))
        lines = [
            f"曲库：{m.get('library', '')}",
            f"路径：{m.get('rel_path', '')}",
            f"绝对路径：{m.get('path', '')}",
            f"歌名：{detail.get('title', '') or m.get('filename', '')}",
            f"歌手：{detail.get('artist', '')}",
            f"专辑：{detail.get('album', '')}",
            f"格式：{m.get('format', '')}",
            f"时长：{_fmt_duration(detail.get('duration'))}",
            f"DR：{detail.get('dr', '—')}",
            f"评分：{m.get('score', '')}",
            f"证据：{ev or '—'}",
            "证据基于上次扫描缓存（只读）",
        ]
        if m.get("stale"):
            lines.append(f"⚠ {STALE_NOTE}")
        QMessageBox.information(self, "重复候选详情", "\n".join(lines))