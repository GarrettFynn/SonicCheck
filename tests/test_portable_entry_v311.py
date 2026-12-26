#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.1.1 BL-026 便携模式可见入口回归（offscreen）

覆盖：HealthPanel 可选便携开关（`show_portable`）与状态同步屏蔽信号；
WorkbenchWindow 信号转发；控制器 `_workbench_portable_toggled` 的未选曲库 /
取消 / 失败 / 真实启用与关闭路径；设置页保险箱随便携状态可用；驾驶舱兼容
入口不受影响。
运行: python tests/test_portable_entry_v311.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SONICCHECK_CONFIG_DIR"] = str(
    Path(tempfile.mkdtemp(prefix="portable_entry_cfg_")))

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  str(Path(tempfile.mkdtemp(prefix="portable_entry_qs_"))))
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
app = QApplication.instance() or QApplication([])

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def main() -> int:
    import main_window as MW
    from core.user_paths import (disable_portable, normalize_root,
                                 portable_config_dir, portable_root)
    from widgets.cockpit_dialog import CockpitDialog
    from widgets.health_panel import HealthPanel
    from widgets.settings_dialog import SettingsDialog
    from widgets.workbench_window import WorkbenchWindow

    disable_portable()
    lib = Path(tempfile.mkdtemp(prefix="portable_entry_lib_"))

    print("1. HealthPanel：可选便携开关与信号屏蔽")
    hp = HealthPanel(show_portable=True)
    got = []
    hp.portable_toggled.connect(lambda v: got.append(v))
    check("show_portable=True 时创建开关与状态标签",
          hp.chk_portable is not None and hp.lbl_portable is not None
          and not hp.chk_portable.isChecked()
          and "未开启" in hp.lbl_portable.text(),
          hp.lbl_portable.text())
    hp.set_portable_state(True, str(lib))
    check("set_portable_state 同步勾选与说明且不发信号",
          hp.chk_portable.isChecked() and str(lib) in hp.lbl_portable.text()
          and got == [], f"{hp.lbl_portable.text()} / {got}")
    hp.set_portable_state(False, "")
    check("set_portable_state 复位且不发信号",
          not hp.chk_portable.isChecked() and "未开启" in hp.lbl_portable.text()
          and got == [], f"{hp.lbl_portable.text()} / {got}")
    hp.chk_portable.setChecked(True)
    check("用户勾选发出 portable_toggled(True)", got == [True], str(got))
    hp.close()

    hp2 = HealthPanel()
    hp2.set_portable_state(True, str(lib))   # 默认不建控件：应是空操作
    check("默认 HealthPanel 不建便携控件（驾驶舱兼容入口不变）",
          hp2.chk_portable is None and hp2.lbl_portable is None)
    hp2.close()

    print("2. WorkbenchWindow：转发与状态同步")
    wb0 = WorkbenchWindow()
    fwd = []
    wb0.portable_toggled.connect(lambda v: fwd.append(v))
    check("工作台健康卡带便携开关",
          wb0.health_panel.chk_portable is not None)
    wb0.health_panel.chk_portable.setChecked(True)
    check("工作台转发 portable_toggled", fwd == [True], str(fwd))
    wb0.set_portable_state(False, "")
    check("工作台 set_portable_state 复位且不重复发信号",
          not wb0.health_panel.chk_portable.isChecked() and fwd == [True],
          str(fwd))
    wb0.close()

    cd = CockpitDialog()
    cd.update_state(portable_root="", current_root=str(lib))
    check("驾驶舱仍用自己的页脚开关，健康卡不重复出现便携控件",
          cd.chk_portable is not None
          and cd.health_panel.chk_portable is None
          and not cd.chk_portable.isChecked())
    cd.close()

    print("3. 控制器：取消 / 未选曲库 / 失败 / 真实启用与关闭")
    s = QSettings()
    s.setValue("settings/check_updates", False)
    s.setValue("guide_seen", True)
    s.sync()

    w = MW.MainWindow()
    orig_question = QMessageBox.question
    orig_warning = QMessageBox.warning
    orig_information = QMessageBox.information
    orig_apply = w.apply_portable_mode
    asked, warned, applied = [], [], []

    def fake_question(_parent, title, text, *args, **kwargs):
        asked.append((title, text))
        return answer[0]

    def fake_warning(_parent, title, text, *args, **kwargs):
        warned.append((title, text))
        return QMessageBox.StandardButton.Ok

    answer = [QMessageBox.StandardButton.No]
    QMessageBox.question = staticmethod(fake_question)
    QMessageBox.warning = staticmethod(fake_warning)
    QMessageBox.information = staticmethod(fake_warning)
    try:
        w.set_folder(str(lib))
        w.on_workbench()
        app.processEvents()
        wb = w.ops._workbench
        chk = wb.health_panel.chk_portable
        check("初始未开启：勾选态与说明正确",
              not chk.isChecked() and "未开启" in wb.health_panel.lbl_portable.text())

        # 3a 取消：不动配置，勾选态复位
        w.apply_portable_mode = lambda root, enabled: (
            applied.append((root, enabled)) or True)
        chk.setChecked(True)
        app.processEvents()
        check("取消确认后不调用 apply 且勾选态复位",
              applied == [] and not chk.isChecked() and portable_root() == ""
              and asked and asked[-1][0] == "开启便携模式",
              f"{applied} / {asked[-1][0] if asked else None}")

        # 3b 未选曲库：提示并复位
        asked.clear()
        warned.clear()
        saved_folder = w._current_folder
        w._current_folder = ""
        answer[0] = QMessageBox.StandardButton.Yes
        chk.setChecked(True)
        app.processEvents()
        check("未选曲库时提示且不启用",
              applied == [] and warned
              and "请先在主窗口选择曲库文件夹" in warned[-1][1]
              and not chk.isChecked(), f"{warned}")
        w._current_folder = saved_folder

        # 3c 失败：提示并复位
        warned.clear()
        w.apply_portable_mode = lambda root, enabled: False
        chk.setChecked(True)
        app.processEvents()
        check("切换失败时提示且勾选态复位",
              warned and "切换失败" in warned[-1][1] and not chk.isChecked(),
              f"{warned}")

        # 3d 真实启用
        w.apply_portable_mode = orig_apply
        asked.clear()
        chk.setChecked(True)
        app.processEvents()
        norm = normalize_root(str(lib))
        cfg = portable_config_dir(norm)
        check("真实启用：指针指向当前曲库",
              portable_root() == norm,
              f"{portable_root()!r} vs {norm!r}")
        check("真实启用：marker 落盘", (cfg / "portable.json").is_file(),
              str(cfg))
        check("真实启用：勾选态与说明到位",
              chk.isChecked()
              and portable_root() in wb.health_panel.lbl_portable.text(),
              f"checked={chk.isChecked()} / {wb.health_panel.lbl_portable.text()}")
        check("启用确认文案说明目标目录与不覆盖",
              asked and "不会改动任何音频文件" in asked[-1][1]
              and str(cfg) in asked[-1][1], asked[-1][1] if asked else "")
        dlg = SettingsDialog({"vault_portable": bool(portable_root()),
                             "vault_crypto_ok": True,
                             "ai_vault_enabled": False})
        check("便携开启后设置页保险箱可勾选",
              dlg.chk_vault.isEnabled() and not dlg.chk_vault.isChecked())
        dlg.close()
        dlg2 = SettingsDialog({"vault_portable": False,
                               "vault_crypto_ok": True})
        check("非便携时设置页保险箱仍置灰", not dlg2.chk_vault.isEnabled())
        dlg2.close()

        # 3e 真实关闭：只删指针，U 盘配置保留
        asked.clear()
        chk.setChecked(False)
        app.processEvents()
        check("确认后关闭：指针删除、U 盘配置保留、勾选态复位",
              portable_root() == "" and (cfg / "portable.json").is_file()
              and not chk.isChecked()
              and "未开启" in wb.health_panel.lbl_portable.text(),
              f"{portable_root()}")
        check("关闭确认文案写明 U 盘配置保留",
              asked and "U 盘里的配置文件原样保留" in asked[-1][1],
              asked[-1][1] if asked else "")
    finally:
        QMessageBox.question = orig_question
        QMessageBox.warning = orig_warning
        QMessageBox.information = orig_information
        w.apply_portable_mode = orig_apply
        disable_portable()
        w.close()
        app.processEvents()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
