#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 辅助（DEC-013 批 2）：灰区预筛 + 三项能力

省 token 的三道闸（这是这个功能存在的理由）：
1. **本地预筛**（is_grey）：明确的真/假无损本地结案，只有规则拿不准的
   灰区才送 AI——绝大多数样本零 token
2. **紧凑指标行**（metric_line）：每首只送一行结构化指标（约 150~250
   token），不送 PCM、不送整段频谱
3. **批量 + 缓存**：一次送 batch_size 条共享同一段系统提示词；结论写
   ai_cache（绑定文件版本），同一文件永不问第二次

铁律：AI **只建议不执行**。结论是附加信息，不进 DEC-001 冻结口径——
不进判定、不进评分（定位等同 upscale_hint）。用户照旧在待处理队列里
做决定。

core 模块保持 Qt-free。
"""

import base64
import hashlib
import json
import math

from core.ai_client import AIError, extract_json
from models.result_item import STATUS_DONE

VERDICT_FAKE = "fake"
VERDICT_TRUE = "true"
VERDICT_UNCERTAIN = "uncertain"
VALID_VERDICTS = (VERDICT_FAKE, VERDICT_TRUE, VERDICT_UNCERTAIN)

# ---- 灰区判据（本地判定，零 token）----
GREY_UPSCALE = "疑似升频提示命中"
GREY_WEAK_FAKE = "假无损判定但截止较高（高码率有损，痕迹弱）"
GREY_BORDER = "未判假但截止落在边界区且 DR 偏低"

# 高码率有损（320kbps MP3 等）截止常在 20-20.5kHz、断崖微弱——README
# 承认的已知局限，正是 AI 该帮忙看的部分
WEAK_FAKE_CUTOFF = 18000.0
BORDER_CUTOFF_LO, BORDER_CUTOFF_HI = 19000.0, 21000.0
BORDER_DR_MAX = 8.0

_VERDICT_SYSTEM = """你是音频真伪鉴定助手。输入是本地频谱分析引擎给出的结构化指标行。引擎口径：
- 假无损三规则：频谱断崖且 <20kHz；-60dB 截止 <16kHz；24bit 但 DR<4
- 六维评分 0-100（假无损再 -20）
送来的都是引擎拿不准的灰区样本（高码率有损痕迹弱、疑似升频、边界值）。
请对每条给出倾向与理由。严格只输出 JSON，不要任何解释文字：
{"verdicts":[{"id":0,"verdict":"fake|true|uncertain","confidence":0.0-1.0,"reason":"不超过60字"}]}
判据提示：320kbps MP3 截止常在 20-20.5kHz、断崖微弱；老录音/黑胶转制天然高频少但呈渐变衰减。
拿不准就给 uncertain，不要硬猜——你的输出只是建议，不改引擎判定。"""

_NAMING_SYSTEM = """你是音乐文件名规范化助手。输入是本地文件的「当前文件名 + 标签」。
给出规范文件名主干，格式「歌手 - 歌名」（扩展名由程序补，不要带）。
规则：保留原语言（中文歌名不要翻译）；feat./featuring 统一为「feat.」；
繁简保持原样；去掉多余括号、日期、码率后缀（如 [320kbps]、_假无损、_真无损）；
标签缺失时从文件名推断，推断不出就保留原主干。
严格只输出 JSON：{"names":[{"id":0,"name":"规范主干","confidence":0.0-1.0}]}"""

_BRIEF_SYSTEM = """你是曲库整理顾问。输入是本地曲库的统计摘要（不是逐首数据）。
给出可执行的整理行动清单，按性价比排序，每条不超过 80 字。
严格只输出 JSON：
{"actions":[{"title":"短标题","detail":"怎么做","priority":"high|medium|low"}]}"""


# ---------------- 缓存键（绑定输入版本，输入变了自然失效） ----------------
def verdict_cache_key(rel_path: str, size: int, mtime: float) -> str:
    """灰区裁决的缓存键：绑定文件版本，文件变了就重新问"""
    return f"verdict:{rel_path}:{int(size)}:{int(float(mtime))}"


def naming_cache_key(rel_path: str, stem: str) -> str:
    """命名建议的缓存键：文件名或标签变了就重新问"""
    return f"naming:{rel_path}:{stem}"


def brief_cache_key(stats: dict) -> str:
    """整库顾问的缓存键：统计摘要变了就重新问"""
    return "brief:" + json.dumps(stats, sort_keys=True, ensure_ascii=False)


# ---------------- 灰区预筛（本地，零 token） ----------------
def is_grey(item) -> tuple:
    """本地判定「规则给不出结论」的样本。返回 (是否灰区, 原因)。

    明确的样本直接本地结案，不送 AI——这是省 token 的第一道闸。
    """
    detail = getattr(item, "detail", None) or {}
    if detail.get("insufficient"):
        return False, "数据不足（静音/过短），无有效指标"
    cutoffs = detail.get("cutoffs") or {}
    cut = float(cutoffs.get("-60dB", 0) or 0)
    dr = float(detail.get("dr", 0) or 0)
    if detail.get("upscale_hint"):
        return True, GREY_UPSCALE
    if item.is_fake:
        if cut >= WEAK_FAKE_CUTOFF:
            return True, GREY_WEAK_FAKE
        return False, "假无损证据充分（截止明显偏低）"
    if BORDER_CUTOFF_LO <= cut < BORDER_CUTOFF_HI and 0 < dr < BORDER_DR_MAX:
        return True, GREY_BORDER
    return False, "本地结论明确"


def split_grey(items: list) -> tuple:
    """返回 (灰区样本列表, [(item, 原因)])"""
    grey, reasons = [], []
    for item in items:
        if getattr(item, "status", "") != STATUS_DONE:
            continue
        flag, why = is_grey(item)
        if flag:
            grey.append(item)
            reasons.append((item, why))
    return grey, reasons


# ---------------- 紧凑指标行 ----------------
def _fmt_duration(sec) -> str:
    try:
        sec = float(sec or 0)
    except (TypeError, ValueError):
        return "?"
    if sec <= 0:
        return "?"
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def metric_line(item, idx: int = 0) -> str:
    """一行结构化指标（约 150~250 token）——不送 PCM、不送整段频谱"""
    d = getattr(item, "detail", None) or {}
    m = d.get("meta") or {}
    c = d.get("cutoffs") or {}
    cliff = (f"有@{int(float(d.get('cliff_freq', 0) or 0))}Hz"
             if d.get("cliff") else "无")
    parts = [
        f"#{idx}",
        f"格式={m.get('format', '?')} {m.get('sample_rate', 0)}Hz/"
        f"{m.get('bit_depth', 0)}bit {int(m.get('bitrate') or 0)}kbps",
        f"时长={_fmt_duration(m.get('duration'))}",
        f"截止-60dB={int(float(c.get('-60dB', 0) or 0))}Hz",
        f"断崖={cliff}",
        f"DR={float(d.get('dr', 0) or 0):.1f}",
        f"相关={float(d.get('correlation', 0) or 0):.2f}",
        f"峰值={float(d.get('peak', 0) or 0):.1f}dB",
        f"评分={round(float(item.score), 1)}",
        f"本地判定={'假无损' if item.is_fake else '真无损'}",
    ]
    title, artist = m.get("title", ""), m.get("artist", "")
    if title or artist:
        parts.append(f"标签={title}/{artist}")
    parts.append(f"文件名={item.filename}")
    return " | ".join(parts)


# ---------------- 能力一：灰区音质裁决 ----------------
def build_verdict_messages(items: list, reasons: list = None) -> list:
    """构造裁决请求的 messages（系统提示词固定，利于 prompt caching）"""
    lines = []
    for i, item in enumerate(items):
        line = metric_line(item, i)
        if reasons and i < len(reasons):
            line += f" | 灰区原因={reasons[i][1]}"
        lines.append(line)
    return [{"role": "system", "content": _VERDICT_SYSTEM},
            {"role": "user", "content": "\n".join(lines)}]


def parse_verdict_reply(content: str) -> dict:
    """解析裁决回复，返回 {id: {'verdict','confidence','reason'}}。

    结构不对抛 AIError——宁可整批失败也不猜，猜错会污染建议。
    """
    data = extract_json(content)
    out: dict = {}
    for row in (data.get("verdicts") or []):
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        verdict = str(row.get("verdict", "")).strip().lower()
        if verdict not in VALID_VERDICTS:
            verdict = VERDICT_UNCERTAIN
        try:
            conf = float(row.get("confidence", 0))
        except (TypeError, ValueError):
            conf = 0.0
        out[idx] = {
            "verdict": verdict,
            "confidence": max(0.0, min(1.0, conf)),
            "reason": str(row.get("reason", ""))[:120],
        }
    if not out:
        raise AIError("模型回复里没有可用的结论")
    return out


# ---------------- 能力二：文件名/标签规范化 ----------------
def build_naming_messages(items: list) -> list:
    lines = []
    for i, item in enumerate(items):
        m = (getattr(item, "detail", None) or {}).get("meta") or {}
        lines.append(f"#{i} | 文件名={item.stem} | 标签歌名={m.get('title', '')}"
                     f" | 标签歌手={m.get('artist', '')}")
    return [{"role": "system", "content": _NAMING_SYSTEM},
            {"role": "user", "content": "\n".join(lines)}]


def parse_naming_reply(content: str) -> dict:
    """返回 {id: {'name': 规范主干, 'confidence': float}}"""
    data = extract_json(content)
    out: dict = {}
    for row in (data.get("names") or []):
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        try:
            conf = float(row.get("confidence", 0))
        except (TypeError, ValueError):
            conf = 0.0
        out[idx] = {"name": name[:120],
                    "confidence": max(0.0, min(1.0, conf))}
    if not out:
        raise AIError("模型回复里没有可用的命名建议")
    return out


# ---------------- 能力三：整库整理顾问 ----------------
def library_stats(items: list) -> dict:
    """整库统计摘要（几十行以内）——整库顾问只送这个，不送逐首数据"""
    done = [i for i in items if getattr(i, "status", "") == STATUS_DONE]
    total = len(done)
    if not total:
        return {"total": 0}
    scores = sorted(float(i.score) for i in done)
    formats: dict = {}
    fake = hints = insuff = no_tag = 0
    for i in done:
        d = getattr(i, "detail", None) or {}
        m = d.get("meta") or {}
        fmt = m.get("format", "?")
        formats[fmt] = formats.get(fmt, 0) + 1
        fake += 1 if i.is_fake else 0
        hints += 1 if d.get("upscale_hint") else 0
        insuff += 1 if d.get("insufficient") else 0
        no_tag += 1 if not m.get("title") else 0
    return {
        "total": total,
        "fake": fake,
        "fake_pct": round(fake * 100 / total, 1),
        "avg_score": round(sum(scores) / total, 1),
        "score_p10": round(scores[int(len(scores) * 0.1)], 1),
        "score_p50": round(scores[len(scores) // 2], 1),
        "formats": formats,
        "upscale_hints": hints,
        "insufficient": insuff,
        "missing_tags": no_tag,
    }


def build_brief_messages(stats: dict) -> list:
    return [{"role": "system", "content": _BRIEF_SYSTEM},
            {"role": "user",
             "content": json.dumps(stats, ensure_ascii=False, indent=1)}]


def parse_brief_reply(content: str) -> list:
    """返回 [{'title','detail','priority'}]"""
    data = extract_json(content)
    out: list = []
    for row in (data.get("actions") or []):
        if not isinstance(row, dict):
            continue
        title = str(row.get("title", "")).strip()
        if not title:
            continue
        prio = str(row.get("priority", "medium")).strip().lower()
        if prio not in ("high", "medium", "low"):
            prio = "medium"
        out.append({"title": title[:60],
                    "detail": str(row.get("detail", ""))[:200],
                    "priority": prio})
    if not out:
        raise AIError("模型回复里没有可用的行动建议")
    return out


# ====================================================================
# v2.3.0 E：AI 加餐（重复组保留建议 / 自然语言查询 / 多模态灰区裁决）
# 全部只建议不执行，不进判定/评分。
# ====================================================================

_DUPKEEP_SYSTEM = """你是重复音乐文件整理助手。输入是本地音频分析得到的重复组：每组有若干成员（文件名 + 紧凑技术指标行）。请为每组建议保留哪一个文件，依据音质指标（格式、采样率/位深、截止频率、断崖、DR、评分、本地判定）综合判断，优先保留无损/指标更好/更像原始文件的版本。
约束：keep 必须是该组成员输入里出现过的一个文件名（原样照抄，不写路径）；拿不准时 confidence 给低分。
严格只输出 JSON，不要任何解释文字：
{"groups":[{"id":0,"keep":"文件名","confidence":0.0-1.0,"reason":"不超过60字"}]}
你的输出只是建议，不改引擎判定。"""

_QUERY_SYSTEM = """你是音乐曲库筛选条件翻译助手。把用户的一句自然语言查询翻译成结构化筛选条件；不要返回曲目列表，不要编造逐首数据。
可用过滤字段（全部可选）：
- keyword: 字符串，对文件名/歌名/歌手/专辑/格式做不区分大小写子串匹配
- title / artist / album: 字符串子串匹配
- format: 字符串，如 FLAC / MP3 / WAV
- is_fake: true（只假无损）/ false（只真无损）
- min_score / max_score: 0-100 分数范围
- dr_min / dr_max: DR 动态范围范围
- cutoff_min / cutoff_max: -60dB 截止频率范围（Hz）
- duration_min / duration_max: 时长范围（秒）
- upscale_only: true 只筛有疑似升频提示的
- missing_tags: true 只筛缺少歌名或歌手的
- limit: 最多返回条数（正整数，默认 100）
严格只输出 JSON，不要解释文字：
{"filters": {...}, "explain": "不超过40字，说明如何理解"}"""

_MULTIMODAL_EXTRA = (
    "\n本次每个样本附带一张频谱概要 PNG 图（对数频率 20Hz–24kHz，"
    "纵轴 -100..0 dB；黄线为 -60dB 截止，红线为疑似断崖频率）。"
    "请结合指标行与频谱图判断，仍只输出同样结构的 JSON。")


# ---------------- 重复组保留建议 ----------------
def _dup_item_row(item) -> dict:
    """从 ResultItem / 鸭子类型提取参与缓存与消息的稳定技术字段"""
    d = getattr(item, "detail", None) or {}
    m = d.get("meta") or {}
    c = d.get("cutoffs") or {}
    return {
        "filename": str(getattr(item, "filename", "") or ""),
        "format": str(m.get("format", "") or ""),
        "sample_rate": m.get("sample_rate", 0),
        "bit_depth": m.get("bit_depth", 0),
        "bitrate": m.get("bitrate", 0),
        "duration": round(float(m.get("duration", 0) or 0), 2),
        "cutoff_60db": round(float(c.get("-60dB", 0) or 0), 1),
        "cliff": bool(d.get("cliff")),
        "cliff_freq": round(float(d.get("cliff_freq", 0) or 0), 1),
        "dr": round(float(d.get("dr", 0) or 0), 2),
        "correlation": round(float(d.get("correlation", 0) or 0), 3),
        "peak": round(float(d.get("peak", 0) or 0), 2),
        "score": round(float(getattr(item, "score", 0) or 0), 2),
        "is_fake": bool(getattr(item, "is_fake", False)),
        "upscale_hint": str(d.get("upscale_hint", "") or ""),
    }


def _dup_member_line(item) -> str:
    d = getattr(item, "detail", None) or {}
    m = d.get("meta") or {}
    c = d.get("cutoffs") or {}
    cliff = (f"有@{int(float(d.get('cliff_freq', 0) or 0))}Hz"
             if d.get("cliff") else "无")
    return (
        f"  - 文件名={getattr(item, 'filename', '')}"
        f" | 格式={m.get('format', '?')} {m.get('sample_rate', 0)}Hz/"
        f"{m.get('bit_depth', 0)}bit {int(m.get('bitrate') or 0)}kbps"
        f" | 时长={_fmt_duration(m.get('duration'))}"
        f" | 截止-60dB={int(float(c.get('-60dB', 0) or 0))}Hz"
        f" | 断崖={cliff}"
        f" | DR={float(d.get('dr', 0) or 0):.1f}"
        f" | 相关={float(d.get('correlation', 0) or 0):.2f}"
        f" | 峰值={float(d.get('peak', 0) or 0):.1f}dB"
        f" | 评分={round(float(getattr(item, 'score', 0) or 0), 1)}"
        f" | 本地判定={'假无损' if getattr(item, 'is_fake', False) else '真无损'}"
    )


def build_duplicate_messages(groups: list) -> list:
    """重复组保留建议请求（组名 + 成员紧凑技术行，不送逐首全部明细）"""
    lines = []
    for gi, group in enumerate(groups or []):
        label = str(getattr(group, "label", "") or "")
        items = list(getattr(group, "items", None) or [])
        lines.append(f"重复组 #{gi} | 组标签={label} | 成员数={len(items)}")
        for item in items:
            lines.append(_dup_member_line(item))
    return [{"role": "system", "content": _DUPKEEP_SYSTEM},
            {"role": "user", "content": "\n".join(lines)}]


def parse_duplicate_reply(content: str) -> dict:
    """解析保留建议 → {id: {'keep','confidence','reason'}}；结构不对抛 AIError"""
    data = extract_json(content)
    out: dict = {}
    for row in (data.get("groups") or []):
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        keep = str(row.get("keep", "")).strip()
        if not keep:
            continue
        try:
            conf = float(row.get("confidence", 0))
        except (TypeError, ValueError):
            conf = 0.0
        out[idx] = {
            "keep": keep[:260],
            "confidence": max(0.0, min(1.0, conf)),
            "reason": str(row.get("reason", ""))[:120],
        }
    if not out:
        raise AIError("模型回复里没有可用的保留建议")
    return out


def duplicate_signature(group) -> str:
    """单个重复组的稳定签名（成员文件名 + 技术字段，用于缓存失效）"""
    label = str(getattr(group, "label", "") or "")
    items = [_dup_item_row(it) for it in (getattr(group, "items", None) or [])]
    return json.dumps({"label": label, "items": items}, sort_keys=True,
                      ensure_ascii=False)


def dupkeep_cache_key(group_or_groups) -> str:
    """重复组保留建议缓存键：接受单个组或组列表；输入变了自然失效"""
    if (group_or_groups is not None
            and hasattr(group_or_groups, "items")
            and not isinstance(group_or_groups, (list, tuple))):
        groups = [group_or_groups]
    else:
        groups = list(group_or_groups or [])
    payload = [json.loads(duplicate_signature(g)) for g in groups]
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    digest = hashlib.blake2b(raw.encode("utf-8"), digest_size=16).hexdigest()
    return f"dupkeep:{digest}"


# ---------------- 自然语言查询 ----------------
def build_query_messages(query: str, hint: str = None) -> list:
    """只送查询句 + 可选界面提示，绝不送逐首曲目数据"""
    user = f"用户查询：{str(query or '').strip()}"
    if hint:
        user += f"\n补充说明：{str(hint).strip()}"
    return [{"role": "system", "content": _QUERY_SYSTEM},
            {"role": "user", "content": user}]


def _to_bool(value):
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


def _to_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse_query_reply(content: str) -> dict:
    """解析查询翻译回复 → {'filters': {...}, 'explain': str}（类型清洗）"""
    data = extract_json(content)
    if not isinstance(data, dict):
        raise AIError("查询翻译回复不是 JSON 对象")
    raw_filters = data.get("filters")
    if not isinstance(raw_filters, dict):
        raw_filters = {}
    filters: dict = {}
    for key in ("keyword", "title", "artist", "album"):
        if key in raw_filters and raw_filters[key] is not None:
            s = str(raw_filters[key]).strip()
            if s:
                filters[key] = s[:200]
    if raw_filters.get("format") not in (None, ""):
        s = str(raw_filters["format"]).strip().lstrip(".").upper()
        if s:
            filters["format"] = s[:20]
    for key in ("is_fake", "upscale_only", "missing_tags"):
        if key in raw_filters and raw_filters[key] is not None:
            b = _to_bool(raw_filters[key])
            if b is not None:
                filters[key] = b
    bounds = {
        "min_score": (0.0, 100.0),
        "max_score": (0.0, 100.0),
        "dr_min": (0.0, 60.0),
        "dr_max": (0.0, 60.0),
        "cutoff_min": (0.0, 24000.0),
        "cutoff_max": (0.0, 24000.0),
        "duration_min": (0.0, 86400.0),
        "duration_max": (0.0, 86400.0),
    }
    for key, (lo, hi) in bounds.items():
        if key in raw_filters:
            n = _to_number(raw_filters[key])
            if n is not None:
                filters[key] = max(lo, min(hi, n))
    if "limit" in raw_filters:
        n = _to_number(raw_filters["limit"])
        if n is not None and n > 0:
            filters["limit"] = max(1, min(500, int(n)))
    explain = str(data.get("explain", "") or "").strip()[:120]
    return {"filters": filters, "explain": explain}


def query_cache_key(query: str) -> str:
    """自然语言查询缓存键：规范化查询句（去首尾/折叠空白/小写）"""
    norm = " ".join(str(query or "").strip().lower().split())
    digest = hashlib.blake2b(norm.encode("utf-8"), digest_size=16).hexdigest()
    return f"query:{digest}"


def _filter_num(filters: dict, key: str):
    if key not in filters:
        return None
    v = filters.get(key)
    if isinstance(v, bool):
        return None
    return _to_number(v)


def _filter_bool(filters: dict, key: str):
    if key not in filters:
        return None
    return _to_bool(filters.get(key))


def apply_natural_query(items: list, filters: dict) -> list:
    """本地过滤扫描结果（仅 STATUS_DONE；不联网、不改任何对象）"""
    f = filters if isinstance(filters, dict) else {}
    kw = str(f.get("keyword", "") or "").strip().casefold()
    q_title = str(f.get("title", "") or "").strip().casefold()
    q_artist = str(f.get("artist", "") or "").strip().casefold()
    q_album = str(f.get("album", "") or "").strip().casefold()
    q_fmt = str(f.get("format", "") or "").strip().lstrip(".").casefold()
    f_fake = _filter_bool(f, "is_fake")
    f_upscale = _filter_bool(f, "upscale_only")
    f_missing = _filter_bool(f, "missing_tags")
    min_score = _filter_num(f, "min_score")
    max_score = _filter_num(f, "max_score")
    dr_min = _filter_num(f, "dr_min")
    dr_max = _filter_num(f, "dr_max")
    cutoff_min = _filter_num(f, "cutoff_min")
    cutoff_max = _filter_num(f, "cutoff_max")
    dur_min = _filter_num(f, "duration_min")
    dur_max = _filter_num(f, "duration_max")
    limit = 100
    try:
        if "limit" in f and not isinstance(f.get("limit"), bool):
            limit = int(float(f.get("limit")))
    except (TypeError, ValueError):
        limit = 100
    limit = max(1, min(500, limit))

    out = []
    for item in items or []:
        if getattr(item, "status", "") != STATUS_DONE:
            continue
        d = getattr(item, "detail", None) or {}
        m = d.get("meta") or {}
        c = d.get("cutoffs") or {}
        filename = str(getattr(item, "filename", "") or "")
        stem = str(getattr(item, "stem", "") or "")
        filepath = str(getattr(item, "filepath", "") or "")
        title = str(m.get("title", "") or "")
        artist = str(m.get("artist", "") or "")
        album = str(m.get("album", "") or "")
        fmt = str(m.get("format", "") or "").strip().lstrip(".")
        if not fmt and "." in filename:
            fmt = filename.rsplit(".", 1)[-1]
        if kw:
            hay = "\n".join((filename, stem, filepath, title, artist, album,
                             fmt)).casefold()
            if kw not in hay:
                continue
        if q_title and q_title not in title.casefold():
            continue
        if q_artist and q_artist not in artist.casefold():
            continue
        if q_album and q_album not in album.casefold():
            continue
        if q_fmt and q_fmt != fmt.casefold():
            continue
        if f_fake is not None and bool(getattr(item, "is_fake", False)) != f_fake:
            continue
        score = float(getattr(item, "score", 0) or 0)
        if min_score is not None and score < min_score:
            continue
        if max_score is not None and score > max_score:
            continue
        dr = _to_number(d.get("dr", 0)) or 0.0
        if dr_min is not None and dr < dr_min:
            continue
        if dr_max is not None and dr > dr_max:
            continue
        cutoff = _to_number(c.get("-60dB", 0)) or 0.0
        if cutoff_min is not None and cutoff < cutoff_min:
            continue
        if cutoff_max is not None and cutoff > cutoff_max:
            continue
        duration = _to_number(m.get("duration", 0)) or 0.0
        if dur_min is not None and duration < dur_min:
            continue
        if dur_max is not None and duration > dur_max:
            continue
        if f_upscale is True and not d.get("upscale_hint"):
            continue
        if f_missing is True and title.strip() and artist.strip():
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


# ---------------- 多模态灰区裁决（频谱 PNG） ----------------
def build_multimodal_verdict_messages(item, why: str, png_bytes: bytes) -> list:
    """构造图文裁决请求：指标文本 + 频谱 PNG 的 OpenAI 兼容 image_url"""
    text = metric_line(item, 0)
    if why:
        text += f" | 灰区原因={why}"
    data_url = ("data:image/png;base64,"
                + base64.b64encode(bytes(png_bytes or b"")).decode("ascii"))
    return [
        {"role": "system", "content": _VERDICT_SYSTEM + _MULTIMODAL_EXTRA},
        {"role": "user", "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]},
    ]
