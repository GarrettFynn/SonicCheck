#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果表格数据层（V20-1）：QAbstractTableModel + QSortFilterProxyModel

ResultTableModel：rows = list[ResultItem]，角色化暴露五列数据；
状态用枚举存 UserRole（顺手替换旧"按显示文本匹配"的脆弱实现）。
ResultProxyModel：真/假筛选 + 文本搜索合一（下沉 v1.3.0 的手工
setRowHidden 遍历），支持动态 filter 参数。

v2.0 起 ResultTable（widgets/result_table.py）内部改走本模块；
对外 API 不变，main_window 零改动。
"""

from PyQt6.QtCore import (QAbstractTableModel, QModelIndex, QSortFilterProxyModel,
                          Qt)

from core.verdicts import StatusKind, kind_of, verdict_key, verdict_sort_rank
from models.result_item import (STATUS_ANALYZING, STATUS_CANCELLED, STATUS_DONE,
                                STATUS_DRM, STATUS_ERROR, STATUS_PENDING,
                                ResultItem)
from widgets.theme import color as token_color

COLUMNS = ("文件名", "评分", "截止(-60dB)", "DR(dB)", "状态", "标记")

COLOR_TRUE = token_color("sem_ok")
COLOR_FAKE = token_color("sem_bad")
COLOR_GRAY = token_color("text_muted")
COLOR_ERROR = token_color("sem_bad")
COLOR_DRM = token_color("sem_warn")
COLOR_MARK_HIGH = token_color("sem_bad")
COLOR_MARK_MEDIUM = token_color("sem_warn")
COLOR_MARK_LOW = token_color("text_muted")

PATH_ROLE = Qt.ItemDataRole.UserRole + 1      # 完整路径（对外契约保留）
KIND_ROLE = Qt.ItemDataRole.UserRole + 2      # 状态种类：StatusKind
RESULT_ITEM_ROLE = Qt.ItemDataRole.UserRole + 3   # data() 直接吐 ResultItem
MARK_ROLE = Qt.ItemDataRole.UserRole + 4      # 批 1：该行的标记列表（proxy 筛选用）
SPECTRUM_ROLE = Qt.ItemDataRole.UserRole + 5  # P1：解码后的频谱概要（model 侧缓存）

MARK_COL = 5
_SEVERITY_RANK = {"high": 3, "medium": 2, "low": 1}
_SEVERITY_COLOR = {"high": COLOR_MARK_HIGH, "medium": COLOR_MARK_MEDIUM,
                   "low": COLOR_MARK_LOW}


# StatusKind / kind_of 的单一实现在 core/verdicts.py（BL-001 / DEP-01，Qt-free）；
# 本模块从那里再导出，GUI 侧导入路径与行为不变。

_STATUS_TEXT = {
    StatusKind.TRUE: "● 真无损",
    StatusKind.FAKE: "● 假无损",
    StatusKind.ERROR: "! 失败",
    StatusKind.ANALYZING: "分析中…",
    StatusKind.PENDING: "○ 等待",
    StatusKind.CANCELLED: "已取消",
    StatusKind.DRM: "DRM 保护",
}
_STATUS_COLOR = {
    StatusKind.TRUE: COLOR_TRUE,
    StatusKind.FAKE: COLOR_FAKE,
    StatusKind.ERROR: COLOR_ERROR,
    StatusKind.ANALYZING: COLOR_GRAY,
    StatusKind.PENDING: COLOR_GRAY,
    StatusKind.CANCELLED: COLOR_GRAY,
    StatusKind.DRM: COLOR_DRM,
}


# kind_of 已在 core/verdicts.py（BL-001 / DEP-01），本模块只做再导出。


def _mark_sort_key(rows: list) -> tuple:
    """标记列排序键：有标记的在前，高危更靠前，再按待处理条数。"""
    if not rows:
        return (0, 0)
    top = max((_SEVERITY_RANK.get(r.get("severity"), 0) for r in rows),
              default=0)
    pending = sum(1 for r in rows if r.get("status") == "pending")
    return (1 + top, pending)


class ResultTableModel(QAbstractTableModel):
    """rows: list[ResultItem]（model 持有顺序；排序交给 proxy）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[ResultItem] = []
        self._row_by_path: dict[str, int] = {}
        self._marks_by_path: dict[str, list] = {}   # 批 1：路径 → 标记行
        # P1：路径 → (原始 bytes 的 id, 解码后的频谱数组或 None)
        # delegate 每次绘制只读缓存，不重复解码 / 不做 I/O。
        self._spectrum_cache: dict[str, tuple[int, object]] = {}

    # ---------------- Qt 基础 ----------------
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and \
                role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self._rows[index.row()]
        col = index.column()
        if role == PATH_ROLE and col == 0:
            return item.filepath
        if role == KIND_ROLE and col == 4:
            return kind_of(item)
        if role == RESULT_ITEM_ROLE:
            return item
        if role == MARK_ROLE and col == MARK_COL:
            return self._marks_by_path.get(item.filepath, [])
        if role == SPECTRUM_ROLE and col == 0:
            return self.spectrum_of(item)
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return item.filename
            if col == 1:
                return round(item.score, 1)
            if col == 2:
                return int(round(item.cutoff_60db))
            if col == 3:
                return round(item.dr, 1)
            if col == 4:
                return _STATUS_TEXT[kind_of(item)]
        if role == Qt.ItemDataRole.ForegroundRole and col == 4:
            return _STATUS_COLOR[kind_of(item)]
        if role == Qt.ItemDataRole.ToolTipRole:
            if col == 0:
                return item.filepath
            if col == 4:
                tips = list(item.fake_reasons)
                if item.status == STATUS_DONE:
                    hint = item.detail.get('upscale_hint', '')
                    if hint:
                        tips.append('⚠ ' + hint)
                    # v2.0.2 审查修复②：静音/过短的"数据不足"提示
                    if item.detail.get('insufficient'):
                        tips.append('⚠ 数据不足（静音或过短），'
                                    '未参与真假判定')
                if tips:
                    return "\n".join(tips)
                if item.status == STATUS_ERROR and item.error_message:
                    return item.error_message
                if item.status == STATUS_DRM:
                    hint = item.detail.get('drm_hint', '')
                    return ((item.error_message or '受 DRM 保护')
                            + ("\n" + hint if hint else ""))
        if col == MARK_COL:
            rows = self._marks_by_path.get(item.filepath, [])
            if role == Qt.ItemDataRole.DisplayRole:
                if not rows:
                    return ""
                pending = [r for r in rows if r.get("status") == "pending"]
                labels: list = []
                for r in (pending or rows):
                    lb = r.get("kind_label") or r.get("kind", "")
                    if lb and lb not in labels:
                        labels.append(lb)
                text = " · ".join(labels)
                return text if pending else f"{text}（已处理）"
            if role == Qt.ItemDataRole.ForegroundRole:
                if not rows:
                    return None
                top = max((_SEVERITY_RANK.get(r.get("severity"), 0)
                           for r in rows), default=0)
                for name, rank in _SEVERITY_RANK.items():
                    if rank == top:
                        return _SEVERITY_COLOR[name]
                return None
            if role == Qt.ItemDataRole.ToolTipRole:
                lines: list = []
                for r in rows:
                    state = "" if r.get("status") == "pending" \
                        else f"（{r.get('status')}）"
                    lines.append(
                        f"【{r.get('kind_label', r.get('kind', ''))}】"
                        f"{r.get('reason', '')}{state}")
                    if r.get("suggestion"):
                        lines.append(f"　→ {r['suggestion']}")
                return "\n".join(lines) if lines else None
            return None
        return None

    # ---------------- 频谱缓存（P1 delegate 用） ----------------
    def spectrum_of(self, item: ResultItem):
        """返回该行已解码的频谱数组；旧结果无 spectrum 时返回 None。

        缓存键使用文件路径 + 原始 bytes 对象身份；update_by_path 会主动失效。
        """
        raw = ((item.detail or {}).get('spectrum')
               if item is not None else None)
        if not raw:
            return None
        key = item.filepath or f"item:{id(item)}"
        raw_id = id(raw)
        hit = self._spectrum_cache.get(key)
        if hit is not None and hit[0] == raw_id:
            return hit[1]
        try:
            from core.analyzer import decode_spectrum_summary
            points = decode_spectrum_summary(raw)
        except Exception:
            points = None
        self._spectrum_cache[key] = (raw_id, points)
        return points

    # ---------------- 数据操作（ResultTable 外壳调用） ----------------
    def reset_rows(self, items: list) -> None:
        self.beginResetModel()
        self._rows = list(items)
        self._spectrum_cache.clear()
        self._reindex()
        self.endResetModel()

    # ---------------- 标记（批 1） ----------------
    def set_marks(self, rows: list) -> None:
        """rows：core.marks.enrich() 的结果（须含 abs_path / status / kind_label）

        只改标记列，不动行数据——扫描结果与标记是两条独立数据源。
        """
        self._marks_by_path = {}
        for r in rows:
            self._marks_by_path.setdefault(r.get("abs_path", ""), []).append(r)
        if self._rows:
            self.dataChanged.emit(
                self.index(0, MARK_COL),
                self.index(len(self._rows) - 1, MARK_COL))

    def marks_of(self, filepath: str) -> list:
        return self._marks_by_path.get(filepath, [])

    def append_row(self, item: ResultItem) -> None:
        row = len(self._rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rows.append(item)
        self._row_by_path[item.filepath] = row
        self.endInsertRows()

    def update_by_path(self, filepath: str, item: ResultItem) -> bool:
        idx = self._row_by_path.get(filepath, -1)
        if idx < 0 or self._rows[idx].filepath != filepath:
            # 映射失效（防御）：线性回退
            for i, r in enumerate(self._rows):
                if r.filepath == filepath:
                    idx = i
                    break
            else:
                return False
        self._rows[idx] = item
        self._row_by_path[filepath] = idx
        self._spectrum_cache.pop(filepath, None)
        self.dataChanged.emit(self.index(idx, 0),
                              self.index(idx, len(COLUMNS) - 1))
        return True

    def rename_path(self, old_path: str, new_path: str) -> bool:
        """改名行同步（审查修复④）：调用方已原地改写 item.filepath 后，
        用旧键修正 _row_by_path 并通知视图重绘/重过滤。

        update_by_path(old, …) 在这种时序下必然失败：行内对象已持有
        新路径，"路径==old"的查找找不到任何行。"""
        idx = self._row_by_path.get(old_path, -1)
        if idx < 0 or self._rows[idx].filepath != new_path:
            for i, r in enumerate(self._rows):
                if r.filepath == new_path:
                    idx = i
                    break
            else:
                return False
        self._row_by_path.pop(old_path, None)
        self._row_by_path[new_path] = idx
        self._spectrum_cache.pop(old_path, None)
        self._spectrum_cache.pop(new_path, None)
        self.dataChanged.emit(self.index(idx, 0),
                              self.index(idx, len(COLUMNS) - 1))
        return True

    def remove_by_paths(self, paths) -> int:
        targets = set(paths)
        idxs = [i for i, r in enumerate(self._rows) if r.filepath in targets]
        for offset, i in enumerate(sorted(idxs, reverse=True)):
            self._spectrum_cache.pop(self._rows[i].filepath, None)
            self.beginRemoveRows(QModelIndex(), i, i)
            del self._rows[i]
            self.endRemoveRows()
        self._reindex()
        return len(idxs)

    def mark_cancelled(self) -> int:
        """把等待/分析中行置为已取消（数据层状态，替代按文本匹配）"""
        count = 0
        for i, r in enumerate(self._rows):
            k = kind_of(r)
            if k in (StatusKind.PENDING, StatusKind.ANALYZING):
                r.status = STATUS_CANCELLED
                count += 1
                self.dataChanged.emit(self.index(i, 0),
                                  self.index(i, len(COLUMNS) - 1))
        return count

    def _reindex(self):
        self._row_by_path = {r.filepath: i for i, r in enumerate(self._rows)}


    def sort_by_column(self, col: int, order) -> None:
        """model 侧物理排序（V20-1 性能优化）。

        默认 proxy 排序要对 2 万行做 ~28 万次 lessThan，每次跨 Python
        data() 调用，实测 ~0.65s；改为 model 一次性 list.sort 后发
        layoutChanged，proxy 零逐对比较。ResultTable 在 view 的
        sortIndicatorChanged 里转调本方法并拦截 proxy 默认排序。
        """
        reverse = (order == Qt.SortOrder.DescendingOrder)
        keymap = {
            0: lambda r: r.filename.lower(),
            1: lambda r: r.score,
            2: lambda r: r.cutoff_60db,
            3: lambda r: r.dr,
            4: verdict_sort_rank,
            5: lambda r: _mark_sort_key(self._marks_by_path.get(r.filepath, [])),
        }.get(col)
        if keymap is None:
            return
        self.layoutAboutToBeChanged.emit()
        self._rows.sort(key=keymap, reverse=reverse)
        self._reindex()
        # 记录旧 proxy 行映射，发 layoutChanged 让 view 精确迁移选中
        self.layoutChanged.emit()

    # ---------------- 外部只读访问 ----------------
    def item_at(self, proxy_index) -> ResultItem | None:
        """由 proxy 索引取 ResultItem（视图层选中行用）"""
        return proxy_index.data(RESULT_ITEM_ROLE)

    def row_of_path(self, filepath: str) -> int:
        return self._row_by_path.get(filepath, -1)

    @property
    def rows(self) -> list:
        return self._rows

class ResultProxyModel(QSortFilterProxyModel):
    """筛选 + 文本搜索合一（v1.3.0 手工 setRowHidden 遍历下沉至此）。

    kind_filter: None=全部；StatusKind.TRUE/FAKE=只看对应两侧聚合。
    verdict_filter: ""=不按六态精确过滤；否则按 ``verdict_key(item)`` 等值匹配。
    search_text: 文件名/完整路径/标签歌名/歌手子串（大小写不敏感）。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._kind = None
        self._verdict_key = ''
        self._needle = ''
        self._only_pending = False   # 批 1：只看待处理标记

    def set_kind_filter(self, kind) -> None:
        self._kind = kind
        self.invalidateFilter()

    def set_verdict_filter(self, key: str) -> None:
        self._verdict_key = str(key or '')
        self.invalidateFilter()

    def set_search_text(self, text: str) -> None:
        self._needle = (text or '').strip().lower()
        self.invalidateFilter()

    def set_only_pending(self, flag: bool) -> None:
        self._only_pending = bool(flag)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent) -> bool:
        model = self.sourceModel()
        idx4 = model.index(source_row, 4, source_parent)
        kind = idx4.data(KIND_ROLE)
        if self._kind is not None and kind is not self._kind:
            return False
        if self._verdict_key:
            item = model.index(source_row, 0,
                               source_parent).data(RESULT_ITEM_ROLE)
            if item is None or verdict_key(item) != self._verdict_key:
                return False
        if self._only_pending:
            rows = model.index(source_row, MARK_COL,
                               source_parent).data(MARK_ROLE) or []
            if not any(r.get("status") == "pending" for r in rows):
                return False
        if not self._needle:
            return True
        idx0 = model.index(source_row, 0, source_parent)
        item = idx0.data(RESULT_ITEM_ROLE)
        if item is None:
            return False
        if self._needle in item.filename.lower()                 or self._needle in item.filepath.lower():
            return True
        meta = item.detail.get('meta', {})
        hay = f"{meta.get('title', '')} {meta.get('artist', '')}".lower()
        return self._needle in hay
