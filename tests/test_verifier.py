# -*- coding: utf-8 -*-
"""传输校验回归（DEC-013 批 3）

覆盖：全部一致 / 缺失 / 多余 / 大小不符 / hash 不符 / **校验只读**
（目标目录文件内容与 mtime 前后零变化）。

运行: python tests/test_verifier.py
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS = []


def check(name, cond, extra=""):
    cond = bool(cond)
    PASS.append((name, cond))
    print(f"  {'✓' if cond else '✗'} {name} {extra}")
    assert cond, f"{name} {extra}"


def snapshot(root: Path) -> dict:
    """目录内每个文件的内容 + mtime（校验只读断言用）"""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = (
                p.read_bytes(), st.st_mtime_ns, st.st_size)
    return out


def main():
    from core.manifest import build_manifest, write_manifest
    from core.library_db import LibraryDB
    from core.verifier import format_report, format_summary, verify

    tmp = Path(tempfile.mkdtemp(prefix="verifier_"))
    src = tmp / "src"
    dst = tmp / "dst"
    (src / "sub").mkdir(parents=True)
    dst.mkdir(parents=True)

    (src / "a.flac").write_bytes(b"AAAA" * 100)
    (src / "sub" / "b.flac").write_bytes(b"BBBB" * 100)
    (dst / "a.flac").write_bytes(b"AAAA" * 100)
    (dst / "sub").mkdir()
    (dst / "sub" / "b.flac").write_bytes(b"BBBB" * 100)

    db = LibraryDB(str(src)).open()
    import json as _json
    for p in (src / "a.flac", src / "sub" / "b.flac"):
        rel = p.relative_to(src).as_posix()
        st = p.stat()
        db.upsert_track(
            rel_path=rel, size=st.st_size, mtime=round(st.st_mtime, 6),
            quick_hash="q", engine_version=1, analyze_seconds=30,
            is_fake=False, insufficient=False, score=80.0, fake_reasons=[],
            metrics={"meta": {"format": "FLAC"}}, spectrum=b"")
    manifest = build_manifest(db, str(src), tool_version="2.0.2")
    db.close()

    print("1. 全部一致")
    r = verify(manifest, str(dst))
    check("结论为一致", r["ok"] is True)
    check("无缺失", r["missing"] == [])
    check("无大小不符", r["size_mismatch"] == [])
    check("无 hash 不符", r["hash_mismatch"] == [])
    check("检查数正确", r["checked"] == 2, str(r["checked"]))
    check("多余为空", r["extra"] == [])

    print("2. 校验只读（目标目录零变化）")
    before = snapshot(dst)
    verify(manifest, str(dst))
    after = snapshot(dst)
    check("文件内容与 mtime 未变", before == after)

    print("3. 缺失")
    (dst / "a.flac").unlink()
    r = verify(manifest, str(dst))
    check("报缺失", r["missing"] == ["a.flac"], str(r["missing"]))
    check("结论为不一致", r["ok"] is False)
    (dst / "a.flac").write_bytes(b"AAAA" * 100)

    print("4. hash 不符（同大小改一字节）")
    data = bytearray((dst / "a.flac").read_bytes())
    data[0] ^= 0xFF
    (dst / "a.flac").write_bytes(bytes(data))
    r = verify(manifest, str(dst))
    check("报 hash 不符", r["hash_mismatch"] == ["a.flac"],
          str(r["hash_mismatch"]))
    check("不算缺失", r["missing"] == [])
    (dst / "a.flac").write_bytes(b"AAAA" * 100)

    print("5. 大小不符")
    (dst / "a.flac").write_bytes(b"AAAA" * 101)
    r = verify(manifest, str(dst))
    check("报大小不符", r["size_mismatch"] == ["a.flac"],
          str(r["size_mismatch"]))
    check("大小不符时不重复报 hash", r["hash_mismatch"] == [])
    (dst / "a.flac").write_bytes(b"AAAA" * 100)

    print("6. 多余（仅提示）")
    (dst / "cover.jpg").write_bytes(b"JPEG")
    r = verify(manifest, str(dst))
    check("报多余", r["extra"] == ["cover.jpg"], str(r["extra"]))
    check("多余不影响结论", r["ok"] is True)
    (dst / "cover.jpg").unlink()

    print("7. 报告文本")
    r = verify(manifest, str(dst))
    s = format_summary(r)
    check("摘要含一致结论", "全部一致" in s)
    check("摘要声明只读", "只读" in s)
    rep = format_report(r)
    check("报告含结论", "全部一致" in rep)
    r2 = verify(manifest, str(dst / "nope"))
    check("目标不存在时全报缺失",
          len(r2["missing"]) == 2 and r2["ok"] is False)
    check("明细列出缺失文件", "a.flac" in format_report(r2))

    failed = [n for n, ok in PASS if not ok]
    print(f"\n结果: {len(PASS) - len(failed)}/{len(PASS)} 通过")
    if failed:
        print("失败项:", failed)
        sys.exit(1)


if __name__ == "__main__":
    main()
