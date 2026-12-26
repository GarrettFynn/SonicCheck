#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify 命令（Phase 2B）：拿传输清单校验目标介质目录（只读）。

- 位置 ``dir`` 是目标介质目录（只读；绝不修改、删除目录里任何文件）；
- ``--manifest <path>`` 是清单 JSON（``core.manifest.read_manifest`` 只读）；
- 比对复用 ``core.verifier.verify``：ok 只看缺失 / 大小不符 / hash 不符，
  多余（extra）仅提示、不算失败；
- 不一致 → 抛 ``E_VERIFY_MISMATCH``（退出码 5，PRD EX-04），结构化差异
  全部放 ``error.details``（``data`` 按协议恒为 null）；
- 一致 → ``data`` 返回同一份结构，退出码 0；
- 清单不存在 / 非法 JSON / 版本不符 / ``..`` 逃逸 → 退出码 13
  （``E_PATH_NOT_FOUND`` / ``E_MANIFEST_INVALID`` / ``E_PATH_FORBIDDEN``）。
"""

import os
from pathlib import Path

_PAYLOAD_NOTES = [
    "校验只读：不修改、不删除目标目录里的任何文件",
    "ok 只看缺失 / 大小不符 / hash 不符；多余（extra）仅提示、不算失败",
    "列表里是清单里的相对 POSIX 路径；每类最多列 --limit 条，counts 始终给全量",
]


def _resolve_manifest(raw: str) -> Path:
    from cli.errors import CliError
    if not raw:
        raise CliError(
            "E_BAD_ARGS", "缺少必填参数 --manifest <path>",
            {"param": "--manifest", "command": "verify",
             "usage": "soniccheck-cli verify <dir> --manifest <path>"})
    if ".." in Path(raw).parts:
        raise CliError("E_PATH_FORBIDDEN", "清单路径包含 .. 逃逸",
                       {"path": raw, "param": "--manifest"})
    path = Path(raw).expanduser()
    try:
        path = path.resolve(strict=False)
    except OSError:
        path = Path(os.path.abspath(str(path)))
    if not path.exists():
        raise CliError("E_PATH_NOT_FOUND", f"传输清单不存在：{path}",
                       {"path": str(path), "param": "--manifest"})
    if not path.is_file():
        raise CliError("E_PATH_NOT_FOUND", f"传输清单不是文件：{path}",
                       {"path": str(path), "param": "--manifest"})
    return path


def _payload(root: Path, mpath: Path, manifest: dict, result: dict,
             limit: int) -> dict:
    def _cut(items):
        values = list(items or [])
        return values[:limit], len(values) > limit

    missing, missing_tr = _cut(result.get("missing"))
    extra, extra_tr = _cut(result.get("extra"))
    size_mm, size_tr = _cut(result.get("size_mismatch"))
    hash_mm, hash_tr = _cut(result.get("hash_mismatch"))
    return {
        "schema": "cli.verify/1.0",
        "root": str(root),
        "manifest": {
            "path": str(mpath),
            "format_version": manifest.get("format_version"),
            "generated_at": manifest.get("generated_at") or "",
            "tool_version": manifest.get("tool_version") or "",
            "root_name": manifest.get("root_name") or "",
            "file_count": manifest.get("file_count"),
            "total_bytes": manifest.get("total_bytes"),
        },
        "ok": bool(result.get("ok")),
        "checked": int(result.get("checked") or 0),
        "total_bytes": int(result.get("total_bytes") or 0),
        "limit": int(limit),
        "counts": {
            "missing": len(list(result.get("missing") or [])),
            "extra": len(list(result.get("extra") or [])),
            "size_mismatch": len(list(result.get("size_mismatch") or [])),
            "hash_mismatch": len(list(result.get("hash_mismatch") or [])),
        },
        "truncated": {
            "missing": missing_tr, "extra": extra_tr,
            "size_mismatch": size_tr, "hash_mismatch": hash_tr,
        },
        "missing": missing,
        "extra": extra,
        "size_mismatch": size_mm,
        "hash_mismatch": hash_mm,
        "notes": list(_PAYLOAD_NOTES),
    }


def run_verify(ctx, ns) -> dict:
    from cli.errors import CliError
    from cli.library import validate_root
    from core.manifest import ManifestError, read_manifest
    from core.verifier import verify

    root = validate_root(ns.dir)
    mpath = _resolve_manifest(getattr(ns, "manifest", "") or "")
    limit = int(getattr(ns, "limit", 200))
    ctx.add_redact_root(root)
    ctx.add_redact_root(str(mpath))

    try:
        manifest = read_manifest(str(mpath))
    except ManifestError as exc:
        raise CliError(
            "E_MANIFEST_INVALID", f"传输清单不可用：{exc}",
            {"path": str(mpath), "param": "--manifest",
             "reason": str(exc),
             "hint": "用源曲库重新导出传输清单（--export-manifest / 清单导出）后再校验"})

    result = verify(manifest, str(root))
    payload = _payload(root, mpath, manifest, result, limit)
    counts = payload["counts"]
    ctx.log.info("verify: root=%s manifest=%s ok=%s checked=%d "
                 "missing=%d extra=%d size=%d hash=%d",
                 str(root), str(mpath), payload["ok"], payload["checked"],
                 counts["missing"], counts["extra"],
                 counts["size_mismatch"], counts["hash_mismatch"])
    if not payload["ok"]:
        raise CliError(
            "E_VERIFY_MISMATCH",
            "传输校验不一致：缺失 {missing} / 大小不符 {size_mismatch} / "
            "hash 不符 {hash_mismatch}（多余 {extra} 仅提示）".format(**counts),
            dict(payload, hint="重传不一致的文件，或用源曲库重新导出清单后再校验"))
    if counts["extra"]:
        ctx.warn(f"目标目录另有 {counts['extra']} 个多余文件不在清单里（仅提示，不影响结论）")
    return payload