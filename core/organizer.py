#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目录归整 + 歌单 m3u8 导出（v2.2.0 A2，Qt-free）

目录归整：
- 默认模板 `{artist}/{album}/{track2}{title}`（`track2` = `03-` 或空；
  `{artist}` 缺失跳过、`{album}` 缺失用「未知专辑」）；
- 每个路径片段走 `sanitize_filename`，目标 resolve 后必须仍在曲库根内；
- 目标已存在/同名冲突/目标父路径撞已有文件一律跳过，绝不覆盖；
- 同 stem 的 .lrc 跟随音频一起移动；
- 复用 `renamer.RenameOp` / `execute_plan` 与 journal（ACTION_ORGANIZE，可撤销）。

歌单导出：
- `#EXTM3U` + `#EXTINF`，默认相对路径（跨盘时回退绝对路径），统一 `/` 分隔；
- 不覆盖已有文件（`unique_path`）；只收磁盘上仍存在的音频。
"""

import os
import re
import string
from dataclasses import dataclass, field
from pathlib import Path

from core.fsutil import companion_lrc, unique_path
from core.renamer import KIND_AUDIO, KIND_LRC, RenameOp, RenameSkip, execute_plan
from core.tag_renamer import sanitize_filename
from models.result_item import STATUS_DONE

DEFAULT_TEMPLATE = "{artist}/{album}/{track2}{title}"
TEMPLATE_FIELDS = ('artist', 'album', 'title', 'track', 'track2', 'year')
UNKNOWN_ALBUM = "未知专辑"
UNKNOWN_ARTIST = "未知歌手"

_SLASH_SPLIT = re.compile(r'[\\/]+')
_TRACK_NUM = re.compile(r'^\s*(\d+)')
_EXTINF_DUR = re.compile(r'^#EXTINF:\s*([^,]*),(.*)$', re.IGNORECASE)


@dataclass
class OrganizeItem:
    filepath: str
    title: str = ""
    artist: str = ""
    album: str = ""
    track: str = ""
    year: str = ""


@dataclass
class M3U8Result:
    out_path: str
    count: int
    skipped: list = field(default_factory=list)  # [(path, why)]


def validate_template(template: str) -> str:
    """检查模板占位符；返回空串表示合法，否则返回原因。"""
    template = str(template or "").strip()
    if not template:
        return "模板不能为空"
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError as exc:
        return f"模板格式非法: {exc}"
    names = []
    for _literal, field_name, _fmt, _conv in parsed:
        if field_name is None:
            continue
        key = field_name.split('.')[0].split('[')[0].strip()
        if key not in TEMPLATE_FIELDS:
            return f"未知占位符 {{{field_name}}}（可用: " + " ".join(
                f"{{{k}}}" for k in TEMPLATE_FIELDS) + "）"
        names.append(key)
    if not any(field_name for _, field_name, _, _ in parsed):
        return "模板至少包含一个占位符"
    return ""


def _track2(track: str) -> str:
    m = _TRACK_NUM.match(str(track or ''))
    if not m:
        return ""
    n = int(m.group(1))
    return f"{n:02d}-" if n > 0 else ""


def _extract_fields(raw) -> tuple:
    """从 ResultItem / OrganizeItem / dict 提取 (filepath, fields)"""
    if isinstance(raw, (str, Path)):
        return str(raw), {k: "" for k in ('title', 'artist', 'album', 'track', 'year')}
    if isinstance(raw, dict):
        fp = str(raw.get('filepath') or raw.get('path') or '')
        src = raw.get('meta') if isinstance(raw.get('meta'), dict) else raw
        fields = {k: str(src.get(k, '') or '').strip()
                  for k in ('title', 'artist', 'album', 'track', 'year')}
        return fp, fields
    fp = str(getattr(raw, 'filepath', '') or '')
    detail = getattr(raw, 'detail', None)
    meta = detail.get('meta', {}) if isinstance(detail, dict) else {}
    fields = {}
    for k in ('title', 'artist', 'album', 'track', 'year'):
        v = ''
        if isinstance(meta, dict):
            v = meta.get(k, '') or ''
        if not v and isinstance(detail, dict):
            v = detail.get(k, '') or ''
        if not v:
            v = getattr(raw, k, '') or ''
        fields[k] = str(v).strip()
    return fp, fields


def _read_more_tags(filepath: str, fields: dict) -> dict:
    """meta 缺专辑/音轨/年份时，从文件标签补全（读失败静默忽略）"""
    if fields.get('album') and fields.get('track') and fields.get('year'):
        return fields
    try:
        from core.tag_writer import read_tags
        tags = read_tags(filepath)
    except Exception:
        return fields
    for k in ('title', 'artist', 'album', 'track', 'year'):
        if not fields.get(k) and tags.get(k):
            fields[k] = str(tags[k]).strip()
    return fields


def _within_root(target: Path, root: Path) -> bool:
    try:
        target.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def _parent_conflict(target: Path, root: Path) -> bool:
    """目标父路径上已有同名文件（不是目录）→ 无法创建目录"""
    cur = target.parent
    root_res = root.resolve()
    while True:
        try:
            cur_res = cur.resolve()
        except OSError:
            return False
        if cur_res == root_res:
            return False
        if cur.exists() and not cur.is_dir():
            return True
        if not cur.exists():
            nxt = cur.parent
            if nxt == cur:
                return False
            cur = nxt
            continue
        # 已存在且是目录：继续往上无意义，冲突只会发生在不存在段
        return False


def build_organize_plan(items: list, root: str,
                        template: str = DEFAULT_TEMPLATE) -> tuple:
    """生成目录归整计划，返回 (plan, skipped)。

    plan 元素为 RenameOp(old_path, new_path, kind, reason="目录归整")；
    skipped 元素为 RenameSkip(path, why)。绝不改文件。
    """
    root_str = str(root or '').strip()
    if not root_str:
        raise ValueError("缺少曲库根目录")
    root_path = Path(root_str)
    err = validate_template(template)
    if err:
        raise ValueError(err)

    template = str(template).strip().replace('\\', '/')
    segments_tpl = [s for s in template.split('/') if s != '']

    plan: list = []
    skipped: list = []
    planned_targets = set()

    for raw in sorted(items or [], key=lambda r: _extract_fields(r)[0]):
        fp, fields = _extract_fields(raw)
        if not fp:
            skipped.append(RenameSkip("", "条目缺少文件路径"))
            continue
        if hasattr(raw, 'status') and getattr(raw, 'status') != STATUS_DONE:
            skipped.append(RenameSkip(fp, "未分析完成，跳过"))
            continue
        old = Path(fp)
        if not old.is_file():
            skipped.append(RenameSkip(fp, "文件不存在"))
            continue
        if not _within_root(old, root_path):
            skipped.append(RenameSkip(fp, "不在曲库根目录内，跳过"))
            continue
        fields = _read_more_tags(fp, fields)
        if not fields.get('artist'):
            skipped.append(RenameSkip(fp, "缺少歌手标签"))
            continue
        if not fields.get('title'):
            fields['title'] = old.stem
        if not fields.get('album'):
            fields['album'] = UNKNOWN_ALBUM
        ctx = dict(fields)
        ctx['track2'] = _track2(fields.get('track', ''))

        try:
            rendered = []
            for seg_tpl in segments_tpl:
                seg = seg_tpl.format(**ctx)
                seg = sanitize_filename(seg)
                if not seg:
                    raise ValueError("模板片段净化后为空")
                rendered.append(seg)
        except (ValueError, KeyError, IndexError) as exc:
            skipped.append(RenameSkip(fp, f"模板渲染失败: {exc}"))
            continue
        if not rendered:
            skipped.append(RenameSkip(fp, "目标路径为空"))
            continue

        target = root_path.joinpath(*rendered[:-1], rendered[-1] + old.suffix)
        if not _within_root(target, root_path):
            skipped.append(RenameSkip(fp, "目标路径越出曲库根目录"))
            continue
        if str(target).lower() == str(old).lower():
            skipped.append(RenameSkip(fp, "已在目标路径，无需归整"))
            continue
        new_key = str(target).lower()
        if target.exists() or new_key in planned_targets:
            skipped.append(RenameSkip(fp, f"目标已存在: {target.name}"))
            continue
        if _parent_conflict(target, root_path):
            skipped.append(RenameSkip(fp, f"目标父路径与已有文件冲突: {target.name}"))
            continue
        planned_targets.add(new_key)
        plan.append(RenameOp(str(old), str(target), KIND_AUDIO, "目录归整"))

        lrc_old = companion_lrc(old)
        if lrc_old is not None:
            lrc_new = target.with_suffix('.lrc')
            lrc_key = str(lrc_new).lower()
            if lrc_new.exists() or lrc_key in planned_targets:
                skipped.append(RenameSkip(str(lrc_old),
                                          f"目标已存在: {lrc_new.name}"))
            else:
                planned_targets.add(lrc_key)
                plan.append(RenameOp(str(lrc_old), str(lrc_new),
                                     KIND_LRC, "目录归整"))
    return plan, skipped


def execute_organize_plan(plan: list) -> list:
    """执行归整计划（自动建目标目录；不覆盖）；返回 [(op, ok, error)]"""
    return execute_plan(plan)


# ---------------- m3u8 导出 ----------------

def _item_play_info(raw) -> tuple:
    """从条目取 (filepath, duration, artist, title)"""
    if isinstance(raw, (str, Path)):
        p = Path(raw)
        return str(p), 0, "", p.stem
    if isinstance(raw, dict):
        fp = str(raw.get('filepath') or raw.get('path') or '')
        meta = raw.get('meta') if isinstance(raw.get('meta'), dict) else {}
        dur = raw.get('duration', meta.get('duration', 0)) or 0
        artist = raw.get('artist') or meta.get('artist', '') or ''
        title = raw.get('title') or meta.get('title', '') or ''
        return fp, dur, str(artist).strip(), str(title).strip()
    fp = str(getattr(raw, 'filepath', '') or '')
    detail = getattr(raw, 'detail', None)
    meta = detail.get('meta', {}) if isinstance(detail, dict) else {}
    dur = getattr(raw, 'duration', 0) or meta.get('duration', 0) or 0
    artist = (meta.get('artist', '') if isinstance(meta, dict) else '') or ''
    title = (meta.get('title', '') if isinstance(meta, dict) else '') or ''
    if not artist or not title:
        try:
            from core.tag_writer import read_tags
            tags = read_tags(fp)
            artist = artist or tags.get('artist', '')
            title = title or tags.get('title', '')
        except Exception:
            pass
    if not title:
        title = Path(fp).stem
    return fp, dur, str(artist).strip(), str(title).strip()


def _safe_duration(dur, filepath: str) -> int:
    try:
        val = float(dur)
        if val > 0:
            return int(round(val))
    except (TypeError, ValueError):
        pass
    try:
        from core.tag_writer import _probe_info
        info = _probe_info(filepath)
        if info and info[0] > 0:
            return int(round(info[0]))
    except Exception:
        pass
    return -1


def export_m3u8(items: list, out_path: str,
                prefer_relative: bool = True) -> M3U8Result:
    """导出 m3u8 歌单：不覆盖已有文件（自动加 (n)）；只收已存在音频。"""
    from core.analyzer import AUDIO_EXTS
    out = Path(str(out_path))
    if out.suffix.lower() != '.m3u8':
        out = out.with_suffix('.m3u8')
    skipped = []
    entries = []
    seen = set()
    for raw in items or []:
        fp, dur, artist, title = _item_play_info(raw)
        if not fp:
            skipped.append((str(fp), "条目缺少文件路径"))
            continue
        p = Path(fp)
        if not p.is_file():
            skipped.append((fp, "文件不存在"))
            continue
        if p.suffix.lower() not in AUDIO_EXTS:
            skipped.append((fp, "不是支持的音频格式"))
            continue
        key = str(p.resolve()).lower()
        if key in seen:
            skipped.append((fp, "重复条目"))
            continue
        seen.add(key)
        entries.append((p, _safe_duration(dur, str(p)), artist, title))
    if not entries:
        return M3U8Result(out_path="", count=0, skipped=skipped)

    final_out = unique_path(out)
    try:
        final_out.parent.mkdir(parents=True, exist_ok=True)
        out_dir = final_out.parent
        lines = ["#EXTM3U"]
        for p, dur, artist, title in entries:
            display = f"{artist} - {title}" if artist else title
            lines.append(f"#EXTINF:{dur},{display}")
            target = None
            if prefer_relative:
                try:
                    target = os.path.relpath(str(p.resolve()),
                                            str(out_dir.resolve()))
                except ValueError:
                    target = None
            if target is None:
                target = str(p.resolve())
            lines.append(target.replace('\\', '/'))
        text = "\n".join(lines) + "\n"
        # 不覆盖红线：unique_path 之后仍用独占创建兜底
        try:
            with open(final_out, 'x', encoding='utf-8', newline='\n') as f:
                f.write(text)
        except FileExistsError:
            final_out = unique_path(final_out)
            with open(final_out, 'x', encoding='utf-8', newline='\n') as f:
                f.write(text)
    except OSError as exc:
        return M3U8Result(out_path="", count=0,
                          skipped=skipped + [(str(final_out), str(exc))])
    return M3U8Result(out_path=str(final_out), count=len(entries),
                      skipped=skipped)


def parse_m3u8(path: str) -> dict:
    """解析导出/外部 m3u8（测试与自检用）：返回 {'entries': [(dur, title, target)]}"""
    out = []
    dur, title = -1, ""
    with open(path, 'r', encoding='utf-8-sig') as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            if s.upper().startswith('#EXTINF:'):
                m = _EXTINF_DUR.match(s)
                if m:
                    try:
                        dur = int(float(m.group(1).strip()))
                    except ValueError:
                        dur = -1
                    title = m.group(2).strip()
                continue
            if s.startswith('#'):
                continue
            out.append((dur, title, s))
            dur, title = -1, ""
    return {'entries': out}


__all__ = [
    "DEFAULT_TEMPLATE", "TEMPLATE_FIELDS", "UNKNOWN_ALBUM", "UNKNOWN_ARTIST",
    "OrganizeItem", "M3U8Result", "validate_template", "build_organize_plan",
    "execute_organize_plan", "export_m3u8", "parse_m3u8",
]