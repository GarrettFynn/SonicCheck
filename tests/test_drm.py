#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DRM 合规识别包回归（v2.2.0 D）

运行: python tests/test_drm.py
"""

import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import drm
from core.csv_exporter import CSV_COLUMNS, export_csv
from core.html_report import export_html_report
from core.library_db import LibraryDB
from core.marks import (KIND_DRM, SEV_HIGH, build_marks, enrich,
                        sync_marks)
from core.scanner import find_audio_files
from models.result_item import STATUS_DRM, ResultItem

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def box(typ: bytes, payload: bytes) -> bytes:
    return (8 + len(payload)).to_bytes(4, 'big') + typ + payload


def sample_entry(typ: bytes, children: bytes = b'') -> bytes:
    # AudioSampleEntry 固定 28 字节 payload
    fixed = (b'\x00' * 6 + (1).to_bytes(2, 'big') + b'\x00' * 8
             + (2).to_bytes(2, 'big') + (16).to_bytes(2, 'big')
             + b'\x00' * 2 + b'\x00' * 2 + (44100 << 16).to_bytes(4, 'big'))
    assert len(fixed) == 28
    return box(typ, fixed + children)


def mp4_bytes(entry: bytes) -> bytes:
    stsd = box(b'stsd', b'\x00\x00\x00\x00' + (1).to_bytes(4, 'big') + entry)
    stbl = box(b'stbl', stsd)
    minf = box(b'minf', stbl)
    mdia = box(b'mdia', minf)
    trak = box(b'trak', mdia)
    moov = box(b'moov', trak)
    ftyp = box(b'ftyp', b'M4A \x00\x00\x00\x00M4A mp42isom')
    return ftyp + moov


def drm_item(path: Path, reason: str, rel_root: Path) -> ResultItem:
    return ResultItem(
        filename=path.name, stem=path.stem, filepath=str(path),
        status=STATUS_DRM, error_message=reason,
        detail={'drm_reason': reason, 'drm_hint': drm.channel_hint(),
                'meta': {'filename': path.name,
                         'format': path.suffix.lstrip('.').upper()}})


def main():
    tmp = Path(tempfile.mkdtemp(prefix='v22_drm_'))

    print("1. 最小 MP4 box：明文 mp4a vs enca vs sinf")
    clear = tmp / 'clear.m4a'
    clear.write_bytes(mp4_bytes(sample_entry(b'mp4a')))
    enca = tmp / 'enca.m4a'
    enca.write_bytes(mp4_bytes(sample_entry(b'enca')))
    sinf_child = box(b'sinf', box(b'frma', b'mp4a'))
    sinf = tmp / 'sinf.m4a'
    sinf.write_bytes(mp4_bytes(sample_entry(b'mp4a', sinf_child)))
    m4p = tmp / 'locked.m4p'
    m4p.write_bytes(b'not-even-mp4')

    check("明文 mp4a 不算 DRM", not drm.inspect_drm(clear).is_drm)
    info_e = drm.inspect_drm(enca)
    check("采样项 enca 判为 DRM", info_e.is_drm and 'enca' in info_e.reason,
          info_e.reason)
    info_s = drm.inspect_drm(sinf)
    check("mp4a + sinf 子 box 判为 DRM", info_s.is_drm and 'sinf' in info_s.reason,
          info_s.reason)
    info_p = drm.inspect_drm(m4p)
    check(".m4p 扩展名直接判为 DRM", info_p.is_drm and '.m4p' in info_p.reason,
          info_p.reason)
    bad = tmp / 'broken.m4a'
    bad.write_bytes(b'\x00\x00\x00\x05xxxx')
    check("损坏/截断 m4a 不抛错且不误报", not drm.inspect_drm(bad).is_drm)
    check("非音频后缀直接不检出", not drm.inspect_drm(tmp / 'x.flac').is_drm)

    print("2. scanner 纳入 .m4p，且非 .m4p 也保留")
    scan_dir = tmp / 'scan'
    scan_dir.mkdir()
    for p in (clear, enca, m4p):
        (scan_dir / p.name).write_bytes(p.read_bytes())
    files, skipped = find_audio_files(str(scan_dir))
    names = {Path(f).name for f in files}
    check("扫描结果含 .m4p 与 .m4a",
          names == {'clear.m4a', 'enca.m4a', 'locked.m4p'} and skipped == 0,
          str(sorted(names)))

    print("3. 标记同步：KIND_DRM / high / 建议渠道 / prune 保护")
    root = tmp / 'lib'
    root.mkdir()
    locked = root / 'locked.m4p'
    locked.write_bytes(b'x')
    protected = root / 'sub' / 'protected.m4a'
    protected.parent.mkdir()
    protected.write_bytes(mp4_bytes(sample_entry(b'drms')))
    items = [
        drm_item(locked, ".m4p 扩展名（受保护音频）", root),
        drm_item(protected, "MP4 采样项 drms（受 DRM 保护）", root),
    ]
    marks = build_marks(items, str(root))
    check("build_marks 生成 2 条 DRM 标记",
          len(marks) == 2 and all(m.kind == KIND_DRM and m.severity == SEV_HIGH
                                  for m in marks), str([(m.rel_path, m.kind) for m in marks]))
    check("建议文案含合规获取渠道与不解锁声明",
          all('iTunes Store' in m.suggestion and '不解锁' in m.suggestion
              for m in marks))
    db = LibraryDB(str(root)).open()
    try:
        stats = sync_marks(db, marks)
        pending = enrich(db, db.list_marks(status='pending', kind=KIND_DRM))
        check("sync_marks 入队 2 条 DRM",
              stats['new'] == 2 and len(pending) == 2
              and all(r['kind_label'] == 'DRM 保护' for r in pending))
        # 模拟扫描刷新时的 prune：文件仍在磁盘 → 不得误删
        check("prune_marks 保留磁盘仍存在的 DRM 标记", db.prune_marks() == 0
              and len(db.list_marks(kind=KIND_DRM)) == 2)
        locked.unlink()
        check("磁盘文件消失后 prune 才清理",
              db.prune_marks() == 1 and len(db.list_marks(kind=KIND_DRM)) == 1)
        # 重新写入 locked 以复用后续报告
        locked.write_bytes(b'x')
    finally:
        db.close()

    print("4. CSV / HTML 报告 DRM 提示位（不参与评分）")
    csv_path = tmp / 'report.csv'
    rows = export_csv(items, str(csv_path))
    with open(csv_path, 'r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        check("CSV 含 DRM/建议获取渠道 列",
              'DRM/建议获取渠道' in (reader.fieldnames or []),
              str(reader.fieldnames))
        csv_rows = list(reader)
    check("CSV 写出 2 条 DRM 提示行且评分留空",
          rows == 2 and len(csv_rows) == 2
          and all(r['综合评分'] == '' and 'DRM 保护' in r['DRM/建议获取渠道']
                  and 'iTunes Store' in r['DRM/建议获取渠道'] for r in csv_rows),
          str(csv_rows[:1]))
    html_path = tmp / 'report.html'
    hrows = export_html_report(items, str(root), str(html_path))
    html = html_path.read_text(encoding='utf-8')
    check("HTML 写出 2 行并含 DRM 提示位",
          hrows == 2 and 'DRM 保护 / 建议获取渠道' in html
          and 'locked.m4p' in html and 'iTunes Store' in html
          and '未参与' in html, f"hrows={hrows}")
    check("HTML 汇总卡含 DRM 保护数量", '>2</div>DRM 保护' in html)

    print("5. CLI --scan 遇到仅 DRM 目录：不调用分析，导出 CSV 提示")
    only = tmp / 'only_drm'
    only.mkdir()
    (only / 'locked.m4p').write_bytes(b'x')
    out_csv = tmp / 'cli_drm.csv'
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
    r = subprocess.run(
        [sys.executable, str(ROOT / 'main.py'), '--scan', str(only),
         '--out', str(out_csv)], capture_output=True, text=True,
        encoding='utf-8', errors='replace', env=env)
    check("CLI 退出码 0 且无 ffmpeg 失败",
          r.returncode == 0 and 'DRM 保护' in r.stdout
          and 'locked.m4p' in r.stdout, f"rc={r.returncode} out={r.stdout[:300]!r} err={r.stderr[:200]!r}")
    check("CLI 导出 CSV 含 DRM 行",
          out_csv.is_file() and 'locked.m4p' in out_csv.read_text(encoding='utf-8-sig'))

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == '__main__':
    main()