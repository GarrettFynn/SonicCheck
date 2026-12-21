#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标签写回回归（v2.2.0 A1：mutagen）

覆盖：5 种格式写回往返 / 封面 / 白名单跳过 / 失败不改原文件 /
缓存联动 / journal 撤销恢复与冲突保护。
运行: python tests/test_tag_writer.py
"""

import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import tag_writer
from core.journal import ACTION_TAG_WRITE, build_undo_plan, execute_undo
from core.library_db import LibraryDB
from core.ffmpeg_locator import find_ffmpeg

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


# 1x1 透明 PNG
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lK3VAAAAAElFTkSuQmCC")

FMT_ARGS = {
    '.flac': ['-c:a', 'flac'],
    '.mp3': ['-c:a', 'libmp3lame', '-b:a', '128k'],
    '.m4a': ['-c:a', 'aac', '-b:a', '128k'],
    '.ogg': ['-c:a', 'libvorbis', '-q:a', '3'],
    '.opus': ['-c:a', 'libopus', '-b:a', '64k'],
    '.wav': ['-c:a', 'pcm_s16le'],
}


def make_audio(ffmpeg, folder: Path, name: str) -> Path:
    p = folder / name
    args = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
            '-f', 'lavfi', '-i',
            'anoisesrc=color=pink:duration=1.2:sample_rate=44100:amplitude=0.2',
            *FMT_ARGS[p.suffix.lower()], str(p)]
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise RuntimeError(f"生成样本失败 {name}: {r.stderr[:200]}")
    return p


def main():
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("  - 未找到 ffmpeg，跳过写标签测试")
        return

    tmp = Path(tempfile.mkdtemp(prefix='v22_tag_writer_'))
    media = tmp / 'media'
    media.mkdir()
    cover = tmp / 'cover.png'
    cover.write_bytes(TINY_PNG)

    print("1. 5 种格式写回往返 + 封面")
    made = {}
    for ext in ('.flac', '.mp3', '.m4a', '.ogg', '.opus'):
        made[ext] = make_audio(ffmpeg, media, 'song' + ext)
    edits = []
    for ext, p in made.items():
        edits.append(tag_writer.TagEdit(
            filepath=str(p), title='晴天', artist='周杰伦',
            album='叶惠美', track='3', year='2003',
            cover=str(cover)))
    plan, skipped = tag_writer.build_write_plan(edits, str(tmp))
    check("生成 5 条写回计划", len(plan) == 5 and not skipped,
          f"plan={len(plan)} skip={[(s.path, s.why) for s in skipped]}")
    originals = {ext: p.read_bytes() for ext, p in made.items()}

    results = tag_writer.execute_write_plan(plan, str(tmp / 'backups'))
    check("5 条全部成功", all(ok for _, ok, _ in results),
          str([(Path(op.filepath).name, err) for op, ok, err in results if not ok]))
    for ext, p in made.items():
        tags = tag_writer.read_tags(str(p))
        ok = (tags['title'] == '晴天' and tags['artist'] == '周杰伦'
              and tags['album'] == '叶惠美' and tags['track'] in ('3', '3/0')
              and tags['year'] == '2003' and tags['has_cover'])
        check(f"{ext} 写回后可读回", ok, str(tags))
    check("写后字节发生变化", all(p.read_bytes() != originals[ext]
                                 for ext, p in made.items()))
    check("写前备份均存在", all(Path(op.backup_path).is_file() for op in plan))
    check("post_sha256 已记录",
          all(len(op.post_sha256) == 64 for op in plan))

    print("2. 跳过项：白名单 / 无变化 / 非法音轨 / 缺文件")
    wav = make_audio(ffmpeg, media, 'plain.wav')
    wav_bytes = wav.read_bytes()
    plan2, skipped2 = tag_writer.build_write_plan([
        tag_writer.TagEdit(filepath=str(wav), title='X'),
        tag_writer.TagEdit(filepath=str(made['.flac']), title='晴天',
                           artist='周杰伦', album='叶惠美', track='3',
                           year='2003'),
        tag_writer.TagEdit(filepath=str(made['.flac']), title='Y', track='abc'),
        tag_writer.TagEdit(filepath=str(media / 'missing.flac'), title='Z'),
    ], str(tmp))
    why = [s.why for s in skipped2]
    check("WAV 不支持写标签被跳过", any('不支持写标签的格式' in w for w in why), str(why))
    check("无变化被跳过", any('标签无变化' in w for w in why), str(why))
    check("非法音轨号被跳过", any('音轨号' in w for w in why), str(why))
    check("缺文件被跳过", any('文件不存在' in w for w in why), str(why))
    check("无计划条目", plan2 == [] and len(skipped2) == 4)
    check("跳过时 WAV 字节不变", wav.read_bytes() == wav_bytes)

    print("3. 失败安全：写坏临时副本不污染原文件")
    victim = make_audio(ffmpeg, media, 'victim.flac')
    vbytes = victim.read_bytes()
    vplan, _ = tag_writer.build_write_plan([
        tag_writer.TagEdit(filepath=str(victim), title='新标题')], str(tmp))
    check("生成 1 条失败测试计划", len(vplan) == 1)
    orig_write = tag_writer._write_tags

    def boom(path, fields, cover_bytes=None, cover_mime=""):
        Path(path).write_bytes(b'corrupted-partial')
        raise tag_writer.TagWriteError("模拟写入失败")

    tag_writer._write_tags = boom
    try:
        r3 = tag_writer.execute_write_plan(vplan, str(tmp / 'backups_fail'))
    finally:
        tag_writer._write_tags = orig_write
    check("写入失败返回 ok=False", len(r3) == 1 and not r3[0][1])
    check("失败后原文件字节不变", victim.read_bytes() == vbytes)
    leftovers = list(media.glob('.victim*.sc_tmp_*'))
    check("半截临时文件已清理", not leftovers, str(leftovers))

    print("4. 缓存联动 + journal 撤销恢复")
    lib = tmp / 'lib'
    lib.mkdir()
    song = make_audio(ffmpeg, lib, '曲目.flac')
    orig_bytes = song.read_bytes()
    db = LibraryDB(str(lib)).open()
    try:
        st0 = song.stat()
        db.upsert_track(
            rel_path='曲目.flac', size=st0.st_size,
            mtime=round(st0.st_mtime, 6), quick_hash='oldhash',
            engine_version=1, analyze_seconds=30, is_fake=False,
            insufficient=False, score=80.0, fake_reasons=[],
            metrics={"meta": {"filename": '曲目.flac', "title": '旧标题',
                              "artist": '旧歌手'}},
            spectrum=b'')
        db.set_content_hash('曲目.flac', 'abc123', st0.st_size,
                            st0.st_mtime, 'sha256')
        p4, _ = tag_writer.build_write_plan([
            tag_writer.TagEdit(filepath=str(song), title='新标题',
                               artist='新歌手', album='专辑', track='2',
                               year='2024')], str(lib))
        r4 = tag_writer.execute_write_plan(p4, str(tmp / 'backups_undo'))
        check("缓存测试写入成功", bool(r4 and r4[0][1]))
        op = p4[0]
        bid = db.begin_batch('tag_write', 'test')
        okc, failc = tag_writer.record_tag_writes(db, bid, r4)
        db.end_batch(bid, '写回 1 首')
        check("journal 记账成功 1 失败 0", okc == 1 and failc == 0)
        tag_writer.refresh_track_cache(db, str(song))
        row = db.get_track('曲目.flac')
        st1 = song.stat()
        metrics = json.loads(row['metrics'])
        check("tracks.size/mtime/quick_hash 已刷新",
              row['size'] == st1.st_size and abs(row['mtime'] - st1.st_mtime) < 1e-3
              and row['quick_hash'] != 'oldhash')
        check("tracks.meta 标签字段已更新",
              metrics['meta']['title'] == '新标题'
              and metrics['meta']['artist'] == '新歌手', str(metrics.get('meta')))
        check("content_hash 缓存已清空", db.get_content_hash('曲目.flac') is None)

        plan5, skipped5 = build_undo_plan(db, bid)
        check("撤销计划识别 tag_write 条目",
              len(plan5) == 1 and plan5[0].action == ACTION_TAG_WRITE,
              str(skipped5))
        undo_id = db.begin_batch('undo', 'undo test')
        ok5, fail5, _ = execute_undo(db, bid, undo_id)
        db.end_batch(undo_id, 'undo')
        check("撤销恢复成功", ok5 == 1 and fail5 == 0)
        check("撤销后原文件字节完全恢复", song.read_bytes() == orig_bytes)
        tags_back = tag_writer.read_tags(str(song))
        check("撤销后标签回滚", tags_back['title'] == '' and tags_back['artist'] == '')
        row2 = db.get_track('曲目.flac')
        meta2 = json.loads(row2['metrics'])
        check("撤销后 tracks.meta 同步回滚",
              meta2['meta']['title'] == '', str(meta2.get('meta')))

        # 冲突保护：写回后再改文件 → 撤销应跳过
        p6, _ = tag_writer.build_write_plan([
            tag_writer.TagEdit(filepath=str(song), title='再写一次')], str(lib))
        r6 = tag_writer.execute_write_plan(p6, str(tmp / 'backups_conflict'))
        bid6 = db.begin_batch('tag_write', 'conflict')
        tag_writer.record_tag_writes(db, bid6, r6)
        db.end_batch(bid6, 'x')
        # 用户之后又动过这个文件
        song.write_bytes(song.read_bytes() + b'extra')
        plan7, skipped7 = build_undo_plan(db, bid6)
        check("写后被改动 → 撤销跳过不覆盖",
              not plan7 and any('又被修改' in why for _, why in skipped7),
              str(skipped7))
    finally:
        db.close()

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == "__main__":
    main()