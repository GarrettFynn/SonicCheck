#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用户入口动态巡检（v2.0.1）：mock 全部对话框后逐个真实调用

静态审计（test_slot_refs）拦"引用不存在的方法"；本巡检拦"运行到一半
才炸"的路径——每个用户可触发入口（按钮槽/回调）都以取消语义真实执行
一遍，任何异常即失败。OFFSCREEN + QSettings 隔离。

运行: python dev/audit_slots_dynamic.py
"""

import os
import sys
import tempfile
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QSettings  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="audit_slots_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
# v2.3.0 C：隔离便携配置目录，不读/写真实 ~/.soniccheck
os.environ.setdefault(
    "SONICCHECK_CONFIG_DIR",
    str(Path(tempfile.mkdtemp(prefix="audit_slots_cfg_"))))

from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog,  # noqa: E402
                             QInputDialog, QMessageBox)

app = QApplication([])  # noqa: E402

# ── 对话框全部改为"取消"语义 ──
QDialog.exec = lambda self: QDialog.DialogCode.Rejected
QMessageBox.exec = lambda self: QMessageBox.DialogCode.Rejected
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
QMessageBox.about = staticmethod(lambda *a, **k: None)
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getItem = staticmethod(lambda *a, **k: ("", False))


def main():
    import main_window as MW
    from models.result_item import STATUS_ERROR, ResultItem

    # 批 2：巡检绝不发真实 AI 请求——把配置换成未启用（用户真实配置在
    # ~/.soniccheck/ai_config.json，不受 QSettings 隔离保护）
    import app_controllers as AC
    from core.ai_config import AIConfig
    AC.load_ai = lambda: AIConfig()

    w = MW.MainWindow()
    d = Path(tempfile.mkdtemp(prefix="audit_slots_dir_"))
    w.set_folder(str(d))

    # 一行已完成 + 一行失败（供 pick_scope/dedupe 等取数）
    ok_item = ResultItem(
        filename="ok.flac", stem="ok", filepath=str(d / "ok.flac"),
        score=85.0, status="done",
        detail={"meta": {"duration": 60.0, "title": "歌", "artist": "歌手"},
                "cutoffs": {"-60dB": 20000.0}, "dr": 9.0,
                "correlation": 0.5})
    (d / "ok.flac").write_bytes(b"x" * 64)
    err_item = ResultItem(filename="bad.flac", stem="bad",
                          filepath=str(d / "bad.flac"), status=STATUS_ERROR,
                          error_message="模拟失败")
    for it in (ok_item, err_item):
        w._results[it.filepath] = it
        w.result_table.add_row(it)

    def audit_provider_preset():
        """v3.0-4：Provider 预设 + 测试连接入口（monkeypatch 真实请求，不联网）"""
        from widgets.settings_dialog import SettingsDialog
        orig_chat = AC.chat
        orig_load = AC.load_ai
        AC.chat = lambda cfg, messages, **kw: {
            "content": "pong", "usage": {}}
        try:
            dlg = SettingsDialog({
                "ai_provider_type": "openai_compatible",
                "ai_base_url": "https://api.openai.com/v1",
                "ai_model": "gpt-4o-mini", "ai_api_key": "",
                "ai_vision": True})
            dlg.set_test_connection(w.ops._test_ai_connection)
            dlg.combo_ai_provider.setCurrentIndex(
                dlg.combo_ai_provider.findData("ollama"))
            dlg.btn_ai_test.click()
            assert "连接成功" in dlg.lbl_ai_test.text()
            dlg.close()
            AC.load_ai = lambda: AIConfig(
                enabled=True, provider_type="ollama",
                base_url="http://127.0.0.1:11434/v1", model="qwen2.5:7b",
                api_key="", capabilities={"vision": False})
            w.refresh_ai_menu_state()
            assert not w.result_table._ai_actions["verdict_image"].isEnabled()
        finally:
            AC.chat = orig_chat
            AC.load_ai = orig_load
            w.refresh_ai_menu_state()

    entry_points = [
        ("窗口", w.on_select_folder),
        ("窗口", w.on_start_scan),
        ("窗口", w.on_stop_scan),
        ("窗口", w.on_settings),
        # v3.0.3：便携凭据保险箱解锁入口（无 vault/取消语义，不弹真实口令框）
        ("窗口", w.ops.on_unlock_ai_vault),
        # v3.0.2：非模态工作台（打开/复用只读面板；关闭时由 w.close 收尾）
        ("窗口", w.on_workbench),
        # v2.3.0 C：介质驾驶舱（对话框取消语义，只读健康卡，不写真实配置）
        ("窗口", w.on_cockpit),
        ("窗口", w.on_guide),
        ("窗口", w.on_unlock),
        ("窗口", w.on_export_csv),
        ("窗口", w.on_report),
        ("窗口", w.on_rename),
        ("窗口", w.on_tag_rename),
        ("窗口", w.on_compare),
        ("窗口", w.on_dedupe),
        ("窗口", w.on_restore),
        ("窗口", w.on_playlist),
        # v2.1 批 0：变更历史入口（撤销 / 变更报告）——新增入口必须进巡检，
        # 否则双防线留缺口（P-001：端到端冒烟要覆盖每个用户可触发入口）
        ("窗口", w.on_undo_batch),
        ("窗口", w.on_change_report),
        # v2.6.0：整理记录（回执中心，对话框取消语义）
        ("窗口", w.on_receipts),
        # 批 1：待处理队列
        ("窗口", w.on_marks),
        # 批 1c：声纹采集/比对的完成回调（后台线程 emit → 主线程槽）
        ("控制器", lambda: w.ops._on_fp_done({}, {})),
        ("控制器", lambda: w.ops._on_match_done({})),
        # 批 2：AI 助手三个动作（下方已把 AI 配置换成未启用，巡检不发真实请求）
        ("窗口", lambda: w.on_ai("verdict")),
        ("窗口", lambda: w.on_ai("naming")),
        ("窗口", lambda: w.on_ai("brief")),
        # v2.3.0 E：AI 加餐三项（同样未启用桩，不联网）
        ("窗口", lambda: w.on_ai("verdict_image")),
        ("窗口", lambda: w.on_ai("dupkeep")),
        ("窗口", lambda: w.on_ai("query")),
        # v3.0-4：Provider 预设 / 测试连接 / 视觉能力置灰（请求已 monkeypatch）
        ("设置", audit_provider_preset),
        # 批 3：传输清单导出 / 目标介质校验（文件对话框已 mock，
        # 巡检只走「用户取消」分支，不会往用户目录写清单）
        ("窗口", lambda: w.on_manifest("export")),
        ("窗口", lambda: w.on_manifest("verify")),
        # v2.2.0：整理菜单（写回标签 / 归整目录 / 导出歌单 m3u8；取消语义）
        ("窗口", lambda: w.on_organize("tag_write")),
        ("窗口", lambda: w.on_organize("organize")),
        ("窗口", lambda: w.on_organize("m3u8")),
        # v2.2.0 B：新歌哨兵（立即检查 / 定时轮询开关；仅写临时目录状态库）
        ("窗口", lambda: w.on_organize("sentinel")),
        ("窗口", lambda: w.on_organize("sentinel_timer")),
        ("窗口", lambda: w.on_show_detail("不存在的路径")),
        ("窗口", lambda: w.on_file_started(str(d / "ok.flac"))),
        ("窗口", lambda: w.on_file_done(ok_item)),
        ("窗口", lambda: w.on_progress(1, 1)),
        ("窗口", lambda: w.on_scan_finished(False)),
        ("窗口", lambda: w.on_scan_finished(True)),
        # v2.4：便携凭据提示检查 + 驾驶舱下钻请求（临时库已建，仅只读校验）
        ("窗口", lambda: w._check_portable_ai_key()),
        ("控制器", lambda: w.ops._apply_cockpit_request(
            {"kind": "open_root", "root": str(d)})),
        ("控制器", lambda: w.ops._apply_cockpit_request(
            {"kind": "open_track", "root": str(d),
             "rel_path": "missing.flac"})),
        # v2.5：跨库查重对话框（取消语义）+ 逐库隔离（空列表直接返回）
        ("控制器", w.ops._open_cross_dup_dialog),
        ("控制器", lambda: w.ops._apply_cross_dup_quarantine([])),
        ("窗口", w._refresh_summary),
        ("窗口", w._refresh_restore_enabled),
        ("窗口", w._update_safe_label),
        ("窗口", lambda: w._on_safe_toggled(True)),
        ("窗口", lambda: w._on_safe_toggled(False)),
        ("窗口", lambda: w._check_updates_bg()),
        ("控制器", lambda: w.ops._on_fp_progress(0, 0)),
        ("表格", lambda: rt_action(w)),
        ("左栏", lambda: w.left_panel.set_scanning(True)),
        ("左栏", lambda: w.left_panel.set_scanning(False)),
        ("日志", lambda: w.log_panel.log("巡检 <test> & escaping")),
        ("日志", lambda: w.log_panel.log_error("巡检错误")),
    ]

    def rt_action(w):
        """表格内部处理器：右键无选中返回 / 双击信号 / 单点更新"""
        rt = w.result_table
        rt._on_context_menu(type("P", (), {"x": 0, "y": 0})())
        rt._on_double_clicked(rt.proxy.index(0, 0))
        rt.update_row_by_path(str(d / "ok.flac"), ok_item)
        rt.apply_filter("真无损侧（含疑似升频）")
        rt.apply_filter("全部")
        rt.mark_unfinished_cancelled()
        rt.begin_update()
        rt.end_update()

    failures = []
    for owner, fn in entry_points:
        name = getattr(fn, "__name__", repr(fn)[:40])
        try:
            fn()
            app.processEvents()
            print(f"  ✓ [{owner}] {name}")
        except Exception as exc:
            import traceback
            failures.append((owner, name, exc))
            print(f"  ✗ [{owner}] {name}: {exc!r}")
            traceback.print_exc()

    w.close()
    if failures:
        print(f"\n✗ 巡检发现 {len(failures)} 个入口异常")
        sys.exit(1)
    print(f"\n✓ 动态巡检通过：{len(entry_points)} 个用户入口全部无异常")


if __name__ == "__main__":
    main()
