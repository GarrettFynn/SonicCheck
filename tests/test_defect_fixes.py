#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批 4 缺陷清理回归（v2.0.2 遗留缺陷 D1~D4）

运行: python tests/test_defect_fixes.py
覆盖（随各修复步骤逐步加入本套件）:
1. D2 companion_lrc：剥质量标记配歌词 / 精确同名优先 / 反向场景
2. D2 调用方护栏：renamer / tag_renamer / deduper / playlist 四条链
3. D3 match_entries：歌手校验 / 词边界 token / 歧义入 unmatched / 具体度优先
4. D1 sweep_unlock_temp_dir：只删 unlock_ 前缀临时文件 + 开跑前触发
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import deduper, fsutil, playlist, renamer, tag_renamer
from core import unlock as U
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


# ══════════════════════════════════════════════════════════════════
# D3：歌单「包含」匹配过松
# ══════════════════════════════════════════════════════════════════

def test_d3_playlist_match():
    print("3. D3 match_entries：歌手校验 / 词边界 / 歧义")
    tmp = Path(tempfile.mkdtemp(prefix='d3_match_'))
    E = playlist.PlaylistEntry

    # 3a 「光年之外」→ 光年之外-邓紫棋.flac（无标签，歌手在文件名）
    d = tmp / 'a'
    d.mkdir()
    m = make_item(d, '光年之外-邓紫棋.flac')
    mr = playlist.match_entries([m], [E('光年之外', '邓紫棋')])
    check('带歌手文件名命中', len(mr.matched) == 1
          and mr.matched[0][1] is m)
    mr = playlist.match_entries([m], [E('光年之外', '')])
    check('无歌手条目也命中', len(mr.matched) == 1)

    # 3b 词边界：不做整串子串匹配
    d = tmp / 'b'
    d.mkdir()
    m = make_item(d, '光年之外.flac')
    mr = playlist.match_entries([m], [E('光年', '')])
    check('「光年」不匹配 光年之外.flac',
          not mr.matched and len(mr.unmatched) == 1)
    d = tmp / 'b2'
    d.mkdir()
    m = make_item(d, '歌曲集.flac')
    mr = playlist.match_entries([m], [E('歌', '')])
    check('「歌」不匹配 歌曲集.flac', not mr.matched)

    # 3c 同名不同歌手：A 歌手的歌不配给 B 歌手
    d = tmp / 'c1'
    d.mkdir()
    m_tag = make_item(d, '任意文件名.flac', title='夜空中最亮的星',
                      artist='歌手A')
    mr = playlist.match_entries([m_tag], [E('夜空中最亮的星', '歌手B')])
    check('同名不同歌手（标签）进 unmatched', not mr.matched)
    mr = playlist.match_entries([m_tag], [E('夜空中最亮的星', '歌手A')])
    check('同名同歌手（标签）命中', len(mr.matched) == 1)

    d = tmp / 'c2'
    d.mkdir()
    m_fn = make_item(d, '夜空中最亮的星-歌手A.flac')
    mr = playlist.match_entries([m_fn], [E('夜空中最亮的星', '歌手B')])
    check('同名不同歌手（文件名）进 unmatched', not mr.matched)
    mr = playlist.match_entries([m_fn], [E('夜空中最亮的星', '歌手A')])
    check('同名同歌手（文件名）命中', len(mr.matched) == 1)

    # 3d 歧义：两个同分候选 → unmatched（宁漏勿错，不猜）
    d1 = tmp / 'd1'
    d1.mkdir()
    d2 = tmp / 'd2'
    d2.mkdir()
    x1 = make_item(d1, '晴天-周杰伦.flac')
    x2 = make_item(d2, '晴天-周杰伦.flac')
    mr = playlist.match_entries([x1, x2], [E('晴天', '周杰伦')])
    check('两个同分候选 → unmatched',
          not mr.matched and len(mr.unmatched) == 1)

    # 3e 具体度：标签精确 > token 全等，且与索引顺序无关
    d = tmp / 'e'
    d.mkdir()
    tag_exact = make_item(d, 'zz1.flac', title='晴天', artist='周杰伦')
    name_only = make_item(d, '晴天-周杰伦.flac')
    mr = playlist.match_entries([name_only, tag_exact],
                                [E('晴天', '周杰伦')])
    check('标签精确 > token 全等（一）',
          len(mr.matched) == 1 and mr.matched[0][1] is tag_exact)
    mr = playlist.match_entries([tag_exact, name_only],
                                [E('晴天', '周杰伦')])
    check('标签精确 > token 全等（二）',
          len(mr.matched) == 1 and mr.matched[0][1] is tag_exact)

    # 3f 条目有歌手但候选查不到歌手 → 文件名级不认（宁漏勿错）；
    #    标签歌名精确级沿用旧口径（候选没打歌手标签时放行，保匹配量）
    d = tmp / 'f'
    d.mkdir()
    lone = make_item(d, '晴天.flac')
    mr = playlist.match_entries([lone], [E('晴天', '周杰伦')])
    check('条目有歌手、候选无歌手信息 → 文件名级不认', not mr.matched)
    mr = playlist.match_entries([lone], [E('晴天', '')])
    check('条目无歌手时仍可命中', len(mr.matched) == 1)
    tag_only = make_item(d, 'zz.foo', title='晴天', artist='')
    mr = playlist.match_entries([tag_only], [E('晴天', '周杰伦')])
    check('标签歌名精确级：候选没打歌手标签时照旧命中',
          len(mr.matched) == 1 and mr.matched[0][1] is tag_only)

    # 3g 英文多词歌名：token 边界包含仍能命中
    d = tmp / 'g'
    d.mkdir()
    en = make_item(d, 'Someone Like You-Adele.flac')
    mr = playlist.match_entries([en], [E('Someone Like You', 'Adele')])
    check('英文多词歌名命中', len(mr.matched) == 1)


# ══════════════════════════════════════════════════════════════════
# D1：解锁临时文件崩溃残留
# ══════════════════════════════════════════════════════════════════

def test_d1_sweep_unlock_temp():
    print("4. D1 sweep_unlock_temp_dir：只删自己的临时前缀")
    d = Path(tempfile.mkdtemp(prefix='d1_sweep_'))
    (d / 'unlock_abc123.bin').write_bytes(b'x')
    (d / 'unlock_meta_abc.txt').write_text('m', encoding='utf-8')
    (d / 'unlock_cover_abc.jpg').write_bytes(b'j')
    (d / 'unlock_abc123.flac').write_bytes(b'f')  # 已换成正确扩展名的中间件
    user1 = d / '我的歌.flac'
    user1.write_bytes(b'u')
    user2 = d / '歌名.lrc'
    user2.write_text('l', encoding='utf-8')
    user3 = d / 'unlock'  # 没有下划线，不是临时文件
    user3.write_bytes(b'n')

    n = U.sweep_unlock_temp_dir(str(d))
    check('清理计数为 4', n == 4, str(n))
    left = sorted(p.name for p in d.iterdir())
    check('只剩用户文件',
          left == sorted(['我的歌.flac', '歌名.lrc', 'unlock']), str(left))
    check('重复清理返回 0', U.sweep_unlock_temp_dir(str(d)) == 0)
    check('目录不存在也不抛',
          U.sweep_unlock_temp_dir(str(d / '不存在的目录')) == 0)


def test_d1_dialog_start_sweeps():
    """开跑前（UnlockDialog._on_start）清一次输出目录里的历史残留"""
    print("4b. D1 解锁对话框开跑前触发清理")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])

    from core import qqmusic_key as _Q
    orig_store = _Q.STORE_PATH
    _Q.STORE_PATH = Path(tempfile.mkdtemp(prefix='d1_store_')) / 'ekeys.json'
    try:
        from widgets.unlock_dialog import UnlockDialog
        d = Path(tempfile.mkdtemp(prefix='d1_dialog_'))
        (d / 'unlock_x.bin').write_bytes(b'x')
        (d / '我的歌.flac').write_bytes(b'k')
        dlg = UnlockDialog(default_out=str(d))

        class _FakePool:
            def __init__(self):
                self.started = []

            def start(self, worker):
                self.started.append(worker)

        fake_pool = _FakePool()
        dlg._pool = fake_pool
        dlg._files = [str(d / '不存在.mflac')]
        dlg._on_start()
        app.processEvents()
        check('开跑前删掉 unlock_x.bin', not (d / 'unlock_x.bin').exists())
        check('用户文件未被碰', (d / '我的歌.flac').is_file())
        check('worker 已交给线程池', len(fake_pool.started) == 1)
        dlg._running = False  # 测试桩没真跑 worker，收个尾
    finally:
        _Q.STORE_PATH = orig_store


def main():
    test_d2_companion_lrc()
    test_d2_callers()
    test_d3_playlist_match()
    test_d1_sweep_unlock_temp()
    test_d1_dialog_start_sweeps()

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
        sys.exit(1)


if __name__ == '__main__':
    main()