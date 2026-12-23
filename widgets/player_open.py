#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地曲目播放：把已有音频文件交给系统默认播放器打开。

只读动作：不移动/修改文件、不写状态库、不进入安全模式账本。
"""

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices


def open_local_track(filepath: str) -> tuple[bool, str]:
    """用系统默认播放器打开本地曲目。

    返回 (是否已发起打开请求, 失败原因)。成功时失败原因为空串。
    """
    raw = str(filepath or "").strip()
    if not raw:
        return False, "未找到曲目路径，无法播放"
    try:
        path = Path(raw).resolve()
    except OSError:
        path = Path(raw)
    if not path.exists():
        return False, f"文件不存在或已移动：{path.name}"
    if not path.is_file():
        return False, "曲目路径不是有效文件"
    try:
        ok = bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
    except Exception as exc:  # noqa: BLE001 - 交给界面反馈
        return False, f"无法调用本地播放器：{exc}"
    if not ok:
        return False, "无法调用本地播放器，请检查系统默认播放器设置"
    return True, ""