#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱 UI / 便携模式切换 / 控制器接线冒烟（v2.3.0 C2，offscreen）

覆盖：CockpitDialog 健康卡表、信号、跨库查歌展示；MainWindow 顶栏入口、
便携模式 QSettings 迁移与重启读取；扫描完成自动登记；控制器 on_cockpit
查歌/登记/打开接线。
运行: python tests/test_cockpit_ui.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_CFG_BASE = Path(tempfile.mkdtemp(prefix="cockpit_ui_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(_CFG_BASE)

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="cockpit_ui_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _seed_lib(root: Path):
    from core.library_db import LibraryDB
    db = LibraryDB(str(root)).open()
    metrics = {
        "meta": {"filename": "a.flac", "format": "FLAC",
                 "sample_rate": 44100, "bit_depth": 16, "duration": 180.0,
                 "title": "晴天", "artist": "周杰伦", "album": "叶惠美"},
        "cutoffs": {"-60dB": 19500.0}, "cliff": False, "cliff_freq": 0.0,
        "dr": 11.0, "correlation": 0.3, "peak": -2.0,
        "fake_lossless": False, "fake_reasons": [], "insufficient": False,
        "upscale_hint": "", "score": 88.0,
    }
    db.upsert_track(rel_path="周杰伦/晴天.flac", size=1234, mtime=1700000000.5,
                    quick_hash="h", engine_version=1, analyze_seconds=30,
                    is_fake=False, insufficient=False, score=88.0,
                    fake_reasons=[], metrics=metrics, spectrum=b"")
    db.upsert_mark("周杰伦/晴天.flac", "fake_lossless", "high", "测试")
    db.close()


def main():
    tmp = Path(tempfile.mkdtemp(prefix="cockpit_ui_"))
    lib1 = tmp / "曲库一"
    lib2 = tmp / "曲库二"
    lib3 = tmp / "未扫描库"
    for d in (lib1, lib2, lib3):
        d.mkdir()
    _seed_lib(lib1)

    print("1. CockpitDialog 健康卡表与信号")
    from widgets.cockpit_dialog import CockpitDialog

    dlg = CockpitDialog()
    got = []
    dlg.open_requested.connect(lambda r: got.append(("open", r)))
    dlg.remove_requested.connect(lambda r: got.append(("remove", r)))
    dlg.refresh_requested.connect(lambda: got.append(("refresh", None)))
    dlg.register_requested.connect(lambda: got.append(("register", None)))
    dlg.portable_toggled.connect(lambda v: got.append(("portable", v)))
    dlg.search_requested.connect(lambda q: got.append(("search", q)))

    rows = [
        {"root": str(lib1), "name": "曲库一", "registered": True,
         "current": True, "online": True, "has_db": True, "ok": True,
         "tracks": 5, "fake": 1, "pending": 2,
         "last_checked": "2026-12-21 10:00:00", "status": "在线", "error": ""},
        {"root": str(lib2), "name": "曲库二", "registered": True,
         "current": False, "online": True, "has_db": True, "ok": True,
         "tracks": 3, "fake": 0, "pending": 0,
         "last_checked": "2026-12-20 09:00:00", "status": "在线", "error": ""},
        {"root": str(lib3), "name": "未扫描库", "registered": True,
         "current": False, "online": True, "has_db": False, "ok": True,
         "tracks": 0, "fake": 0, "pending": 0, "last_checked": "",
         "status": "未扫描", "error": ""},
    ]
    dlg.set_rows(rows)
    check("健康卡 7 列 3 行", dlg.table.columnCount() == 7
          and dlg.table.rowCount() == 3)
    check("当前曲库标记与字段展示",
          dlg.table.item(0, 0).text() == "曲库一（当前）"
          and dlg.table.item(0, 2).text() == "在线"
          and dlg.table.item(0, 3).text() == "5"
          and dlg.table.item(0, 4).text() == "1"
          and dlg.table.item(0, 5).text() == "2"
          and dlg.table.item(0, 6).text() == "2026-12-21 10:00:00",
          dlg.table.item(0, 0).text())
    check("空上次校验显示破折号",
          dlg.table.item(2, 6).text() == "—")
    check("摘要统计在线/曲目合计",
          "3 个曲库" in dlg.summary_label.text()
          and "在线 2 个" in dlg.summary_label.text()
          and "曲目合计 8 首" in dlg.summary_label.text(),
          dlg.summary_label.text())
    check("默认选中首行", dlg.selected_root() == str(lib1))

    got.clear()
    dlg.update_state(portable_root=str(lib1), current_root=str(lib1))
    check("update_state 勾选便携但不触发信号",
          dlg.chk_portable.isChecked() and got == [])
    dlg.chk_portable.setChecked(False)
    check("取消勾选发出便携信号",
          ("portable", False) in got, str(got))

    got.clear()
    dlg.table.selectRow(1)
    dlg.btn_open.click()
    dlg.btn_remove.click()
    dlg.btn_register.click()
    dlg.btn_refresh.click()
    check("打开/移除发所选 root，登记/刷新无参",
          got[0] == ("open", str(lib2))
          and ("remove", str(lib2)) in got
          and ("register", None) in got
          and ("refresh", None) in got, str(got))

    got.clear()
    dlg.edit_search.setText("  ")
    dlg.btn_search.click()
    check("空关键词不发查歌信号", got == [])
    dlg.edit_search.setText("晴天")
    dlg.btn_search.click()
    check("点查歌发关键词", got == [("search", "晴天")], str(got))
    got.clear()
    dlg.edit_search.returnPressed.emit()
    check("回车也发查歌信号", got == [("search", "晴天")])

    print("2. 跨库查歌结果展示")
    result = {
        "query": "晴天",
        "results": [
            {"rel_path": "周杰伦/晴天.flac", "path": str(lib1 / "x"),
             "title": "晴天", "artist": "周杰伦", "album": "叶惠美",
             "format": "FLAC", "is_fake": False, "score": 88.0,
             "library": "曲库一", "library_root": str(lib1)},
            {"rel_path": "bad/晴天.mp3", "path": str(lib2 / "y"),
             "title": "晴天", "artist": "", "album": "",
             "format": "MP3", "is_fake": True, "score": 30.0,
             "library": "曲库二", "library_root": str(lib2)},
        ],
        "searched": [{"root": str(lib1), "name": "曲库一", "hits": 1}],
        "offline": [{"root": "Z:/gone", "name": "拔掉的盘"}],
        "errors": [{"root": "X:/bad", "name": "坏库", "error": "file is not a database"}],
    }
    dlg.set_search_results(result)
    check("查歌结果 7 列 2 行", dlg.search_table.columnCount() == 7
          and dlg.search_table.rowCount() == 2)
    check("命中行显示曲库/歌名/歌手/判定/路径",
          dlg.search_table.item(0, 0).text() == "曲库一"
          and dlg.search_table.item(0, 1).text() == "晴天"
          and dlg.search_table.item(0, 2).text() == "周杰伦"
          and dlg.search_table.item(0, 5).text() == "真无损"
          and dlg.search_table.item(0, 6).text() == "周杰伦/晴天.flac"
          and dlg.search_table.item(1, 5).text() == "假无损")
    check("摘要含命中数/离线/读取失败，tooltip 列出明细",
          "命中 2 首" in dlg.search_summary.text()
          and "1 个离线" in dlg.search_summary.text()
          and "1 个读取失败" in dlg.search_summary.text()
          and "拔掉的盘" in dlg.search_summary.toolTip()
          and "file is not a database" in dlg.search_summary.toolTip(),
          dlg.search_summary.text())
    dlg.set_search_results({})
    check("清空查歌结果", dlg.search_table.rowCount() == 0
          and dlg.search_summary.text() == "")

    print("3. MainWindow 顶栏入口 + 便携模式 QSettings 迁移")
    import main_window as MW
    from core.library_registry import is_registered
    from core.user_paths import (disable_portable, portable_config_dir,
                                 portable_root, normalize_root)

    disable_portable()
    w = MW.MainWindow()
    try:
        check("顶栏有曲库驾驶舱按钮", hasattr(w, "btn_cockpit")
              and w.btn_cockpit.text() == "曲库驾驶舱"
              and hasattr(w, "on_cockpit"))
        w._settings.setValue("settings/threads", 4)
        w._settings.sync()
        check("默认非便携：portable_root 为空", portable_root() == "")
        ok = w.apply_portable_mode(str(lib1), True)
        target = (portable_config_dir(lib1) / "settings.ini").resolve()
        check("开启便携成功且 marker/指针/设置文件落位",
              ok and portable_root() == normalize_root(str(lib1))
              and Path(w._settings.fileName()).resolve() == target
              and target.is_file(), w._settings.fileName())
        check("开启便携时 QSettings 值迁移到便携 settings.ini",
              w._settings.value("settings/threads", 0, type=int) == 4)
    finally:
        w.close()

    # 模拟重启：启动时应自动读便携 settings.ini
    w2 = MW.MainWindow()
    try:
        check("重启后自动识别便携配置目录",
              Path(w2._settings.fileName()).resolve()
              == (portable_config_dir(lib1) / "settings.ini").resolve()
              and w2._settings.value("settings/threads", 0, type=int) == 4,
              w2._settings.fileName())
        ok = w2.apply_portable_mode(str(lib1), False)
        check("关闭便携回到本机设置且值保留",
              ok and portable_root() == ""
              and Path(w2._settings.fileName()).resolve()
              != (portable_config_dir(lib1) / "settings.ini").resolve()
              and w2._settings.value("settings/threads", 0, type=int) == 4,
              w2._settings.fileName())
        check("便携模式关闭后 U 盘配置仍保留",
              (portable_config_dir(lib1) / "settings.ini").is_file())
    finally:
        w2.close()

    print("4. 扫描完成自动登记曲库")
    scan_lib = tmp / "扫描库"
    scan_lib.mkdir()
    w3 = MW.MainWindow()
    try:
        w3.set_folder(str(scan_lib))
        db = w3._open_library()
        check("测试库已打开", db is not None)
        w3.on_scan_finished(False)
        check("on_scan_finished(db 非空) 自动登记",
              is_registered(str(scan_lib)), str(scan_lib))
    finally:
        w3.close()

    print("5. 控制器 on_cockpit 接线（查歌 / 登记 / 打开）")
    import app_controllers as AC
    orig_exec = AC.CockpitDialog.exec
    seen = {}

    def fake_exec(self_dlg):
        seen["rows"] = self_dlg.table.rowCount()
        seen["portable"] = self_dlg.chk_portable.isChecked()
        self_dlg.edit_search.setText("晴天")
        self_dlg.btn_search.click()
        seen["hits"] = self_dlg.search_table.rowCount()
        seen["search_summary"] = self_dlg.search_summary.text()
        seen["selected"] = self_dlg.selected_root()
        self_dlg.btn_register.click()
        self_dlg.btn_open.click()
        seen["folder"] = str(w4._current_folder)
        return AC.CockpitDialog.DialogCode.Rejected

    w4 = MW.MainWindow()
    try:
        w4.set_folder(str(lib1))
        AC.CockpitDialog.exec = fake_exec
        w4.on_cockpit()
    finally:
        AC.CockpitDialog.exec = orig_exec
        w4.close()
    check("驾驶舱控制器查到当前库 1 首命中",
          seen.get("hits") == 1 and "命中 1 首" in seen.get("search_summary", ""),
          str(seen))
    check("驾驶舱登记当前库后仍在列表中",
          is_registered(str(lib1)) and seen.get("rows", 0) >= 1)
    check("驾驶舱打开所选切换主窗口文件夹",
          bool(seen.get("selected"))
          and seen.get("folder") == seen.get("selected"), str(seen))

    os.environ.pop("SONICCHECK_CONFIG_DIR", None)
    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()