#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文件系统小工具：renamer / tag_renamer / deduper / playlist 共用"""

from pathlib import Path

from core.quality_marks import known_marks, strip_quality_mark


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

    质量标记（_真无损 / _假无损 / 用户自定义）会让音频与歌词的 stem
    对不上（`歌_真无损.flac` ↔ `歌.lrc`）：先认精确同名，再剥掉标记
    试一次；反向（音频无标记、歌词带标记）按已知标记找一遍。
    同时存在精确与剥标记两份时只认精确的那份，不重复处理。
    """
    p = Path(audio_path)
    exact = p.parent / (p.stem + ".lrc")
    if exact.is_file():
        return exact
    base = strip_quality_mark(p.stem)
    if base and base != p.stem:
        lrc = p.parent / (base + ".lrc")
        return lrc if lrc.is_file() else None
    # 反向：音频不带质量标记、歌词带标记（后缀 / 前缀两种形式）
    for mark in known_marks():
        for cand_stem in (p.stem + mark, mark + p.stem):
            lrc = p.parent / (cand_stem + ".lrc")
            if lrc.is_file():
                return lrc
    return None
