# -*- coding: utf-8 -*-
"""目标介质校验（DEC-013 批 3）

拿清单去目标目录逐文件比对，报告「缺失 / 多余 / 大小不符 / hash 不符」。

**只读**：绝不修改、绝不删除目标目录里的任何文件（红线：宁漏勿错）。
校验不依赖源曲库——只带「介质 + 清单」也能验。

core 模块保持 Qt-free。
"""

import os
from pathlib import Path

from core.manifest import file_hash, human_bytes
from core.scanner import is_excluded_dirname


def list_target_files(root: Path) -> list:
    """目标目录下的全部文件（相对 POSIX 路径）。

    排除口径与扫描一致（.soniccheck / _待清除 / *_安全输出）——状态库
    与隔离区不是介质内容，不参与校验。
    """
    out = []
    if not root.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if not is_excluded_dirname(d)]
        for name in filenames:
            try:
                out.append((Path(dirpath) / name).relative_to(root).as_posix())
            except ValueError:
                continue
    out.sort()
    return out


def verify(manifest: dict, target_root: str, progress_cb=None,
           cancel_check=None) -> dict:
    """逐文件比对（只读）。

    返回 {ok, missing, extra, size_mismatch, hash_mismatch, checked,
    total_bytes}。missing / extra / size_mismatch / hash_mismatch 都是
    相对 POSIX 路径列表。

    ok 只看「缺失 / 大小不符 / hash 不符」；多余（extra）仅提示，不算
    错误——介质上多出的封面、歌词不说明传输坏了。
    """
    entries = manifest.get("files") or []
    target = Path(target_root)
    missing: list = []
    extra: list = []
    size_mismatch: list = []
    hash_mismatch: list = []
    checked = 0
    total_bytes = 0
    total = len(entries)
    listed = set()

    for i, e in enumerate(entries):
        if cancel_check is not None and cancel_check():
            break
        rel = e.get("path") or ""
        listed.add(rel)
        checked += 1
        p = target / Path(rel)
        try:
            st = os.stat(p)
        except OSError:
            missing.append(rel)
            if progress_cb is not None:
                progress_cb(i + 1, total)
            continue
        size = int(st.st_size)
        total_bytes += size
        expected = int(e.get("size") or 0)
        if expected and size != expected:
            size_mismatch.append(rel)      # 大小已不符，不必再算 hash
        else:
            h = file_hash(str(p), cancel_check=cancel_check)
            if h != (e.get("hash") or ""):
                hash_mismatch.append(rel)
        if progress_cb is not None:
            progress_cb(i + 1, total)

    for rel in list_target_files(target):
        if rel not in listed:
            extra.append(rel)

    return {
        "ok": not (missing or size_mismatch or hash_mismatch),
        "missing": missing,
        "extra": extra,
        "size_mismatch": size_mismatch,
        "hash_mismatch": hash_mismatch,
        "checked": checked,
        "total_bytes": total_bytes,
    }


def format_summary(result: dict) -> str:
    """一句话结论（对话框主文本用）"""
    ok = bool(result.get("ok"))
    missing = result.get("missing") or []
    extra = result.get("extra") or []
    size_mm = result.get("size_mismatch") or []
    hash_mm = result.get("hash_mismatch") or []
    head = "全部一致" if ok else "存在不一致"
    lines = [
        f"校验{head}：检查 {result.get('checked', 0)} 个文件，"
        f"{human_bytes(int(result.get('total_bytes') or 0))}",
        f"缺失 {len(missing)}　大小不符 {len(size_mm)}　hash 不符 {len(hash_mm)}",
    ]
    if extra:
        lines.append(f"另有 {len(extra)} 个文件不在清单里（仅提示，不影响结论）")
    lines.append("本次校验只读，未修改目标目录里的任何文件。")
    return "\n".join(lines)


def format_report(result: dict) -> str:
    """完整报告（结论 + 明细），供导出成文件"""
    parts = [format_summary(result)]
    details = []
    for title, items in (("缺失", result.get("missing") or []),
                         ("大小不符", result.get("size_mismatch") or []),
                         ("hash 不符", result.get("hash_mismatch") or []),
                         ("多余（仅提示）", result.get("extra") or [])):
        if items:
            details.append(f"【{title}】{len(items)} 个")
            details += [f"  - {p}" for p in items]
    if details:
        parts.append("")
        parts += details
    return "\n".join(parts)
