#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ffmpeg / ffprobe 定位与子进程辅助

查找顺序：
1. 内置目录（打包后随包分发，解压即用，不依赖用户环境）
2. 兄弟 GUI 目录（v3.2.0 Q8：CLI 冻结包不再自带 ffmpeg，改为定位同一发布包
   / 同一解压目录里 GUI 的 ``_internal/resources/ffmpeg/``）
3. 系统 PATH
4. Windows 常见安装位置（chocolatey / C:\\ffmpeg）
"""

import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path

_EXE = ".exe" if os.name == "nt" else ""

# Windows 常见安装位置兜底
_FALLBACK_DIRS = [
    r"C:\ProgramData\chocolatey\bin",
    r"C:\ffmpeg\bin",
]


def _app_dir() -> Path:
    """应用根目录：打包后为 exe 所在目录，源码运行时为项目根目录"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _sibling_gui_dirs() -> list:
    """兄弟 GUI 目录候选（Q8）。

    发布 zip 解压布局（CLI 与 GUI 同包）::

        <包根>/SonicCheck.exe
        <包根>/_internal/resources/ffmpeg/ffmpeg.exe
        <包根>/SonicCheckCLI/SonicCheckCLI.exe

    CLI 的 ``_app_dir()`` 是 ``<包根>/SonicCheckCLI``，因此 GUI 根是它的父目录；
    另外兼容 GUI 放在子目录 ``SonicCheck/`` 的布局（例如开发机 dist/ 并放）。
    """
    parent = _app_dir().parent
    return [parent, parent / "SonicCheck"]


def _bundled_candidates(name: str):
    base = _app_dir()
    exe = name + _EXE
    # onedir 打包布局：<app>/resources/ffmpeg/ffmpeg.exe
    yield base / "resources" / "ffmpeg" / exe
    yield base / "resources" / "ffmpeg" / "bin" / exe
    # 兄弟 GUI 目录（Q8：CLI 不带 ffmpeg，复用同包 GUI 的那份）
    for gui_dir in _sibling_gui_dirs():
        yield gui_dir / "_internal" / "resources" / "ffmpeg" / exe
        yield gui_dir / "_internal" / "resources" / "ffmpeg" / "bin" / exe
        yield gui_dir / "resources" / "ffmpeg" / exe
    # PyInstaller _MEIPASS（onefile 兼容，本项目用 onedir，此处仅兜底）
    mei = getattr(sys, "_MEIPASS", None)
    if mei:
        yield Path(mei) / "resources" / "ffmpeg" / exe
        yield Path(mei) / "resources" / "ffmpeg" / "bin" / exe


def candidate_paths(name: str) -> list:
    """诊断用：内置 + 兄弟 GUI 候选（绝对路径字符串，不含 PATH / 系统兜底）。

    ``scan`` 报 ``E_FFMPEG_MISSING`` 时用它在 ``details.expected_paths`` 里告诉
    用户 / AI「ffmpeg 应该放在哪」，因此与 ``find_tool`` 的实际查找顺序同源。
    """
    return [str(p) for p in _bundled_candidates(name)]


@functools.lru_cache(maxsize=4)
def find_tool(name: str) -> str:
    """定位 ffmpeg/ffprobe，返回可执行文件绝对路径；找不到返回空字符串

    结果按工具名缓存：每个文件的分析要探测两次（probe+转码），万级曲库
    下不缓存会做两万次全 PATH 扫描。代价是运行中安装 ffmpeg 不会被感知，
    重启程序即可。
    """
    for cand in _bundled_candidates(name):
        if cand.is_file():
            return str(cand)

    found = shutil.which(name)
    if found:
        return str(Path(found).resolve())

    if os.name == "nt":
        for d in _FALLBACK_DIRS:
            cand = Path(d) / (name + _EXE)
            if cand.is_file():
                return str(cand)
    return ""


def find_ffmpeg() -> str:
    return find_tool("ffmpeg")


def find_ffprobe() -> str:
    return find_tool("ffprobe")


def hidden_subprocess_kwargs() -> dict:
    """Windows 下隐藏子进程控制台窗口（--windowed 打包后防黑窗闪烁，⑦-6）"""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {
        "startupinfo": startupinfo,
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }
