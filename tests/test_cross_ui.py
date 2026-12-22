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

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()