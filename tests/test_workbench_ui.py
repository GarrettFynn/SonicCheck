#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.0-2 工作台窗口 / folder_changed / 控制器接线回归（offscreen）

覆盖：WorkbenchWindow 三栏布局、四标签页、侧栏折叠、showEvent 兜底刷新；
MainWindow.folder_changed 真正切库 emit；on_workbench 打开/复用/关闭不影响
主窗口；面板数据与独立对话框一致；控制器健康卡/查歌/AI 提示/查重/回执/快捷
入口接线。运行: python tests/test_workbench_ui.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SONICCHECK_CONFIG_DIR"] = str(
    Path(tempfile.mkdtemp(prefix="workbench_ui_cfg_")))

from PyQt6.QtCore import (QSettings, QRunnable, QThreadPool,  # noqa: E402
                          Qt, pyqtBoundSignal)
from PyQt6.QtWidgets import (QApplication, QFileDialog,  # noqa: E402
                             QLabel, QMessageBox, QWidget)

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="workbench_ui_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def _norm(p) -> str:
    return os.path.normcase(os.path.normpath(str(Path(p).resolve())))


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _make_library(root: Path):
    from core.library_db import LibraryDB
    root.mkdir(parents=True, exist_ok=True)
    db = LibraryDB(str(root)).open()
    return db


def main() -> int:
    import app_controllers as AC
    import main_window as MW
    from core import journal as J
    from core import receipts as receipt_ops
    from core.ai_config import AIConfig
    from core.cockpit import collect_cockpit
    from core.cross_dupes import CrossDupGroup, CrossDupMember
    from core.library_db import LibraryDB
    from core.marks import (KIND_FAKE, Mark, SEV_HIGH, sync_marks)
    from PyQt6.QtCore import pyqtSignal
    from widgets.cockpit_dialog import CockpitDialog
    from widgets.cross_dup_dialog import CrossDupDialog
    from widgets.health_panel import HealthPanel
    from widgets.receipt_center_dialog import ReceiptCenterDialog
    from widgets.workbench_window import WorkbenchWindow

    s = QSettings()
    s.setValue("settings/check_updates", False)
    s.setValue("guide_seen", True)
    s.sync()

    root = Path(tempfile.mkdtemp(prefix="workbench_ui_lib_"))
    root2 = Path(tempfile.mkdtemp(prefix="workbench_ui_lib2_"))
    w = MW.MainWindow()
    w.show()
    w.set_folder(str(root))
    db = w._open_library()
    check("曲库数据库可用", db is not None)

    # 造数据：1 条待处理标记、1 条 dupkeep 缓存、1 个可撤销改名批次
    sync_marks(db, [Mark(rel_path="bad.flac", kind=KIND_FAKE,
                         severity=SEV_HIGH, reason="测试假无损")])
    db.set_ai_cache("dupkeep:test", "dupkeep", "fake-model",
                    {"keep": "best.flac"})
    old1, new1 = root / "r1.flac", root / "r1_new.flac"
    new1.write_bytes(b"R1")
    bid = db.begin_batch("rename", "工作台测试改名", backup=False)
    db.append_journal(bid, J.ACTION_RENAME, str(old1), str(new1),
                      ok=True, reversible=True)
    db.end_batch(bid, "工作台测试改名")

    # 另一个曲库（预先建好状态库，用于 folder_changed 刷新）
    db2 = _make_library(root2)
    db2.close()

    print("1. MainWindow 顶栏入口与 folder_changed")
    check("顶栏存在「工作台」按钮且文案正确",
          hasattr(w, "btn_workbench")
          and w.btn_workbench.text() == "工作台")
    check("MainWindow 定义 folder_changed 信号",
          isinstance(w.folder_changed, pyqtBoundSignal))
    clicked = []
    orig_h = AC.FileOpsController.on_workbench
    AC.FileOpsController.on_workbench = lambda self: clicked.append(1)
    try:
        w.btn_workbench.click()
    finally:
        AC.FileOpsController.on_workbench = orig_h
    check("顶栏按钮经 on_workbench 接线到控制器", clicked == [1])
    seen = []
    w.folder_changed.connect(lambda r: seen.append(r))
    w.set_folder(str(root))          # 相同文件夹：不 emit
    w.set_folder(str(root2))         # 真正切换：emit 新路径
    check("folder_changed 仅在真正切换后 emit",
          seen == [str(root2)], str(seen))
    # 切回主库继续做工作台测试
    w.set_folder(str(root))

    print("2. WorkbenchWindow 壳：三栏 / 四标签 / 侧栏折叠 / 信号转发")
    w.on_workbench()
    wb = w.ops._workbench
    check("on_workbench 创建非模态 WorkbenchWindow 并显示",
          isinstance(wb, WorkbenchWindow) and wb.isVisible())
    check("左侧健康卡 / 四个标签页 / 右侧快捷入口齐备",
          isinstance(wb.health_panel, HealthPanel)
          and [wb.tabs.tabText(i) for i in range(wb.tabs.count())]
          == ["总览", "跨库查歌", "跨库查重", "整理记录"]
          and wb.tabs.widget(0) is wb.overview_tab
          and wb.tabs.widget(1) is wb.search_panel
          and wb.tabs.widget(2) is wb.cross_dup_panel
          and wb.tabs.widget(3) is wb.receipt_panel
          and wb.btn_pending.text() == "打开待处理队列"
          and wb.btn_ai_suggestions.text() == "打开 AI 建议复核")
    wb_labels = wb.findChildren(QLabel)
    check("工作台标题/副标题/弱提示走 objectName 主题归口",
          any(l.objectName() == "PageTitle" and l.text() == "工作台"
              for l in wb_labels)
          and sum(1 for l in wb_labels
                  if l.objectName() == "SubHeading") == 2
          and sum(1 for l in wb_labels
                  if l.objectName() == "MutedHint") == 2)
    check("工作台内无内联 setStyleSheet 残留",
          all(not x.styleSheet() for x in wb.findChildren(QWidget)))
    wb.set_right_collapsed(True)
    app.processEvents()
    check("右侧侧栏可折叠/展开",
          wb.is_right_collapsed() and not wb.right_panel.isVisible()
          and wb.btn_toggle_right.text() == "展开侧栏")
    wb.set_right_collapsed(False)
    app.processEvents()
    check("侧栏展开恢复",
          not wb.is_right_collapsed() and wb.right_panel.isVisible()
          and wb.btn_toggle_right.text() == "收起侧栏")
    wb.tabs.setCurrentIndex(0)
    wb.health_panel.btn_cross_dup.click()
    check("健康卡「跨库查重…」按钮切到跨库查重标签",
          wb.tabs.currentWidget() is wb.cross_dup_panel)
    wb.tabs.setCurrentIndex(0)

    # 旧信号转发：搜索/健康卡/open track
    hits = []
    wb.search_requested.connect(lambda q: hits.append(("search", q)))
    wb.ai_query_requested.connect(lambda q: hits.append(("ai", q)))
    wb.open_track_requested.connect(
        lambda r, rel: hits.append(("track", r, rel)))
    wb.play_track_requested.connect(
        lambda p: hits.append(("play", p)))
    wb.open_root_requested.connect(lambda r: hits.append(("open", r)))
    wb.register_requested.connect(lambda: hits.append(("register", None)))
    wb.remove_requested.connect(lambda r: hits.append(("remove", r)))
    wb.search_panel.edit_search.setText("晴天")
    wb.search_panel.btn_search.click()
    wb.search_panel.edit_search.setText("找假无损")
    orig_load_ai = AC.load_ai
    AC.load_ai = lambda: AIConfig()
    try:
        wb.search_panel.btn_ai_query.click()
    finally:
        AC.load_ai = orig_load_ai
    wb.search_panel.search_table.setRowCount(1)  # 造一行触发 open_track 信号
    from PyQt6.QtWidgets import QTableWidgetItem
    it0 = QTableWidgetItem("库")
    it0.setData(Qt.ItemDataRole.UserRole, str(root))
    wb.search_panel.search_table.setItem(0, 0, it0)
    it6 = QTableWidgetItem("a.flac")
    it6.setData(Qt.ItemDataRole.UserRole, "a.flac")
    it6.setData(Qt.ItemDataRole.UserRole + 1, str(root / "a.flac"))
    wb.search_panel.search_table.setItem(0, 6, it6)
    wb.search_panel.search_table.selectRow(0)
    reqs = []
    orig_apply = w.ops._apply_cockpit_request
    orig_open_local = AC.open_local_track
    w.ops._apply_cockpit_request = lambda req: reqs.append(dict(req))
    AC.open_local_track = lambda p: (True, "")
    try:
        wb.search_panel.search_table.cellDoubleClicked.emit(0, 6)
        wb.search_panel.btn_locate.click()
        wb.health_panel.table.selectRow(0)
        wb.health_panel.btn_open.click()
    finally:
        w.ops._apply_cockpit_request = orig_apply
        AC.open_local_track = orig_open_local
    check("WorkbenchWindow 转发四面板信号",
          ("search", "晴天") in hits and ("ai", "找假无损") in hits
          and ("play", str(root / "a.flac")) in hits
          and ("track", str(root), "a.flac") in hits
          and any(x[0] == "open" for x in hits)
          and any(r.get("kind") == "open_track"
                  and r.get("rel_path") == "a.flac" for r in reqs)
          and any(r.get("kind") == "open_root"
                  and _norm(r.get("root")) == _norm(root) for r in reqs),
          f"{hits} / {reqs}")

    print("3. 控制器打开/复用/关闭不影响主窗口 + showEvent 兜底刷新")
    w_children = w.findChildren(WorkbenchWindow)
    w.on_workbench()
    check("再次 on_workbench 复用已有窗口，不重复创建",
          w.ops._workbench is wb and len(w_children) == 1
          and len(w.findChildren(WorkbenchWindow)) == 1)
    cnt = []
    wb.refresh_requested.connect(lambda: cnt.append(1))
    wb.hide()
    app.processEvents()
    cnt.clear()
    wb.show()
    app.processEvents()
    check("showEvent 主动 emit refresh_requested 兜底刷新", len(cnt) >= 1)
    wb.close()
    app.processEvents()
    check("关闭工作台不影响主窗口且可重新打开",
          not wb.isVisible() and w.isVisible())
    w.on_workbench()
    app.processEvents()
    check("关闭后再次 on_workbench 复用同一实例并显示",
          w.ops._workbench is wb and wb.isVisible())

    print("4. 工作台数据加载：健康卡 / 摘要 / 整理记录 / 总览")
    rows_now = collect_cockpit(extra_roots=[str(root)],
                               current_root=str(root))
    check("健康卡已填充当前曲库",
          wb.health_panel.table.rowCount() >= 1
          and _norm(wb.health_panel.selected_root()) == _norm(root)
          and "共" in wb.health_panel.summary_label.text())
    check("当前曲库标签/总览同步",
          str(root) in wb.lbl_current.text()
          and str(root) in wb.lbl_overview_library.text())
    check("右侧摘要读取待处理/AI 缓存/整理记录",
          "1 项" in wb.lbl_pending_summary.text()
          and "1 条" in wb.lbl_ai_summary.text()
          and wb.receipt_panel.batch_table.rowCount() >= 1
          and wb.receipt_panel.current_batch_id() == bid,
          f"{wb.lbl_pending_summary.text()} | {wb.lbl_ai_summary.text()}")

    print("5. folder_changed 切库后工作台自动刷新")
    seen2 = []
    w.folder_changed.connect(lambda r: seen2.append(r))
    w.set_folder(str(root2))
    app.processEvents()
    check("切库 emit 且工作台刷新到新曲库",
          seen2 == [str(root2)]
          and str(root2) in wb.lbl_current.text()
          and _norm(wb.health_panel.selected_root()) == _norm(root2)
          and "0 项" in wb.lbl_pending_summary.text(),
          f"{wb.lbl_current.text()} | {wb.lbl_pending_summary.text()}")
    w.set_folder(str(root))
    app.processEvents()

    print("6. 面板数据与独立对话框一致")
    cd = CockpitDialog()
    cd.update_state(rows=rows_now, portable_root="",
                    current_root=str(root))
    same_rows = (
        wb.health_panel.table.rowCount() == cd.table.rowCount()
        and all(
            wb.health_panel.table.item(0, c).text()
            == cd.table.item(0, c).text() for c in range(7))
        and wb.health_panel.summary_label.text() == cd.summary_label.text())
    check("健康卡：工作台与 CockpitDialog 一致", same_rows)
    search_res = {
        "query": "晴天", "results": [
            {"rel_path": "周杰伦/晴天.flac", "path": str(root / "x"),
             "title": "晴天", "artist": "周杰伦", "album": "叶惠美",
             "format": "FLAC", "is_fake": False, "score": 88.0,
             "library": "工作台库", "library_root": str(root)}],
        "searched": [{"root": str(root), "name": "工作台库"}],
        "offline": [], "errors": [],
    }
    wb.set_search_results(search_res)
    cd.set_search_results(search_res)
    wb.search_panel.search_table.selectRow(0)
    cd.search_table.selectRow(0)
    check("跨库查歌：工作台与 CockpitDialog 一致",
          wb.search_panel.search_table.rowCount()
          == cd.search_table.rowCount()
          and wb.search_panel.search_summary.text()
          == cd.search_summary.text()
          and wb.search_panel.selected_search_target()
          == (str(root), "周杰伦/晴天.flac"))
    cd.close()

    cd_groups = [CrossDupGroup(
        label="晴天",
        members=[CrossDupMember(
            library_root=str(root), library="工作台库",
            rel_path="周杰伦/晴天.flac", filename="晴天.flac",
            format="FLAC", size=100, mtime=1.0, score=88.0, stale=False,
            evidence=["hash"],
            detail={"title": "晴天", "artist": "周杰伦", "album": "叶惠美",
                    "duration": 240.0, "dr": 11.0})],
        evidence=["hash"])]
    cd_meta = {"online": [{"root": str(root), "name": "工作台库"}],
               "tracks": 1, "offline": [], "unscanned": [], "errors": [],
               "cache_note": "证据基于上次扫描缓存"}
    wb.set_cross_dup_results(cd_groups, cd_meta)
    dd = CrossDupDialog()
    dd.set_results(cd_groups, cd_meta)
    check("跨库查重：工作台与 CrossDupDialog 一致",
          wb.cross_dup_panel.tree.topLevelItemCount()
          == dd.tree.topLevelItemCount()
          and wb.cross_dup_panel.tree.topLevelItem(0).childCount()
          == dd.tree.topLevelItem(0).childCount()
          and wb.cross_dup_panel.summary_label.text()
          == dd.summary_label.text())
    dd.close()

    db = LibraryDB(str(root)).open()  # 切库后旧句柄已关闭，重新打开读批
    batches = receipt_ops.list_receipt_batches(db, limit=200)
    rd = ReceiptCenterDialog(root.name, str(root))
    rd.set_batches(batches)
    wb.set_receipts(batches)
    check("整理记录：工作台与 ReceiptCenterDialog 一致",
          wb.receipt_panel.batch_table.rowCount()
          == rd.batch_table.rowCount()
          and wb.receipt_panel.current_batch_id()
          == rd.current_batch_id()
          and wb.receipt_panel.detail_table.rowCount()
          == rd.detail_table.rowCount())
    rd.close()

    print("7. 控制器接线：快捷入口 / 查歌 / AI / 跨库查重 / 回执")
    marks_calls, ai_calls = [], []
    orig_marks, orig_on_ai = w.ops.on_marks, w.ops.on_ai
    w.ops.on_marks = lambda: marks_calls.append(1)
    w.ops.on_ai = lambda action: ai_calls.append(action)
    try:
        wb.btn_pending.click()
        wb.btn_ai_suggestions.click()
        app.processEvents()
    finally:
        w.ops.on_marks, w.ops.on_ai = orig_marks, orig_on_ai
    check("待处理/AI 建议快捷入口接到既有对话框流程",
          marks_calls == [1] and ai_calls == ["dupkeep"],
          f"{marks_calls} / {ai_calls}")

    wb.search_panel.edit_search.setText("晴天")
    wb.search_panel.btn_search.click()
    app.processEvents()
    check("工作台查歌控制器接到只读跨库查询",
          "「晴天」" in wb.search_panel.search_summary.text()
          and "命中" in wb.search_panel.search_summary.text())

    orig_load_ai = AC.load_ai
    AC.load_ai = lambda: AIConfig()
    try:
        wb.search_panel.edit_search.setText("找假无损")
        wb.search_panel.btn_ai_query.click()
    finally:
        AC.load_ai = orig_load_ai
    check("AI 语义筛选未配置时工作台给可读提示且不联网",
          "AI 未配置或未启用" in wb.search_panel.search_summary.text())

    class FakeDupWorker(QRunnable):
        def __init__(self, extra_roots=None, cancel=None):
            super().__init__()
            self.signals = AC._CrossDupSignals()

        def run(self):
            self.signals.done.emit([], {
                "online": [], "tracks": 0, "offline": [],
                "unscanned": [], "errors": [],
                "cache_note": "证据基于上次扫描缓存"})

    orig_worker = AC._CrossDupWorker
    AC._CrossDupWorker = FakeDupWorker
    try:
        wb.cross_dup_panel.btn_scan.click()
        QThreadPool.globalInstance().waitForDone(3000)
        for _ in range(20):
            app.processEvents()
    finally:
        AC._CrossDupWorker = orig_worker
    check("跨库查重扫描按钮经控制器后台线程回填面板",
          "高置信 0 组" in wb.cross_dup_panel.summary_label.text()
          and wb.cross_dup_panel.btn_scan.isEnabled())

    exp_calls, undo_calls = [], []
    orig_exp = w.ops._export_receipt_to
    orig_undo = w.ops._apply_receipt_undo
    w.ops._export_receipt_to = lambda parent, db_, bid_, path: \
        exp_calls.append((parent, bid_, path))
    w.ops._apply_receipt_undo = lambda parent, db_, bid_, ids, rcb, mcb: \
        undo_calls.append((parent, bid_, list(ids), callable(rcb),
                           callable(mcb)))
    orig_get_save = QFileDialog.getSaveFileName
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (str(root / "wb_receipt.md"), "Markdown (*.md)"))
    try:
        wb.receipt_panel.set_batches(batches)
        wb.receipt_panel.btn_export.click()
        wb.receipt_panel.btn_undo.click()
    finally:
        QFileDialog.getSaveFileName = orig_get_save
        w.ops._export_receipt_to = orig_exp
        w.ops._apply_receipt_undo = orig_undo
    check("工作台回执导出/撤销接线走共享控制器 helper",
          exp_calls and exp_calls[0][0] is wb
          and exp_calls[0][1] == bid
          and undo_calls and undo_calls[0][0] is wb
          and undo_calls[0][1] == bid and undo_calls[0][3]
          and undo_calls[0][4],
          f"{exp_calls} / {undo_calls}")

    # 健康卡打开/待处理下钻走既有 cockpit 请求
    open_marks = []
    orig_marks = w.ops.on_marks
    w.ops.on_marks = lambda: open_marks.append(1)
    try:
        wb.open_pending_requested.emit(str(root2))
        app.processEvents()
        check("工作台待处理下钻切库并打开既有待处理队列",
              _norm(w._current_folder) == _norm(root2) and open_marks == [1])
    finally:
        w.ops.on_marks = orig_marks
    w.set_folder(str(root))
    app.processEvents()

    # 收尾：主窗口关闭自动关闭工作台，不影响旧入口存在
    w.close()
    app.processEvents()
    check("主窗口关闭时一并关闭工作台",
          not wb.isVisible())
    check("旧 CockpitDialog/CrossDupDialog/ReceiptCenterDialog 仍可导入",
          CockpitDialog is not None and CrossDupDialog is not None
          and ReceiptCenterDialog is not None)

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())