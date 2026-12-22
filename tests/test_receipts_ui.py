#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.6 回执中心 UI / 控制器回归（offscreen）

覆盖：回执中心纯视图筛选/明细勾选/信号/导出按钮禁用规则；
主窗口「整理记录…」入口与信号接线；经回执中心撤销改名批次
（单条撤销→只影响该条；整批剩余条目撤销）；撤销 AI 采用决定
恢复旧保留项与标记；导出 HTML 自包含。
运行: python tests/test_receipts_ui.py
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
    Path(tempfile.mkdtemp(prefix="receipts_ui_cfg_")))

from PyQt6.QtCore import QSettings, Qt  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog,  # noqa: E402
                             QMessageBox)

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="receipts_ui_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _item(root: Path, rel: str, score: float = 80.0):
    from models.result_item import STATUS_DONE, ResultItem
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_bytes(b"audio-" + rel.encode("utf-8"))
    return ResultItem(
        filename=p.name, stem=p.stem, filepath=str(p), score=score,
        is_fake=False, fake_reasons=[], status=STATUS_DONE,
        detail={"meta": {"title": p.stem, "artist": "歌手"},
                "cutoffs": {"-60dB": 20000.0}, "dr": 10.0})


def _group(items, label="重复组"):
    from core.deduper import DupGroup
    return DupGroup(label=label, items=list(items))


def _snap(rows):
    from core.dupkeep_decisions import SNAPSHOT_FIELDS
    return [{k: str(r.get(k) or "") for k in SNAPSHOT_FIELDS} for r in rows]


def main() -> int:
    from core import receipts as R
    from widgets.receipt_center_dialog import (BATCH_COLUMNS,
                                                DETAIL_COLUMNS,
                                                ReceiptCenterDialog)

    print("1. 回执中心纯视图：筛选 / 明细勾选 / 信号 / 禁用规则")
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
    e_open = R.ReceiptEntry("journal", 31, "dedupe", "去重清除",
                            "/x → /_待清除/x", ok=True, reversible=True,
                            undone=False)
    b_old = R.ReceiptBatch(
        13, "dedupe",
        (now - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S"),
        "", "未收尾批次", [e_open], undoable_count=1, undone_count=0)

    dlg = ReceiptCenterDialog("测试曲库", "/tmp/测试曲库")
    check("页眉含库名与根路径",
          "测试曲库" in dlg.lbl_header.text()
          and "/tmp/测试曲库" in dlg.lbl_header.text())
    got_undo, got_export, got_refresh = [], [], []
    dlg.undo_requested.connect(lambda bid, ids: got_undo.append((bid, ids)))
    dlg.export_requested.connect(
        lambda bid, path: got_export.append((bid, path)))
    dlg.refresh_requested.connect(lambda: got_refresh.append(1))
    dlg.set_batches([b_recent, b_mid, b_old])
    check("主表列名符合规格",
          tuple(dlg.batch_table.horizontalHeaderItem(i).text()
                for i in range(dlg.batch_table.columnCount()))
          == BATCH_COLUMNS)
    check("默认全部显示 3 批且自动选中首行",
          dlg.batch_table.rowCount() == 3
          and dlg.current_batch_id() == 11)
    check("状态列：已收尾/已撤销/未收尾",
          dlg.batch_table.item(0, 7).text() == "已收尾"
          and dlg.batch_table.item(1, 7).text() == "已撤销"
          and dlg.batch_table.item(2, 7).text() == "未收尾")
    check("主表计数：成功 2 / 失败 1 / 可撤销 2",
          dlg.batch_table.item(0, 4).text() == "2"
          and dlg.batch_table.item(0, 5).text() == "1"
          and dlg.batch_table.item(0, 6).text() == "2")
    check("明细列名符合规格",
          tuple(dlg.detail_table.horizontalHeaderItem(i).text()
                for i in range(dlg.detail_table.columnCount()))
          == DETAIL_COLUMNS)
    check("仅可撤销条目可勾选（失败条目不可勾）",
          bool(dlg.detail_table.item(0, 0).flags()
               & Qt.ItemFlag.ItemIsUserCheckable)
          and bool(dlg.detail_table.item(1, 0).flags()
                   & Qt.ItemFlag.ItemIsUserCheckable)
          and not bool(dlg.detail_table.item(2, 0).flags()
                       & Qt.ItemFlag.ItemIsUserCheckable))
    check("可撤销批次按钮可用", dlg.btn_undo.isEnabled()
          and dlg.btn_export.isEnabled())

    # 过滤：类型
    idx_dec = dlg.combo_kind.findData("decide")
    dlg.combo_kind.setCurrentIndex(idx_dec)
    check("类型筛选=decide 仅 1 批；完全撤销批次禁用撤销",
          dlg.batch_table.rowCount() == 1
          and dlg.current_batch_id() == 12
          and not dlg.btn_undo.isEnabled()
          and dlg.btn_export.isEnabled())
    dlg.combo_kind.setCurrentIndex(dlg.combo_kind.findData(""))
    # 过滤：时间
    dlg.combo_time.setCurrentIndex(dlg.combo_time.findData(7))
    check("近 7 天只剩最近批次",
          dlg.batch_table.rowCount() == 1
          and dlg.current_batch_id() == 11)
    dlg.combo_time.setCurrentIndex(dlg.combo_time.findData(30))
    check("近 30 天含最近与 15 天前两批",
          dlg.batch_table.rowCount() == 2)
    dlg.combo_time.setCurrentIndex(dlg.combo_time.findData("all"))
    # 过滤：仅看可撤销
    dlg.chk_undoable.setChecked(True)
    check("仅看可撤销排除已撤销批次",
          dlg.batch_table.rowCount() == 2
          and all(dlg.batch_table.item(r, 6).text() != "0"
                  for r in range(2)))
    dlg.chk_undoable.setChecked(False)
    # 选中 b_recent，勾选第 0 行
    dlg.batch_table.setCurrentCell(0, 0)
    dlg.batch_table.selectRow(0)
    dlg.detail_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    check("勾选条目解析为 (source, entry_id)",
          dlg.checked_entry_ids() == [("journal", 1)])
    dlg.btn_undo.click()
    check("勾选后撤销信号带选中条目",
          got_undo[-1] == (11, [("journal", 1)]), str(got_undo))
    dlg.detail_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    dlg.btn_undo.click()
    check("未勾选时撤销信号为空列表（=整批）",
          got_undo[-1] == (11, []), str(got_undo))
    orig_get_save = QFileDialog.getSaveFileName
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: ("/tmp/回执.html", "HTML (*.html)"))
    try:
        dlg.btn_export.click()
    finally:
        QFileDialog.getSaveFileName = orig_get_save
    check("导出按钮发 export_requested(batch_id, path)",
          got_export == [(11, "/tmp/回执.html")], str(got_export))
    dlg.btn_refresh.click()
    check("刷新按钮发 refresh_requested", got_refresh == [1])
    dlg.close()

    print("2. 主窗口入口 + 经回执中心条目级撤销改名批次 + 导出 HTML")
    import app_controllers as AC
    import main_window as MW
    from core import journal as J
    from core import receipts as R2

    _s = QSettings()
    _s.setValue("settings/check_updates", False)
    _s.setValue("guide_seen", True)
    _s.sync()

    questions = []
    warnings = []
    orig_question = QMessageBox.question
    orig_warning = QMessageBox.warning
    orig_info = QMessageBox.information
    orig_exec = ReceiptCenterDialog.exec
    orig_get_save = QFileDialog.getSaveFileName

    QMessageBox.question = staticmethod(
        lambda parent, title, text, *a, **k: (
            questions.append((title, text)),
            QMessageBox.StandardButton.Yes)[1])
    QMessageBox.warning = staticmethod(
        lambda parent, title, text, *a, **k: (
            warnings.append((title, text)),
            QMessageBox.StandardButton.Ok)[1])
    QMessageBox.information = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Ok)

    root = Path(tempfile.mkdtemp(prefix="receipts_ui_dir_"))
    old1, new1 = root / "r1.flac", root / "r1_new.flac"
    old2, new2 = root / "r2.flac", root / "r2_new.flac"
    new1.write_bytes(b"R1")
    new2.write_bytes(b"R2")
    w = MW.MainWindow()
    w.set_folder(str(root))
    db = w._open_library()
    check("曲库数据库可用", db is not None)

    # 入口接线：点击按钮触发 on_receipts（临时替换类方法）
    clicked = []
    orig_handler = AC.FileOpsController.on_receipts
    AC.FileOpsController.on_receipts = lambda self: clicked.append(1)
    try:
        check("工具栏存在「整理记录…」按钮",
              w.result_table.btn_receipts.text() == "整理记录…")
        w.result_table.btn_receipts.click()
    finally:
        AC.FileOpsController.on_receipts = orig_handler
    check("按钮点击经 receipts_clicked 接到主窗口槽", clicked == [1])

    bid_rename = db.begin_batch("rename", "改名批次", backup=False)
    jid1 = db.append_journal(bid_rename, J.ACTION_RENAME,
                             str(old1), str(new1), ok=True,
                             reversible=True)
    jid2 = db.append_journal(bid_rename, J.ACTION_RENAME,
                             str(old2), str(new2), ok=True,
                             reversible=True)
    db.end_batch(bid_rename, "改名批次")
    export_html = root / "receipt_export.html"
    stages = {}

    def fake_exec(self):
        # 确认打开时载入批次，并选中改名批次
        for row in range(self.batch_table.rowCount()):
            it = self.batch_table.item(row, 0)
            if it is not None and it.text() == str(bid_rename):
                self.batch_table.setCurrentCell(row, 0)
                self.batch_table.selectRow(row)
                break
        stages["detail_rows"] = self.detail_table.rowCount()
        # 勾选第 0 条 → 只撤销这一条
        self.detail_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        self.btn_undo.click()
        stages["after_single"] = {
            "old1": old1.exists(), "new1": new1.exists(),
            "old2": old2.exists(), "new2": new2.exists(),
            "current": self.current_batch_id(),
        }
        # 刷新后当前批次仍保留；不勾选 → 整批撤销剩余条目
        self.btn_undo.click()
        stages["after_rest"] = {
            "old2": old2.exists(), "new2": new2.exists(),
            "undo_enabled": self.btn_undo.isEnabled(),
        }
        # 导出 HTML（文件对话框桩返回固定路径）
        self.btn_export.click()
        stages["export_clicked"] = True
        return QDialog.DialogCode.Rejected

    ReceiptCenterDialog.exec = fake_exec
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (str(export_html), "HTML (*.html)"))
    try:
        w.on_receipts()
    finally:
        ReceiptCenterDialog.exec = orig_exec
        QFileDialog.getSaveFileName = orig_get_save
        QMessageBox.question = orig_question
        QMessageBox.warning = orig_warning
        QMessageBox.information = orig_info

    check("回执中心载入明细（2 条）", stages.get("detail_rows") == 2,
          str(stages))
    check("单条撤销只影响选中条目：文件1回原位、文件2不动",
          stages["after_single"] == {
              "old1": True, "new1": False,
              "old2": False, "new2": True,
              "current": bid_rename}, str(stages["after_single"]))
    check("整批撤销剩余条目后文件2也回原位，且无可撤销禁用按钮",
          stages["after_rest"]["old2"] is True
          and stages["after_rest"]["new2"] is False
          and stages["after_rest"]["undo_enabled"] is False,
          str(stages["after_rest"]))
    det_after = R2.receipt_detail(db, bid_rename)
    check("改名批次两条均已标记已撤销",
          det_after.undone_count == 2 and det_after.undoable_count == 0)
    check("两次确认预览：先所选 1 项，再整批 1 项",
          len(questions) == 2
          and "所选 1 项" in questions[0][1]
          and "整批 1 项" in questions[1][1],
          str(questions))
    check("导出 HTML 文件生成且自包含无外链",
          export_html.is_file()
          and "<!DOCTYPE html>" in export_html.read_text(encoding="utf-8")
          and "http://" not in export_html.read_text(encoding="utf-8")
          and "https://" not in export_html.read_text(encoding="utf-8"))
    check("导出日志记录实际路径",
          "回执已导出" in w.log_panel.view.toPlainText())
    check("控制器无 warning 报错", warnings == [], str(warnings))

    print("3. 经回执中心撤销 AI 采用决定：保留项/标记恢复旧值")
    from core import dupkeep_decisions as DD
    from core.marks import (KIND_DUPLICATE, build_marks, group_key_of,
                            sync_marks)
    d1 = _item(root, "d1.flac", 90.0)
    d2 = _item(root, "d2.flac", 80.0)
    d3 = _item(root, "d3.flac", 70.0)
    g = _group([d1, d2, d3], "回执中心重复组")
    gk = group_key_of(["d1.flac", "d2.flac", "d3.flac"])
    sync_marks(db, build_marks([d1, d2, d3], str(root), groups=[g]))
    sa, _ = DD.build_suggestion(g, str(root), "d2.flac", 0.8, "选 d2",
                                cache_key="dupkeep:A", model="mA")
    okA, _ = DD.adopt_suggestion(db, g, sa, str(root))
    marks_after_a = _snap(db.list_marks(kind=KIND_DUPLICATE))
    sb, _ = DD.build_suggestion(g, str(root), "d3.flac", 0.9, "选 d3",
                                cache_key="dupkeep:B", model="mB")
    okB, _ = DD.adopt_suggestion(db, g, sb, str(root))
    bid_adopt_b = db.list_batches(1)[0]["id"]
    check("准备状态：A/B 采用成功后 override=d3",
          okA and okB and DD.active_override(db, gk) == "d3.flac")
    stages_ai = {}

    def fake_exec_ai(self):
        for row in range(self.batch_table.rowCount()):
            it = self.batch_table.item(row, 0)
            if it is not None and it.text() == str(bid_adopt_b):
                self.batch_table.setCurrentCell(row, 0)
                self.batch_table.selectRow(row)
                break
        stages_ai["current"] = self.current_batch_id()
        stages_ai["detail_rows"] = self.detail_table.rowCount()
        self.btn_undo.click()   # 不勾选 = 撤销整批（1 条决定）
        stages_ai["after_override"] = DD.active_override(db, gk)
        stages_ai["after_marks"] = _snap(
            db.list_marks(kind=KIND_DUPLICATE))
        return QDialog.DialogCode.Rejected

    questions.clear()
    warnings.clear()
    ReceiptCenterDialog.exec = fake_exec_ai
    orig_q2 = QMessageBox.question
    QMessageBox.question = staticmethod(
        lambda parent, title, text, *a, **k: (
            questions.append((title, text)),
            QMessageBox.StandardButton.Yes)[1])
    try:
        w.on_receipts()
    finally:
        ReceiptCenterDialog.exec = orig_exec
        QMessageBox.question = orig_q2

    check("撤销 AI 采用决定后 override 回到 d2、标记恢复 A 时快照",
          stages_ai.get("current") == bid_adopt_b
          and stages_ai.get("detail_rows") == 1
          and stages_ai.get("after_override") == "d2.flac"
          and stages_ai.get("after_marks") == marks_after_a,
          str(stages_ai))
    check("决定撤销预览含文件 0 条 / 决定 1 条",
          len(questions) == 1 and "文件 0 条、决定 1 条" in questions[0][1],
          str(questions))
    check("AI 决定撤销经共享 helper 后无报错", warnings == [], str(warnings))
    w.close()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())