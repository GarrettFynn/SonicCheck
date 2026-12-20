#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文件系统小工具：renamer / tag_renamer / deduper / playlist 共用"""

from pathlib import Path


def unique_path(path) -> Path:
    """返回一个尚不存在的路径：撞名加 (n) 序号。

    「输出绝不覆盖已有文件」是本项目的红线（AGENTS.md 宁漏勿错）——
    清单、报告这类产出都要走它，调用方以返回值为准。
    """
    p = Path(path)
    n = 1
    while p.exists():
        p = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    return p

def companion_lrc(audio_path) -> Path:
    """同 stem 的 .lrc 歌词伴随文件；不存在返回 None。

    改名/清除/歌单复制四条链路都要「音频动则歌词跟着动」，此前是
    四份相同的三行拷贝，口径收敛到一处。
    """
    p = Path(audio_path)
    lrc = p.parent / (p.stem + ".lrc")
    return lrc if lrc.is_file() else None
