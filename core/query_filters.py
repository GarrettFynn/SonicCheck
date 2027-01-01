#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自然语言查询过滤器（v2.5.0，D-06）

从 ai_advisor.apply_natural_query 抽出的纯函数，供「当前扫描结果」与
「跨库只读查询」共用同一套过滤口径，避免两处语义漂移。

口径（与 v2.3.0 apply_natural_query 逐条等价）：
- keyword 匹配 filename / stem / 绝对 filepath / title / artist / album / fmt；
  跨库时仅在 include_library_in_keyword=True 下追加曲库名（单库不追加）；
- format 为空时从文件名后缀兜底；
- upscale_only / missing_tags 只在值为真时过滤；
- is_fake 按布尔筛选；dr / cutoff(-60dB) / duration 从 metrics 取；
- limit 默认 100，clamp 到 1..500；单库入口仍只处理 STATUS_DONE。

core 模块保持 Qt-free、只读、不写库。
"""

import json
import math
import os
from pathlib import Path
from types import SimpleNamespace

from core.verdicts import VERDICT_KEYS, verdict_key
from models.result_item import STATUS_DONE

DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("true", "1", "yes", "y", "是", "真", "假无损"):
            return True
        if s in ("false", "0", "no", "n", "否", "假", "真无损"):
            return False
    return None


def to_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _filter_num(filters: dict, key: str):
    if key not in filters:
        return None
    v = filters.get(key)
    if isinstance(v, bool):
        return None
    return to_number(v)


def _filter_bool(filters: dict, key: str):
    if key not in filters:
        return None
    return to_bool(filters.get(key))


def _safe_float(value, default: float = 0.0) -> float:
    n = to_number(value)
    return n if n is not None else default


def _safe_metrics_dict(value):
    """metrics 允许是 dict 或 JSON 字符串；坏 JSON / 非 dict 返回 None（跳过不猜）"""
    if isinstance(value, dict):
        return value
    if value is None or value == "":
        return {}
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _build_hay(filename: str, stem: str, filepath: str, title: str,
               artist: str, album: str, fmt: str,
               library: str = "") -> str:
    parts = [filename, stem, filepath, title, artist, album, fmt]
    if library:
        parts.append(str(library))
    return "\n".join(str(p or "") for p in parts).casefold()


def _fmt_of(meta: dict, filename: str) -> str:
    fmt = str(meta.get("format", "") or "").strip().lstrip(".")
    if not fmt and "." in filename:
        fmt = filename.rsplit(".", 1)[-1]
    return fmt


def normalize_item(item) -> dict:
    """从 ResultItem 提取统一过滤字段（单库等价用，不追加库名）"""
    d = getattr(item, "detail", None) or {}
    if not isinstance(d, dict):
        d = {}
    m = d.get("meta") or {}
    if not isinstance(m, dict):
        m = {}
    c = d.get("cutoffs") or {}
    if not isinstance(c, dict):
        c = {}
    filename = str(getattr(item, "filename", "") or "")
    stem = str(getattr(item, "stem", "") or "")
    filepath = str(getattr(item, "filepath", "") or "")
    title = str(m.get("title", "") or "")
    artist = str(m.get("artist", "") or "")
    album = str(m.get("album", "") or "")
    fmt = _fmt_of(m, filename)
    hay = _build_hay(filename, stem, filepath, title, artist, album, fmt)
    return {
        "filename": filename,
        "stem": stem,
        "filepath": filepath,
        "path": filepath,
        "title": title,
        "artist": artist,
        "album": album,
        "format": fmt,
        "fmt": fmt,
        "is_fake": bool(getattr(item, "is_fake", False)),
        "verdict_key": verdict_key(item),
        "score": _safe_float(getattr(item, "score", 0)),
        "dr": _safe_float(d.get("dr", 0)),
        "cutoff": _safe_float(c.get("-60dB", 0)),
        "duration": _safe_float(m.get("duration", 0)),
        "upscale_hint": bool(d.get("upscale_hint")),
        "library": "",
        "library_root": "",
        "rel_path": "",
        "_hay": hay,
    }


def normalize_track_row(row: dict, root: str, library: str,
                        include_library_in_keyword: bool = False):
    """从只读 tracks 行 + metrics 提取同一套过滤/展示字段。

    metrics 损坏（非 JSON / 非对象）返回 None，由调用方跳过并计数，
    绝不猜测坏行内容。filepath 使用绝对路径，与单库 haystack 对齐。
    """
    if not isinstance(row, dict):
        return None
    rel_path = str(row.get("rel_path") or "")
    if not rel_path:
        return None
    metrics = _safe_metrics_dict(row.get("metrics", "{}"))
    if metrics is None:
        return None
    meta = metrics.get("meta") or {}
    if not isinstance(meta, dict):
        meta = {}
    cutoffs = metrics.get("cutoffs") or {}
    if not isinstance(cutoffs, dict):
        cutoffs = {}
    raw_reasons = row.get("fake_reasons")
    if raw_reasons is None:
        raw_reasons = metrics.get("fake_reasons")
    if isinstance(raw_reasons, str):
        try:
            raw_reasons = json.loads(raw_reasons)
        except (TypeError, ValueError):
            raw_reasons = []
    reasons = list(raw_reasons) if isinstance(raw_reasons, (list, tuple)) else []
    vkey = verdict_key(SimpleNamespace(
        status=STATUS_DONE,
        is_fake=bool(row.get("is_fake", False)),
        fake_reasons=reasons,
        detail=metrics,
    ))

    norm_rel = rel_path.replace("\\", "/")
    filename = norm_rel.rsplit("/", 1)[-1]
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    root_str = str(root or "")
    try:
        filepath = str(Path(root_str) / rel_path)
    except (TypeError, ValueError):
        filepath = os.path.join(root_str, rel_path)
    title = str(meta.get("title", "") or "")
    artist = str(meta.get("artist", "") or "")
    album = str(meta.get("album", "") or "")
    fmt = _fmt_of(meta, filename)
    lib = str(library or "")
    hay = _build_hay(
        filename, stem, filepath, title, artist, album, fmt,
        library=lib if include_library_in_keyword else "")
    return {
        "filename": filename,
        "stem": stem,
        "filepath": filepath,
        "path": filepath,
        "title": title,
        "artist": artist,
        "album": album,
        "format": fmt,
        "fmt": fmt,
        "is_fake": bool(row.get("is_fake", False)),
        "verdict_key": vkey,
        "score": _safe_float(row.get("score", 0)),
        "dr": _safe_float(metrics.get("dr", 0)),
        "cutoff": _safe_float(cutoffs.get("-60dB", 0)),
        "duration": _safe_float(meta.get("duration", 0)),
        "upscale_hint": bool(metrics.get("upscale_hint")),
        "library": lib,
        "library_root": root_str,
        "rel_path": rel_path,
        "_hay": hay,
    }


def resolve_limit(filters: dict = None, limit=None) -> int:
    """limit 解析：显式 limit 优先；否则取 filters.limit；默认 100，clamp 1..500"""
    if limit is not None:
        try:
            if isinstance(limit, bool):
                raise ValueError
            v = int(float(limit))
        except (TypeError, ValueError):
            v = DEFAULT_LIMIT
        return max(1, min(MAX_LIMIT, v))
    f = filters if isinstance(filters, dict) else {}
    v = DEFAULT_LIMIT
    try:
        if "limit" in f and not isinstance(f.get("limit"), bool):
            v = int(float(f.get("limit")))
    except (TypeError, ValueError):
        v = DEFAULT_LIMIT
    return max(1, min(MAX_LIMIT, v))


def matches(track: dict, filters: dict) -> bool:
    """判断一条统一字段记录是否命中 filters（不含 limit/状态判断）"""
    if not isinstance(track, dict):
        return False
    f = filters if isinstance(filters, dict) else {}
    kw = str(f.get("keyword", "") or "").strip().casefold()
    q_title = str(f.get("title", "") or "").strip().casefold()
    q_artist = str(f.get("artist", "") or "").strip().casefold()
    q_album = str(f.get("album", "") or "").strip().casefold()
    q_fmt = str(f.get("format", "") or "").strip().lstrip(".").casefold()
    f_fake = _filter_bool(f, "is_fake")
    f_upscale = _filter_bool(f, "upscale_only")
    f_missing = _filter_bool(f, "missing_tags")
    raw_vks = f.get("verdict_keys")
    if isinstance(raw_vks, str):
        raw_vks = [raw_vks]
    vkeys = [k for k in raw_vks if k in VERDICT_KEYS] \
        if isinstance(raw_vks, (list, tuple)) else []
    min_score = _filter_num(f, "min_score")
    max_score = _filter_num(f, "max_score")
    dr_min = _filter_num(f, "dr_min")
    dr_max = _filter_num(f, "dr_max")
    cutoff_min = _filter_num(f, "cutoff_min")
    cutoff_max = _filter_num(f, "cutoff_max")
    dur_min = _filter_num(f, "duration_min")
    dur_max = _filter_num(f, "duration_max")

    filename = str(track.get("filename", "") or "")
    stem = str(track.get("stem", "") or "")
    filepath = str(track.get("filepath", track.get("path", "")) or "")
    title = str(track.get("title", "") or "")
    artist = str(track.get("artist", "") or "")
    album = str(track.get("album", "") or "")
    fmt = str(track.get("fmt", track.get("format", "")) or "").strip()
    if not fmt and "." in filename:
        fmt = filename.rsplit(".", 1)[-1]

    hay = track.get("_hay")
    if not isinstance(hay, str):
        hay = _build_hay(
            filename, stem, filepath, title, artist, album, fmt,
            library=str(track.get("library", "") or ""))
    if kw and kw not in hay.casefold():
        return False
    if q_title and q_title not in title.casefold():
        return False
    if q_artist and q_artist not in artist.casefold():
        return False
    if q_album and q_album not in album.casefold():
        return False
    if q_fmt and q_fmt != fmt.casefold():
        return False
    if vkeys:
        tk = str(track.get("verdict_key", "") or "")
        if not tk:
            # 旧数据 / 未带 verdict_key 的统一记录按 is_fake 粗兜底（仅兼容）
            tk = ("fake_side" if bool(track.get("is_fake", False))
                  else "true_side")
        if tk not in vkeys:
            return False
    if f_fake is not None and bool(track.get("is_fake", False)) != f_fake:
        return False
    score = _safe_float(track.get("score", 0))
    if min_score is not None and score < min_score:
        return False
    if max_score is not None and score > max_score:
        return False
    dr = _safe_float(track.get("dr", 0))
    if dr_min is not None and dr < dr_min:
        return False
    if dr_max is not None and dr > dr_max:
        return False
    cutoff = _safe_float(track.get("cutoff", 0))
    if cutoff_min is not None and cutoff < cutoff_min:
        return False
    if cutoff_max is not None and cutoff > cutoff_max:
        return False
    duration = _safe_float(track.get("duration", 0))
    if dur_min is not None and duration < dur_min:
        return False
    if dur_max is not None and duration > dur_max:
        return False
    if f_upscale is True and not track.get("upscale_hint"):
        return False
    if f_missing is True and title.strip() and artist.strip():
        return False
    return True


def apply_filters(tracks: list, filters: dict, limit=None) -> tuple:
    """对统一字段记录列表应用过滤；返回 (hits, truncated)。

    limit 参数只在显式传入时覆盖 filters 内的 limit。命中数超过 limit
    时只返回前 limit 条并置 truncated=True。
    """
    lim = resolve_limit(filters, limit)
    out = []
    truncated = False
    for track in tracks or []:
        if not isinstance(track, dict):
            continue
        if not matches(track, filters):
            continue
        if len(out) < lim:
            out.append(track)
        else:
            truncated = True
            break
    return out, truncated