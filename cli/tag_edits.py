#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan tag-write 的编辑清单读取（``--edits-json``；Qt-free、只读、文件动作零）。

编辑清单 = UTF-8 JSON，顶层对象是**逐文件字段映射**（Q1 拍板：机器可复核、
参与 ``plan_digest``、可 ``--expect-digest`` 锁定）::

    {
      "Album A/01.flac": {"title": "新歌名", "artist": "新歌手"},
      "Album A/02.flac": {"album": "新专辑", "track": "3/12"},
      "D:/Music/Album A/03.flac": {"year": "2024"}
    }

口径（写进 ``capabilities`` / ``AI_CLI.md``）：

- **键** = 文件路径：相对曲库根，或位于曲库根内的绝对路径；含 ``..`` 逃逸 /
  解析后越出曲库根 → ``E_PATH_FORBIDDEN``（13）；
- **值** = 字段映射，合法键只有 ``title / artist / album / track / year / cover``
  （与 ``core.tag_writer.TagEdit`` 同名字段）；未知字段 / 值不是字符串 → ``E_BAD_ARGS``（2）；
- **省略的字段 = 保持原值**（读当前标签补齐）；显式给空串 ``""`` = 清空该字段；
  ``cover`` 给路径 = 写入新封面（相对曲库根或库内绝对路径），省略或空串 =
  不改封面（``TagEdit`` 语义如此，CLI 不支持清空封面）；
- 文件不存在 / 格式不支持 / 标签无变化等**不在这里报错**：交给
  ``core.tag_writer.build_write_plan`` 进 ``skipped``（可审计、不静默）；
- 清单文件不存在 → ``E_PATH_NOT_FOUND``；非法 JSON / 顶层不是对象 / 空对象 /
  同一文件重复出现 → ``E_BAD_ARGS``。
"""

import json
import os
from pathlib import Path

#: 清单里允许出现的字段（与 core.tag_writer.TagEdit 同名字段）
ALLOWED_FIELDS = ("title", "artist", "album", "track", "year", "cover")
_TAG_ONLY = ("title", "artist", "album", "track", "year")


def _resolve_edits_file(raw) -> Path:
    from cli.errors import CliError
    text = str(raw or "").strip()
    if not text:
        raise CliError(
            "E_BAD_ARGS", "缺少必填参数 --edits-json <文件>",
            {"param": "--edits-json", "command": "plan",
             "usage": "soniccheck-cli plan tag-write <dir> --edits-json <文件>"})
    if ".." in Path(text).parts:
        raise CliError("E_PATH_FORBIDDEN", "编辑清单路径包含 .. 逃逸",
                       {"path": text, "param": "--edits-json"})
    path = Path(text).expanduser()
    try:
        path = path.resolve(strict=False)
    except OSError:
        path = Path(os.path.abspath(str(path)))
    if not path.exists() or not path.is_file():
        raise CliError("E_PATH_NOT_FOUND", f"编辑清单不存在或不是文件：{path}",
                       {"path": str(path), "param": "--edits-json"})
    return path


def _within(root_res: Path, candidate: Path) -> bool:
    r = os.path.normcase(str(root_res)).rstrip("\\/")
    c = os.path.normcase(str(candidate)).rstrip("\\/")
    return c == r or c.startswith(r + os.sep)


def resolve_in_root(raw, root, *, what: str = "编辑目标", param: str = "") -> Path:
    """把清单里的路径解析成**库内绝对路径**；逃逸 / 越界一律 E_PATH_FORBIDDEN。"""
    from cli.errors import CliError
    text = str(raw or "").strip()
    if not text:
        raise CliError("E_BAD_ARGS", f"{what}路径为空",
                       {"param": param, "value": text})
    if ".." in Path(text).parts:
        raise CliError("E_PATH_FORBIDDEN", f"{what}路径包含 .. 逃逸：{text}",
                       {"path": text, "param": param})
    root_res = Path(str(root)).resolve()
    p = Path(text)
    cand = p if p.is_absolute() else (root_res / text)
    try:
        resolved = cand.resolve(strict=False)
    except OSError:
        resolved = Path(os.path.abspath(str(cand)))
    if not _within(root_res, resolved):
        raise CliError("E_PATH_FORBIDDEN", f"{what}路径越出曲库根：{text}",
                       {"path": text, "param": param})
    return resolved


def _coerce_value(value, *, key: str, field: str) -> str:
    from cli.errors import CliError
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise CliError(
            "E_BAD_ARGS",
            f"编辑清单字段值必须是字符串：{key!r} 的 {field!r}",
            {"file": key, "field": field, "param": "--edits-json"})
    return str(value)


def load_tag_edits(raw_path, root) -> list:
    """读 ``--edits-json`` → ``TagEdit`` 同名字段 dict 列表（filepath 已是库内绝对路径）。"""
    from cli.errors import CliError

    path = _resolve_edits_file(raw_path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise CliError("E_PATH_UNREADABLE", f"编辑清单无法读取：{exc}",
                       {"path": str(path), "param": "--edits-json"}) from exc
    try:
        raw = json.loads(text)
    except ValueError as exc:
        raise CliError("E_BAD_ARGS", f"编辑清单不是合法 JSON：{exc}",
                       {"path": str(path), "param": "--edits-json"}) from exc
    if not isinstance(raw, dict) or not raw:
        raise CliError(
            "E_BAD_ARGS", "编辑清单必须是非空 JSON 对象：{文件路径: {字段: 值}}",
            {"path": str(path), "param": "--edits-json"})

    from core.tag_writer import TAG_FIELDS, TagWriteError, read_tags

    edits, seen = [], set()
    for key, fields in raw.items():
        if not isinstance(fields, dict) or not fields:
            raise CliError(
                "E_BAD_ARGS",
                f"编辑清单条目必须是字段映射（{{字段: 值}}）：{key!r}",
                {"file": key, "param": "--edits-json"})
        bad = [k for k in fields if k not in ALLOWED_FIELDS]
        if bad:
            raise CliError(
                "E_BAD_ARGS",
                f"编辑清单含未知字段：{key!r} → {'/'.join(map(str, bad))}；"
                f"合法字段 {'/'.join(ALLOWED_FIELDS)}",
                {"file": key, "unknown_fields": [str(b) for b in bad],
                 "allowed": list(ALLOWED_FIELDS), "param": "--edits-json"})
        target = resolve_in_root(key, root, what="编辑目标", param="--edits-json")
        token = os.path.normcase(str(target))
        if token in seen:
            raise CliError("E_BAD_ARGS", f"编辑清单里同一文件重复出现：{key!r}",
                           {"file": key, "path": str(target),
                            "param": "--edits-json"})
        seen.add(token)

        given = {k: _coerce_value(v, key=key, field=k)
                 for k, v in fields.items()}
        # 省略的字段保持原值：读当前标签补齐（读不到就不补，下游 build_write_plan
        # 会按「文件不存在 / 格式不支持 / 读标签失败」进 skipped）
        current = {k: "" for k in TAG_FIELDS}
        try:
            got = read_tags(str(target)) or {}
            current = {k: str(got.get(k, "") or "") for k in TAG_FIELDS}
        except TagWriteError:
            pass
        edit = {"filepath": str(target), "cover": ""}
        for k in _TAG_ONLY:
            edit[k] = given[k] if k in given else current.get(k, "")
        cover_raw = str(given.get("cover", "") or "").strip()
        if cover_raw:
            cover = resolve_in_root(cover_raw, root, what="封面",
                                    param="--edits-json")
            edit["cover"] = str(cover)
        edits.append(edit)
    return edits


__all__ = ["ALLOWED_FIELDS", "resolve_in_root", "load_tag_edits"]