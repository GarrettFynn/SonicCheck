#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨库查询/查重 v3.0-5 打磨回归测试

覆盖：
- 跨库过滤每库行数/耗时上限、partial/limit_notes、结果上限（≤500）、进度回调；
- 跨库查重每库行数/耗时上限、partial/limit_notes、read/fp 阶段进度；
- CrossSearchPanel 截断上限/部分结果文案、CrossDupPanel/Dialog 进度与部分结果文案；
- 查重 worker 进度信号（不联网、只读）。
运行: python tests/test_cross_polish.py
"""

import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def _metrics(title, artist="人", duration=200.0, dr=10.0,
             corr=0.4, cutoff=18000.0):
    return {
        "meta": {"filename": "a.flac", "format": "FLAC", "duration": duration,
                 "title": title, "artist": artist, "album": "专辑"},
        "cutoffs": {"-60dB": cutoff}, "dr": dr, "correlation": corr,
    }


def _add_track(db, libroot: Path, rel: str, data: bytes, *,
               title="歌", artist="人", duration=200.0, dr=10.0,
               corr=0.4, cutoff=18000.0, score=88.0):
    p = libroot / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    st = p.stat()
    db.upsert_track(
        rel_path=rel, size=st.st_size, mtime=st.st_mtime,
        quick_hash=f"q-{rel}", engine_version=1, analyze_seconds=1,
        is_fake=False, insufficient=False, score=score, fake_reasons=[],
        metrics=_metrics(title, artist, duration, dr, corr, cutoff),
        spectrum=b"")


def main():
    from PyQt6.QtWidgets import QApplication
    from core.library_db import LibraryDB
    from core.library_registry import register_library
    from core.cockpit import query_across_libraries_filtered
    from core import cross_dupes as CD
    from widgets.cross_search_panel import CrossSearchPanel
    from widgets.cross_dup_panel import CrossDupPanel
    from widgets.cross_dup_dialog import CrossDupDialog
    import app_controllers as AC

    app = QApplication.instance() or QApplication([])
    tmp = Path(tempfile.mkdtemp(prefix="cross_polish_"))
    try:
        lib_a, lib_b = tmp / "库A", tmp / "库B"
        lib_a.mkdir(); lib_b.mkdir()
        da, db = LibraryDB(str(lib_a)).open(), LibraryDB(str(lib_b)).open()
        for i in range(3):
            _add_track(da, lib_a, f"a{i}.flac", bytes([65 + i]) * 20,
                       title=f"甲{i}", duration=100.0 + i * 20)
        for i in range(3):
            _add_track(db, lib_b, f"b{i}.flac", bytes([75 + i]) * 20,
                       title=f"乙{i}", duration=200.0 + i * 20)
        da.close(); db.close()
        reg = tmp / "registry.json"
        register_library(str(lib_a), "库A", path=reg)
        register_library(str(lib_b), "库B", path=reg)
        targets = [{"root": str(lib_a), "name": "库A"},
                   {"root": str(lib_b), "name": "库B"}]

        print("1. 跨库过滤：每库行数/耗时上限、结果上限与进度")
        prog = []
        res_cap = query_across_libraries_filtered(
            {}, registry_path=reg,
            progress_cb=lambda k, n: prog.append((k, n)),
            max_rows_per_lib=2, max_ms_per_lib=0)
        check("每库行数上限：只扫前 2 首并标 partial/limit_notes",
              [s["tracks"] for s in res_cap["searched"]] == [2, 2]
              and res_cap["partial"] is True
              and any("每库上限 2 首" in x for x in res_cap["limit_notes"])
              and len(res_cap["results"]) == 4,
              str(res_cap.get("limit_notes")))
        check("跨库过滤进度回调按曲库推进",
              prog == [(1, 2), (2, 2)], str(prog))
        res_time = query_across_libraries_filtered(
            {}, registry_path=reg, max_rows_per_lib=0,
            max_ms_per_lib=0.0001)
        check("每库耗时上限：提前结束并标 partial/耗时说明",
              res_time["partial"] is True
              and any("耗时上限" in x for x in res_time["limit_notes"]),
              str(res_time.get("limit_notes")))
        res_lim = query_across_libraries_filtered(
            {"limit": 99999}, registry_path=reg)
        check("结果上限 clamp 到 500 并写入 limit",
              res_lim["limit"] == 500 and len(res_lim["results"]) == 6,
              str(res_lim.get("limit")))
        seen = {"n": 0}

        def cancel_after_two():
            seen["n"] += 1
            return seen["n"] > 2

        res_cancel = query_across_libraries_filtered(
            {}, registry_path=reg, cancel_check=cancel_after_two)
        check("逐行取消检查：cancelled/partial 且提前停止",
              res_cancel["cancelled"] is True
              and res_cancel["partial"] is True
              and sum(int(s["tracks"]) for s in res_cancel["searched"]) < 6,
              str(res_cancel["searched"]))

        print("2. 跨库查重：每库行数/耗时上限、进度阶段")
        dprog = []

        def dup_prog(stage, k, n):
            dprog.append((stage, k, n))

        g_cap, m_cap = CD.find_cross_duplicates(
            targets=targets, progress_cb=dup_prog,
            max_rows_per_lib=2, max_ms_per_lib=0)
        check("查重每库行数上限：只读前 2 首且明示 limit_notes",
              m_cap["tracks"] == 4
              and m_cap["partial"] is True
              and sum("每库上限 2 首" in x for x in m_cap["limit_notes"]) == 2
              and [x for x in dprog if x[0] == "read"] ==
              [("read", 1, 2), ("read", 2, 2)],
              str((m_cap.get("limit_notes"), dprog)))
        _g_time, m_time = CD.find_cross_duplicates(
            targets=targets, max_rows_per_lib=0,
            max_ms_per_lib=0.0001)
        check("查重每库耗时上限：partial + 耗时说明且不崩",
              m_time["partial"] is True
              and any("耗时上限" in x for x in m_time["limit_notes"])
              and m_time["tracks"] == 0,
              str(m_time.get("limit_notes")))

        print("3. 面板文案与进度")
        sp = CrossSearchPanel()
        sp.set_search_results({
            "results": [{"library": "库A", "title": "甲", "artist": "人",
                         "album": "专辑", "format": "FLAC", "is_fake": False,
                         "library_root": str(lib_a), "rel_path": "a0.flac"}],
            "query": "测试", "explain": "条件", "searched": [],
            "offline": [], "unscanned": [], "errors": [],
            "truncated": True, "limit": 500, "partial": True,
            "limit_notes": ["库A 达到每库耗时上限 100 ms，仅扫描前 1 首"],
            "total_tracks": 1, "filters": {}, "ai_query": True,
        })
        txt = sp.search_summary.text()
        check("查歌面板摘要含上限 500/已截断/部分结果与 tooltip",
              "上限 500 首" in txt and "已截断" in txt
              and "部分结果：库A 达到每库耗时上限" in txt
              and "部分结果：库A 达到每库耗时上限" in sp.search_summary.toolTip(),
              txt)
        sp.deleteLater()

        dp = CrossDupPanel()
        dp.set_scanning(True)
        dp.set_progress("正在比对声纹缓存 1/2 对（只读）…")
        check("查重面板扫描中显示进度",
              "正在比对声纹缓存 1/2 对" in dp.summary_label.text())
        dp.set_results([], {
            "online": [{"root": str(lib_a), "name": "库A", "tracks": 1}],
            "tracks": 1, "offline": [], "unscanned": [], "errors": [],
            "partial": True,
            "limit_notes": ["库A 曲目超过每库上限 2 首，仅扫描前 2 首"],
            "cache_note": "证据基于上次扫描缓存",
        })
        check("查重面板摘要显示部分结果与具体原因",
              "部分结果：库A 曲目超过每库上限 2 首" in dp.summary_label.text(),
              dp.summary_label.text())
        dp.deleteLater()

        dd = CrossDupDialog()
        dd.set_scanning(True)
        dd.set_progress("正在读取在线曲库缓存 1/2（只读）…")
        check("查重对话框转发 set_progress",
              "正在读取在线曲库缓存 1/2" in dd.summary_label.text())
        dd.deleteLater()

        print("4. Worker 进度信号与取消")
        wprog = []
        w = AC._CrossQueryWorker({}, registry_path=str(reg))
        w.signals.progress.connect(
            lambda k, n, stage: wprog.append((stage, k, n)))
        w.run()
        check("_CrossQueryWorker 发出 read 进度",
              ("read", 1, 2) in wprog and ("read", 2, 2) in wprog,
              str(wprog))
        dw = AC._CrossDupWorker(registry_path=str(reg))
        dprog2 = []
        dw.signals.progress.connect(
            lambda k, n, stage: dprog2.append((stage, k, n)))
        dw.run()
        check("_CrossDupWorker 发出 read 进度",
              ("read", 1, 2) in dprog2 and ("read", 2, 2) in dprog2,
              str(dprog2))
        cancel_ev = threading.Event()
        cancel_ev.set()
        cw = AC._CrossDupWorker(registry_path=str(reg), cancel=cancel_ev)
        done = []
        cw.signals.done.connect(lambda gs, meta: done.append((gs, meta)))
        cw.run()
        check("查重 worker 取消事件生效且返回 cancelled",
              len(done) == 1 and done[0][1].get("cancelled") is True
              and done[0][0] == [], str(done))

        before = {p: (p.stat().st_mtime_ns, p.read_bytes())
                  for p in (lib_a / ".soniccheck" / "library.db",
                            lib_b / ".soniccheck" / "library.db")}
        query_across_libraries_filtered({}, registry_path=reg)
        CD.find_cross_duplicates(targets=targets)
        check("新增上限/进度路径保持只读（状态库字节与 mtime 不变）",
              all((p.stat().st_mtime_ns, p.read_bytes()) == before[p]
                  for p in before))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())