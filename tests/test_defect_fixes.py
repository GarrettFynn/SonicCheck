#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批 4 缺陷清理回归（v2.0.2 遗留缺陷 D1~D4）

运行: python tests/test_defect_fixes.py
覆盖（随各修复步骤逐步加入本套件）:
1. D2 companion_lrc：剥质量标记配歌词 / 精确同名优先 / 反向场景
2. D2 调用方护栏：renamer / tag_renamer / deduper / playlist 四条链
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import deduper, fsutil, playlist, renamer, tag_renamer
from models.result_item import STATUS_DONE, ResultItem

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    # assert 化（C4）：失败立即带栈中断而非跑完打印汇总
    assert cond, f"{name} {extra}"


def make_item(folder: Path, name: str, score=80.0, is_fake=False,
              title="", artist="") -> ResultItem:
    """在 folder 里建真实音频占位文件，并返回对应 ResultItem"""
    fp = folder / name
    fp.write_bytes(b'audio')
    return ResultItem(
        filename=name, stem=fp.stem, filepath=str(fp),
        score=score, is_fake=is_fake, status=STATUS_DONE,
        detail={
            'filepath': str(fp),
            'meta': {'filename': name, 'title': title, 'artist': artist,
                     'duration': 200.0, 'format': 'FLAC'},
            'cutoffs': {'-40dB': 21000.0, '-60dB': 21000.0,
                        '-80dB': 21000.0},
            'dr': 9.0, 'correlation': 0.5,
            'fake_lossless': is_fake, 'fake_reasons': [], 'score': score,
        })


# ══════════════════════════════════════════════════════════════════
# D2：lrc 半改名（根因 companion_lrc）
# ══════════════════════════════════════════════════════════════════

def test_d2_companion_lrc():
    print("1. D2 companion_lrc：质量标记歌词配对")
    tmp = Path(tempfile.mkdtemp(prefix='d2_lrc_'))

    # 1a 音频带 _真无损、歌词不带 → 能配上
    d = tmp / 'a'
    d.mkdir()
    audio = d / '歌_真无损.flac'
    audio.write_bytes(b'a')
    lrc = d / '歌.lrc'
    lrc.write_text('lyric', encoding='utf-8')
    check('剥质量标记找到歌词', fsutil.companion_lrc(audio) == lrc)

    # 1b 精确同名优先：两个 lrc 都在 → 只认精确那个
    d2 = tmp / 'b'
    d2.mkdir()
    a2 = d2 / '歌_真无损.flac'
    a2.write_bytes(b'a')
    exact = d2 / '歌_真无损.lrc'
    exact.write_text('exact', encoding='utf-8')
    (d2 / '歌.lrc').write_text('base', encoding='utf-8')
    check('精确同名优先于剥离后同名', fsutil.companion_lrc(a2) == exact)

    # 1c 反向：音频不带标记、歌词带标记
    d3 = tmp / 'c'
    d3.mkdir()
    a3 = d3 / '歌.flac'
    a3.write_bytes(b'a')
    marked = d3 / '歌_真无损.lrc'
    marked.write_text('x', encoding='utf-8')
    check('反向：无标记音频配带标记歌词', fsutil.companion_lrc(a3) == marked)

    # 1d 无对应歌词 → None（邻近的别的歌词不算）
    d4 = tmp / 'd'
    d4.mkdir()
    a4 = d4 / '歌_真无损.flac'
    a4.write_bytes(b'a')
    (d4 / '别的歌.lrc').write_text('x', encoding='utf-8')
    check('无对应歌词返回 None', fsutil.companion_lrc(a4) is None)


def test_d2_callers():
    print("2. D2 四个调用方护栏 + 带标记歌词跟随")
    tmp = Path(tempfile.mkdtemp(prefix='d2_callers_'))

    # 2a renamer：精确同名（回归护栏）
    d = tmp / 'ren1'
    d.mkdir()
    a = make_item(d, '晴天 - 周杰伦.flac', is_fake=False)
    (d / '晴天 - 周杰伦.lrc').write_text('lyric', encoding='utf-8')
    plan, _ = renamer.build_rename_plan([a])
    names = {Path(op.new_path).name for op in plan}
    check('回归·renamer 精确同名 lrc 跟随',
          names == {'晴天 - 周杰伦_真无损.flac',
                    '晴天 - 周杰伦_真无损.lrc'}, str(names))

    # 2a+ 缺陷场景：音频带标记、歌词不带 → 歌词要跟着改名
    d = tmp / 'ren2'
    d.mkdir()
    b = make_item(d, '歌_假无损.flac', is_fake=False)
    (d / '歌.lrc').write_text('lyric', encoding='utf-8')
    plan2, _ = renamer.build_rename_plan([b])
    by_kind = {op.kind: op for op in plan2}
    check('D2·renamer 带标记音频的歌词跟随改名',
          'lrc' in by_kind
          and Path(by_kind['lrc'].new_path).name == '歌_真无损.lrc',
          str([Path(op.new_path).name for op in plan2]))

    # 2b tag_renamer：精确同名（回归护栏）
    d = tmp / 'tag1'
    d.mkdir()
    t = make_item(d, 'track01.flac', title='晴天', artist='周杰伦')
    (d / 'track01.lrc').write_text('x', encoding='utf-8')
    plan3, _ = tag_renamer.build_tag_rename_plan([t])
    names3 = {Path(op.new_path).name for op in plan3}
    check('回归·tag_renamer 精确同名 lrc 跟随',
          names3 == {'晴天-周杰伦.flac', '晴天-周杰伦.lrc'}, str(names3))

    # 2b+ 缺陷场景：track01_真无损.flac + track01.lrc
    d = tmp / 'tag2'
    d.mkdir()
    t2 = make_item(d, 'track01_真无损.flac', title='晴天', artist='周杰伦')
    (d / 'track01.lrc').write_text('x', encoding='utf-8')
    plan4, _ = tag_renamer.build_tag_rename_plan([t2])
    names4 = {Path(op.new_path).name for op in plan4}
    check('D2·tag_renamer 带标记音频的歌词跟随',
          '晴天-周杰伦_真无损.lrc' in names4, str(names4))

    # 2c deduper：精确同名（回归护栏）
    d = tmp / 'dedup1'
    d.mkdir()
    keep = make_item(d, 'song.flac', score=95.0, title='Song',
                     artist='Singer')
    dup = make_item(d, 'song_假无损.flac', score=60.0, title='Song',
                    artist='Singer')
    (d / 'song_假无损.lrc').write_text('x', encoding='utf-8')
    groups = deduper.find_duplicate_groups([keep, dup])
    plan5, _ = deduper.build_clear_plan(groups, str(d))
    names5 = {Path(op.old_path).name for op in plan5}
    check('回归·deduper 精确同名 lrc 进清除计划',
          {'song_假无损.flac', 'song_假无损.lrc'} <= names5, str(names5))

    # 2c+ 缺陷场景：song_假无损.flac + song.lrc → 歌词跟去 _待清除
    d = tmp / 'dedup2'
    d.mkdir()
    keep2 = make_item(d, 'song.flac', score=95.0, title='Song',
                      artist='Singer')
    dup2 = make_item(d, 'song_假无损.flac', score=60.0, title='Song',
                     artist='Singer')
    (d / 'song.lrc').write_text('x', encoding='utf-8')
    groups2 = deduper.find_duplicate_groups([keep2, dup2])
    plan6, _ = deduper.build_clear_plan(groups2, str(d))
    names6 = {Path(op.old_path).name for op in plan6}
    check('D2·deduper 带标记音频的歌词跟去 _待清除',
          'song.lrc' in names6, str(names6))

    # 2d playlist：精确同名（回归护栏）
    d = tmp / 'pl1'
    d.mkdir()
    it = make_item(d, '晴天.flac')
    (d / '晴天.lrc').write_text('x', encoding='utf-8')
    mr = playlist.MatchResult()
    mr.matched = [(playlist.PlaylistEntry('晴天', ''), it)]
    copied, failed, _ = playlist.copy_matched(mr.matched, str(d), '歌单A')
    names7 = sorted(Path(c[1]).name for c in copied)
    check('回归·playlist 精确同名 lrc 一同复制',
          names7 == ['晴天.flac', '晴天.lrc'], str(names7))

    # 2d+ 缺陷场景：晴天_真无损.flac + 晴天.lrc → 歌词一同复制
    d = tmp / 'pl2'
    d.mkdir()
    it2 = make_item(d, '晴天_真无损.flac')
    (d / '晴天.lrc').write_text('x', encoding='utf-8')
    mr = playlist.MatchResult()
    mr.matched = [(playlist.PlaylistEntry('晴天', ''), it2)]
    copied2, failed2, _ = playlist.copy_matched(mr.matched, str(d), '歌单B')
    names8 = sorted(Path(c[1]).name for c in copied2)
    check('D2·playlist 带标记音频的歌词一同复制',
          '晴天.lrc' in names8, str(names8))


def main():
    test_d2_companion_lrc()
    test_d2_callers()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
        sys.exit(1)


if __name__ == '__main__':
    main()