#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目录归整 + 歌单 m3u8 导出回归（v2.2.0 A2）

运行: python tests/test_organizer.py
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import organizer
from core.journal import (ACTION_ORGANIZE, build_undo_plan, execute_undo,
                          record_ops)
from core.library_db import LibraryDB

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def touch(path: Path, data: bytes = b'x') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def main():
    tmp = Path(tempfile.mkdtemp(prefix='v22_organizer_'))

    print("1. 默认模板 + 歌词跟随 + 执行")
    root = tmp / 'lib1'
    src = touch(root / 'inbox' / '晴天.flac', b'AUDIO-DATA')
    lrc = touch(root / 'inbox' / '晴天.lrc', '歌词'.encode('utf-8'))
    items = [organizer.OrganizeItem(
        filepath=str(src), title='晴天', artist='周杰伦', album='叶惠美',
        track='3', year='2003')]
    plan, skipped = organizer.build_organize_plan(items, str(root))
    check("默认模板生成 1 音频 + 1 歌词", len(plan) == 2 and not skipped,
          f"plan={len(plan)} skip={[(s.path, s.why) for s in skipped]}")
    audio_op = next(op for op in plan if op.kind == 'audio')
    target = root / '周杰伦' / '叶惠美' / '03-晴天.flac'
    check("目标路径 = 歌手/专辑/03-歌名.flac",
          Path(audio_op.new_path) == target, str(audio_op.new_path))
    res = organizer.execute_organize_plan(plan)
    check("执行 2 条全部成功", len(res) == 2 and all(ok for _, ok, _ in res))
    check("音频已移动且内容不变",
          target.is_file() and target.read_bytes() == b'AUDIO-DATA'
          and not src.exists())
    lrc_new = target.with_suffix('.lrc')
    check("歌词跟随到新目录", lrc_new.is_file() and not lrc.exists())

    print("2. 缺失字段：缺专辑→未知专辑；无音轨→无前缀；缺歌手→跳过")
    root2 = tmp / 'lib2'
    a = touch(root2 / 'a' / 'a.mp3')
    b = touch(root2 / 'b' / 'b.m4a')
    c = touch(root2 / 'c' / 'c.ogg')
    items2 = [
        organizer.OrganizeItem(filepath=str(a), title='歌A', artist='歌手1'),
        organizer.OrganizeItem(filepath=str(b), title='歌B', artist='歌手2',
                               album='专辑2', track='12/15'),
        organizer.OrganizeItem(filepath=str(c), title='歌C', artist=''),
    ]
    plan2, skipped2 = organizer.build_organize_plan(items2, str(root2))
    check("缺专辑用「未知专辑」、无音轨无前缀",
          any(op.old_path == str(a)
              and Path(op.new_path) == root2 / '歌手1' / '未知专辑' / '歌A.mp3'
              for op in plan2 if op.kind == 'audio'))
    check("track=12/15 → 12- 前缀",
          any(op.old_path == str(b)
              and Path(op.new_path) == root2 / '歌手2' / '专辑2' / '12-歌B.m4a'
              for op in plan2 if op.kind == 'audio'))
    check("缺歌手跳过", any(s.path == str(c) and '缺少歌手' in s.why
                            for s in skipped2), str([(s.path, s.why) for s in skipped2]))

    print("3. 路径净化 / 越界防护 / 模板校验")
    root3 = tmp / 'lib3'
    bad = touch(root3 / 'bad.flac')
    weird = organizer.OrganizeItem(
        filepath=str(bad), title='..', artist='AC/DC', album='a:b*c?',
        track='')
    p3, s3 = organizer.build_organize_plan([weird], str(root3))
    check("title='..' 净化后为空被跳过", not p3 and any(
        '模板渲染失败' in s.why or '目标' in s.why for s in s3),
        str([(s.path, s.why) for s in s3]))
    weird2 = organizer.OrganizeItem(
        filepath=str(bad), title='Back In Black', artist='AC/DC',
        album='a:b*c?', track='1')
    p3b, s3b = organizer.build_organize_plan([weird2], str(root3))
    check("非法字符净化且目标仍在根内",
          len(p3b) == 1 and Path(p3b[0].new_path).resolve().is_relative_to(
              root3.resolve()) and ':' not in Path(p3b[0].new_path).name
          and '?' not in str(p3b[0].new_path), str([op.new_path for op in p3b]))
    check("未知占位符校验", bool(organizer.validate_template('{artist}/{foo}')) is True)
    raised = False
    try:
        organizer.build_organize_plan([], str(root3), '{artist}/{foo}')
    except ValueError:
        raised = True
    check("非法模板抛 ValueError", raised)

    print("4. 撞名跳过不覆盖 / 计划内同名 / 已在目标路径")
    root4 = tmp / 'lib4'
    s1 = touch(root4 / 'x' / 's1.flac', b'ONE')
    s2 = touch(root4 / 'y' / 's2.flac', b'TWO')
    exist = touch(root4 / '歌手' / '专辑' / '01-同名.flac', b'EXIST')
    it = dict(title='同名', artist='歌手', album='专辑', track='1')
    p4, sk4 = organizer.build_organize_plan([
        {**it, 'filepath': str(s1)},
        {**it, 'filepath': str(s2)},
    ], str(root4))
    check("目标已存在则跳过", not p4 and len(sk4) == 2 and all(
        '目标已存在' in s.why for s in sk4), str([(s.path, s.why) for s in sk4]))
    check("已有文件字节未被覆盖", exist.read_bytes() == b'EXIST')
    s3 = touch(root4 / 'p' / 'a.flac')
    s4 = touch(root4 / 'q' / 'b.flac')
    p4b, sk4b = organizer.build_organize_plan([
        {**it, 'filepath': str(s3), 'title': '另一首'},
        {**it, 'filepath': str(s4), 'title': '另一首'},
    ], str(root4))
    check("计划内同名只收第一首、第二首跳过",
          len([op for op in p4b if op.kind == 'audio']) == 1
          and len(sk4b) == 1 and '目标已存在' in sk4b[0].why,
          str([(op.old_path, op.new_path) for op in p4b]) + str([(s.path, s.why) for s in sk4b]))
    already = root4 / '歌手' / '专辑' / '01-原处.flac'
    touch(already)
    p4c, sk4c = organizer.build_organize_plan([
        {'filepath': str(already), 'title': '原处', 'artist': '歌手',
         'album': '专辑', 'track': '1'},
    ], str(root4))
    check("已在目标路径跳过", not p4c and any('无需归整' in s.why for s in sk4c),
          str([(s.path, s.why) for s in sk4c]))

    print("5. 歌词撞名：音频移动，歌词跳过")
    root5 = tmp / 'lib5'
    a5 = touch(root5 / 'in' / 'g.flac')
    touch(root5 / 'in' / 'g.lrc')
    touch(root5 / 'Z' / 'A' / 'g.lrc')
    p5, sk5 = organizer.build_organize_plan([
        {'filepath': str(a5), 'title': 'g', 'artist': 'Z', 'album': 'A'}],
        str(root5))
    check("音频入计划、已存在的歌词跳过",
          len(p5) == 1 and p5[0].kind == 'audio' and any(
              '目标已存在' in s.why and s.path.endswith('.lrc') for s in sk5),
          str([(op.kind, op.new_path) for op in p5]) + str([(s.path, s.why) for s in sk5]))

    print("6. journal 记账 + 撤销还原（含 tracks 缓存键同步）")
    root6 = tmp / 'lib6'
    root6.mkdir()
    old_path = touch(root6 / 'in' / '晴天.flac', b'DATA-6')
    db = LibraryDB(str(root6)).open()
    try:
        db.upsert_track(
            rel_path='in/晴天.flac', size=6, mtime=1.0, quick_hash='h',
            engine_version=1, analyze_seconds=1, is_fake=False,
            insufficient=False, score=80.0, fake_reasons=[],
            metrics={'meta': {'filename': '晴天.flac', 'title': '晴天'}},
            spectrum=b'')
        p6, _ = organizer.build_organize_plan([
            {'filepath': str(old_path), 'title': '晴天', 'artist': '周杰伦',
             'album': '叶惠美', 'track': '3'}], str(root6))
        r6 = organizer.execute_organize_plan(p6)
        bid = db.begin_batch('organize', 'test')
        okc, failc = record_ops(db, bid, ACTION_ORGANIZE, r6)
        db.end_batch(bid, '归整 1 首')
        check("journal 记账成功", okc == 1 and failc == 0)
        new_rel = '周杰伦/叶惠美/03-晴天.flac'
        check("tracks 缓存键已随归整同步",
              db.get_track(new_rel) is not None
              and db.get_track('in/晴天.flac') is None)
        check("新路径文件存在", (root6 / new_rel).is_file())
        up, usk = build_undo_plan(db, bid)
        check("撤销计划 1 条、无跳过", len(up) == 1 and not usk, str(usk))
        undo_id = db.begin_batch('undo', 'undo')
        ok6, fail6, _ = execute_undo(db, bid, undo_id)
        db.end_batch(undo_id, 'undo')
        check("撤销成功", ok6 == 1 and fail6 == 0)
        check("文件回到原路径、新路径已移除",
              old_path.is_file() and old_path.read_bytes() == b'DATA-6'
              and not (root6 / new_rel).exists())
        check("tracks 缓存键随撤销还原", db.get_track('in/晴天.flac') is not None)
    finally:
        db.close()

    print("7. 导出 m3u8：内容 / 相对路径 / 不覆盖 / 跳过项")
    plib = tmp / 'plib'
    plib.mkdir()
    f1 = touch(plib / 'music' / '03-晴天.flac')
    f2 = touch(plib / 'music' / '七里香.mp3')
    txt = touch(plib / 'music' / 'note.txt')
    out = plib / 'lists' / '我的歌单.m3u8'
    entries = [
        {'filepath': str(f1), 'duration': 269.6, 'artist': '周杰伦',
         'title': '晴天'},
        {'filepath': str(f2), 'duration': 0, 'artist': '周杰伦',
         'title': '七里香'},
        {'filepath': str(plib / 'music' / 'missing.flac'), 'title': '不存在'},
        {'filepath': str(txt), 'title': '文本'},
        {'filepath': str(f1), 'title': '重复'},
        {'filepath': str(f2), 'title': '重复'},
    ]
    r7 = organizer.export_m3u8(entries, str(out))
    check("导出成功 2 首", r7.count == 2 and Path(r7.out_path) == out,
          f"count={r7.count} path={r7.out_path}")
    text = out.read_text(encoding='utf-8')
    lines = text.splitlines()
    check("以 #EXTM3U 开头", lines[0] == '#EXTM3U')
    check("EXTINF 含时长与 歌手 - 歌名",
          '#EXTINF:270,周杰伦 - 晴天' in lines
          and any(l.startswith('#EXTINF:') and l.endswith(',周杰伦 - 七里香')
                  for l in lines), str(lines))
    parsed = organizer.parse_m3u8(str(out))
    check("解析回 2 条且为相对路径（/ 分隔）",
          len(parsed['entries']) == 2
          and all(not t.startswith('/') and '\\' not in t
                  and t.startswith('../music/') for _, _, t in parsed['entries']),
          str(parsed['entries']))
    check("跳过缺失/非音频/重复", len(r7.skipped) == 4,
          str([(Path(p).name, w) for p, w in r7.skipped]))

    out.write_text('OLD-CONTENT', encoding='utf-8')
    r7b = organizer.export_m3u8(entries[:1], str(out))
    check("同名输出不覆盖，自动 (1)",
          Path(r7b.out_path).name == '我的歌单 (1).m3u8' and Path(r7b.out_path).is_file())
    check("旧歌单内容未被覆盖", out.read_text(encoding='utf-8') == 'OLD-CONTENT')
    r7c = organizer.export_m3u8(entries[:1], str(plib / 'abs.m3u8'),
                                prefer_relative=False)
    p_abs = organizer.parse_m3u8(r7c.out_path)['entries'][0][2]
    check("prefer_relative=False 输出绝对路径", Path(p_abs).is_absolute(),
          p_abs)
    r7d = organizer.export_m3u8([entries[2]], str(plib / 'none.m3u8'))
    check("无有效条目时不创建文件", r7d.count == 0 and r7d.out_path == ""
          and not (plib / 'none.m3u8').exists())

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == '__main__':
    main()