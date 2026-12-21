#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整理 UI 冒烟（v2.2.0 A3，offscreen）：对话框与结果表菜单

运行: python tests/test_v22_ui.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication, QFileDialog  # noqa: E402

app = QApplication.instance() or QApplication([])

from core.organizer import OrganizeItem  # noqa: E402
from core.renamer import KIND_AUDIO, RenameOp, RenameSkip  # noqa: E402
from core.tag_writer import TagSkip, TagWriteOp  # noqa: E402
from widgets.organize_dialog import OrganizePreviewDialog  # noqa: E402
from widgets.result_table import ResultTable  # noqa: E402
from widgets.tag_write_dialog import (TagWriteDialog,  # noqa: E402
                                     TagWritePreviewDialog, parse_filename_tags)

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def main():
    tmp = Path(tempfile.mkdtemp(prefix='v22_ui_'))
    f1 = tmp / '周杰伦 - 晴天.flac'
    f1.write_bytes(b'not-a-real-flac')
    f2 = tmp / 'bad.wav'
    f2.write_bytes(b'RIFF')

    print("1. 文件名补全解析")
    cases = [
        ("周杰伦 - 晴天", ("晴天", "周杰伦")),
        ("周杰伦 - 晴天_真无损", ("晴天", "周杰伦")),
        ("03-七里香", ("七里香", "")),
        ("只有歌名", ("只有歌名", "")),
    ]
    for stem, expect in cases:
        got = parse_filename_tags(stem)
        check(f"解析 {stem!r} → {expect}", got == expect, str(got))

    class Item:
        def __init__(self, fp, title="", artist=""):
            self.filepath = str(fp)
            self.detail = {'meta': {'title': title, 'artist': artist,
                                    'duration': 10}}

    print("2. TagWriteDialog 编辑 + 从文件名补全 + 编辑结果")
    dlg = TagWriteDialog([Item(f1), Item(f2)], None)
    check("显示 2 行 7 列", dlg.table.rowCount() == 2
          and dlg.table.columnCount() == 7)
    check("不支持格式文件名置灰", dlg.table.item(1, 0).foreground().color()
          .name().lower() == '#808080')
    filled = dlg.fill_from_filenames()
    check("从文件名补全歌名/歌手", filled == 2
          and dlg.table.item(0, 1).text() == '晴天'
          and dlg.table.item(0, 2).text() == '周杰伦',
          f"filled={filled}")
    # 修改专辑与年份再取 edits
    dlg.table.item(0, 3).setText('叶惠美')
    dlg.table.item(0, 4).setText('3')
    dlg.table.item(0, 5).setText('2003')
    DIALOG_RESULT = ['']
    orig_open = QFileDialog.getOpenFileName
    QFileDialog.getOpenFileName = staticmethod(
        lambda *a, **k: (str(tmp / 'cover.png'), ''))
    try:
        dlg.pick_cover()
    finally:
        QFileDialog.getOpenFileName = orig_open
    check("统一封面填入所有行", dlg.table.item(0, 6).text() == 'cover.png'
          and dlg.table.item(1, 6).text() == 'cover.png')
    edits = dlg.edits()
    check("edits 返回 2 条 TagEdit 且字段正确",
          len(edits) == 2 and edits[0].filepath == str(f1)
          and edits[0].title == '晴天' and edits[0].artist == '周杰伦'
          and edits[0].album == '叶惠美' and edits[0].track == '3'
          and edits[0].year == '2003'
          and edits[0].cover == str(tmp / 'cover.png'))

    print("3. TagWritePreviewDialog 预览行/跳过项")
    op = TagWriteOp(filepath=str(f1), rel_path=f1.name,
                    old={'title': '', 'artist': '周杰伦', 'album': '',
                         'track': '', 'year': ''},
                    new={'title': '晴天', 'artist': '周杰伦', 'album': '叶惠美',
                         'track': '3', 'year': '2003'},
                    changed=['title', 'album', 'track', 'year'])
    pv = TagWritePreviewDialog([op], [TagSkip(str(f2), '不支持写标签的格式')],
                               None)
    check("预览 2 行（1 待写回 + 1 跳过）", pv.table.rowCount() == 2)
    check("预览展示旧→新字段", '歌名: (空) → 晴天' in pv.table.item(0, 1).text()
          and '跳过' == pv.table.item(1, 2).text(),
          pv.table.item(0, 1).text())

    print("4. OrganizePreviewDialog 预览")
    org_plan = [RenameOp(str(f1), str(tmp / '周杰伦' / '叶惠美' / '03-晴天.flac'),
                         KIND_AUDIO, '目录归整')]
    ov = OrganizePreviewDialog(org_plan, [RenameSkip(str(f2), '缺少歌手标签')],
                               '{artist}/{album}/{track2}{title}', str(tmp), None)
    check("归整预览 2 行", ov.table.rowCount() == 2)
    check("归整预览显示相对目标路径",
          str(Path('周杰伦') / '叶惠美' / '03-晴天.flac')
          == ov.table.item(0, 2).text().replace('/', os.sep),
          ov.table.item(0, 2).text())
    check("归整跳过项展示原因", '缺少歌手标签' == ov.table.item(1, 2).text())

    print("5. ResultTable「整理 ▾」菜单与启用状态")
    rt = ResultTable()
    check("整理按钮初始禁用", not rt.btn_organize.isEnabled())
    rt.set_actions_enabled(True)
    check("有结果后整理按钮启用", rt.btn_organize.isEnabled())
    actions = [a for a in rt.btn_organize.menu().actions()
               if not a.isSeparator()]
    check("菜单五项：整理三项 + 新歌哨兵两项",
          [a.text() for a in actions] == ['写回标签…', '归整目录…',
                                          '导出歌单 m3u8…',
                                          '新歌哨兵：立即检查',
                                          '新歌哨兵：定时轮询开关（5 分钟）'],
          str([a.text() for a in actions]))
    got = []
    rt.organize_clicked.connect(got.append)
    for a in actions:
        a.trigger()
    check("菜单信号键正确",
          got == ['tag_write', 'organize', 'm3u8', 'sentinel', 'sentinel_timer'],
          str(got))

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == '__main__':
    main()