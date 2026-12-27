#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""无 Qt 读取用户设置（安全模式 + 质量标记）—— Phase 3 Step 1（DEP-04 / BL-004）。

为什么需要：GUI 用 ``QSettings`` 读 ``settings/safe`` 与 ``settings/marks/*``，而
``cli/`` 有 import 审计（不得 import PyQt6 / widgets / main_window / app_controllers）。
但写操作必须与 GUI 用**同一份设置**：

- 安全模式读错方向 → CLI 在用户以为开着安全模式时直接改原文件；
- 质量标记读错 → 计划里的目标文件名与 GUI 改名结果不一致。

读取路径与 GUI 完全一致（``main_window._make_settings``）：

- 便携模式（``core.user_paths.portable_root()`` 非空）→
  ``<portable_root>/.soniccheck/config/settings.ini``（``QSettings.IniFormat``）；
- 非便携 → 注册表 ``HKCU\\Software\\SonicCheck\\SonicCheck``
  （``ORG_NAME`` / ``APP_NAME``，见 ``main_window.py``）。

实测布局（2026-12-27，Step 0 探针）：

- INI：``[settings]`` 段 + 键 ``safe`` / ``marks\\true`` / ``marks\\fake`` /
  ``marks\\position``；bool 存 ``true`` / ``false``；``configparser`` 可直接读
  （需 ``optionxform = str`` 保留键大小写）。
- 注册表：``settings`` 子键的值 ``safe``（**REG_SZ 字符串** ``'true'`` / ``'false'``，
  不是 DWORD）；``settings\\marks`` 子键的值 ``true`` / ``fake`` / ``position``；
  走默认 64 位视图（**不要**加 ``KEY_WOW64_32KEY``）。

口径：

- 「键 / 文件不存在」= 未设置 → ``source="default"``（``safe=False``、默认标记）；
- 「存在但读不出来 / 解析失败」= ``source="error"`` + ``error`` 文案 ——
  调用方（写命令）必须拒绝执行，**不允许**当成「安全模式关」；
- 只读，不写任何设置（CLI 不提供写设置的参数）。
"""

import configparser
from pathlib import Path

#: GUI ``QSettings()`` 的落点：``HKCU\Software\<ORG_NAME>\<APP_NAME>``
SETTINGS_REGISTRY_KEY = r"Software\SonicCheck\SonicCheck"

SOURCE_PORTABLE = "portable-ini"
SOURCE_REGISTRY = "registry"
SOURCE_DEFAULT = "default"
SOURCE_ERROR = "error"

SAFE_MODE_KEY = "safe"
SETTINGS_SECTION = "settings"
MARKS_SUBKEY = r"settings\marks"
MARKS_TRUE_KEY = r"marks\true"
MARKS_FAKE_KEY = r"marks\fake"
MARKS_POSITION_KEY = r"marks\position"

SAFE_MODE_CHOICES = ("auto", "on", "off")

_TRUE_VALUES = {"true", "1", "yes", "on"}
_FALSE_VALUES = {"false", "0", "no", "off", ""}

DEFAULT_MARK_TRUE = "_真无损"
DEFAULT_MARK_FAKE = "_假无损"
DEFAULT_POSITION = "suffix"
_VALID_POSITIONS = ("suffix", "prefix")


def _default_marks() -> dict:
    return {"true": DEFAULT_MARK_TRUE, "fake": DEFAULT_MARK_FAKE,
            "position": DEFAULT_POSITION}


def _result(*, safe=False, marks=None, source=SOURCE_DEFAULT, path="",
            error="", safe_present=False, marks_present=False) -> dict:
    return {
        "safe": bool(safe),
        "marks": dict(marks or _default_marks()),
        "source": source,
        "path": str(path),
        "error": str(error),
        "safe_present": bool(safe_present),
        "marks_present": bool(marks_present),
    }


def as_bool(raw, default: bool = False) -> bool:
    """设置值 → bool。QSettings 写出来的 bool 是字符串 ``'true'`` / ``'false'``。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    if raw is None:
        return default
    text = str(raw).strip().strip('"').strip("'").lower()
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    return default


def _clean_text(raw, default: str) -> str:
    if raw is None:
        return default
    text = str(raw).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text or default


def _clean_position(raw, default: str = DEFAULT_POSITION) -> str:
    text = _clean_text(raw, default).lower()
    return text if text in _VALID_POSITIONS else default


def read_ini_settings(path) -> dict:
    """读便携 ``settings.ini``。文件不存在 → default；存在但解析失败 → error。"""
    p = Path(path)
    if not p.is_file():
        return _result(source=SOURCE_DEFAULT, path=p)
    parser = configparser.ConfigParser()
    parser.optionxform = str  # 保留键大小写（QSettings 写 ``marks\true``）
    try:
        with p.open("r", encoding="utf-8") as fh:
            parser.read_file(fh)
    except (configparser.Error, OSError, UnicodeDecodeError) as exc:
        return _result(source=SOURCE_ERROR, path=p,
                       error=f"settings.ini 读取或解析失败：{exc}")
    if not parser.has_section(SETTINGS_SECTION):
        # 文件可读但没有 [settings] 段：等于没写过设置，按默认值给
        return _result(source=SOURCE_PORTABLE, path=p)
    section = {k.lower(): v for k, v in parser.items(SETTINGS_SECTION)}
    safe_present = SAFE_MODE_KEY in section
    marks_present = any(k in section for k in
                        (MARKS_TRUE_KEY, MARKS_FAKE_KEY, MARKS_POSITION_KEY))
    marks = _default_marks()
    if MARKS_TRUE_KEY in section:
        marks["true"] = _clean_text(section[MARKS_TRUE_KEY], marks["true"])
    if MARKS_FAKE_KEY in section:
        marks["fake"] = _clean_text(section[MARKS_FAKE_KEY], marks["fake"])
    if MARKS_POSITION_KEY in section:
        marks["position"] = _clean_position(section[MARKS_POSITION_KEY],
                                            marks["position"])
    return _result(safe=as_bool(section.get(SAFE_MODE_KEY), False),
                   marks=marks, source=SOURCE_PORTABLE, path=p,
                   safe_present=safe_present, marks_present=marks_present)


def _registry_query(winreg, key: str, subkey: str, name: str):
    """返回 ``(值, 是否存在, 错误文案)``；键 / 值不存在不算错误。"""
    full = key + ("\\" + subkey if subkey else "")
    try:
        handle = winreg.OpenKey(winreg.HKEY_CURRENT_USER, full)
    except FileNotFoundError:
        return None, False, ""
    except OSError as exc:
        return None, False, f"打开注册表键 {full} 失败：{exc}"
    try:
        with handle:
            try:
                value = winreg.QueryValueEx(handle, name)[0]
            except FileNotFoundError:
                return None, False, ""
            except OSError as exc:
                return None, False, f"读取注册表值 {full}\\{name} 失败：{exc}"
        return value, True, ""
    except OSError as exc:  # pragma: no cover —— with 块关闭句柄的兜底
        return None, False, f"读取注册表值 {full}\\{name} 失败：{exc}"


def read_registry_settings(key: str = SETTINGS_REGISTRY_KEY) -> dict:
    """读非便携注册表设置。键不存在 → default；存在但读不了 → error。"""
    full_key = "HKEY_CURRENT_USER\\" + key
    try:
        import winreg
    except ImportError:
        return _result(source=SOURCE_ERROR, path=full_key,
                       error="winreg 不可用（本项目仅支持 Windows 10/11 x64）")
    safe_raw, safe_present, safe_err = _registry_query(
        winreg, key, "settings", SAFE_MODE_KEY)
    true_raw, true_present, true_err = _registry_query(
        winreg, key, MARKS_SUBKEY, "true")
    fake_raw, fake_present, fake_err = _registry_query(
        winreg, key, MARKS_SUBKEY, "fake")
    pos_raw, pos_present, pos_err = _registry_query(
        winreg, key, MARKS_SUBKEY, "position")
    errors = [e for e in (safe_err, true_err, fake_err, pos_err) if e]
    if errors:
        return _result(source=SOURCE_ERROR, path=full_key,
                       error="；".join(errors))
    marks = _default_marks()
    if true_present:
        marks["true"] = _clean_text(true_raw, marks["true"])
    if fake_present:
        marks["fake"] = _clean_text(fake_raw, marks["fake"])
    if pos_present:
        marks["position"] = _clean_position(pos_raw, marks["position"])
    source = SOURCE_REGISTRY if (safe_present or true_present or fake_present
                                 or pos_present) else SOURCE_DEFAULT
    return _result(safe=as_bool(safe_raw, False) if safe_present else False,
                   marks=marks, source=source, path=full_key,
                   safe_present=safe_present,
                   marks_present=bool(true_present or fake_present
                                      or pos_present))


def _portable_ini_path():
    """当前生效的便携 ``settings.ini`` 路径；未启用便携返回 ``None``。"""
    from core.user_paths import portable_config_dir, portable_root
    root = portable_root()
    if not root:
        return None
    return portable_config_dir(root) / "settings.ini"


def read_user_settings(*, ini_path=None, registry_key=None) -> dict:
    """按 GUI 口径读一份用户设置（只读）。

    - ``ini_path`` 显式给定时只读该 INI（测试 / 便携路径已知时用）；
    - 否则：便携模式读 ``<portable_root>/.soniccheck/config/settings.ini``，
      非便携读注册表 ``HKCU\\Software\\SonicCheck\\SonicCheck``。

    返回 ``{safe, marks{true,fake,position}, source, path, error,
    safe_present, marks_present}``；``source`` ∈
    ``portable-ini | registry | default | error``。
    """
    if ini_path is not None:
        return read_ini_settings(ini_path)
    try:
        portable_ini = _portable_ini_path()
    except Exception as exc:  # noqa: BLE001 —— 指针文件异常也要如实报 error
        return _result(source=SOURCE_ERROR, path="",
                       error=f"读取便携指针失败：{exc}")
    if portable_ini is not None:
        return read_ini_settings(portable_ini)
    return read_registry_settings(registry_key or SETTINGS_REGISTRY_KEY)


def apply_marks_config(settings: dict) -> dict:
    """把读到的质量标记注入 ``core.quality_marks``（与 GUI ``_load_marks_config`` 同口径）。

    返回注入后实际生效的配置（``core.quality_marks.get_config()``）。
    """
    from core.quality_marks import get_config, set_config
    marks = (settings or {}).get("marks") or {}
    set_config(mark_true=marks.get("true") or None,
               mark_fake=marks.get("fake") or None,
               position=marks.get("position") or None)
    return get_config()


def resolve_safe_mode(settings: dict, override: str = "auto") -> tuple:
    """``(是否安全模式, 来源)``。

    - ``override`` ∈ ``auto | on | off``；``on`` / ``off`` 是显式覆盖，来源记 ``override``；
    - ``auto`` 用设置值，来源记设置来源（``portable-ini`` / ``registry`` / ``default`` /
      ``error``）—— ``error`` 时调用方必须拒绝写操作，不要把它当成「关」。
    """
    mode = str(override or "auto").strip().lower()
    if mode == "on":
        return True, "override"
    if mode == "off":
        return False, "override"
    if mode != "auto":
        raise ValueError(f"--safe-mode 只接受 auto / on / off，收到：{override}")
    settings = settings or {}
    return bool(settings.get("safe")), str(settings.get("source") or SOURCE_DEFAULT)


def describe(settings: dict, override: str = "auto") -> dict:
    """给命令输出用的设置摘要（写进 plan / apply 的 data，如实声明来源）。"""
    settings = settings or {}
    safe_mode, safe_source = resolve_safe_mode(settings, override)
    marks = dict(settings.get("marks") or _default_marks())
    return {
        "safe_mode": bool(safe_mode),
        "safe_mode_source": safe_source,
        "settings_source": str(settings.get("source") or SOURCE_DEFAULT),
        "settings_path": str(settings.get("path") or ""),
        "settings_error": str(settings.get("error") or ""),
        "marks_config": {"true": marks.get("true", DEFAULT_MARK_TRUE),
                         "fake": marks.get("fake", DEFAULT_MARK_FAKE),
                         "position": marks.get("position", DEFAULT_POSITION)},
    }


def settings_source_is_usable(settings: dict) -> bool:
    """``source != error`` 时才允许执行写操作（读不到 ≠ 未设置）。"""
    return str((settings or {}).get("source") or SOURCE_DEFAULT) != SOURCE_ERROR


__all__ = [
    "SETTINGS_REGISTRY_KEY", "SOURCE_PORTABLE", "SOURCE_REGISTRY",
    "SOURCE_DEFAULT", "SOURCE_ERROR", "SAFE_MODE_CHOICES",
    "as_bool", "read_ini_settings", "read_registry_settings",
    "read_user_settings", "apply_marks_config", "resolve_safe_mode",
    "describe", "settings_source_is_usable",
]
