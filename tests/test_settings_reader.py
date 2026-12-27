#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""core/settings_reader.py 回归（Phase 3 Step 1 / DEP-04 / BL-004）。

A. Qt-free + 只读：三个 Step 1 模块都不 import PyQt6 / widgets / GUI 模块，也不写注册表 / 设置文件。
B. INI 读取：实测布局（[settings] + safe / marks\\true / marks\\fake / marks\\position）、
   bool 口径、缺键默认、解析失败 → error。
C. 注册表读取：键不存在 → default；读取异常 → error；不碰真实键。
D. 选路与派生：read_user_settings 走便携 / 注册表；resolve_safe_mode / describe /
   apply_marks_config / settings_source_is_usable。
运行: python tests/test_settings_reader.py
"""

import ast
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = FAIL = 0
_TMP = ""
_SEQ = 0

_BANNED_IMPORTS = ("PyQt6", "widgets", "main_window", "app_controllers", "main")


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def _write_ini(text: str) -> Path:
    global _SEQ
    _SEQ += 1
    p = Path(_TMP) / f"settings_{_SEQ:03d}.ini"
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _import_lines(src: str) -> list:
    out = []
    for line in src.splitlines():
        stripped = line.strip()
        if stripped.startswith("import ") or stripped.startswith("from "):
            out.append(stripped)
    return out


def section_a() -> None:
    print("\n[A] Qt-free + 只读")
    import core.plan_store  # noqa: F401
    import core.settings_reader as sr
    import core.wlock  # noqa: F401

    leaked = sorted(m for m in sys.modules
                    if m == "PyQt6" or m.startswith("PyQt6.")
                    or m == "widgets" or m.startswith("widgets."))
    check("A1 导入三个 Step 1 模块不加载 PyQt6 / widgets", not leaked,
          str(leaked[:5]) if leaked else "")

    for rel in ("core/settings_reader.py", "core/wlock.py", "core/plan_store.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        bad = [ln for ln in _import_lines(src)
               if any(b in ln for b in _BANNED_IMPORTS)]
        check(f"A2 {rel} 不 import Qt / GUI 模块", not bad, str(bad))

    for rel in ("core/settings_reader.py", "core/wlock.py", "core/plan_store.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        used = ({n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
                | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)})
        hit = sorted(used & {"QSettings", "QtCore", "QtWidgets", "QObject"})
        check(f"A3 {rel} 代码里不出现 QSettings / Qt 类型", not hit, str(hit))

    src = (ROOT / "core" / "settings_reader.py").read_text(encoding="utf-8")
    writes = [kw for kw in ("SetValueEx", "CreateKey", "DeleteKey", "setValue",
                            "write_text", ".write(", 'open("w"', "unlink")
              if kw in src]
    check("A4 settings_reader 不写注册表 / 设置文件", not writes, str(writes))

    check("A5 常量：注册表键与来源枚举",
          sr.SETTINGS_REGISTRY_KEY == r"Software\SonicCheck\SonicCheck"
          and (sr.SOURCE_PORTABLE, sr.SOURCE_REGISTRY, sr.SOURCE_DEFAULT,
               sr.SOURCE_ERROR) == ("portable-ini", "registry", "default", "error"))
    check("A6 safe-mode 候选值 = auto / on / off",
          tuple(sr.SAFE_MODE_CHOICES) == ("auto", "on", "off"))


def section_b() -> None:
    print("\n[B] INI 读取")
    from core import settings_reader as sr

    ini = _write_ini("[settings]\n"
                     "safe=true\n"
                     "marks\\true=_真无损\n"
                     "marks\\fake=_假无损\n"
                     "marks\\position=suffix\n"
                     "threads=8\n")
    res = sr.read_ini_settings(ini)
    check("B1 实测布局可读：source=portable-ini + safe=true",
          res["source"] == sr.SOURCE_PORTABLE and res["safe"] is True
          and res["safe_present"] and res["marks_present"], str(res["source"]))
    check("B2 marks 三键解析（大小写敏感键不被 configparser 改写）",
          res["marks"] == {"true": "_真无损", "fake": "_假无损",
                           "position": "suffix"}, str(res["marks"]))
    check("B3 path 指向该 INI、error 为空",
          res["path"] == str(ini) and res["error"] == "")

    for raw, expect in (("false", False), ("1", True), ("0", False),
                        ("yes", True), ("no", False), ("on", True),
                        ("off", False), ("TRUE", True), ('"true"', True),
                        ("garbage", False), ("", False)):
        p = _write_ini(f"[settings]\nsafe={raw}\n")
        got = sr.read_ini_settings(p)["safe"]
        check(f"B4 bool 口径 safe={raw!r} → {expect}", got is expect, str(got))

    p = _write_ini("[settings]\nmarks\\position=prefix\nmarks\\true=[HI-RES]\n")
    res = sr.read_ini_settings(p)
    check("B5 自定义标记与 prefix 位置",
          res["marks"]["position"] == "prefix"
          and res["marks"]["true"] == "[HI-RES]"
          and res["marks"]["fake"] == sr.DEFAULT_MARK_FAKE, str(res["marks"]))
    check("B6 缺 safe 键 → False 且 safe_present=False",
          res["safe"] is False and res["safe_present"] is False)

    p = _write_ini("[settings]\nmarks\\position=sideways\n")
    check("B7 非法 position 回退 suffix",
          sr.read_ini_settings(p)["marks"]["position"] == "suffix")

    p = _write_ini("[other]\nsafe=true\n")
    res = sr.read_ini_settings(p)
    check("B8 没有 [settings] 段 → 默认值 + source=portable-ini",
          res["source"] == sr.SOURCE_PORTABLE and res["safe"] is False
          and res["safe_present"] is False)

    missing = Path(_TMP) / "no_such_settings.ini"
    res = sr.read_ini_settings(missing)
    check("B9 文件不存在 → source=default（不是 error）",
          res["source"] == sr.SOURCE_DEFAULT and res["error"] == ""
          and res["safe"] is False, str(res["source"]))

    broken = _write_ini("[settings\nsafe=true\n")
    res = sr.read_ini_settings(broken)
    check("B10 解析失败 → source=error + error 文案",
          res["source"] == sr.SOURCE_ERROR and bool(res["error"]), res["error"][:60])


def section_c() -> None:
    print("\n[C] 注册表读取")
    from core import settings_reader as sr

    bogus = r"Software\SonicCheckNoSuchKey_%d" % os.getpid()
    res = sr.read_registry_settings(bogus)
    check("C1 键不存在 → source=default + 默认标记",
          res["source"] == sr.SOURCE_DEFAULT and res["safe"] is False
          and res["marks"]["true"] == sr.DEFAULT_MARK_TRUE, str(res["source"]))
    check("C2 path 写成完整注册表路径",
          res["path"] == "HKEY_CURRENT_USER\\" + bogus, res["path"])

    import winreg
    original = winreg.OpenKey

    def boom(*_a, **_kw):
        raise PermissionError(5, "拒绝访问")

    winreg.OpenKey = boom
    try:
        res = sr.read_registry_settings(bogus)
    finally:
        winreg.OpenKey = original
    check("C3 读取异常 → source=error（不允许当成「安全模式关」）",
          res["source"] == sr.SOURCE_ERROR and "拒绝访问" in res["error"],
          res["error"][:60])
    check("C4 error 时 settings_source_is_usable=False",
          sr.settings_source_is_usable(res) is False)

    res = sr.read_registry_settings()
    check("C5 读真实键不抛异常（只读）",
          res["source"] in (sr.SOURCE_DEFAULT, sr.SOURCE_REGISTRY,
                            sr.SOURCE_ERROR), str(res["source"]))


def section_d() -> None:
    print("\n[D] 选路与派生")
    from core import quality_marks as qm
    from core import settings_reader as sr

    ini = _write_ini("[settings]\nsafe=true\nmarks\\true=[T]\n")
    res = sr.read_ini_settings(ini)
    check("D1 ini_path 显式给定时只读该 INI",
          sr.read_user_settings(ini_path=ini)["source"] == sr.SOURCE_PORTABLE
          and sr.read_user_settings(ini_path=ini)["safe"] is True)

    bogus = r"Software\SonicCheckNoSuchKey_%d" % os.getpid()
    res = sr.read_user_settings(registry_key=bogus)
    check("D2 非便携走注册表（本机无便携指针）",
          res["source"] in (sr.SOURCE_DEFAULT, sr.SOURCE_REGISTRY),
          str(res["source"]))

    res = sr.read_ini_settings(ini)
    check("D3 resolve_safe_mode auto 用设置值 + 记来源",
          sr.resolve_safe_mode(res, "auto") == (True, sr.SOURCE_PORTABLE))
    check("D4 resolve_safe_mode on / off 是显式覆盖",
          sr.resolve_safe_mode(res, "on") == (True, "override")
          and sr.resolve_safe_mode(res, "off") == (False, "override"))
    try:
        sr.resolve_safe_mode(res, "maybe")
        check("D5 非法 override 抛 ValueError", False)
    except ValueError:
        check("D5 非法 override 抛 ValueError", True)

    info = sr.describe(res, "auto")
    check("D6 describe 声明 safe_mode / 来源 / marks_config",
          info["safe_mode"] is True
          and info["safe_mode_source"] == sr.SOURCE_PORTABLE
          and info["settings_source"] == sr.SOURCE_PORTABLE
          and info["marks_config"]["true"] == "[T]", str(info))

    err = sr._result(source=sr.SOURCE_ERROR, error="boom")
    check("D7 describe 把 error 带出去", sr.describe(err)["settings_error"] == "boom")

    backup = qm.get_config()
    try:
        applied = sr.apply_marks_config(res)
        check("D8 apply_marks_config 注入 quality_marks",
              applied["mark_true"] == "[T]"
              and qm.get_config()["mark_true"] == "[T]"
              and qm.apply_mark("song", False) == "song[T]", str(applied))
        default_back = sr.apply_marks_config(sr._result())
        check("D9 默认设置 → 回落默认标记",
              default_back["mark_true"] == qm.DEFAULT_MARK_TRUE
              and default_back["mark_fake"] == qm.DEFAULT_MARK_FAKE
              and default_back["position"] == qm.POS_SUFFIX)
        check("D10 空 marks 不崩（不覆盖当前配置）",
              sr.apply_marks_config({"marks": {}})["mark_true"]
              == qm.DEFAULT_MARK_TRUE)
    finally:
        qm.set_config(**backup)
    check("D11 测试后恢复 quality_marks 配置",
          qm.get_config() == backup, str(qm.get_config()))


def main() -> int:
    global _TMP
    _TMP = tempfile.mkdtemp(prefix="sc_settings_reader_")
    os.environ["SONICCHECK_CONFIG_DIR"] = _TMP      # 便携指针隔离
    try:
        section_a()
        section_b()
        section_c()
        section_d()
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
