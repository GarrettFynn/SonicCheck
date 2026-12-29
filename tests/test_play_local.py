#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双击歌曲行调用本地默认播放器回归测试（offscreen）。

覆盖：路径校验与 QDesktopServices 调用、主结果表双击改播放、
MainWindow/控制器接线与失败 Toast、跨库查歌绝对路径播放与定位按钮。
运行: python tests/test_play_local.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SONICCHECK_CONFIG_DIR"] = str(
    Path(tempfile.mkdtemp(prefix="play_local_cfg_")))

from PyQt6.QtCore import QEvent, QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="play_local_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


class _FakeDesktop:
    calls = []
    result = True
    raise_exc = False

    @classmethod
    def openUrl(cls, url):
        cls.calls.append(url)
        if cls.raise_exc:
            raise RuntimeError("no desktop")
        return cls.result


def main():
    tmp = Path(tempfile.mkdtemp(prefix="play_local_"))
    song = tmp / "晴天.flac"
    song.write_bytes(b"fake-audio-bytes")

    print("1. open_local_track 路径校验与系统播放器调用")
    import widgets.player_open as PO

    orig_desktop = PO.QDesktopServices
    PO.QDesktopServices = _FakeDesktop
    try:
        _FakeDesktop.calls = []
        _FakeDesktop.result = True
        _FakeDesktop.raise_exc = False
        ok, msg = PO.open_local_track(str(song))
        check("有效文件调用 QDesktopServices.openUrl(file://…)",
              ok and msg == "" and len(_FakeDesktop.calls) == 1
              and _FakeDesktop.calls[0].isLocalFile()
              and Path(_FakeDesktop.calls[0].toLocalFile()).resolve()
              == song.resolve(),
              str(msg))

        _FakeDesktop.calls.clear()
        ok, msg = PO.open_local_track("   ")
        check("空路径拒绝并给可读原因",
              not ok and "未找到曲目路径" in msg
              and _FakeDesktop.calls == [], msg)

        ok, msg = PO.open_local_track(str(tmp / "gone.flac"))
        check("缺失文件拒绝且不调用播放器",
              not ok and "不存在或已移动" in msg
              and "gone.flac" in msg and _FakeDesktop.calls == [], msg)

        ok, msg = PO.open_local_track(str(tmp))
        check("目录路径拒绝且不调用播放器",
              not ok and "不是有效文件" in msg
              and _FakeDesktop.calls == [], msg)

        _FakeDesktop.result = False
        ok, msg = PO.open_local_track(str(song))
        check("系统拒绝打开请求时返回明确失败",
              not ok and "系统默认播放器设置" in msg, msg)

        _FakeDesktop.raise_exc = True
        ok, msg = PO.open_local_track(str(song))
        check("播放器调用异常被转为失败原因",
              not ok and "无法调用本地播放器" in msg
              and "no desktop" in msg, msg)
    finally:
        PO.QDesktopServices = orig_desktop

    print("2. 主结果表双击改为本地播放（不再触发详情）")
    from models.result_item import ResultItem, STATUS_DONE
    from widgets.result_table import ResultTable
    rt = ResultTable()
    plays, details = [], []
    rt.play_requested.connect(lambda p: plays.append(p))
    rt.detail_requested.connect(lambda p: details.append(p))
    rt.add_row(ResultItem(
        filename=song.name, stem=song.stem, filepath=str(song),
        score=90.0, is_fake=False, fake_reasons=[], status=STATUS_DONE))
    rt.table.doubleClicked.emit(rt.proxy.index(0, 0))
    check("双击行发 play_requested(filepath) 且不发 detail_requested",
          plays == [str(song)] and details == [],
          f"{plays} / {details}")
    rt.deleteLater()

    print("3. MainWindow 接线：双击调用播放器、失败 Toast、旧详情入口保留")
    import app_controllers as AC
    import main_window as MW
    w = MW.MainWindow()
    calls = []
    orig_open = AC.open_local_track
    orig_toast = w._show_toast
    toasts = []
    try:
        AC.open_local_track = lambda p: (calls.append(p) or (True, ""))
        w._show_toast = lambda text, tone="info", **kw: toasts.append((text, tone))
        before_files = sorted(x.name for x in tmp.iterdir())
        before_bytes = song.read_bytes()
        w._results[str(song)] = ResultItem(
            filename=song.name, stem=song.stem, filepath=str(song),
            score=90.0, is_fake=False, fake_reasons=[], status=STATUS_DONE)
        w.result_table.add_row(w._results[str(song)])
        w.result_table.table.doubleClicked.emit(w.result_table.proxy.index(0, 0))
        app.processEvents()
        check("主结果表双击经控制器打开本地播放器且不弹详情",
              calls == [str(song)] and toasts == []
              and w.inspector.current_item is None,
              f"{calls} / {toasts}")
        check("播放动作不改文件字节/不新增文件",
              song.read_bytes() == before_bytes
              and sorted(x.name for x in tmp.iterdir()) == before_files)

        w.ops.on_show_detail(str(song))
        check("旧详情仍在 Inspector 展示且兼容入口按钮可用",
              w.inspector.current_item is not None
              and w.inspector.current_item.filepath == str(song)
              and w.inspector.btn_legacy_detail.isEnabled())

        calls.clear()
        toasts.clear()
        AC.open_local_track = lambda p: (False, "文件不存在或已移动：gone.flac")
        w.ops.on_play_track(str(song))
        check("打开失败时走 Toast(warn) 且不静默",
              toasts and "文件不存在或已移动" in toasts[-1][0]
              and toasts[-1][1] == "warn", str(toasts))
    finally:
        AC.open_local_track = orig_open
        w._show_toast = orig_toast
        w.close()

    print("4. 跨库查歌播放路径回退与无路径保护")
    from widgets.cross_search_panel import CrossSearchPanel
    sp = CrossSearchPanel()
    plays, opens = [], []
    sp.play_track_requested.connect(lambda p: plays.append(p))
    sp.open_track_requested.connect(lambda r, rel: opens.append((r, rel)))
    sp.set_search_results({"query": "x", "results": [
        {"library_root": str(tmp), "rel_path": "晴天.flac",
         "title": "晴天", "library": "测试库"},
        {"title": "无路径", "library": "测试库"},
    ]})
    sp.search_table.selectRow(0)
    sp.search_table.cellDoubleClicked.emit(0, 6)
    sp.btn_locate.click()
    check("缺 path 字段时由 library_root+rel_path 拼出绝对路径播放",
          plays == [str(tmp / "晴天.flac")]
          and opens == [(str(tmp), "晴天.flac")], f"{plays} / {opens}")
    plays.clear()
    opens.clear()
    sp.search_table.selectRow(1)
    sp.search_table.cellDoubleClicked.emit(1, 0)
    sp.btn_locate.click()
    check("无绝对路径且无库根/相对路径的行不发播放/定位信号",
          plays == [] and opens == [], f"{plays} / {opens}")
    sp.deleteLater()

    print("5. 使用指南同步双击播放文案")
    from widgets.guide_dialog import GUIDE_TEXT
    check("指南写明双击播放、单击看详情，不再把双击写成详情",
          "双击任意行：用系统默认播放器播放该音频" in GUIDE_TEXT
          and "单击任意行：在右侧 Inspector 查看完整详情" in GUIDE_TEXT
          and "查看该文件完整详情（可打开所在文件夹）" not in GUIDE_TEXT)

    # v3.2.2 门禁顺手修：解释器退出阶段偶发 access violation（断言 14/14
    # 全绿后崩在退出；退出码 -1073741819 = 0xC0000005，单跑复现 1/5），
    # 与 BL-027 同类：显式按「控件 → 应用」顺序释放，不用 os._exit。
    w.close()
    del w, rt, sp
    app.processEvents()
    QApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    app.processEvents()

    print(f"\n全部 {len(PASS)} 项通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())