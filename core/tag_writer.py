#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标签写回（v2.2.0 A1，mutagen）

把整理后的 title / artist / album / track / year / 封面写回音频文件。
能力边界：
- 只支持 FLAC / MP3 / M4A / OGG / OPUS；WAV / APE / WMA / 裸 AAC 只读不写
  （进 skipped 并说明原因）；
- 只改元数据块，不重新编码音频流；
- 写前备份（.soniccheck/tag_backups/...）→ 临时副本写入 → 重新打开校验 →
  原子替换；失败时原文件字节不变；
- journal 新增 ACTION_TAG_WRITE，可经「撤销上一批」从备份恢复（恢复前校验
  当前文件仍是本批写入的版本，避免覆盖用户之后的新改动）；
- 写成功后同步刷新 tracks 的缓存键与 meta 标签字段，并清空 content_hash
  四列（下次导出传输清单会重算）。

core 模块保持 Qt-free。
"""

import base64
import hashlib
import os
import re
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from core.fsutil import unique_path
from core.journal import ACTION_TAG_WRITE
from core.library_db import to_rel

WRITABLE_EXTS = {'.flac', '.mp3', '.m4a', '.ogg', '.opus'}
TAG_FIELDS = ('title', 'artist', 'album', 'track', 'year')
FIELD_LABELS = {
    'title': '歌名', 'artist': '歌手', 'album': '专辑',
    'track': '音轨', 'year': '年份', 'cover': '封面',
}
_MAX_COVER_BYTES = 10 * 1024 * 1024
_TRACK_RE = re.compile(r'^\s*(\d+)(?:\s*/\s*(\d+))?\s*$')
_POST_HASH_RE = re.compile(r'post_sha256=([0-9a-f]{64})')
_PNG_MAGIC = b'\x89PNG\r\n\x1a\n'
_JPEG_MAGIC = b'\xff\xd8\xff'


class TagWriteError(Exception):
    """标签读写失败（原因可直接展示给用户）"""


@dataclass
class TagEdit:
    filepath: str
    title: str = ""
    artist: str = ""
    album: str = ""
    track: str = ""
    year: str = ""
    cover: str = ""


@dataclass
class TagSkip:
    path: str
    why: str


@dataclass
class TagWriteOp:
    filepath: str
    rel_path: str
    old: dict
    new: dict
    cover_path: str = ""
    cover_mime: str = ""
    changed: list = field(default_factory=list)
    backup_path: str = ""
    post_sha256: str = ""


# ---------------- 底层读写（mutagen） ----------------

def _open_audio(path: str):
    ext = Path(path).suffix.lower()
    if ext == '.flac':
        from mutagen.flac import FLAC
        return FLAC(path)
    if ext == '.mp3':
        from mutagen.mp3 import MP3
        return MP3(path)
    if ext == '.m4a':
        from mutagen.mp4 import MP4
        return MP4(path)
    if ext == '.ogg':
        from mutagen.oggvorbis import OggVorbis
        return OggVorbis(path)
    if ext == '.opus':
        from mutagen.oggopus import OggOpus
        return OggOpus(path)
    raise TagWriteError(f"不支持写标签的格式: {ext or '(无扩展名)'}")


def _first(tags, key: str) -> str:
    try:
        vals = tags.get(key) or []
    except Exception:
        return ""
    if isinstance(vals, str):
        return vals
    return str(vals[0]) if vals else ""


def _id3_text(tags, key: str) -> str:
    if tags is None:
        return ""
    frames = tags.getall(key)
    if not frames:
        return ""
    try:
        return str(frames[0].text[0])
    except Exception:
        return ""


def _mp4_track(tags) -> str:
    trkn = tags.get('trkn') if tags else None
    if trkn:
        try:
            n, total = trkn[0][0], trkn[0][1]
            return f"{int(n)}/{int(total)}" if total else str(int(n))
        except Exception:
            return ""
    return ""


def read_tags(path: str) -> dict:
    """读取标签字段；返回 title/artist/album/track/year/has_cover。

    不支持/损坏文件抛 TagWriteError。
    """
    p = Path(path)
    if not p.is_file():
        raise TagWriteError("文件不存在")
    ext = p.suffix.lower()
    try:
        audio = _open_audio(str(p))
        tags = audio.tags
    except TagWriteError:
        raise
    except Exception as exc:
        raise TagWriteError(f"读取标签失败: {exc}") from exc

    out = {k: "" for k in TAG_FIELDS}
    out["has_cover"] = False
    try:
        if ext == '.flac':
            for key, fieldname in (('title', 'title'), ('artist', 'artist'),
                                   ('album', 'album'), ('tracknumber', 'track'),
                                   ('date', 'year')):
                out[fieldname] = _first(tags, key)
            out["has_cover"] = bool(audio.pictures)
        elif ext == '.mp3':
            out['title'] = _id3_text(tags, 'TIT2')
            out['artist'] = _id3_text(tags, 'TPE1')
            out['album'] = _id3_text(tags, 'TALB')
            out['track'] = _id3_text(tags, 'TRCK')
            out['year'] = _id3_text(tags, 'TDRC') or _id3_text(tags, 'TYER')
            out["has_cover"] = bool(tags is not None and tags.getall('APIC'))
        elif ext == '.m4a':
            out['title'] = _first(tags, '\xa9nam')
            out['artist'] = _first(tags, '\xa9ART')
            out['album'] = _first(tags, '\xa9alb')
            out['track'] = _mp4_track(tags)
            out['year'] = _first(tags, '\xa9day')
            out["has_cover"] = bool(tags is not None and tags.get('covr'))
        else:  # .ogg / .opus
            for key in ('title', 'artist', 'album', 'tracknumber', 'date'):
                out['track' if key == 'tracknumber'
                    else 'year' if key == 'date' else key] = _first(tags, key)
            out["has_cover"] = bool(tags is not None
                                    and tags.get('metadata_block_picture'))
    except Exception as exc:
        raise TagWriteError(f"解析标签失败: {exc}") from exc
    return {k: str(v).strip() if isinstance(v, str) else v
            for k, v in out.items()}


def _vorbis_set(tags, key: str, value: str) -> None:
    if value:
        tags[key] = [value]
    elif key in tags:
        del tags[key]


def _load_cover(cover_path) -> tuple:
    """读封面字节并判断 MIME；返回 (bytes, mime)。"""
    p = Path(cover_path)
    if not p.is_file():
        raise TagWriteError("封面文件不存在")
    try:
        st = p.stat()
        if st.st_size <= 0:
            raise TagWriteError("封面文件为空")
        if st.st_size > _MAX_COVER_BYTES:
            raise TagWriteError("封面文件超过 10 MB")
        data = p.read_bytes()
    except OSError as exc:
        raise TagWriteError(f"读取封面失败: {exc}") from exc
    if data.startswith(_PNG_MAGIC):
        return data, 'image/png'
    if data.startswith(_JPEG_MAGIC):
        return data, 'image/jpeg'
    ext = p.suffix.lower()
    if ext == '.png':
        return data, 'image/png'
    return data, 'image/jpeg'


def _write_tags(path: str, fields: dict, cover_bytes=None,
                cover_mime: str = "") -> None:
    """在给定文件上直接写标签（由调用方保证 path 是临时副本）"""
    ext = Path(path).suffix.lower()
    try:
        if ext == '.flac':
            audio = _open_audio(path)
            tags = audio.tags
            for key, fname in (('title', 'title'), ('artist', 'artist'),
                               ('album', 'album'),
                               ('tracknumber', 'track'), ('date', 'year')):
                _vorbis_set(tags, key, fields.get(fname, ''))
            if cover_bytes is not None:
                from mutagen.flac import Picture
                pic = Picture()
                pic.data = cover_bytes
                pic.mime = cover_mime or 'image/jpeg'
                pic.type = 3
                pic.desc = 'Cover'
                audio.clear_pictures()
                audio.add_picture(pic)
            audio.save()

        elif ext == '.mp3':
            from mutagen.id3 import APIC, TALB, TDRC, TIT2, TPE1, TRCK
            audio = _open_audio(path)
            if audio.tags is None:
                audio.add_tags()
            tags = audio.tags
            frames = (('TIT2', 'title', TIT2), ('TPE1', 'artist', TPE1),
                      ('TALB', 'album', TALB), ('TRCK', 'track', TRCK),
                      ('TDRC', 'year', TDRC))
            for frame_id, fname, cls in frames:
                tags.delall(frame_id)
                value = fields.get(fname, '')
                if value:
                    tags.add(cls(encoding=3, text=[value]))
            if cover_bytes is not None:
                tags.delall('APIC')
                tags.add(APIC(encoding=3, mime=cover_mime or 'image/jpeg',
                              type=3, desc='Cover', data=cover_bytes))
            audio.save()

        elif ext == '.m4a':
            from mutagen.mp4 import MP4Cover
            audio = _open_audio(path)
            if audio.tags is None:
                audio.add_tags()
            tags = audio.tags
            for key, fname in (('\xa9nam', 'title'), ('\xa9ART', 'artist'),
                               ('\xa9alb', 'album'), ('\xa9day', 'year')):
                value = fields.get(fname, '')
                if value:
                    tags[key] = [value]
                elif key in tags:
                    del tags[key]
            track = fields.get('track', '')
            m = _TRACK_RE.match(track) if track else None
            if track and not m:
                raise TagWriteError(f"音轨号格式非法: {track!r}")
            if m:
                tags['trkn'] = [(int(m.group(1)),
                                 int(m.group(2)) if m.group(2) else 0)]
            elif 'trkn' in tags:
                del tags['trkn']
            if cover_bytes is not None:
                fmt = (MP4Cover.FORMAT_PNG
                       if (cover_mime or '').lower() == 'image/png'
                       else MP4Cover.FORMAT_JPEG)
                tags['covr'] = [MP4Cover(cover_bytes, imageformat=fmt)]
            audio.save()

        else:  # .ogg / .opus
            audio = _open_audio(path)
            tags = audio.tags
            for key, fname in (('title', 'title'), ('artist', 'artist'),
                               ('album', 'album'),
                               ('tracknumber', 'track'), ('date', 'year')):
                _vorbis_set(tags, key, fields.get(fname, ''))
            if cover_bytes is not None:
                from mutagen.flac import Picture
                pic = Picture()
                pic.data = cover_bytes
                pic.mime = cover_mime or 'image/jpeg'
                pic.type = 3
                pic.desc = 'Cover'
                encoded = base64.b64encode(pic.write()).decode('ascii')
                tags['metadata_block_picture'] = [encoded]
            audio.save()
    except TagWriteError:
        raise
    except Exception as exc:
        raise TagWriteError(f"写入标签失败: {exc}") from exc


def _probe_info(path: str):
    """取 (时长秒, 采样率, 声道)；用于确认写标签没有破坏音频流"""
    try:
        from mutagen import File as MutagenFile
        audio = MutagenFile(path)
        if audio is None or audio.info is None:
            return None
        return (float(getattr(audio.info, 'length', 0.0) or 0.0),
                int(getattr(audio.info, 'sample_rate', 0) or 0),
                int(getattr(audio.info, 'channels', 0) or 0))
    except Exception:
        return None


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _normalize_fields(edit: TagEdit) -> dict:
    return {k: str(getattr(edit, k, '') or '').strip() for k in TAG_FIELDS}


# ---------------- 计划与执行 ----------------

def build_write_plan(edits: list, root: str = "") -> tuple:
    """生成标签写回计划，返回 (plan, skipped)。

    edits 元素为 TagEdit 或同名字段 dict。绝不改文件；所有可预见问题进 skipped。
    """
    plan: list = []
    skipped: list = []
    root_str = str(root or '')
    for raw in edits or []:
        try:
            edit = raw if isinstance(raw, TagEdit) else TagEdit(**raw)
        except (TypeError, ValueError) as exc:
            skipped.append(TagSkip("", f"条目格式非法: {exc}"))
            continue
        p = Path(edit.filepath)
        if not p.is_file():
            skipped.append(TagSkip(str(p), "文件不存在"))
            continue
        ext = p.suffix.lower()
        if ext not in WRITABLE_EXTS:
            skipped.append(TagSkip(str(p),
                                   f"不支持写标签的格式: {ext or '(无扩展名)'}"
                                   "（仅 FLAC/MP3/M4A/OGG/OPUS）"))
            continue
        new = _normalize_fields(edit)
        if new['track'] and not _TRACK_RE.match(new['track']):
            skipped.append(TagSkip(str(p), f"音轨号必须是数字或 数字/总数: {new['track']!r}"))
            continue
        cover_path = str(edit.cover or '').strip()
        cover_mime = ""
        if cover_path:
            try:
                _bytes, cover_mime = _load_cover(cover_path)
            except TagWriteError as exc:
                skipped.append(TagSkip(str(p), f"封面不可用: {exc}"))
                continue
        try:
            old = read_tags(str(p))
        except TagWriteError as exc:
            skipped.append(TagSkip(str(p), str(exc)))
            continue
        changed = [k for k in TAG_FIELDS if old.get(k, '') != new[k]]
        if cover_path:
            changed.append('cover')
        if not changed:
            skipped.append(TagSkip(str(p), "标签无变化"))
            continue
        rel = to_rel(root_str, str(p)) if root_str else p.name
        if not rel:
            rel = p.name
        plan.append(TagWriteOp(
            filepath=str(p), rel_path=rel, old=old, new=new,
            cover_path=cover_path, cover_mime=cover_mime, changed=changed))
    return plan, skipped


def _write_one(op: TagWriteOp, cover_bytes=None, cover_mime: str = "") -> None:
    src = Path(op.filepath)
    before = _probe_info(str(src))
    tmp = src.with_name(
        f".{src.stem}.sc_tmp_{uuid.uuid4().hex[:8]}{src.suffix}")
    try:
        shutil.copy2(src, tmp)
        _write_tags(str(tmp), op.new, cover_bytes, cover_mime)
        got = read_tags(str(tmp))
        for k in TAG_FIELDS:
            if got.get(k, '') != op.new.get(k, ''):
                raise TagWriteError(
                    f"写后校验失败 {k}: 读回 {got.get(k, '')!r} != 写入 {op.new.get(k, '')!r}")
        if cover_bytes is not None and not got.get('has_cover'):
            raise TagWriteError("写后校验失败：封面未写入")
        after = _probe_info(str(tmp))
        if before and after:
            if abs(before[0] - after[0]) > 0.05:
                raise TagWriteError(
                    f"写后校验失败：音频时长变化 {before[0]:.3f}s → {after[0]:.3f}s")
            if before[1] != after[1] or before[2] != after[2]:
                raise TagWriteError("写后校验失败：采样率/声道数变化")
        os.replace(tmp, src)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def execute_write_plan(plan: list, backup_root: str) -> list:
    """执行写回计划：逐个备份 → 写临时副本 → 校验 → 原子替换。

    返回 [(op, ok, error)]；单条失败不中断整批，失败项原文件保持不动。
    """
    results: list = []
    root = Path(backup_root)
    for op in plan:
        try:
            cover_bytes, cover_mime = ((None, "") if not op.cover_path
                                       else _load_cover(op.cover_path))
            backup = root / op.rel_path
            if backup.exists():
                backup = unique_path(backup)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(op.filepath, backup)
            op.backup_path = str(backup)
            _write_one(op, cover_bytes, cover_mime)
            op.post_sha256 = _sha256_file(op.filepath)
            results.append((op, True, ""))
        except Exception as exc:
            results.append((op, False, str(exc)))
    return results


def _journal_reason(op: TagWriteOp) -> str:
    labels = "、".join(FIELD_LABELS.get(k, k) for k in op.changed) or "标签"
    return f"写回标签 [{labels}] | post_sha256={op.post_sha256}"


def record_tag_writes(db, batch_id: int, results: list) -> tuple:
    """把写回结果记入 journal，返回 (成功数, 失败数)。db/batch_id 缺失时跳过。"""
    if db is None or not batch_id:
        return (sum(1 for _, ok, _ in results if ok),
                sum(1 for _, ok, _ in results if not ok))
    ok_cnt = fail_cnt = 0
    for op, ok, err in results:
        try:
            db.append_journal(
                batch_id, ACTION_TAG_WRITE, src=op.filepath,
                dst=op.backup_path, reason=_journal_reason(op),
                ok=bool(ok), error=str(err or ""),
                reversible=bool(ok and op.backup_path))
            if ok:
                ok_cnt += 1
            else:
                fail_cnt += 1
        except Exception:
            if ok:
                fail_cnt += 1
    return ok_cnt, fail_cnt


def default_backup_root(root: str, batch_id: int) -> str:
    return str(Path(root) / '.soniccheck' / 'tag_backups'
               / f"batch_{int(batch_id or 0)}")


def refresh_track_cache(db, filepath: str, tags: dict = None) -> bool:
    """写回/撤销后刷新 tracks 缓存键与 meta 标签字段，并清空 content_hash。"""
    if db is None:
        return False
    try:
        rel = to_rel(db.root, filepath)
    except Exception:
        rel = ""
    if not rel:
        return False
    try:
        st = os.stat(filepath)
        from core.incremental import quick_hash
        qh = quick_hash(filepath)
        if tags is None:
            tags = read_tags(filepath)
        return bool(db.refresh_track_after_tag_write(
            rel, int(st.st_size), round(float(st.st_mtime), 6), qh, tags))
    except Exception:
        return False


def parse_post_hash(reason: str) -> str:
    m = _POST_HASH_RE.search(reason or "")
    return m.group(1) if m else ""


def restore_backup(original: str, backup: str) -> None:
    """从备份恢复原文件（写临时副本后原子替换；失败原文件不动）。"""
    orig = Path(original)
    bak = Path(backup)
    if not bak.is_file():
        raise TagWriteError("备份文件不存在")
    if not orig.parent.exists():
        raise TagWriteError("原文件目录不存在")
    tmp = orig.with_name(
        f".{orig.stem}.restore_{uuid.uuid4().hex[:8]}{orig.suffix}")
    try:
        shutil.copy2(bak, tmp)
        os.replace(tmp, orig)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


__all__ = [
    "WRITABLE_EXTS", "TAG_FIELDS", "FIELD_LABELS", "TagWriteError",
    "TagEdit", "TagSkip", "TagWriteOp", "read_tags", "build_write_plan",
    "execute_write_plan", "record_tag_writes", "default_backup_root",
    "refresh_track_cache", "parse_post_hash", "restore_backup",
]