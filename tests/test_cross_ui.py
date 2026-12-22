#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库版 UI 与控制器接线测试（v2.5.0，offscreen）

覆盖 v2.5-3 驾驶舱 AI 语义筛选与 v2.5-5 跨库查重对话框/逐库处置。
运行: python tests/test_cross_ui.py
"""

import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_CFG_BASE = Path(tempfile.mkdtemp(prefix="cross_ui_cfg_"))
os.environ["SONICCHECK_CONFIG_DIR"] = str(_CFG_BASE)

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="cross_ui_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _metrics(title="晴天", artist="周杰伦", album="叶惠美", fmt="FLAC",
             duration=240.0, dr=11.0, cutoff=20000.0):
    return {
        "meta": {"filename": "a.flac", "format": fmt, "sample_rate": 44100,
                 "bit_depth": 16, "duration": duration, "title": title,
                 "artist": artist, "album": album},
        "cutoffs": {"-60dB": cutoff}, "cliff": False, "cliff_freq": 0.0,
        "dr": dr, "correlation": 0.3, "peak": -2.0,
        "fake_lossless": False, "fake_reasons": [], "insufficient": False,
        "upscale_hint": "", "score": 88.0,
    }


def _seed_lib(root: Path, specs: list):
    """specs: [(rel_path, bytes, is_fake, title, artist, fmt, score, dr,
    cutoff, duration, content_hash)]"""
    from core.library_db import LibraryDB
    db = LibraryDB(str(root)).open()
    for (rel, data, fake, title, artist, fmt, score, dr, cutoff,
         duration, chash) in specs:
        fp = root / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(data)
        st = fp.stat()
        m = _metrics(title=title, artist=artist, album="专辑", fmt=fmt,
                     duration=duration, dr=dr, cutoff=cutoff)
        m["meta"]["filename"] = fp.name
        db.upsert_track(
            rel_path=rel, size=st.st_size, mtime=st.st_mtime,
            quick_hash="q", engine_version=1, analyze_seconds=30,
            is_fake=fake, insufficient=False, score=score,
            fake_reasons=[], metrics=m, spectrum=b"")
        if chash:
            db.set_content_hash(rel, chash, st.st_size, st.st_mtime,
                               "blake2b")
    db.close()


def wait_until(pred, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.02)
    app.processEvents()
    return bool(pred())


def main():
    from core.library_db import LibraryDB
    from core.library_registry import register_library
    from core.ai_advisor import query_cache_key

    tmp = Path(tempfile.mkdtemp(prefix="cross_ui_"))
    lib1 = tmp / "库一"
    lib2 = tmp / "库二"
    unsc = tmp / "未扫描"
    for d in (lib1, lib2, unsc):
        d.mkdir()
    _seed_lib(lib1, [
        ("华语/晴天.flac", b"A" * 100, 0, "晴天", "周杰伦", "FLAC",
         88.0, 11.0, 20000.0, 240.0, ""),
        ("华语/夜曲.mp3", b"B" * 80, 1, "夜曲", "周杰伦", "MP3",
         55.0, 6.0, 16000.0, 200.0, ""),
    ])
    _seed_lib(lib2, [
        ("专辑/晴天.flac", b"A" * 100, 0, "晴天", "周杰伦", "FLAC",
         90.0, 12.0, 20100.0, 241.0, ""),
        ("专辑/升频.flac", b"C" * 90, 0, "升频", "某人", "FLAC",
         70.0, 9.0, 19000.0, 120.0, ""),
    ])
    register_library(str(lib1), "库一")
    register_library(str(lib2), "库二")
    register_library(str(unsc), "未扫描")

    print("1. CockpitDialog AI 语义筛选按钮与过滤结果摘要")
    from widgets.cockpit_dialog import CockpitDialog
    dlg = CockpitDialog()
    got = []
    dlg.ai_query_requested.connect(lambda q: got.append(q))
    dlg.edit_search.setText("  ")
    dlg.btn_ai_query.click()
    check("空查询句不发请求且给可读提示",
          got == [] and "请先输入自然语言查询句" in dlg.search_summary.text())
    dlg.edit_search.setText("找假无损")
    dlg.btn_ai_query.click()
    check("AI 语义筛选按钮发出查询句",
          got == ["找假无损"]
          and "不发送曲目数据" in dlg.btn_ai_query.toolTip())
    filtered = {
        "query": "找假无损", "explain": "假无损且评分低",
        "ai_query": True, "filters": {"is_fake": True},
        "results": [{"rel_path": "bad/夜曲.mp3", "path": str(lib1 / "x"),
                     "title": "夜曲", "artist": "周杰伦", "album": "",
                     "format": "MP3", "is_fake": True, "score": 55.0,
                     "library": "库一", "library_root": str(lib1)}],
        "searched": [{"root": str(lib1), "name": "库一", "tracks": 2, "hits": 1},
                     {"root": str(lib2), "name": "库二", "tracks": 2, "hits": 0}],
        "offline": [{"root": "Z:/gone", "name": "拔掉的盘"}],
        "unscanned": [{"root": str(unsc), "name": "未扫描"}],
        "errors": [{"root": "X:/bad", "name": "坏库", "error": "file is bad"}],
        "truncated": True, "total_tracks": 4,
    }
    dlg.set_search_results(filtered)
    txt = dlg.search_summary.text()
    check("过滤结果摘要含在线库/曲目/离线/未扫描/失败/截断",
          "AI 理解：假无损且评分低" in txt and "命中 1 首" in txt
          and "已搜索 2 个在线库 / 4 首" in txt and "离线 1" in txt
          and "未扫描 1" in txt and "读取失败 1" in txt
          and "已截断" in txt, txt)
    check("未扫描/离线/坏库明细在 tooltip",
          "未扫描" in dlg.search_summary.toolTip()
          and "拔掉的盘" in dlg.search_summary.toolTip()
          and "file is bad" in dlg.search_summary.toolTip())
    check("过滤结果仍 7 列 1 行",
          dlg.search_table.columnCount() == 7
          and dlg.search_table.rowCount() == 1)
    dlg.set_search_notice("AI 未配置")
    check("set_search_notice 清表并显示提示",
          dlg.search_table.rowCount() == 0
          and dlg.search_summary.text() == "AI 未配置")
    dlg.deleteLater()

    print("2. 控制器：AI 未配置 / 缓存命中 / 新翻译流程")
    import app_controllers as AC
    import main_window as MW

    w = MW.MainWindow()
    try:
        w.set_folder(str(lib1))
        alive = {"open": True}
        state = {"workers": [], "cancel": None}
        d = CockpitDialog()
        orig_load = AC.load_ai
        AC.load_ai = lambda: types.SimpleNamespace(ready=False)
        try:
            w.ops._cockpit_ai_query(d, "找晴天", str(lib1), alive, state)
        finally:
            AC.load_ai = orig_load
        check("AI 未配置：不跑本地查询，给可读提示并写日志",
              "未配置或未启用" in d.search_summary.text()
              and d.search_table.rowCount() == 0
              and "AI 未配置或未启用" in w.log_panel.view.toPlainText(),
              d.search_summary.text())

        # 缓存命中：预先写入当前库 ai_cache，不调用 AI
        cfg = types.SimpleNamespace(ready=True, max_tokens=50000,
                                    model="fake-model")
        q_cache = "只找假无损测试"
        db = w._open_library()
        db.set_ai_cache(query_cache_key(q_cache), "query", "fake-model",
                        {"filters": {"is_fake": True},
                         "explain": "缓存解释", "query": q_cache})
        orig_load = AC.load_ai
        orig_confirm = w.ops._confirm_ai
        AC.load_ai = lambda: cfg
        w.ops._confirm_ai = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("缓存命中不应再调用确认/AI"))
        try:
            w.ops._cockpit_ai_query(d, q_cache, str(lib1), alive, state)
        finally:
            AC.load_ai = orig_load
            w.ops._confirm_ai = orig_confirm
        ok = wait_until(
            lambda: "命中 1 首" in d.search_summary.text(),
            timeout=6.0)
        check("缓存命中直接本地跨库过滤并填表（7 列）",
              ok and d.search_table.rowCount() == 1
              and d.search_table.item(0, 1).text() == "夜曲"
              and "缓存解释" in d.search_summary.text(),
              d.search_summary.text())

        # 新翻译流程：假 chat 返回 filters，确认为 Yes，主线程写缓存
        q_new = "找评分高于85的真无损"
        seen_confirm = []
        seen_chat = []
        orig_load = AC.load_ai
        orig_confirm = w.ops._confirm_ai
        orig_chat = AC.chat
        AC.load_ai = lambda: cfg

        def fake_confirm(title, text, info):
            seen_confirm.append((title, text, info))
            return True
        w.ops._confirm_ai = fake_confirm

        def fake_chat(cfg_, messages, **kw):
            seen_chat.append(messages)
            return {"content": json.dumps({
                "filters": {"is_fake": False, "min_score": 85},
                "explain": "真无损且评分≥85"}, ensure_ascii=False),
                "usage": {}}
        AC.chat = fake_chat
        try:
            w.ops._cockpit_ai_query(d, q_new, str(lib1), alive, state)
            ok = wait_until(
                lambda: "命中 2 首" in d.search_summary.text(),
                timeout=6.0)
        finally:
            AC.load_ai = orig_load
            w.ops._confirm_ai = orig_confirm
            AC.chat = orig_chat
        info_text = seen_confirm[0][2] if seen_confirm else ""
        check("新翻译：确认框逐条说明只发查询句+字段说明",
              bool(seen_confirm)
              and "只发送查询句与字段说明，不发送曲目数据" in info_text
              and "个在线已扫描曲库" in info_text, info_text)
        check("新翻译：发往 AI 的消息只含查询句与字段说明",
              len(seen_chat) == 1
              and "找评分高于85的真无损" in json.dumps(
                  seen_chat[0], ensure_ascii=False)
              and "晴天" not in json.dumps(seen_chat[0], ensure_ascii=False)
              and "周杰伦" not in json.dumps(seen_chat[0], ensure_ascii=False))
        check("新翻译：结果展示且含 AI 理解",
              ok and "命中 2 首" in d.search_summary.text()
              and "真无损且评分≥85" in d.search_summary.text()
              and d.search_table.columnCount() == 7,
              d.search_summary.text())
        payload = db.get_ai_cache(query_cache_key(q_new))
        check("新翻译：filters 仅在主线程写入当前库 ai_cache",
              bool(payload) and payload.get("kind") == "query"
              and payload.get("payload", {}).get("filters", {}).get(
                  "min_score") == 85,
              str(payload))
        alive["open"] = False
        if state.get("cancel"):
            state["cancel"].set()
        d.deleteLater()
    finally:
        w.close()

    print("3. CrossDupDialog：证据标签、弱显隐、按钮启用与信号")
    from PyQt6.QtCore import Qt
    from core.cross_dupes import CrossDupGroup, CrossDupMember
    from widgets.cross_dup_dialog import CrossDupDialog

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
        size=100, mtime=1.0, score=90.0, stale=True,
        evidence=["hash"],
        detail={"title": "晴天", "artist": "周杰伦", "album": "叶惠美",
                "duration": 241.0, "dr": 12.0})
    m_weak = CrossDupMember(
        library_root=str(lib2), library="库二",
        rel_path="专辑/同名歌.flac", filename="同名歌.flac", format="FLAC",
        size=90, mtime=1.0, score=70.0, stale=False,
        evidence=["weak_name"],
        detail={"title": "同名歌", "artist": "某人", "album": "",
                "duration": 180.0, "dr": 8.0})
    dd = CrossDupDialog()
    ev_scan, ev_cancel, ev_open, ev_quar = [], [], [], []
    dd.scan_requested.connect(lambda: ev_scan.append(1))
    dd.cancel_scan_requested.connect(lambda: ev_cancel.append(1))
    dd.open_library_requested.connect(lambda r: ev_open.append(r))
    dd.quarantine_requested.connect(lambda ms: ev_quar.append(ms))
    check("初始状态：可扫描、不可取消、未选成员禁处置",
          dd.btn_scan.isEnabled() and not dd.btn_cancel.isEnabled()
          and not dd.btn_quarantine.isEnabled()
          and not dd.chk_weak.isChecked())
    dd.btn_scan.click()
    check("扫描候选按钮发出 scan_requested", ev_scan == [1])
    dd.set_results(
        [CrossDupGroup(label="晴天", members=[m_ok, m_stale],
                       evidence=["hash", "signature"]),
         CrossDupGroup(label="同名歌", members=[m_weak],
                       evidence=["weak_name"], weak=True)],
        {"online": [{"root": str(lib1), "name": "库一", "tracks": 2},
                    {"root": str(lib2), "name": "库二", "tracks": 2}],
         "tracks": 4, "libraries": 2,
         "offline": [{"root": "Z:/gone", "name": "离线盘"}],
         "unscanned": [{"root": str(unsc), "name": "未扫描"}],
         "errors": [{"root": "X:/bad", "name": "坏库", "error": "坏"}],
         "cache_note": "证据基于上次扫描缓存", "stale_members": 1})
    summ = dd.summary_label.text()
    check("摘要含高置信/弱组数、在线/离线/未扫描/失败与缓存声明",
          "高置信 1 组" in summ and "弱同名 1 组" in summ
          and "已扫描 2 个在线库 / 4 首" in summ and "离线 1" in summ
          and "未扫描 1" in summ and "读取失败 1" in summ
          and "证据基于上次扫描缓存" in summ, summ)
    top0 = dd.tree.topLevelItem(0)
    top1 = dd.tree.topLevelItem(1)
    check("弱同名组默认隐藏，高置信组展开 2 个成员",
          not top0.isHidden() and top1.isHidden()
          and top0.isExpanded() and top0.childCount() == 2)
    check("组行与成员行显示证据中文标签与 stale 提示",
          "哈希一致、内容签名一致" in top0.text(5)
          and "哈希一致、内容签名一致" in top0.child(0).text(5)
          and "文件已变化，请重新扫描" in top0.child(1).text(5),
          str((top0.text(5), top0.child(1).text(5))))
    dd.tree.setCurrentItem(top0.child(0))
    app.processEvents()
    check("选中高置信非 stale 成员：打开/详情/隔离启用",
          dd.btn_open_lib.isEnabled() and dd.btn_detail.isEnabled()
          and dd.btn_quarantine.isEnabled())
    dd.btn_open_lib.click()
    dd.btn_quarantine.click()
    check("打开所在库/隔离请求信号携带成员信息",
          ev_open == [str(lib1)] and len(ev_quar) == 1
          and ev_quar[0][0]["rel_path"] == "华语/晴天.flac"
          and ev_quar[0][0]["group_weak"] is False)
    dd.tree.setCurrentItem(top0.child(1))
    app.processEvents()
    dd.btn_quarantine.click()
    check("stale 成员禁用隔离且不发信号",
          not dd.btn_quarantine.isEnabled() and len(ev_quar) == 1)
    dd.chk_weak.setChecked(True)
    app.processEvents()
    check("勾选显示弱同名后弱组可见", not top1.isHidden())
    dd.tree.setCurrentItem(top1.child(0))
    app.processEvents()
    dd.btn_quarantine.click()
    check("弱同名成员可打开所在库但禁止处置",
          dd.btn_open_lib.isEnabled() and not dd.btn_quarantine.isEnabled()
          and len(ev_quar) == 1)
    dd.chk_weak.setChecked(False)
    app.processEvents()
    check("取消勾选后弱组隐藏且隐藏成员不可操作",
          top1.isHidden() and not dd.btn_quarantine.isEnabled()
          and not dd.btn_open_lib.isEnabled())
    dd.set_scanning(True)
    check("扫描中：扫描禁用、取消启用、隔离禁用",
          not dd.btn_scan.isEnabled() and dd.btn_cancel.isEnabled()
          and not dd.btn_quarantine.isEnabled())
    dd.btn_cancel.click()
    check("取消扫描按钮发出 cancel_scan_requested", ev_cancel == [1])
    dd.set_scanning(False)
    check("扫描结束恢复扫描按钮", dd.btn_scan.isEnabled()
          and not dd.btn_cancel.isEnabled())
    dd.deleteLater()

    cd = CockpitDialog()
    cd_got = []
    cd.cross_dup_requested.connect(lambda: cd_got.append(1))
    cd.btn_cross_dup.click()
    check("CockpitDialog 跨库查重按钮发信号",
          cd_got == [1] and "跨库查重" in cd.btn_cross_dup.toolTip())
    cd.deleteLater()

    print("4. 控制器：驾驶舱转交 + 后台只读扫描 + 跨库查重对话框")
    dup_a = tmp / "查重库A"
    dup_b = tmp / "查重库B"
    dup_a.mkdir(); dup_b.mkdir()
    _seed_lib(dup_a, [
        ("dupes/同名.flac", b"D" * 100, 0, "重复歌", "歌手A", "FLAC",
         88.0, 10.0, 20000.0, 200.0, "HASH_DUP_1"),
    ])
    _seed_lib(dup_b, [
        ("other/同名.flac", b"E" * 100, 0, "重复歌", "歌手A", "FLAC",
         80.0, 14.0, 14000.0, 260.0, "HASH_DUP_1"),
    ])
    register_library(str(dup_a), "查重库A")
    register_library(str(dup_b), "查重库B")
    db_a_file = dup_a / ".soniccheck" / "library.db"
    db_b_file = dup_b / ".soniccheck" / "library.db"
    before_db_bytes = db_a_file.read_bytes()
    before_db_mtime = db_a_file.stat().st_mtime_ns
    before_b_bytes = db_b_file.read_bytes()
    before_b_mtime = db_b_file.stat().st_mtime_ns

    w2 = MW.MainWindow()
    orig_dlg_cls = AC.CrossDupDialog
    orig_question = QMessageBox.question
    orig_warning = QMessageBox.warning
    orig_information = QMessageBox.information
    try:
        w2.set_folder(str(lib1))
        called = []
        orig_open_cd = w2.ops._open_cross_dup_dialog
        w2.ops._open_cross_dup_dialog = lambda: called.append(1)
        try:
            w2.ops._apply_cockpit_request({"kind": "cross_dup"})
        finally:
            w2.ops._open_cross_dup_dialog = orig_open_cd
        check("驾驶舱 cross_dup 请求转交独立对话框",
              called == [1])

        cap = {}

        class ProbeDialog(orig_dlg_cls):
            def exec(self):
                self.btn_scan.click()
                ok = wait_until(
                    lambda: (not self._scanning
                             and self.tree.topLevelItemCount() > 0
                             and "高置信" in self.summary_label.text()),
                    timeout=12.0)
                cap["ok"] = ok
                cap["summary"] = self.summary_label.text()
                cap["groups"] = self.tree.topLevelItemCount()
                members = []
                for i in range(self.tree.topLevelItemCount()):
                    top = self.tree.topLevelItem(i)
                    if top.isHidden():
                        continue
                    for j in range(top.childCount()):
                        d = top.child(j).data(0, Qt.ItemDataRole.UserRole)
                        if isinstance(d, dict):
                            members.append(dict(d))
                cap["members"] = members
                cap["dlg"] = self
                return 0

        AC.CrossDupDialog = ProbeDialog
        w2.ops._open_cross_dup_dialog()
        AC.CrossDupDialog = orig_dlg_cls
        check("跨库查重后台扫描完成并填充对话框",
              cap.get("ok") is True and cap.get("groups", 0) >= 1
              and "证据基于上次扫描缓存" in cap.get("summary", ""),
              str(cap.get("summary")))
        dup_members = {m.get("library"): m for m in cap.get("members", [])
                       if m.get("detail", {}).get("title") == "重复歌"}
        check("重复歌跨库 hash 组包含两库成员且仅 hash 证据",
              "查重库A" in dup_members and "查重库B" in dup_members
              and dup_members["查重库A"]["evidence"] == ["hash"]
              and dup_members["查重库B"]["evidence"] == ["hash"]
              and dup_members["查重库A"]["group_weak"] is False,
              str(dup_members))
        check("扫描只读：状态库字节与 mtime 未变",
              db_a_file.read_bytes() == before_db_bytes
              and db_a_file.stat().st_mtime_ns == before_db_mtime
              and db_b_file.read_bytes() == before_b_bytes
              and db_b_file.stat().st_mtime_ns == before_b_mtime)
        member_a = dup_members["查重库A"]
        member_b = dup_members["查重库B"]
        file_a = dup_a / "dupes" / "同名.flac"
        file_b = dup_b / "other" / "同名.flac"
        orig_a_bytes = file_a.read_bytes()
        orig_a_stat = os.stat(file_a)

        print("5. 逐库隔离：拒绝路径与成功隔离/撤销")
        qa = {"confirm": QMessageBox.StandardButton.Yes}
        asked, warns, infos = [], [], []

        def fake_question(*a, **k):
            asked.append((a, k))
            return qa["confirm"]

        def fake_warning(*a, **k):
            warns.append(a[2] if len(a) > 2 else str(a))

        def fake_information(*a, **k):
            infos.append(a[2] if len(a) > 2 else str(a))

        QMessageBox.question = staticmethod(fake_question)
        QMessageBox.warning = staticmethod(fake_warning)
        QMessageBox.information = staticmethod(fake_information)

        # 5a 安全模式
        w2.left_panel.chk_safe.setChecked(True)
        w2.ops._apply_cross_dup_quarantine([member_a])
        check("安全模式：不移动不写库并提示",
              w2.safe_mode_on and file_a.is_file()
              and not (dup_a / "_待清除").exists()
              and any("安全模式开启，跨库查重不执行移动" in x
                      for x in infos), str(infos))
        w2.left_panel.chk_safe.setChecked(False)

        # 5b 弱同名
        weak_m = dict(member_a)
        weak_m["group_weak"] = True
        weak_m["evidence"] = ["weak_name"]
        w2.ops._apply_cross_dup_quarantine([weak_m])
        check("弱同名成员被拒绝且不改文件",
              file_a.is_file() and not (dup_a / "_待清除").exists()
              and any("弱同名或非高置信证据，禁止处置" in x
                      for x in warns), str(warns[-1:]))

        # 5c stale 标记
        stale_m = dict(member_a)
        stale_m["stale"] = True
        w2.ops._apply_cross_dup_quarantine([stale_m])
        check("stale 成员被拒绝并提示重扫",
              file_a.is_file() and any("文件已变化，请重新扫描" in x
                                       for x in warns), str(warns[-1:]))

        # 5d 越界（相对 ../ 与绝对路径）
        out_m = dict(member_a)
        out_m["rel_path"] = "../逃逸.flac"
        w2.ops._apply_cross_dup_quarantine([out_m])
        abs_m = dict(member_a)
        abs_m["rel_path"] = str(file_b.resolve())
        w2.ops._apply_cross_dup_quarantine([abs_m])
        check("越界/绝对路径成员被拒绝且不改任何文件",
              file_a.is_file() and file_b.is_file()
              and sum("路径越界" in x for x in warns) >= 2, str(warns[-2:]))

        # 5e 实时 stat 与 DB 不一致（扫描后文件被改）
        with open(file_a, "ab") as fh:
            fh.write(b"X")
        w2.ops._apply_cross_dup_quarantine([member_a])
        check("扫描后文件变化：实时 stat 校验拒绝并提示重扫",
              file_a.is_file() and any("文件已变化，请重新扫描" in x
                                       for x in warns), str(warns[-1:]))
        file_a.write_bytes(orig_a_bytes)
        os.utime(file_a, ns=(orig_a_stat.st_atime_ns,
                             orig_a_stat.st_mtime_ns))

        # 5f 状态库不可写
        orig_mode = stat.S_IMODE(os.stat(db_a_file).st_mode)
        os.chmod(db_a_file, 0o444)
        try:
            w2.ops._apply_cross_dup_quarantine([member_a])
            check("目标库不可写：拒绝且不动文件",
                  file_a.is_file() and not (dup_a / "_待清除").exists()
                  and any("不可写" in x for x in warns), str(warns[-1:]))
        finally:
            os.chmod(db_a_file, orig_mode)

        # 5g 逐库确认取消
        qa["confirm"] = QMessageBox.StandardButton.No
        asked.clear()
        w2.ops._apply_cross_dup_quarantine([member_a])
        check("确认取消：不移动并记录取消",
              file_a.is_file() and not (dup_a / "_待清除").exists()
              and "已取消跨库隔离" in w2.log_panel.view.toPlainText()
              and asked, "")
        # 确认文案必须含逐库/不删除/可撤销/其他库不受影响/清空结果
        confirm_text = asked[-1][0][2] if asked else ""
        check("确认文案含逐库目标与不删除/可撤销/其他库不受影响/清空结果",
              "将把以下 1 个文件移入 查重库A/_待清除/；"
              "不删除，可在该库撤销；其他曲库不受影响。" in confirm_text
              and "清空当前界面结果" in confirm_text, confirm_text)

        # 5h 确认成功：只动目标库，另一库完全不变，目标库可还原
        qa["confirm"] = QMessageBox.StandardButton.Yes
        asked.clear()
        w2.ops._apply_cross_dup_quarantine([member_a])
        clear_a = dup_a / "_待清除"
        moved_files = list(clear_a.rglob("*.flac")) if clear_a.exists() else []
        from core.deduper import load_restore_map
        restored_map = load_restore_map(str(clear_a)) if clear_a.exists() else {}
        check("成功隔离：目标库文件移入 _待清除 并有还原清单",
              not file_a.exists() and len(moved_files) == 1
              and moved_files[0].name == "同名.flac"
              and bool(restored_map), str((moved_files, restored_map)))
        check("其他曲库完全不受影响（文件与状态库字节/mtime 未变）",
              file_b.is_file() and file_b.read_bytes() == b"E" * 100
              and db_b_file.read_bytes() == before_b_bytes
              and db_b_file.stat().st_mtime_ns == before_b_mtime)
        check("隔离后当前曲库切到目标库",
              os.path.normcase(w2._current_folder)
              == os.path.normcase(str(dup_a.resolve())))

        # 目标库可撤销：真实调用 on_restore（替换模态框为自动点「还原」）
        RealQMB = AC.QMessageBox

        class FakeBox:
            ButtonRole = RealQMB.ButtonRole

            def __init__(self, *a, **k):
                self._btn = None

            def setWindowTitle(self, *a, **k):
                pass

            def setText(self, *a, **k):
                pass

            def addButton(self, text, role):
                btn = types.SimpleNamespace(text=lambda: text)
                if text == "还原":
                    self._btn = btn
                return btn

            def exec(self):
                return 0

            def clickedButton(self):
                return self._btn

        AC.QMessageBox = FakeBox
        try:
            w2.ops.on_restore()
        finally:
            AC.QMessageBox = RealQMB
        restored_ok = (file_a.is_file()
                       and file_a.read_bytes() == orig_a_bytes
                       and (not clear_a.exists()
                            or not list(clear_a.rglob("*.flac"))))
        check("目标库「还原清除」把文件移回原位且内容一致",
              restored_ok, str(file_a.exists()))
    finally:
        AC.CrossDupDialog = orig_dlg_cls
        QMessageBox.question = orig_question
        QMessageBox.warning = orig_warning
        QMessageBox.information = orig_information
        w2.close()

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()