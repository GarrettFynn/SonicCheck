#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""介质驾驶舱 UI / 便携模式切换 / 控制器接线冒烟（v2.3.0 C2，offscreen）

覆盖：CockpitDialog 健康卡表、信号、跨库查歌展示；MainWindow 顶栏入口、
便携模式 QSettings 迁移与重启读取；扫描完成自动登记；控制器 on_cockpit
查歌/登记/打开接线。
运行: python tests/test_cockpit_ui.py
"""

import json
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
    check("摘要统计在线/可统计/曲目合计",
          "3 个曲库" in dlg.summary_label.text()
          and "在线 2 个" in dlg.summary_label.text()
          and "可统计 2 个" in dlg.summary_label.text()
          and "曲目合计 8 首" in dlg.summary_label.text(),
          dlg.summary_label.text())
    check("未扫描行三列计数为破折号且不计入合计",
          all(dlg.table.item(2, c).text() == "—" for c in (3, 4, 5)))
    check("默认选中首行", dlg.selected_root() == str(lib1))
    check("selected_row 在线行返回曲目数",
          dlg.selected_row()["status"] == "在线"
          and dlg.selected_row()["tracks"] == "5", str(dlg.selected_row()))

    # v2.4-1：离线/读取失败行显示 —，摘要可统计 0；空列表摘要
    bad_rows = [dict(rows[2]), {
        "root": str(tmp / "离线库"), "name": "离线库", "registered": True,
        "current": False, "online": False, "has_db": True, "ok": False,
        "tracks": 99, "fake": 9, "pending": 9,
        "last_checked": "", "status": "离线", "error": "盘符不存在"}]
    dlg.set_rows(bad_rows)
    check("离线/未扫描行三列 — 且不计入合计",
          all(dlg.table.item(i, c).text() == "—"
              for i in (0, 1) for c in (3, 4, 5))
          and "曲目合计 0 首" in dlg.summary_label.text()
          and "可统计 0 个" in dlg.summary_label.text()
          and dlg.table.item(1, 6).text() == "—",
          dlg.summary_label.text())
    dlg.table.selectRow(1)
    check("selected_row 非在线 tracks 返回 —",
          dlg.selected_row()["tracks"] == "—")
    dlg.set_rows([])
    check("空列表摘要诚实",
          dlg.summary_label.text()
          == "曲库健康卡：共 0 个曲库（在线 0 个，可统计 0 个；曲目合计 0 首）",
          dlg.summary_label.text())
    dlg.set_rows(rows)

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

    print("6. v2.4-1 key_status 四态与便携换机一次性提示")
    from core import ai_config
    from core.user_paths import base_config_dir, enable_portable
    orig_decrypt = ai_config.dpapi.decrypt
    try:
        disable_portable()
        check("key_status: 非便携 → no_portable",
              ai_config.key_status() == "no_portable")
        miss = tmp / "no_such_ai.json"
        check("key_status: 不存在文件 → missing",
              ai_config.key_status(miss) == "missing"
              and ai_config.key_status(tmp) == "missing")
        plain = tmp / "ai_plain.json"
        plain.write_text(json.dumps({"api_key_encrypted": "sk-old-plain"}),
                         encoding="utf-8")
        check("key_status: 旧明文非空 → ok",
              ai_config.key_status(str(plain)) == "ok")
        empty_f = tmp / "ai_empty.json"
        empty_f.write_text(json.dumps({"api_key_encrypted": ""}),
                           encoding="utf-8")
        check("key_status: 密文空 → missing",
              ai_config.key_status(empty_f) == "missing")
        enc_f = tmp / "ai_enc.json"
        enc_f.write_text(json.dumps(
            {"api_key_encrypted": "dpapi:FAKE-CIPHER-XYZ"}),
            encoding="utf-8")
        ai_config.dpapi.decrypt = lambda s: ""
        check("key_status: dpapi 解密为空 → undecryptable",
              ai_config.key_status(enc_f) == "undecryptable")
        ai_config.dpapi.decrypt = lambda s: "sk-real"
        check("key_status: dpapi 解密非空 → ok",
              ai_config.key_status(enc_f) == "ok")
        fp_plain = ai_config.key_fingerprint(plain)
        check("key_fingerprint: 16 位十六进制且不含密文",
              len(fp_plain) == 16 and all(c in "0123456789abcdef"
                                           for c in fp_plain)
              and "sk-old" not in fp_plain, fp_plain)
        check("key_fingerprint: 无密文/缺失 → 空",
              ai_config.key_fingerprint(empty_f) == ""
              and ai_config.key_fingerprint(miss) == "")

        # MainWindow 提示条：便携 + 启用 + dpapi 解不开 → 本机只提示一次
        enable_portable(str(lib1))
        pcfg = portable_config_dir(lib1) / "ai_config.json"
        pcfg.write_text(json.dumps({
            "enabled": True, "base_url": "https://example.invalid/v1",
            "model": "m", "api_key_encrypted": "dpapi:FAKE-CIPHER-XYZ"}),
            encoding="utf-8")
        ai_config.dpapi.decrypt = lambda s: ""
        notice = base_config_dir() / "portable_key_notice.json"
        if notice.exists():
            notice.unlink()
        fp = ai_config.key_fingerprint()
        check("便携场景 key_fingerprint 非空", len(fp) == 16)
        w5 = MW.MainWindow()
        try:
            w5.portable_key_bar.hide()
            check("首次调用显示提示条并返回 True",
                  w5._check_portable_ai_key() is True
                  and not w5.portable_key_bar.isHidden())
            saved = json.loads(notice.read_text(encoding="utf-8"))
            check("本机状态文件记录指纹（保留最近 20）",
                  fp in saved.get("fingerprints", [])
                  and len(saved["fingerprints"]) <= 20, str(saved))
            w5._on_portable_key_dismiss()
            check("暂不：只隐藏提示条不重置指纹",
                  w5.portable_key_bar.isHidden()
                  and fp in json.loads(
                      notice.read_text(encoding="utf-8"))["fingerprints"])
            check("同配置本机二次调用不再显示",
                  w5._check_portable_ai_key() is False
                  and w5.portable_key_bar.isHidden())
            notice.unlink(missing_ok=True)
            w5.portable_key_bar.hide()
            check("换机（本机状态为空）会再提示一次",
                  w5._check_portable_ai_key() is True
                  and not w5.portable_key_bar.isHidden())
            # AI 未启用不提示
            pcfg.write_text(json.dumps({
                "enabled": False,
                "api_key_encrypted": "dpapi:FAKE-CIPHER-XYZ"}),
                encoding="utf-8")
            notice.unlink(missing_ok=True)
            w5.portable_key_bar.hide()
            check("AI 未启用不显示",
                  w5._check_portable_ai_key() is False
                  and w5.portable_key_bar.isHidden())
            # 去填写：调用 on_settings；key_status 变 ok 后隐藏
            pcfg.write_text(json.dumps({
                "enabled": True,
                "api_key_encrypted": "dpapi:FAKE-CIPHER-XYZ"}),
                encoding="utf-8")
            notice.unlink(missing_ok=True)
            w5.portable_key_bar.hide()
            check("恢复启用后再次显示", w5._check_portable_ai_key() is True)
            called = []
            w5.on_settings = lambda: called.append(1)
            orig_ks = MW.key_status
            MW.key_status = lambda *a, **k: "ok"
            try:
                w5.btn_portable_key_fix.click()
            finally:
                MW.key_status = orig_ks
            check("去填写调用 on_settings，返回 ok 后隐藏",
                  called == [1] and w5.portable_key_bar.isHidden())
            log_txt = w5.log_panel.view.toPlainText()
            check("提示日志到位且不含 key/密文",
                  "便携配置已加载" in log_txt
                  and "设置 → AI" in log_txt
                  and "FAKE-CIPHER" not in log_txt
                  and "sk-old" not in log_txt, log_txt[-200:])
            # 非便携不提示
            disable_portable()
            notice.unlink(missing_ok=True)
            w5.portable_key_bar.hide()
            check("非便携不显示",
                  w5._check_portable_ai_key() is False
                  and w5.portable_key_bar.isHidden())
        finally:
            w5.close()
            disable_portable()
    finally:
        ai_config.dpapi.decrypt = orig_decrypt

    os.environ.pop("SONICCHECK_CONFIG_DIR", None)
    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()