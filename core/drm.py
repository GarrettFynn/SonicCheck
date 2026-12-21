#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DRM 合规识别包（v2.2.0 D，Qt-free，只鉴定不解锁）

识别规则：
- `.m4p` 扩展名 → 受 DRM 保护；
- MP4/M4A ISO-BMFF：`stsd` 采样项为 `enca` / `drms` / `drmi`，或采样项内含
  `sinf` box → 受 DRM 保护。

边界：
- 只读文件头/box 结构，不解密、不绕过、不修改任何文件；
- 解析全程防御式读取，损坏/非 MP4 文件一律返回未检出，不抛异常、不阻塞扫描；
- 仅提供合规渠道提示文案（iTunes Store 买断 ALAC / 国内数字专辑买断 FLAC）。
"""

import os
from dataclasses import dataclass
from pathlib import Path

DRM_EXTS = {'.m4p'}
_INSPECT_EXTS = {'.m4p', '.m4a', '.mp4', '.m4b', '.m4v'}
_DRM_SAMPLE_ENTRIES = {b'enca', b'drms', b'drmi'}
_CONTAINER_BOXES = {b'moov', b'trak', b'mdia', b'minf', b'stbl'}
_MAX_DEPTH = 10

DRM_CHANNEL_HINT = (
    "建议获取渠道（仅提示，本软件不解锁/不绕过 DRM）："
    "iTunes Store 购买无 DRM 的 ALAC 买断音频（用官方客户端/授权设备播放）；"
    "或国内数字音乐平台购买数字专辑，下载平台提供的 FLAC 无损文件。")


@dataclass
class DrmInfo:
    is_drm: bool = False
    reason: str = ""
    ext: str = ""


def channel_hint() -> str:
    return DRM_CHANNEL_HINT


def _read_box_header(f, offset: int, end: int):
    """读取 box header，返回 (type, header_len, box_size, box_start) 或 None"""
    if offset + 8 > end:
        return None
    try:
        f.seek(offset)
        hdr = f.read(8)
    except OSError:
        return None
    if len(hdr) < 8:
        return None
    size = int.from_bytes(hdr[:4], 'big')
    typ = hdr[4:8]
    header = 8
    if size == 1:
        try:
            ext = f.read(8)
        except OSError:
            return None
        if len(ext) < 8:
            return None
        size = int.from_bytes(ext, 'big')
        header = 16
    elif size == 0:
        size = end - offset
    if size < header or offset + size > end:
        return None
    return typ, header, size, offset


def _contains_sinf_box(data: bytes) -> bool:
    """在采样项 payload 内寻找结构合法的 sinf box（防误报做长度校验）"""
    idx = 0
    while True:
        pos = data.find(b'sinf', idx)
        if pos < 4:
            return False
        size = int.from_bytes(data[pos - 4:pos], 'big')
        if size >= 8 and (pos - 4) + size <= len(data):
            return True
        idx = pos + 4


def _scan_stsd(f, payload_start: int, end: int, depth: int) -> str:
    """stsd：version/flags(4) + entry_count(4) + sample entries"""
    try:
        f.seek(payload_start)
        head = f.read(8)
    except OSError:
        return ""
    if len(head) < 8:
        return ""
    entry_count = int.from_bytes(head[4:8], 'big')
    pos = payload_start + 8
    for _ in range(min(entry_count, 256)):
        info = _read_box_header(f, pos, end)
        if info is None:
            break
        typ, hlen, size, box_start = info
        box_end = box_start + size
        if typ in _DRM_SAMPLE_ENTRIES:
            return f"MP4 采样项 {typ.decode('ascii', 'replace')}（受 DRM 保护）"
        if depth < _MAX_DEPTH:
            # 采样项子 box：读取受限长度检查 sinf（不依赖固定偏移，兼容版本差异）
            try:
                f.seek(box_start + hlen)
                chunk = f.read(min(max(0, size - hlen), 65536))
            except OSError:
                chunk = b""
            if _contains_sinf_box(chunk):
                return "MP4 采样项内含 sinf（受 DRM 保护）"
        pos = box_end
    return ""


def _scan_boxes(f, start: int, end: int, depth: int = 0) -> str:
    pos = start
    while pos + 8 <= end:
        info = _read_box_header(f, pos, end)
        if info is None:
            break
        typ, hlen, size, box_start = info
        payload = box_start + hlen
        box_end = box_start + size
        if typ in _DRM_SAMPLE_ENTRIES or typ == b'sinf':
            name = typ.decode('ascii', 'replace')
            return f"MP4 box 含 {name}（受 DRM 保护）"
        if typ == b'stsd':
            reason = _scan_stsd(f, payload, box_end, depth + 1)
            if reason:
                return reason
        elif typ in _CONTAINER_BOXES and depth < _MAX_DEPTH:
            reason = _scan_boxes(f, payload, box_end, depth + 1)
            if reason:
                return reason
        pos = box_end
    return ""


def inspect_drm(path) -> DrmInfo:
    """识别单个文件是否受 DRM 保护；任何异常都返回未检出。"""
    p = Path(str(path))
    ext = p.suffix.lower()
    if ext not in _INSPECT_EXTS:
        return DrmInfo(False, "", ext)
    if ext in DRM_EXTS:
        return DrmInfo(True, ".m4p 扩展名（受保护音频）", ext)
    try:
        if not p.is_file():
            return DrmInfo(False, "", ext)
        with open(p, 'rb') as f:
            end = os.fstat(f.fileno()).st_size
            if end < 8:
                return DrmInfo(False, "", ext)
            reason = _scan_boxes(f, 0, end, 0)
    except (OSError, ValueError, OverflowError):
        return DrmInfo(False, "", ext)
    if reason:
        return DrmInfo(True, reason, ext)
    return DrmInfo(False, "", ext)


def is_drm_file(path) -> bool:
    return inspect_drm(path).is_drm


def item_is_drm(item) -> bool:
    """ResultItem 是否为 DRM 行（status == 'drm' 或 detail 标注）"""
    try:
        if getattr(item, 'status', '') == 'drm':
            return True
        detail = getattr(item, 'detail', None) or {}
        return bool(detail.get('drm_reason') or detail.get('drm'))
    except Exception:
        return False


__all__ = [
    "DRM_EXTS", "DRM_CHANNEL_HINT", "DrmInfo", "channel_hint",
    "inspect_drm", "is_drm_file", "item_is_drm",
]