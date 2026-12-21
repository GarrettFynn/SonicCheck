#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新歌哨兵回归（v2.2.0 B）

运行: python tests/test_sentinel.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import sentinel
from core.incremental import quick_hash
from core.library_db import LibraryDB
from core.marks import KIND_NEW_SONG, SEV_LOW

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def touch(path: Path, data: bytes = b'x' * 32) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def main():
    tmp = Path(tempfile.mkdtemp(prefix='v22_sentinel_'))

    print("1. 新文件识别 + 标记入队 + 音频零修改")
    root = tmp / 'lib1'
    watch = root / 'downloads'
    f1 = touch(watch / 'new1.flac', b'FLAC-DATA-1' * 10)
    f2 = touch(watch / 'sub' / 'new2.mp3', b'MP3-DATA-2' * 10)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (f1, f2)}
    db = LibraryDB(str(root)).open()
    try:
        r1 = sentinel.run_sentinel([str(watch)], str(root), db=db)
        check("发现 2 首新歌", len(r1.new_songs) == 2
              and r1.new_count == 2 and r1.changed_count == 0,
              str([(e.filename, e.change) for e in r1.new_songs]))
        check("未入库文件标记为未命中缓存",
              all(not e.cached for e in r1.new_songs))
        check("入队统计 = 2", r1.enqueued == 2 and r1.scanned == 2)
        marks = db.list_marks(kind=KIND_NEW_SONG, status="pending")
        check("marks 表写入 2 条「新歌」待处理",
              len(marks) == 2 and all('新歌哨兵' in m['reason'] for m in marks),
              str([(m['rel_path'], m['reason']) for m in marks]))
        check("摘要含新歌清单与入队说明",
              '发现 2 首' in r1.summary() and 'new1.flac' in r1.summary()
              and '未命中缓存' in r1.summary() and '待处理队列' in r1.summary())
        check("音频文件字节与 mtime 零变化",
              all(p.read_bytes() == before[p][0]
                  and p.stat().st_mtime_ns == before[p][1]
                  for p in (f1, f2)))
        check("快照已写入", Path(r1.snapshot_path).is_file())

        print("2. 已见文件不重复提示")
        r2 = sentinel.run_sentinel([str(watch)], str(root), db=db)
        check("第二次运行无新歌、入队 0",
              not r2.new_songs and r2.enqueued == 0 and r2.scanned == 2)
        check("marks 不重复", len(db.list_marks(kind=KIND_NEW_SONG)) == 2)
        check("摘要提示未发现新歌", '未发现新歌' in r2.summary())

        print("3. 后续新增/变化识别")
        f3 = touch(watch / 'new3.ogg', b'OGG-DATA-3' * 10)
        f1.write_bytes(b'FLAC-DATA-1-MODIFIED-LONGER' * 10)
        r3 = sentinel.run_sentinel([str(watch)], str(root), db=db)
        by_name = {e.filename: e for e in r3.new_songs}
        check("新增 1 + 变化 1",
              r3.new_count == 1 and r3.changed_count == 1
              and by_name['new3.ogg'].change == 'new'
              and by_name['new1.flac'].change == 'changed',
              str([(e.filename, e.change) for e in r3.new_songs]))
        check("变化文件入队", r3.enqueued == 2)

        print("4. 命中缓存零 ffmpeg（analyze 未被调用）")
        watch2 = root / 'dl2'
        touch(watch2 / 'baseline.flac', b'BASE' * 10)
        r4 = sentinel.run_sentinel([str(watch2)], str(root), db=db)
        check("基线文件建立快照", r4.new_count == 1)
        cached_file = touch(watch2 / 'cached.flac', b'CACHED-AUDIO' * 20)
        st = cached_file.stat()
        qh = quick_hash(str(cached_file))
        db.upsert_track(
            rel_path='dl2/cached.flac', size=int(st.st_size),
            mtime=round(float(st.st_mtime), 6), quick_hash=qh,
            engine_version=1, analyze_seconds=30, is_fake=False,
            insufficient=False, score=80.0, fake_reasons=[],
            metrics={'meta': {'filename': 'cached.flac'}}, spectrum=b'')
        import core.analyzer as analyzer_mod
        orig_analyze = analyzer_mod.analyze_file

        def _boom(*a, **k):
            raise AssertionError("新歌哨兵不应调用 analyze_file")

        analyzer_mod.analyze_file = _boom
        try:
            r5 = sentinel.run_sentinel([str(watch2)], str(root), db=db)
        finally:
            analyzer_mod.analyze_file = orig_analyze
        hit = [e for e in r5.new_songs if e.filename == 'cached.flac']
        check("缓存命中新文件 cached=True", len(hit) == 1 and hit[0].cached
              and r5.cache_hits == 1, str([(e.filename, e.cached) for e in r5.new_songs]))
        check("摘要标明缓存命中零 ffmpeg", '缓存命中（零 ffmpeg）' in r5.summary())

        print("5. prune_marks 不误删磁盘仍存在的标记")
        kept_rel, gone_rel = 'ghost_keep.flac', 'ghost_gone.flac'
        touch(root / kept_rel, b'KEEP')
        db.upsert_mark(kept_rel, 'drm_protected', SEV_LOW, 'DRM')
        db.upsert_mark(gone_rel, 'drm_protected', SEV_LOW, 'DRM')
        pruned = db.prune_marks()
        rels = {m['rel_path'] for m in db.list_marks()}
        check("磁盘存在的标记保留、不存在的清理",
              pruned == 1 and kept_rel in rels and gone_rel not in rels,
              f"pruned={pruned} rels={sorted(rels)}")
    finally:
        db.close()

    print("6. dry-run 只扫描不落库不写快照")
    root2 = tmp / 'lib2'
    watch3 = root2 / 'inbox'
    touch(watch3 / 'dry.flac', b'DRY' * 20)
    r6 = sentinel.run_sentinel([str(watch3)], str(root2), dry_run=True)
    check("dry-run 报出新歌但不入队",
          len(r6.new_songs) == 1 and r6.enqueued == 0 and r6.dry_run)
    check("dry-run 不创建 .soniccheck / 快照",
          not (root2 / '.soniccheck').exists())
    check("dry-run 摘要说明未落库", 'dry-run' in r6.summary())

    print("7. CLI --sentinel --sentinel-dry-run")
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
    r = subprocess.run(
        [sys.executable, str(ROOT / 'main.py'), '--sentinel', str(watch3),
         '--sentinel-dry-run'], capture_output=True, text=True,
        encoding='utf-8', errors='replace', env=env)
    check("CLI 退出码 0 且输出哨兵摘要",
          r.returncode == 0 and '新歌哨兵' in r.stdout and 'dry.flac' in r.stdout,
          f"rc={r.returncode} out={r.stdout[:200]!r} err={r.stderr[:200]!r}")

    print(f"\n结果: {sum(1 for _, ok in PASS if ok)}/{len(PASS)} 通过")


if __name__ == '__main__':
    main()