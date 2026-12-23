#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.0-1 只读面板抽离回归测试（offscreen）

覆盖：HealthPanel / CrossSearchPanel / CrossDupPanel / ReceiptPanel 独立使用，
以及 CockpitDialog / CrossDupDialog / ReceiptCenterDialog 作为薄包装与面板
数据/信号/属性保持一致。运行: python tests/test_readonly_panels.py
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SONICCHECK_CONFIG_DIR"] = str(
    Path(tempfile.mkdtemp(prefix="readonly_panels_cfg_")))

from PyQt6.QtCore import QEvent, QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog)  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="readonly_panels_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _rows(tmp: Path):
    lib1, lib2, lib3 = tmp / "库一", tmp / "库二", tmp / "未扫描"
    return [
        {"root": str(lib1), "name": "库一", "registered": True,
         "current": True, "online": True, "has_db": True, "ok": True,
         "tracks": 5, "fake": 1, "pending": 2,
         "last_checked": "2026-12-21 10:00:00", "status": "在线", "error": ""},
        {"root": str(lib2), "name": "库二", "registered": True,
         "current": False, "online": True, "has_db": True, "ok": True,
         "tracks": 3, "fake": 0, "pending": 0,
         "last_checked": "2026-12-20 09:00:00", "status": "在线", "error": ""},
        {"root": str(lib3), "name": "未扫描", "registered": True,
         "current": False, "online": True, "has_db": False, "ok": True,
         "tracks": 0, "fake": 0, "pending": 0, "last_checked": "",
         "status": "未扫描", "error": ""},
    ]


def _search_result(tmp: Path):
    lib1, lib2 = tmp / "库一", tmp / "库二"
    return {
        "query": "晴天",
        "results": [
            {"rel_path": "周杰伦/晴天.flac", "path": str(lib1 / "x"),
             "title": "晴天", "artist": "周杰伦", "album": "叶惠美",
             "format": "FLAC", "is_fake": False, "score": 88.0,
             "library": "库一", "library_root": str(lib1)},
            {"rel_path": "bad/晴天.mp3", "path": str(lib2 / "y"),
             "title": "晴天", "artist": "", "album": "",
             "format": "MP3", "is_fake": True, "score": 30.0,
             "library": "库二", "library_root": str(lib2)},
        ],
        "searched": [{"root": str(lib1), "name": "库一", "hits": 1}],
        "offline": [{"root": "Z:/gone", "name": "拔掉的盘"}],
        "errors": [{"root": "X:/bad", "name": "坏库",
                    "error": "file is not a database"}],
    }


def _dup_fixture(tmp: Path):
    from core.cross_dupes import CrossDupGroup, CrossDupMember
    lib1, lib2 = tmp / "库一", tmp / "库二"
    m_ok = CrossDupMember(
        library_root=str(lib1), library="库一",
        rel_path="华语/晴天.flac", filename="晴天.flac", format="FLAC",
        size=100, mtime=1.0, score=88.0, stale=False,
        evidence=["hash", "signature"],
        detail={"title": "晴天", "artist": "周杰伦", "album": "叶惠美",
                "duration": 240.0, "dr": 11.0})
    m_stale = CrossDupMember(
        library_root=str(lib2), library="库二",
        rel_path="专辑/晴天.flac", filename="晴天.flac", format="FLAC",
        size=100, mtime=1.0, score=90.0, stale=True, evidence=["hash"],
        detail={"title": "晴天", "artist": "周杰伦", "album": "叶惠美",
                "duration": 241.0, "dr": 12.0})
    m_weak = CrossDupMember(
        library_root=str(lib2), library="库二",
        rel_path="专辑/同名歌.flac", filename="同名歌.flac", format="FLAC",
        size=90, mtime=1.0, score=70.0, stale=False, evidence=["weak_name"],
        detail={"title": "同名歌", "artist": "某人", "album": "",
                "duration": 180.0, "dr": 8.0})
    groups = [
        CrossDupGroup(label="晴天", members=[m_ok, m_stale],
                      evidence=["hash", "signature"]),
        CrossDupGroup(label="同名歌", members=[m_weak],
                      evidence=["weak_name"], weak=True),
    ]
    meta = {
        "online": [{"root": str(lib1), "name": "库一", "tracks": 2},
                   {"root": str(lib2), "name": "库二", "tracks": 2}],
        "tracks": 4, "libraries": 2,
        "offline": [{"root": "Z:/gone", "name": "离线盘"}],
        "unscanned": [{"root": str(tmp / "未扫描"), "name": "未扫描"}],
        "errors": [{"root": "X:/bad", "name": "坏库", "error": "坏"}],
        "cache_note": "证据基于上次扫描缓存", "stale_members": 1,
    }
    return groups, meta


def _receipt_batches():
    from core import receipts as R
    now = datetime.now()
    e1 = R.ReceiptEntry("journal", 1, "rename", "一键重命名",
                        "/a → /b", ok=True, reversible=True, undone=False)
    e2 = R.ReceiptEntry("journal", 2, "rename", "一键重命名",
                        "/c → /d", ok=True, reversible=True, undone=False)
    e3 = R.ReceiptEntry("journal", 3, "rename", "一键重命名",
                        "/e → /f", ok=False, reversible=False,
                        reason="权限不足")
    b_recent = R.ReceiptBatch(
        11, "rename", now.strftime("%Y-%m-%d %H:%M:%S"),
        now.strftime("%Y-%m-%d %H:%M:%S"), "最近改名",
        [e1, e2, e3], undoable_count=2, undone_count=0)
    e_ai = R.ReceiptEntry("decision", 21, "ai_dupkeep_adopt",
                          "AI 采用保留建议", "b.flac", ok=True,
                          reversible=True, undone=True, reason="已撤销")
    b_mid = R.ReceiptBatch(
        12, "decide",
        (now - timedelta(days=15)).strftime("%Y-%m-%d %H:%M:%S"),
        (now - timedelta(days=15)).strftime("%Y-%m-%d %H:%M:%S"),
        "人工决定：已撤销", [e_ai], undoable_count=0, undone_count=1)
    return [b_recent, b_mid]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="readonly_panels_"))
    rows = _rows(tmp)
    result = _search_result(tmp)
    groups, meta = _dup_fixture(tmp)
    batches = _receipt_batches()

    print("1. HealthPanel 独立只读面板：表格/摘要/信号/下钻")
    from widgets.health_panel import HEALTH_HEADERS, HealthPanel
    hp = HealthPanel()
    got = []
    hp.open_requested.connect(lambda r: got.append(("open", r)))
    hp.open_pending_requested.connect(lambda r: got.append(("pending", r)))
    hp.remove_requested.connect(lambda r: got.append(("remove", r)))
    hp.refresh_requested.connect(lambda: got.append(("refresh", None)))
    hp.register_requested.connect(lambda: got.append(("register", None)))
    hp.cross_dup_requested.connect(lambda: got.append(("cross_dup", None)))
    hp.set_rows(rows)
    check("健康卡 7 列 3 行 + 默认首行",
          hp.table.columnCount() == len(HEALTH_HEADERS)
          and hp.table.rowCount() == 3
          and hp.selected_root() == str(tmp / "库一"))
    check("健康卡摘要/离线口径",
          "共 3 个曲库" in hp.summary_label.text()
          and "在线 2 个" in hp.summary_label.text()
          and "曲目合计 8 首" in hp.summary_label.text())
    hp.table.selectRow(1)
    for w in (hp.btn_open, hp.btn_open_pending, hp.btn_remove,
              hp.btn_refresh, hp.btn_register, hp.btn_cross_dup):
        w.click()
    check("健康卡动作只发信号且携带选中 root",
          ("open", str(tmp / "库二")) in got
          and ("pending", str(tmp / "库二")) in got
          and ("remove", str(tmp / "库二")) in got
          and ("refresh", None) in got
          and ("register", None) in got
          and ("cross_dup", None) in got, str(got))
    got.clear()
    hp.table.cellDoubleClicked.emit(0, 0)
    hp.table.selectRow(1)
    app.sendEvent(hp.table, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Return,
        Qt.KeyboardModifier.NoModifier))
    check("健康表双击/回车发 open_pending_requested",
          got == [("pending", str(tmp / "库一")),
                  ("pending", str(tmp / "库二"))], str(got))

    print("2. CrossSearchPanel 独立只读面板：查询/摘要/信号")
    from widgets.cross_search_panel import CrossSearchPanel, SEARCH_HEADERS
    sp = CrossSearchPanel()
    sgot = []
    sp.search_requested.connect(lambda q: sgot.append(("search", q)))
    sp.ai_query_requested.connect(lambda q: sgot.append(("ai", q)))
    sp.open_track_requested.connect(
        lambda r, rel: sgot.append(("track", r, rel)))
    sp.play_track_requested.connect(lambda p: sgot.append(("play", p)))
    sp.edit_search.setText("  ")
    sp.btn_search.click()
    sp.btn_ai_query.click()
    check("空关键词/空查询句不发信号并给提示",
          sgot == [] and "请先输入自然语言查询句" in sp.search_summary.text())
    sp.edit_search.setText("晴天")
    sp.btn_search.click()
    sp.edit_search.returnPressed.emit()
    sp.edit_search.setText("找假无损")
    sp.btn_ai_query.click()
    check("关键词/回车/AI 语义筛选发对应信号",
          sgot == [("search", "晴天"), ("search", "晴天"),
                   ("ai", "找假无损")], str(sgot))
    sp.set_search_results(result)
    check("查歌结果 7 列 2 行且摘要/明细 tooltip 正确",
          sp.search_table.columnCount() == len(SEARCH_HEADERS)
          and sp.search_table.rowCount() == 2
          and "命中 2 首" in sp.search_summary.text()
          and "拔掉的盘" in sp.search_summary.toolTip()
          and "file is not a database" in sp.search_summary.toolTip())
    sp.search_table.selectRow(0)
    sgot.clear()
    sp.search_table.cellDoubleClicked.emit(0, 6)
    app.sendEvent(sp.search_table, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Enter,
        Qt.KeyboardModifier.NoModifier))
    check("查歌行双击/回车发 play_track_requested(绝对路径)",
          sgot == [("play", str(tmp / "库一" / "x"))] * 2, str(sgot))
    sgot.clear()
    sp.btn_locate.click()
    check("「在曲库中定位」按钮发 open_track_requested(root, rel_path)",
          sgot == [("track", str(tmp / "库一"), "周杰伦/晴天.flac")],
          str(sgot))
    sp.set_search_notice("AI 未配置")
    check("set_search_notice 清表并显示提示",
          sp.search_table.rowCount() == 0
          and sp.search_summary.text() == "AI 未配置")

    print("3. CrossDupPanel 独立只读面板：证据/弱显隐/处置门禁")
    from PyQt6.QtCore import Qt as Q
    from widgets.cross_dup_panel import CrossDupPanel, DUP_HEADERS
    dp = CrossDupPanel()
    dgot = []
    dp.scan_requested.connect(lambda: dgot.append("scan"))
    dp.cancel_scan_requested.connect(lambda: dgot.append("cancel"))
    dp.open_library_requested.connect(lambda r: dgot.append(("open", r)))
    dp.quarantine_requested.connect(
        lambda ms: dgot.append(("quar", ms[0]["rel_path"])))
    check("独立面板无关闭按钮/初始按钮状态",
          dp.btn_close is None and dp.btn_scan.isEnabled()
          and not dp.btn_cancel.isEnabled()
          and not dp.btn_quarantine.isEnabled())
    dp.btn_scan.click()
    dp.set_results(groups, meta)
    check("跨库查重树 7 列/高置信可见/弱同名隐藏",
          dp.tree.columnCount() == len(DUP_HEADERS)
          and dp.tree.topLevelItemCount() == 2
          and not dp.tree.topLevelItem(0).isHidden()
          and dp.tree.topLevelItem(1).isHidden()
          and "高置信 1 组" in dp.summary_label.text()
          and "证据基于上次扫描缓存" in dp.summary_label.text())
    top0 = dp.tree.topLevelItem(0)
    dp.tree.setCurrentItem(top0.child(0))
    app.processEvents()
    dp.btn_open_lib.click()
    dp.btn_quarantine.click()
    dp.tree.setCurrentItem(top0.child(1))
    app.processEvents()
    check("高置信可发打开/隔离信号，stale 禁处置",
          ("open", str(tmp / "库一")) in dgot
          and ("quar", "华语/晴天.flac") in dgot
          and not dp.btn_quarantine.isEnabled())
    dp.chk_weak.setChecked(True)
    dp.tree.setCurrentItem(dp.tree.topLevelItem(1).child(0))
    app.processEvents()
    check("弱同名可显示但禁止处置",
          not dp.tree.topLevelItem(1).isHidden()
          and dp.btn_open_lib.isEnabled()
          and not dp.btn_quarantine.isEnabled())
    dp.set_scanning(True)
    dp.btn_cancel.click()
    check("扫描中可取消且禁用处置",
          not dp.btn_scan.isEnabled() and dp.btn_cancel.isEnabled()
          and "cancel" in dgot and not dp.btn_quarantine.isEnabled())
    dp.set_scanning(False)

    print("4. ReceiptPanel 独立只读面板：筛选/勾选/信号/上下文")
    from widgets.receipt_panel import BATCH_COLUMNS, DETAIL_COLUMNS, ReceiptPanel
    rp = ReceiptPanel("测试曲库", "/tmp/测试曲库")
    rgot = []
    rp.undo_requested.connect(lambda bid, ids: rgot.append(("undo", bid, ids)))
    rp.export_requested.connect(
        lambda bid, path: rgot.append(("export", bid, path)))
    rp.refresh_requested.connect(lambda: rgot.append(("refresh", None)))
    check("回执面板页眉/无关闭按钮",
          "测试曲库" in rp.lbl_header.text()
          and "/tmp/测试曲库" in rp.lbl_header.text()
          and rp.btn_close is None)
    rp.set_batches(batches)
    check("默认 2 批/自动选中首行/列名正确",
          rp.batch_table.rowCount() == 2
          and rp.current_batch_id() == 11
          and tuple(rp.batch_table.horizontalHeaderItem(i).text()
                   for i in range(rp.batch_table.columnCount()))
          == BATCH_COLUMNS
          and tuple(rp.detail_table.horizontalHeaderItem(i).text()
                   for i in range(rp.detail_table.columnCount()))
          == DETAIL_COLUMNS)
    rp.detail_table.item(0, 0).setCheckState(Q.CheckState.Checked)
    check("勾选可撤销条目解析为 (source, entry_id)",
          rp.checked_entry_ids() == [("journal", 1)])
    rp.btn_undo.click()
    rp.detail_table.item(0, 0).setCheckState(Q.CheckState.Unchecked)
    rp.btn_undo.click()
    rp.btn_refresh.click()
    orig_get_save = QFileDialog.getSaveFileName
    seen_default = []
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (seen_default.append(a[2]) or "/tmp/回执.html",
                         "HTML (*.html)"))
    try:
        rp.btn_export.click()
    finally:
        QFileDialog.getSaveFileName = orig_get_save
    check("撤销/刷新/导出信号正确",
          ("undo", 11, [("journal", 1)]) in rgot
          and ("undo", 11, []) in rgot
          and ("refresh", None) in rgot
          and ("export", 11, "/tmp/回执.html") in rgot
          and seen_default
          and Path(seen_default[0]).parent == Path("/tmp/测试曲库"),
          str(rgot))
    rp.set_context("新库名", "/tmp/新库")
    check("set_context 更新页眉与默认导出目录",
          "新库名" in rp.lbl_header.text()
          and "/tmp/新库" in rp.lbl_header.text())

    print("5. 旧对话框薄包装：嵌入面板 + 数据一致 + 兼容入口")
    from widgets.cockpit_dialog import CockpitDialog
    from widgets.cross_dup_dialog import CrossDupDialog
    from widgets.receipt_center_dialog import ReceiptCenterDialog

    cd = CockpitDialog()
    check("CockpitDialog 内嵌两块只读面板且属性指向同一控件",
          isinstance(cd.health_panel, HealthPanel)
          and isinstance(cd.search_panel, CrossSearchPanel)
          and cd.table is cd.health_panel.table
          and cd.search_table is cd.search_panel.search_table)
    cd.set_rows(rows)
    cd.set_search_results(result)
    hp_ref = HealthPanel()
    hp_ref.set_rows(rows)
    sp_ref = CrossSearchPanel()
    sp_ref.set_search_results(result)
    check("CockpitDialog 与独立面板数据/摘要一致",
          cd.table.rowCount() == hp_ref.table.rowCount()
          and all(cd.table.item(0, c).text() == hp_ref.table.item(0, c).text()
                  for c in range(7))
          and cd.search_table.rowCount() == sp_ref.search_table.rowCount()
          and cd.search_summary.text() == sp_ref.search_summary.text())
    cd.close()

    dd = CrossDupDialog()
    check("CrossDupDialog 内嵌 CrossDupPanel 且属性指向同一控件",
          isinstance(dd.panel, CrossDupPanel) and dd.tree is dd.panel.tree
          and dd.btn_close is dd.panel.btn_close)
    dd.set_results(groups, meta)
    dp_ref = CrossDupPanel()
    dp_ref.set_results(groups, meta)
    check("CrossDupDialog 与独立面板树/摘要一致",
          dd.tree.topLevelItemCount() == dp_ref.tree.topLevelItemCount()
          and dd.tree.topLevelItem(0).childCount()
          == dp_ref.tree.topLevelItem(0).childCount()
          and dd.summary_label.text() == dp_ref.summary_label.text()
          and dd._scanning is dp_ref._scanning)
    dd.btn_close.click()
    check("CrossDupDialog 关闭按钮走 reject",
          dd.result() == QDialog.DialogCode.Rejected)
    dd.close()

    rd = ReceiptCenterDialog("测试曲库", "/tmp/测试曲库")
    check("ReceiptCenterDialog 内嵌 ReceiptPanel 且属性指向同一控件",
          isinstance(rd.panel, ReceiptPanel)
          and rd.batch_table is rd.panel.batch_table
          and rd.btn_close is rd.panel.btn_close)
    rd.set_batches(batches)
    rp_ref = ReceiptPanel("测试曲库", "/tmp/测试曲库")
    rp_ref.set_batches(batches)
    check("ReceiptCenterDialog 与独立面板批次/明细一致",
          rd.batch_table.rowCount() == rp_ref.batch_table.rowCount()
          and rd.current_batch_id() == rp_ref.current_batch_id()
          and rd.detail_table.rowCount() == rp_ref.detail_table.rowCount()
          and rd.batch_table.item(0, 2).text()
          == rp_ref.batch_table.item(0, 2).text())
    rd.btn_close.click()
    check("ReceiptCenterDialog 关闭按钮走 reject",
          rd.result() == QDialog.DialogCode.Rejected)
    rd.close()

    # 旧对话框信号仍可被控制器连接（面板→包装转发）
    cd2 = CockpitDialog()
    forwarded = []
    cd2.open_requested.connect(lambda r: forwarded.append(("open", r)))
    cd2.search_requested.connect(lambda q: forwarded.append(("search", q)))
    cd2.set_rows(rows)
    cd2.table.selectRow(1)
    cd2.btn_open.click()
    cd2.edit_search.setText("晴天")
    cd2.btn_search.click()
    check("CockpitDialog 面板信号转发到旧信号",
          forwarded == [("open", str(tmp / "库二")),
                        ("search", "晴天")], str(forwarded))
    cd2.close()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())