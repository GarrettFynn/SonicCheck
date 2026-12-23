#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离屏渲染 Modern Dark 主题走查截图（P0 骨架 + P1 组件升级，仅用于视觉验收）

产物（dev/）：
  m2_scan_screenshot.png             真实扫描结果 1440x900（兼容旧文件名）
  m2_scan_screenshot_1280x800.png    真实扫描结果 1280x800
  p0_state_empty_1440x900.png        空态（未选文件夹，Inspector 空态）
  p0_state_loading_1440x900.png      加载态（扫描中：已完成/分析中/等待/DRM）
  p0_state_error_1440x900.png        错误态（损坏文件分析失败）
  p0_workbench_1440x900.png          工作台窗口（卡片化只读面板，独立兼容模式）
  p2b_command_palette.png            命令面板（P2b-1，分组动作 + 快捷键）
  p2b2_workbench_shell_1440x900.png  单壳工作台页 1440x900（P2b-2 左导航嵌入）
  p2b2_workbench_shell_1280x800.png  单壳工作台页 1280x800
  p2c1_inspector_compare_1440x900.png Inspector 只读对比（P2c-1）
  p2c1_inspector_result_1440x900.png Inspector 只读结果（P2c-1）
  p2c2_marks_dialog.png              待处理队列（P2c-2 预填选中行）
  p2c2_suggestion_review.png         AI 建议复核（P2c-2 预填选中组）

仓库不含 samples/ 时，用内置 ffmpeg 在临时目录合成 6 个样本：
真无损 / 有损转码（假无损）/ 疑似升频 / 损坏文件 / DRM 保护 / 假无损（24bit 低 DR）。
仅走截图流程，不改业务逻辑。
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QFont, QFontDatabase  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core.ffmpeg_locator import find_ffmpeg  # noqa: E402
from main import load_stylesheet  # noqa: E402
from main_window import APP_NAME, ORG_NAME, MainWindow  # noqa: E402
from models.result_item import (STATUS_DRM, ResultItem)  # noqa: E402
from widgets.result_model import RESULT_ITEM_ROLE  # noqa: E402
from widgets.result_style import verdict_for  # noqa: E402
from widgets.scan_settings_dialog import ScanSettingsDialog  # noqa: E402
from widgets.settings_dialog import SettingsDialog  # noqa: E402
from widgets.shortcuts_dialog import ShortcutsDialog  # noqa: E402
from widgets.workbench_window import WorkbenchWindow  # noqa: E402


def _ffmpeg(args: list) -> None:
    r = subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 失败: {r.stderr[:300]}")


def _synth_samples() -> tuple:
    """合成走查样本；返回 (目录, 临时目录或 None)。"""
    existing = ROOT / "samples"
    if existing.is_dir() and any(existing.iterdir()):
        return existing, None
    root = Path(tempfile.mkdtemp(prefix="soniccheck_p0_samples_"))
    pink = "anoisesrc=color=pink:duration=6:sample_rate=44100:amplitude=0.3"
    # 真无损：44.1k/16bit FLAC
    _ffmpeg(["-f", "lavfi", "-i", pink, "-c:a", "flac", "-sample_fmt", "s16",
             str(root / "01_夜曲_真无损.flac")])
    # 有损转码（假无损）：128k MP3（截止 15k）转 44.1k FLAC
    mp3 = root / "_tmp_128k.mp3"
    _ffmpeg(["-f", "lavfi", "-i", pink, "-c:a", "libmp3lame", "-b:a", "128k",
             "-cutoff", "15000", str(mp3)])
    _ffmpeg(["-i", str(mp3), "-c:a", "flac",
             str(root / "02_晴天_有损转码.flac")])
    # 疑似升频：128k MP3（截止 18.5k）升频到 96k/24bit FLAC（不触发假无损）
    mp3b = root / "_tmp_128k_b.mp3"
    _ffmpeg(["-f", "lavfi", "-i", pink, "-c:a", "libmp3lame", "-b:a", "128k",
             "-cutoff", "18500", str(mp3b)])
    _ffmpeg(["-i", str(mp3b), "-ar", "96000", "-c:a", "flac",
             "-sample_fmt", "s32", str(root / "03_七里香_疑似升频.flac")])
    mp3.unlink(missing_ok=True)
    mp3b.unlink(missing_ok=True)
    # 损坏文件：非音频字节（分析失败 → 错误行）
    (root / "04_雨下一整晚_损坏.flac").write_bytes(b"not-a-valid-flac " * 32)
    # DRM 保护：.m4p 扩展名识别
    (root / "05_加密单曲.m4p").write_bytes(b"\x00" * 64)
    # 假无损：恒包络调频信号（96k/24bit，DR≈3.5dB）→ 24bit 但 DR 过低
    fm = ("aevalsrc=0.95*sin(2*PI*440*t+5*sin(2*PI*3000*t)):"
          "s=96000:d=6")
    _ffmpeg(["-f", "lavfi", "-i", fm, "-c:a", "flac",
             "-sample_fmt", "s32",
             str(root / "06_半岛铁盒_假无损.flac")])
    return root, root


def _synth_error_only() -> Path:
    root = Path(tempfile.mkdtemp(prefix="soniccheck_p0_error_"))
    (root / "损坏音频_A.flac").write_bytes(b"broken flac payload " * 32)
    (root / "损坏音频_B.mp3").write_bytes(b"broken mp3 payload " * 32)
    return root


def _pump(app: QApplication, rounds: int = 4, delay: float = 0.08) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(delay)


def _fresh_window(app: QApplication, width: int = 1440,
                   height: int = 900) -> MainWindow:
    QSettings().clear()
    win = MainWindow()
    win.resize(width, height)
    win.show()
    _pump(app, 2, 0.05)
    return win


def _scan_folder(app: QApplication, folder: Path,
                 width: int = 1440, height: int = 900) -> tuple:
    win = _fresh_window(app, width, height)
    win.set_folder(str(folder))
    win.on_start_scan()
    done = {"ok": False}
    win._scan_manager.scan_finished.connect(
        lambda _stopped: done.update(ok=True))
    deadline = time.monotonic() + 120
    while not done["ok"] and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    if not done["ok"]:
        raise TimeoutError("等待扫描完成超时（120s）")
    _pump(app, 5, 0.08)
    return win, dict(win._results)


def _save(win, path: Path) -> None:
    ok = win.grab().save(str(path))
    if not ok:
        raise RuntimeError(f"截图保存失败: {path}")
    print(f"截图已保存: {path}")


def _print_rows(win: MainWindow) -> None:
    """打印列表当前可见状态/标记及实际绘制颜色，便于走查记录。"""
    table = win.result_table.table
    model = table.model()
    for row in range(model.rowCount()):
        name = model.index(row, 0).data()
        status = model.index(row, 4).data()
        item = model.index(row, 0).data(RESULT_ITEM_ROLE)
        label, tone = verdict_for(item) if item is not None else ("—", "—")
        scol = model.index(row, 4).data(Qt.ItemDataRole.ForegroundRole)
        mark = model.index(row, 5).data()
        mcol = model.index(row, 5).data(Qt.ItemDataRole.ForegroundRole)
        print(f"  行{row}: {name} | {status} | 绘制徽章={label}({tone}) "
              f"色={scol.name() if scol else '-'} | 标记={mark!r} "
              f"色={mcol.name() if mcol else '-'}")


def _render_workbench(app: QApplication, out_dir: Path) -> None:
    wb = WorkbenchWindow()
    wb.resize(1440, 900)
    wb.show()
    _pump(app, 2, 0.05)
    wb.set_current_library(r"D:\Music\我的无损曲库")
    wb.set_summary("曲库健康卡：待处理 3 项，假无损 2 首", 3, 5, False)
    _pump(app, 3, 0.06)
    _save(wb, out_dir / "p0_workbench_1440x900.png")
    wb.close()
    _pump(app, 2, 0.03)


def _render_palette(app: QApplication, out_dir: Path) -> None:
    """P2b-1：顶栏入口打开命令面板（不真正执行任何动作）。"""
    win = _fresh_window(app)
    win.btn_command.click()
    _pump(app, 3, 0.08)
    _save(win.command_palette, out_dir / "p2b_command_palette.png")
    win.command_palette.close()
    _pump(app, 2, 0.03)
    win.close()
    _pump(app, 2, 0.03)


def _render_workbench_shell(app: QApplication, out_dir: Path,
                            folder: Path) -> None:
    """P2b-2：单壳内打开工作台页（左导航 + 顶栏曲库切换器）。"""
    import core.cockpit as cockpit
    win = _fresh_window(app)
    win.set_folder(str(folder))
    # 渲染夹具：隔离本机登记过的曲库，健康卡只展示当前样本曲库
    orig_list = cockpit.list_libraries
    cockpit.list_libraries = lambda *_a, **_k: []
    try:
        win.on_workbench()
        _pump(app, 3, 0.08)
    finally:
        cockpit.list_libraries = orig_list
    wb = win.ops._workbench
    if wb is not None:
        wb.set_current_library(str(folder))
        wb.set_summary("曲库健康卡：待处理 3 项，假无损 2 首", 3, 5, False)
    _pump(app, 3, 0.08)
    _save(win, out_dir / "p2b2_workbench_shell_1440x900.png")
    win.resize(1280, 800)
    _pump(app, 5, 0.1)
    _save(win, out_dir / "p2b2_workbench_shell_1280x800.png")
    win.close()
    _pump(app, 2, 0.03)


def _render_p2c2_dialogs(app: QApplication, out_dir: Path) -> None:
    """P2c-2：Inspector 写动作入口打开的既有对话框（预填选中行/组）。"""
    from widgets.marks_dialog import MarksDialog
    from widgets.suggestion_review_dialog import SuggestionReviewDialog
    mark_rows = [
        {"id": 1, "severity": "high", "severity_label": "高危",
         "kind": "fake", "kind_label": "假无损",
         "filename": "02_晴天_有损转码.flac",
         "abs_path": r"D:\Music\02_晴天_有损转码.flac",
         "reason": "频谱在 15000Hz 处断崖式截断",
         "suggestion": "倾向假无损，建议替换无损源"},
        {"id": 2, "severity": "medium", "severity_label": "中危",
         "kind": "upscale", "kind_label": "疑似升频",
         "filename": "03_七里香_疑似升频.flac",
         "abs_path": r"D:\Music\03_七里香_疑似升频.flac",
         "reason": "96000Hz 采样但 -60dB 截止仅 18500Hz",
         "suggestion": "核对来源，保留项可忽略"},
    ]
    md = MarksDialog(mark_rows, focus_path=r"D:\Music\02_晴天_有损转码.flac")
    md.show()
    _pump(app, 2, 0.05)
    _save(md, out_dir / "p2c2_marks_dialog.png")
    md.close()
    _pump(app, 2, 0.03)

    review_rows = [
        {"group_key": "gk1", "label": "晴天",
         "members_text": "01_晴天_无损.flac / 02_晴天_有损转码.flac",
         "keep_display": "01_晴天_无损.flac", "confidence": 0.94,
         "reason": "无损源，频谱完整", "current_keep": "01_晴天_无损.flac",
         "status": "待决定", "status_key": "pending",
         "adoptable": True, "can_undo": False},
        {"group_key": "gk2", "label": "七里香",
         "members_text": "03_七里香_疑似升频.flac / 04_七里香_原版.flac",
         "keep_display": "04_七里香_原版.flac", "confidence": 0.88,
         "reason": "原版动态范围更高", "current_keep": "03_七里香_疑似升频.flac",
         "status": "待决定", "status_key": "pending",
         "adoptable": True, "can_undo": False},
    ]
    sd = SuggestionReviewDialog(review_rows, focus_group_key="gk1")
    sd.show()
    _pump(app, 2, 0.05)
    _save(sd, out_dir / "p2c2_suggestion_review.png")
    sd.close()
    _pump(app, 2, 0.03)


def _render_p2d_scan_settings(app, out_dir: Path) -> None:
    """P2d：左栏扫描设置弹层截图（字段与 SettingsDialog 扫描组一致）。"""
    dlg = ScanSettingsDialog({"threads": 8, "seconds": 30, "safe": False})
    dlg.show()
    _pump(app, 2, 0.05)
    _save(dlg, out_dir / "p2d_scan_settings_dialog.png")
    dlg.close()
    _pump(app, 2, 0.03)


def _render_p3(app, out_dir: Path) -> None:
    """P3：三态覆盖层 / Toast / 快捷键帮助 / 设置页卡片重排。"""
    # 加载态覆盖层（0 行 + 扫描中）
    win = _fresh_window(app)
    win.left_panel.set_scanning(True)
    _pump(app, 3, 0.08)
    _save(win, out_dir / "p3_state_loading_1440x900.png")
    win.left_panel.set_scanning(False)
    win.close()
    _pump(app, 2, 0.03)

    # 错误态覆盖层（无效文件夹路径）
    err = _fresh_window(app)
    err.set_folder(str(Path(tempfile.gettempdir()) / "soniccheck_不存在的曲库"))
    _pump(app, 3, 0.08)
    _save(err, out_dir / "p3_state_error_1440x900.png")
    err.close()
    _pump(app, 2, 0.03)

    # Toast + 撤销入口
    tw = _fresh_window(app)
    tw._show_toast("扫描设置已更新：8 线程 · 30 秒 · 安全模式关", "ok",
                   action_text="撤销", action_callback=lambda: None)
    _pump(app, 2, 0.06)
    _save(tw, out_dir / "p3_toast_undo_1440x900.png")
    tw.close()
    _pump(app, 2, 0.03)

    # 快捷键帮助页
    sw = _fresh_window(app)
    sd = ShortcutsDialog(sw.action_registry, sw)
    sd.show()
    _pump(app, 2, 0.05)
    _save(sd, out_dir / "p3_shortcuts_dialog.png")
    sd.close()
    sw.close()
    _pump(app, 2, 0.03)

    # 设置页卡片重排
    settings = SettingsDialog({
        "threads": 8, "seconds": 30, "safe": False,
        "mark_true": "_真无损", "mark_fake": "_假无损",
        "position": "suffix", "check_updates": True,
        "ai_enabled": False, "ai_provider_type": "openai",
        "ai_base_url": "", "ai_model": "", "ai_api_key": "",
        "ai_vision": True, "ai_remember_local": True,
        "ai_max_tokens": 200000, "ai_batch_size": 25,
        "ai_vault_enabled": False, "vault_portable": False,
        "vault_crypto_ok": True,
    })
    settings.show()
    _pump(app, 2, 0.05)
    _save(settings, out_dir / "p3_settings_dialog.png")
    settings.close()


def main() -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(ORG_NAME)
    app = QApplication(sys.argv)
    # 离屏环境无系统字体回退，手动加载雅黑 + 符号字体保证中文/▾ 可渲染（仅测试用）
    QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\msyh.ttc")
    sym_font = Path(r"C:\Windows\Fonts\seguisym.ttf")
    if sym_font.is_file():
        QFontDatabase.addApplicationFont(str(sym_font))
    app.setFont(QFont("Microsoft YaHei", 9))
    load_stylesheet(app)
    QSettings().clear()

    out_dir = ROOT / "dev"
    sample_dir, tmp_samples = _synth_samples()
    tmp_error = None
    try:
        # 1) 真实扫描结果：1440x900 + 1280x800
        win, results = _scan_folder(app, sample_dir)
        win.result_table.table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        win.result_table.table.selectRow(0)
        _pump(app, 4, 0.1)
        print("扫描结果列表状态与颜色：")
        _print_rows(win)
        _save(win, out_dir / "m2_scan_screenshot.png")
        win.resize(1280, 800)
        _pump(app, 5, 0.1)
        _save(win, out_dir / "m2_scan_screenshot_1280x800.png")

        # P2c-1 Inspector 只读对比 / 只读结果（用真实扫描结果构造展示夹具）
        from core.deduper import DupGroup
        win.resize(1440, 900)
        done_items = sorted(
            [r for r in results.values() if r.status == "done"],
            key=lambda x: float(x.score or 0), reverse=True)
        if len(done_items) >= 2:
            g = DupGroup(label="夜曲（截图夹具）",
                         items=done_items[:2], fp_note="声纹相似 91%")
            win.inspector.show_compare([g])
            _pump(app, 4, 0.08)
            _save(win, out_dir / "p2c1_inspector_compare_1440x900.png")
        win.ops._show_query_results("假无损", {"is_fake": True})
        _pump(app, 4, 0.08)
        _save(win, out_dir / "p2c1_inspector_result_1440x900.png")
        win.close()
        _pump(app, 2, 0.05)

        # 2) 加载态：复用真实扫描结果构造「部分完成 / 分析中 / 等待 / DRM」
        order = sorted(results.keys())
        loading = _fresh_window(app)
        loading.set_folder(str(sample_dir))
        loading.result_table.clear_rows()
        loading._results.clear()
        loading.progress.reset()
        loading.summary_bar.reset()
        for fp in order:
            p = Path(fp)
            loading.result_table.add_row(ResultItem(
                filename=p.name, stem=p.stem, filepath=fp))
        drm_paths = [fp for fp in order
                     if results[fp].status == STATUS_DRM]
        normal_paths = [fp for fp in order if fp not in drm_paths]
        for fp in drm_paths:
            loading._results[fp] = results[fp]
            loading.result_table.update_row_by_path(fp, results[fp])
        loading.left_panel.set_scanning(True)
        loading.result_table.set_actions_enabled(False)
        if len(normal_paths) >= 2:
            loading.progress.set_progress(1, len(normal_paths))
            loading.on_file_done(results[normal_paths[0]])
            loading.on_file_started(normal_paths[1])
        loading.log_panel.log(
            f"扫描中：正在分析 {Path(normal_paths[1]).name if len(normal_paths) >= 2 else '—'}")
        if normal_paths:
            loading.result_table.select_path(normal_paths[0])
        _pump(app, 4, 0.08)
        print("加载态列表状态与颜色：")
        _print_rows(loading)
        _save(loading, out_dir / "p0_state_loading_1440x900.png")
        loading.close()
        _pump(app, 2, 0.05)

        # 3) 空态：未选择文件夹
        empty = _fresh_window(app)
        _pump(app, 3, 0.06)
        _save(empty, out_dir / "p0_state_empty_1440x900.png")
        empty.close()
        _pump(app, 2, 0.05)

        # 4) 错误态：损坏文件全失败的真实扫描
        tmp_error = _synth_error_only()
        err_win, _ = _scan_folder(app, tmp_error)
        err_win.result_table.table.selectRow(0)
        _pump(app, 3, 0.08)
        print("错误态列表状态与颜色：")
        _print_rows(err_win)
        _save(err_win, out_dir / "p0_state_error_1440x900.png")
        err_win.close()
        _pump(app, 2, 0.05)

        # 5) 工作台窗口
        _render_workbench(app, out_dir)
        # 6) 命令面板（P2b-1）
        _render_palette(app, out_dir)
        # 7) 单壳工作台页（P2b-2）
        _render_workbench_shell(app, out_dir, sample_dir)
        # 8) P2c-2 预填对话框
        _render_p2c2_dialogs(app, out_dir)
        # 9) P2d 扫描设置弹层
        _render_p2d_scan_settings(app, out_dir)
        # 10) P3 三态 / Toast / 快捷键帮助 / 设置页
        _render_p3(app, out_dir)
    finally:
        QSettings().clear()
        if tmp_samples is not None:
            shutil.rmtree(tmp_samples, ignore_errors=True)
        if tmp_error is not None:
            shutil.rmtree(tmp_error, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())