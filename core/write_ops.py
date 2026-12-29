#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写操作服务层（DEP-02 / D-01）—— Phase 3 Step 2。

只做编排，文件动作一律调既有 core 原语（renamer / organizer / journal /
receipts / library_db），不新增任何文件动作语义：

- 计划构建：``plan_rename`` / ``plan_organize`` → 草稿（不落盘）；``create_plan``
  把草稿落成计划文件（空计划不落盘）；
- 前置校验：``fingerprint_ops`` / ``verify_plan``（纯只读，任一冲突 → 整批拒绝）；
- 执行：``apply_plan``（调用方保证已持锁、已过指纹校验）＋ ``run_apply``
  （按设计书 §3.6 的零写入顺序跑完整流程）；
- 撤销：``preview_undo`` / ``undo_batch`` ＋ ``run_undo``（``dry_run`` 只读预览）。

硬口径（与 ``docs/design/WRITE_SERVICE.md`` v1.1 一致）：

- Qt-free、**不 import cli/**；异常统一 ``WriteOpError(code, message, details)``；
- 指纹 = ``src_size`` + ``src_mtime``（容差 ``core.incremental.MTIME_TOL``），任一冲突
  → 整批拒绝、**零文件写入**（只允许把计划置 ``conflict`` 这一处元数据写入）；
- 安全模式：rename 复制到 ``<曲库父>/<曲库名>_安全输出``（记 ``ACTION_COPY``、不可逆）；
  organize 直接拒绝（``safe_mode_blocks_organize``）；undo 执行拒绝
  （``safe_mode_blocks_undo``，需显式 ``--safe-mode off`` 放行）；
- 不做 GUI 的 QMessageBox / 日志面板 / 表格同步 / 内存 ``_results`` 更新。

Step 5（GUI 切服务层）复用口径：GUI 的写入口自己构建计划（对话框要展示
``RenameOp``）并负责加锁、日志与表格同步，**执行与记账**改调 ``apply_plan`` /
``undo_batch``；为此 ``apply_plan`` 追加了四个**可选**参数
（``journal_action`` / ``begin_note`` / ``end_summary`` / ``with_results``）与
``ops_to_items()``，默认值与 CLI 行为完全一致。
"""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from core import plan_store
from core import receipts as receipts_mod
from core.incremental import MTIME_TOL
from core.journal import (ACTION_COPY, ACTION_MOVE, ACTION_ORGANIZE,
                          ACTION_RENAME, ACTION_TAG_RENAME, ACTION_TAG_WRITE,
                          ACTION_UNDO, REVERSIBLE_ACTIONS, record_ops)
from core.library_db import LibraryDB
from core.organizer import (DEFAULT_TEMPLATE, build_organize_plan,
                            execute_organize_plan, validate_template)
from core.renamer import (RenameOp, build_rename_plan, execute_copy_plan,
                          execute_plan)
from core.tag_renamer import (FMT_ARTIST_TITLE, FMT_TITLE_ARTIST,
                              build_tag_rename_plan)
from core.wlock import LockBusy, LockUnavailable, library_write_lock

# ---------------------------------------------------------------- 常量

POLICY_QUALITY = "quality"
POLICY_TITLE_ARTIST = FMT_TITLE_ARTIST      # "title-artist"（歌名-歌手）
POLICY_ARTIST_TITLE = FMT_ARTIST_TITLE      # "artist-title"（歌手-歌名）
RENAME_POLICIES = (POLICY_QUALITY, POLICY_TITLE_ARTIST, POLICY_ARTIST_TITLE)

#: 计划 policy → journal 动作（与 GUI ``_JOURNAL_BY_NAME`` 同口径）
JOURNAL_BY_POLICY = {
    POLICY_QUALITY: ACTION_RENAME,
    POLICY_TITLE_ARTIST: ACTION_TAG_RENAME,
    POLICY_ARTIST_TITLE: ACTION_TAG_RENAME,
}

SAFE_SUFFIX = "_安全输出"

REASON_SETTINGS = "settings_unreadable"
REASON_SAFE_ORGANIZE = "safe_mode_blocks_organize"
REASON_SAFE_UNDO = "safe_mode_blocks_undo"

#: v3.2.1（BL-005）新增计划 kind
KIND_DEDUPE = "dedupe"
KIND_TAG_WRITE = "tag-write"
REASON_SAFE_DEDUPE = "safe_mode_blocks_dedupe"
REASON_SAFE_TAG_WRITE = "safe_mode_blocks_tag_write"

CONFLICT_SRC_MISSING = "src_missing"
CONFLICT_SRC_CHANGED = "src_changed"
CONFLICT_DST_EXISTS = "dst_exists"
CONFLICT_PARENT_CONFLICT = "parent_conflict"

#: 冲突 / 失败明细在 details 里最多带几条（超出只给 counts + truncated）
MAX_DETAIL_ITEMS = 50


class WriteOpError(Exception):
    """写操作服务层统一异常：``code`` 与 CLI 错误码同名（Step 3 直接映射）。"""

    def __init__(self, code: str, message: str = "", details=None,
                 retryable: bool = False):
        self.code = str(code or "E_INTERNAL")
        self.message = str(message or "")
        self.details = dict(details or {})
        self.retryable = bool(retryable)
        super().__init__(f"{self.code}: {self.message}" if self.message
                         else self.code)

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message,
                "details": self.details, "retryable": self.retryable}


# ---------------------------------------------------------------- 设置

def _resolve_settings(settings=None, override="auto"):
    """读设置 + 判可用 + 解析安全模式。

    设置存在但读不出来（``source == "error"``）且没有显式 ``--safe-mode on|off``
    覆盖时，**拒绝执行写操作**（``E_STATE_CONFLICT`` + ``settings_unreadable``）。
    """
    from core import settings_reader as sr
    if settings is None:
        settings = sr.read_user_settings()
    settings = dict(settings or {})
    try:
        safe_mode, safe_source = sr.resolve_safe_mode(settings, override)
    except ValueError as exc:
        raise WriteOpError("E_BAD_ARGS", str(exc),
                           {"safe_mode": str(override)}) from exc
    if not sr.settings_source_is_usable(settings) and safe_source != "override":
        raise WriteOpError(
            "E_STATE_CONFLICT",
            "用户设置存在但读取失败，拒绝执行写操作（如需继续请显式 --safe-mode on|off）",
            {"reason": REASON_SETTINGS,
             "settings_error": str(settings.get("error") or ""),
             "settings_path": str(settings.get("path") or ""),
             "hint": "--safe-mode on|off 显式覆盖后继续"})
    return settings, bool(safe_mode), str(safe_source)


def _inject_marks(settings):
    """把读到的质量标记注入 ``core.quality_marks``（与 GUI 同口径）。"""
    from core import settings_reader as sr
    try:
        return sr.apply_marks_config(settings)
    except Exception as exc:  # noqa: BLE001 —— 注入失败必须 fail-closed
        raise WriteOpError("E_INTERNAL",
                           f"质量标记配置注入失败：{exc}", {}) from exc


def _marks_config(settings) -> dict:
    from core.settings_reader import (DEFAULT_MARK_FAKE, DEFAULT_MARK_TRUE,
                                      DEFAULT_POSITION)
    marks = dict((settings or {}).get("marks") or {})
    return {"true": str(marks.get("true") or DEFAULT_MARK_TRUE),
            "fake": str(marks.get("fake") or DEFAULT_MARK_FAKE),
            "position": str(marks.get("position") or DEFAULT_POSITION)}


def _safe_blocked(kind, *, stage, plan_id=None, safe_source=""):
    """安全模式下拒绝 organize / dedupe / tag-write（都会移动或改写曲库原文件）。

    ``stage``：``plan`` = 生成计划时拒绝（不生成计划）；``apply`` = 执行时拒绝。
    """
    reason, what = {
        "organize": (REASON_SAFE_ORGANIZE, "目录归整会移动曲库原文件"),
        KIND_DEDUPE: (REASON_SAFE_DEDUPE, "去重清除会移动曲库原文件"),
        KIND_TAG_WRITE: (REASON_SAFE_TAG_WRITE, "写回标签会修改曲库原文件"),
    }.get(str(kind), (REASON_SAFE_ORGANIZE, "该操作会移动或改写曲库原文件"))
    tail = "已拒绝（不生成计划）" if stage == "plan" else "已拒绝执行"
    details = {"reason": reason}
    if plan_id is not None:
        details["plan_id"] = str(plan_id)
    if safe_source:
        details["safe_mode_source"] = str(safe_source)
    return WriteOpError("E_STATE_CONFLICT",
                        f"安全模式已开启：{what}，{tail}", details)


# ---------------------------------------------------------------- 计划构建

def _stat(path):
    try:
        st = os.stat(str(path))
    except (OSError, ValueError):
        return None, None
    return int(st.st_size), float(st.st_mtime)


def _op_to_item(op) -> dict:
    src = str(getattr(op, "old_path", "") or "")
    size, mtime = _stat(src)
    return {"src": src,
            "dst": str(getattr(op, "new_path", "") or ""),
            "kind": str(getattr(op, "kind", "") or ""),
            "reason": str(getattr(op, "reason", "") or ""),
            "src_size": size,
            "src_mtime": mtime}


def _skip_to_dict(skip) -> dict:
    if isinstance(skip, dict):
        return {"path": str(skip.get("path") or skip.get("target") or ""),
                "why": str(skip.get("why") or skip.get("reason") or "")}
    return {"path": str(getattr(skip, "path", "") or ""),
            "why": str(getattr(skip, "why", "") or "")}


def ops_to_items(ops) -> list:
    """``RenameOp`` 列表 → 计划 items（与 ``_draft`` 同一口径，Step 5 GUI 复用）。

    GUI 侧已经构建好计划（预览对话框要展示 ``RenameOp``）时，用它把计划转成
    ``apply_plan`` 能吃的 items，避免 GUI 与服务层各写一份转换逻辑。
    """
    return [_op_to_item(op) for op in ops or []]


def move_ops_to_items(ops) -> list:
    """``deduper.MoveOp`` 列表 → 计划 items（v3.2.1 Step 5 GUI 隔离区处置用）。

    与 ``plan_dedupe`` 内部走同一个 ``_move_op_to_item``（``reason`` 取
    ``group_label``），让 GUI 的「隔离区处置」在不经 ``plan_dedupe`` 的情况下
    也能组出与去重完全同构的 dedupe 执行草稿。
    """
    return [_move_op_to_item(op) for op in ops or []]


def _move_op_to_item(op) -> dict:
    """``deduper.MoveOp`` → 计划 item。

    ``MoveOp`` 第 4 个字段名是 ``group_label``，而 ``_plan_moves`` 传进去的是
    「组名（保留: 保留文件名）」文案；``_op_to_item`` 取 ``reason`` 会拿到空串，
    所以这里显式取 ``group_label``（不改 ``MoveOp`` 字段名，GUI / 还原清单都在用）。
    """
    src = str(getattr(op, "old_path", "") or "")
    size, mtime = _stat(src)
    return {"src": src,
            "dst": str(getattr(op, "new_path", "") or ""),
            "kind": str(getattr(op, "kind", "") or ""),
            "reason": str(getattr(op, "group_label", "")
                          or getattr(op, "reason", "") or ""),
            "src_size": size, "src_mtime": mtime}


def _tag_op_to_item(op) -> dict:
    """``tag_writer.TagWriteOp`` → 计划 item（原地改写：``dst = src``）。

    ``plan_store._normalize_items`` 要求 ``src / dst / kind`` 非空，所以原地
    改写用 ``dst = src`` 表达；``verify_plan`` 对 ``tag-write`` 跳过目标冲突判定。
    """
    from core.tag_writer import FIELD_LABELS

    src = str(getattr(op, "filepath", "") or "")
    size, mtime = _stat(src)
    labels = "、".join(FIELD_LABELS.get(str(k), str(k))
                      for k in (getattr(op, "changed", []) or []))
    return {"src": src, "dst": src, "kind": KIND_TAG_WRITE,
            "reason": f"写回标签 [{labels}]" if labels else "写回标签",
            "src_size": size, "src_mtime": mtime}


def _draft(kind, params, ops, skipped, *, scanned=0, settings=None,
           safe_mode=False, safe_source="", items=None) -> dict:
    items = (list(items) if items is not None
             else [_op_to_item(op) for op in ops])
    skip_dicts = [_skip_to_dict(s) for s in skipped or []]
    settings = dict(settings or {})
    return {
        "kind": kind,
        "params": dict(params or {}),
        "items": items,
        "skipped": skip_dicts,
        "stats": {"scanned": int(scanned), "total": len(items),
                  "skipped": len(skip_dicts)},
        "safe_mode": bool(safe_mode),
        "safe_mode_source": str(safe_source or ""),
        "marks_config": _marks_config(settings),
        # 设置来源如实声明（AC-P3-19）：source ∈ portable-ini / registry /
        # default / error；error 时写命令已在 _resolve_settings 拒绝，不会走到这里
        "settings_source": str(settings.get("source") or ""),
        "settings_path": str(settings.get("path") or ""),
        "settings_error": str(settings.get("error") or ""),
    }


def plan_rename(root, items, policy=POLICY_QUALITY, *, settings=None,
                safe_mode_override="auto") -> dict:
    """重命名计划草稿（不落盘、不写任何文件）。

    ``policy`` ∈ ``quality``（质量后缀）/ ``title-artist`` / ``artist-title``；
    返回 ``{kind, params, items[], skipped[], stats, safe_mode, ...}``。
    """
    policy = str(policy or POLICY_QUALITY).strip().lower()
    if policy not in RENAME_POLICIES:
        raise WriteOpError(
            "E_BAD_ARGS",
            f"--policy 只接受 {' / '.join(RENAME_POLICIES)}，收到：{policy!r}",
            {"policy": policy})
    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    _inject_marks(settings)
    items = list(items or [])
    try:
        if policy == POLICY_QUALITY:
            ops, skipped = build_rename_plan(items)
        else:
            ops, skipped = build_tag_rename_plan(items, policy)
    except Exception as exc:  # noqa: BLE001 —— 原语异常统一收口
        raise WriteOpError("E_INTERNAL", f"重命名计划构建失败：{exc}",
                           {"policy": policy}) from exc
    return _draft("rename", {"policy": policy}, ops, skipped,
                  scanned=len(items), settings=settings,
                  safe_mode=safe_mode, safe_source=safe_source)


def plan_organize(root, items, template=DEFAULT_TEMPLATE, *, settings=None,
                  safe_mode_override="auto") -> dict:
    """目录归整计划草稿（不落盘、不写任何文件）。

    安全模式开启时**直接拒绝**（归整会移动曲库原文件），不生成计划。
    """
    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    if safe_mode:
        raise WriteOpError(
            "E_STATE_CONFLICT",
            "安全模式已开启：目录归整会移动曲库原文件，已拒绝（不生成计划）",
            {"reason": REASON_SAFE_ORGANIZE, "safe_mode_source": safe_source})
    template = str(template or DEFAULT_TEMPLATE)
    reason = validate_template(template)
    if reason:
        raise WriteOpError("E_BAD_ARGS", f"目录归整模板非法：{reason}",
                           {"template": template})
    items = list(items or [])
    try:
        ops, skipped = build_organize_plan(items, root, template)
    except ValueError as exc:
        raise WriteOpError("E_BAD_ARGS", f"目录归整计划生成失败：{exc}",
                           {"template": template}) from exc
    except Exception as exc:  # noqa: BLE001
        raise WriteOpError("E_INTERNAL", f"目录归整计划构建失败：{exc}",
                           {"template": template}) from exc
    return _draft("organize", {"template": template}, ops, skipped,
                  scanned=len(items), settings=settings,
                  safe_mode=safe_mode, safe_source=safe_source)


def plan_dedupe(root, groups, *, settings=None,
                safe_mode_override="auto") -> dict:
    """去重清除计划草稿（不落盘、不写任何文件）。

    ``groups`` 为 ``core.deduper.DupGroup`` 列表：每组保留 ``group.keep``
    （默认评分最高者），其余移入 ``<root>/_待清除/``——**只移动、不删除**，
    可经 journal 撤销，也可经还原清单移回。调用方（CLI）必须与只读
    ``duplicates`` 命令**同源分组**，本函数不重新判定重复。
    安全模式开启时**直接拒绝**（会移动曲库原文件）。
    """
    from core.deduper import build_clear_plan

    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    _inject_marks(settings)
    if safe_mode:
        raise _safe_blocked(KIND_DEDUPE, stage="plan",
                            safe_source=safe_source)
    groups = list(groups or [])
    scanned = sum(len(getattr(g, "items", []) or []) for g in groups)
    try:
        ops, skipped = build_clear_plan(groups, str(root))
    except Exception as exc:  # noqa: BLE001 —— 原语异常统一收口
        raise WriteOpError("E_INTERNAL", f"去重计划构建失败：{exc}",
                           {"groups": len(groups)}) from exc
    items = move_ops_to_items(ops)
    return _draft(KIND_DEDUPE, {"keep_strategy": "score"}, ops, skipped,
                  scanned=scanned, settings=settings, safe_mode=safe_mode,
                  safe_source=safe_source, items=items)


def plan_tag_write(root, edits, *, settings=None,
                   safe_mode_override="auto") -> dict:
    """标签写回计划草稿（原地改写文件标签；不落盘、不写任何文件）。

    ``edits`` 元素为 ``tag_writer.TagEdit`` 或同名字段 dict，``filepath``
    必须是**库内绝对路径**（调用方负责解析，并拒绝 ``..`` 越界 / 库外路径）。
    编辑字段落在 ``params.edits``（**参与 plan_digest**），内容指纹落在草稿
    ``fingerprints``（``create_plan`` 注入顶层键，**不进摘要**，与
    rename / organize「摘要 = 操作身份、指纹 = 现场状态」口径一致）。
    安全模式开启时**直接拒绝**（会改写曲库原文件）。
    """
    from core.tag_writer import TAG_FIELDS, _sha256_file, build_write_plan

    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    _inject_marks(settings)
    if safe_mode:
        raise _safe_blocked(KIND_TAG_WRITE, stage="plan",
                            safe_source=safe_source)
    edits = list(edits or [])
    try:
        ops, skipped = build_write_plan(edits, str(root))
    except Exception as exc:  # noqa: BLE001
        raise WriteOpError("E_INTERNAL", f"标签写回计划构建失败：{exc}",
                           {"edits": len(edits)}) from exc
    items = [_tag_op_to_item(op) for op in ops]
    params_edits, fingerprints = {}, {}
    for op in ops:
        src = str(getattr(op, "filepath", "") or "")
        new = dict(getattr(op, "new", {}) or {})
        params_edits[src] = {
            **{k: str(new.get(k, "") or "") for k in TAG_FIELDS},
            "cover": str(getattr(op, "cover_path", "") or "")}
        fingerprints[src] = _sha256_file(src)
    draft = _draft(KIND_TAG_WRITE, {"edits": params_edits}, ops, skipped,
                   scanned=len(edits), settings=settings, safe_mode=safe_mode,
                   safe_source=safe_source, items=items)
    draft["fingerprints"] = fingerprints
    return draft


def create_plan(root, draft, *, ttl_minutes=plan_store.DEFAULT_TTL_MINUTES,
                versions=None) -> dict:
    """草稿 → 计划文件。空计划不落盘（``saved=False`` / ``plan_id=None``）。"""
    items = list((draft or {}).get("items") or [])
    if not items:
        return {"plan_id": None, "record": None, "path": "", "saved": False,
                "reason": "empty_plan"}
    versions = dict(versions or {})
    fps = (draft or {}).get("fingerprints")
    if fps:
        # tag-write 的内容指纹：顶层键、不进摘要（plan_store 白名单会丢掉 item 额外键）
        versions.setdefault("fingerprints", dict(fps))
    try:
        record = plan_store.build_record(
            root=str(root), kind=draft.get("kind"),
            params=draft.get("params"), items=items,
            safe_mode=draft.get("safe_mode", False),
            safe_mode_source=draft.get("safe_mode_source", ""),
            marks_config=draft.get("marks_config") or {},
            skipped=draft.get("skipped"), stats=draft.get("stats"),
            ttl_minutes=ttl_minutes, versions=versions)
        path = plan_store.save_plan(root, record)
    except ValueError as exc:
        raise WriteOpError("E_BAD_ARGS", f"计划参数非法：{exc}",
                           {"ttl_minutes": ttl_minutes}) from exc
    except plan_store.PlanError as exc:
        raise WriteOpError(exc.code, exc.message,
                           dict(exc.details or {})) from exc
    return {"plan_id": record["plan_id"], "record": record,
            "path": str(path), "saved": True, "reason": ""}


# ---------------------------------------------------------------- 指纹与校验

def _op_src(op) -> str:
    if isinstance(op, dict):
        return str(op.get("src") or op.get("old_path") or "")
    return str(getattr(op, "old_path", "") or "")


def fingerprint_ops(ops) -> list:
    """给 ops（计划 items 或 RenameOp）取当前磁盘指纹（纯只读）。"""
    out = []
    for op in ops or []:
        src = _op_src(op)
        size, mtime = _stat(src)
        out.append({"path": src, "size": size, "mtime": mtime})
    return out


def safe_output_root(root) -> str:
    """``<曲库父>/<曲库名>_安全输出``（与 GUI ``MainWindow._safe_root`` 同口径）。"""
    target = Path(str(root))
    return str(target.parent / f"{target.name}{SAFE_SUFFIX}")


def safe_map(path, root, safe_root="") -> str:
    """把曲库内路径映射到安全输出目录（保留相对子目录，同 ``_safe_map``）。"""
    src = Path(str(path))
    base = Path(str(root)) if root else None
    rel = None
    if base is not None:
        try:
            rel = src.relative_to(base)
        except ValueError:
            rel = None
    if rel is None:
        rel = Path(src.name)
    out = Path(str(safe_root)) if safe_root else Path(safe_output_root(root))
    return str(out / rel)


def _parent_conflict(target: Path) -> bool:
    """目标父路径上存在「同名文件顶替目录」→ True（与 organizer 同口径）。"""
    cur = target.parent
    while True:
        if cur.exists():
            return not cur.is_dir()
        nxt = cur.parent
        if nxt == cur:
            return False
        cur = nxt


def verify_plan(plan, *, safe_mode=False, safe_root="", root="") -> list:
    """全量前置校验，返回冲突列表（空 = 可执行）。纯只读、不写任何文件。

    冲突分类：``src_missing`` / ``src_changed`` / ``dst_exists`` /
    ``parent_conflict``；安全模式下目标按安全输出映射后的路径判定。
    ``tag-write``（原地改写，``dst == src``）按顶层 ``fingerprints`` 的内容
    sha256 校验，缺指纹按冲突处理，且不判目标冲突。
    """
    plan = plan or {}
    kind = str(plan.get("kind") or "")
    fingerprints = dict(plan.get("fingerprints") or {})
    base_root = str(root or plan.get("root") or "")
    conflicts = []
    for item in plan.get("items") or []:
        src = str(item.get("src") or "")
        dst = str(item.get("dst") or "")
        eff_dst = safe_map(dst, base_root, safe_root) if safe_mode else dst
        if not src:
            conflicts.append({"kind": CONFLICT_SRC_MISSING, "path": src})
            continue
        if kind == KIND_TAG_WRITE:
            # 原地改写（dst == src）：按**内容指纹**校验，size+mtime 不足以发现
            # 内容被改；且不判 dst_exists / parent_conflict。
            if not Path(src).is_file():
                conflicts.append({"kind": CONFLICT_SRC_MISSING, "path": src})
                continue
            expected = str(fingerprints.get(src) or "")
            if not expected:
                conflicts.append({
                    "kind": CONFLICT_SRC_CHANGED, "path": src,
                    "note": "计划缺少内容指纹，无法校验（按冲突处理）"})
                continue
            from core.tag_writer import _sha256_file
            try:
                actual = _sha256_file(src)
            except OSError as exc:
                conflicts.append({
                    "kind": CONFLICT_SRC_CHANGED, "path": src,
                    "note": f"读取文件计算指纹失败：{exc}"})
                continue
            if actual != expected:
                conflicts.append({
                    "kind": CONFLICT_SRC_CHANGED, "path": src,
                    "expected": {"sha256": expected},
                    "actual": {"sha256": actual}})
            continue
        size, mtime = _stat(src)
        if size is None:
            conflicts.append({"kind": CONFLICT_SRC_MISSING, "path": src})
            continue
        exp_size, exp_mtime = item.get("src_size"), item.get("src_mtime")
        try:
            exp_size_i = int(exp_size)
            exp_mtime_f = float(exp_mtime)
        except (TypeError, ValueError):
            conflicts.append({
                "kind": CONFLICT_SRC_CHANGED, "path": src,
                "expected": {"size": exp_size, "mtime": exp_mtime},
                "actual": {"size": size, "mtime": mtime},
                "note": "计划缺少可用指纹，无法校验（按冲突处理）"})
            continue
        if exp_size_i != size or abs(exp_mtime_f - mtime) > MTIME_TOL:
            conflicts.append({
                "kind": CONFLICT_SRC_CHANGED, "path": src,
                "expected": {"size": exp_size_i, "mtime": exp_mtime_f},
                "actual": {"size": size, "mtime": mtime}})
            continue
        if eff_dst and Path(eff_dst).exists():
            conflicts.append({"kind": CONFLICT_DST_EXISTS, "path": src,
                              "dst": eff_dst})
            continue
        if eff_dst and _parent_conflict(Path(eff_dst)):
            conflicts.append({"kind": CONFLICT_PARENT_CONFLICT, "path": src,
                              "dst": eff_dst})
            continue
    return conflicts


def _count_kinds(conflicts) -> dict:
    counts = {}
    for c in conflicts or []:
        kind = str(c.get("kind") or "")
        counts[kind] = counts.get(kind, 0) + 1
    return counts


# ---------------------------------------------------------------- 执行

def _journal_action(plan) -> str:
    kind = str((plan or {}).get("kind") or "")
    if kind == "organize":
        return ACTION_ORGANIZE
    if kind == KIND_DEDUPE:
        return ACTION_MOVE
    if kind == KIND_TAG_WRITE:
        return ACTION_TAG_WRITE
    policy = str(((plan or {}).get("params") or {}).get("policy")
                 or POLICY_QUALITY)
    return JOURNAL_BY_POLICY.get(policy, ACTION_RENAME)


def apply_plan(db, plan, *, safe_mode=False, safe_root="",
               journal_action="", begin_note=None, end_summary=None,
               with_results=False, batch_kind="") -> dict:
    """执行计划并记账（**调用方保证已持锁、已过指纹校验**）。

    单条失败不中断；返回 ``ApplyResult``（含 ``batch_id`` / ``failed_items``）。

    Step 5 追加（GUI 写入口复用，**全部可选、默认行为与 CLI 完全一致**）：

    - ``journal_action``：显式指定 journal 动作（GUI 的「重命名 / 标签改名 /
      AI 命名建议」映射），留空仍按 ``params.policy`` 推导；安全模式一律
      ``copy``，不受此参数影响；
    - ``begin_note``：批次开头的 summary；``None`` 保持 ``"CLI <kind>"``，
      ``""`` 表示不写（GUI 现行口径）；
    - ``end_summary``：批次收尾文案；``None`` 保持 ``"CLI <kind>：成功 N，失败 M"``，
      可传字符串或 ``callable(ok, fail) -> str``；
    - ``with_results=True``：额外返回逐条结果 ``results[]``
      （``{src, dst, kind, ok, error}``，顺序与 items 一致，``dst`` 为实际落点），
      GUI 用它打逐条日志与同步表格；tag-write 另带 ``backup``（备份文件实路径）；
    - ``batch_kind``：批次表 ``batches.kind``（与 journal 条目 ``action`` 解耦）。
      留空时：dedupe（非安全模式）记 ``"dedupe"``、其余同 ``journal_action``。
      GUI「隔离区处置」与去重共用 move 动作，但批次类别要记 ``"quarantine"``。
    """
    plan = plan or {}
    kind = str(plan.get("kind") or "")
    plan_root = str(plan.get("root") or "")
    items = list(plan.get("items") or [])
    if not items:
        raise WriteOpError("E_PLAN_INVALID", "计划没有任何条目，无法执行",
                           {"plan_id": plan.get("plan_id")})
    if kind not in plan_store.ALLOWED_KINDS:
        raise WriteOpError("E_PLAN_INVALID", f"计划 kind 非法：{kind!r}",
                           {"kind": kind, "plan_id": plan.get("plan_id")})
    if safe_mode and kind != "rename":
        raise _safe_blocked(kind, stage="apply",
                            plan_id=plan.get("plan_id"))
    if kind == KIND_TAG_WRITE:
        # 原地改写文件内容：不能走通用 execute_ops + record_ops（会丢
        # post_sha256，撤销侧 parse_post_hash 无从校验），走专用分支。
        return _apply_tag_write(db, plan, journal_action=journal_action,
                                begin_note=begin_note, end_summary=end_summary,
                                with_results=with_results,
                                batch_kind=batch_kind)

    journal_action = str(journal_action or "") or _journal_action(plan)
    ops = [RenameOp(str(it.get("src") or ""), str(it.get("dst") or ""),
                    str(it.get("kind") or ""), str(it.get("reason") or ""))
           for it in items]
    eff_root = str(safe_root or "") if safe_mode else ""
    if safe_mode:
        for op in ops:
            op.new_path = safe_map(op.new_path, plan_root, eff_root)
        journal_action = ACTION_COPY

    batch_kind = str(batch_kind or "")
    if not batch_kind:
        batch_kind = ("dedupe" if (not safe_mode and kind == KIND_DEDUPE)
                      else journal_action)
    notes = []
    begin_note = f"CLI {kind}" if begin_note is None else str(begin_note)
    try:
        batch_id = db.begin_batch(batch_kind, begin_note)
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"状态库开启批次失败：{exc}",
                           {"plan_id": plan.get("plan_id")}) from exc

    try:
        if safe_mode:
            results = execute_copy_plan(ops)
        elif kind == "organize":
            results = execute_organize_plan(ops)
        elif kind == KIND_DEDUPE:
            from core.deduper import execute_move_plan
            results = execute_move_plan(ops)
        else:
            results = execute_plan(ops)
    except Exception as exc:  # noqa: BLE001 —— 原语不应抛；真抛了也要收口批次
        results = [(op, False, f"{type(exc).__name__}: {exc}") for op in ops]
        notes.append(f"执行阶段异常，已按整批失败记账：{type(exc).__name__}: {exc}")

    journal_error = ""
    try:
        ok, fail = record_ops(db, batch_id, journal_action, results)
    except sqlite3.Error as exc:
        journal_error = f"记账失败：{exc}"
        ok = sum(1 for _, flag, _ in results if flag)
        fail = len(results) - ok
        notes.append(journal_error)
    if kind == KIND_DEDUPE:
        # 还原清单（GUI「还原清除」用）：new→old 映射；写失败不影响已移动文件
        from core.deduper import CLEAR_DIR_NAME, record_restore_map
        moved = [(str(op.new_path), str(op.old_path))
                 for op, flag, _err in results if flag]
        if moved:
            try:
                record_restore_map(
                    str(Path(plan_root) / CLEAR_DIR_NAME), moved)
            except OSError as exc:
                notes.append(f"还原清单写入失败（不影响已移动文件）：{exc}")
    try:
        if callable(end_summary):
            summary = str(end_summary(ok, fail))
        elif end_summary is None:
            summary = f"CLI {kind}：成功 {ok}，失败 {fail}"
        else:
            summary = str(end_summary)
        db.end_batch(batch_id, summary)
    except sqlite3.Error as exc:
        notes.append(f"批次收尾失败：{exc}")

    failed_items = [{"src": str(op.old_path), "dst": str(op.new_path),
                     "error": str(err or "")}
                    for op, flag, err in results if not flag]
    reversible = journal_action in REVERSIBLE_ACTIONS
    batch = int(batch_id or 0)
    if reversible and batch:
        undo_hint = f"undo {plan_root} {batch} --confirm"
    elif safe_mode:
        undo_hint = "安全模式副本不可自动撤销，需人工处理"
    else:
        undo_hint = ""
    result = {
        "plan_id": plan.get("plan_id"),
        "kind": kind,
        "batch_id": batch,
        "journal_action": journal_action,
        "total": len(ops),
        "applied": int(ok),
        "failed": int(fail),
        "failed_items": failed_items[:MAX_DETAIL_ITEMS],
        "failed_truncated": len(failed_items) > MAX_DETAIL_ITEMS,
        "reversible": bool(reversible),
        "db_backup": True,
        "safe_mode": bool(safe_mode),
        "safe_root": eff_root,
        "undo_hint": undo_hint,
        "notes": notes,
    }
    if journal_error:
        result["journal_error"] = journal_error
    if with_results:
        result["results"] = [
            {"src": str(op.old_path), "dst": str(op.new_path),
             "kind": str(getattr(op, "kind", "") or ""),
             "ok": bool(flag), "error": str(err or "")}
            for op, flag, err in results]
    return result


def _apply_tag_write(db, plan, *, journal_action="", begin_note=None,
                     end_summary=None, with_results=False,
                     batch_kind="") -> dict:
    """``tag-write`` 专用执行：重算计划 → 备份 → 写 → 读回校验 → 原子替换 → 记账。

    - 记账**必须**走 ``core.tag_writer.record_tag_writes``（``src`` = 原文件 /
      ``dst`` = 备份 / ``reason`` 带 ``post_sha256``），否则撤销侧
      ``parse_post_hash`` 无从校验；
    - apply 时按 ``params.edits`` **重算**计划（重新读标签、重算 ``changed``、
      跳过「标签无变化」），不信任计划里记录的旧 ``changed``；
    - 单条失败不中断；失败项原文件保持不动（``execute_write_plan`` 保证）。
    """
    from core.tag_writer import (TAG_FIELDS, build_write_plan,
                                 default_backup_root, execute_write_plan,
                                 record_tag_writes, refresh_track_cache)

    plan = plan or {}
    plan_root = str(plan.get("root") or "")
    items = list(plan.get("items") or [])
    edits_map = dict((plan.get("params") or {}).get("edits") or {})
    raw_edits = []
    for it in items:
        src = str(it.get("src") or "")
        fields = dict(edits_map.get(src) or {})
        if not src or not fields:
            raise WriteOpError(
                "E_PLAN_INVALID", f"计划条目缺少编辑字段：{src or '(空)'}",
                {"plan_id": plan.get("plan_id"), "src": src})
        raw_edits.append({
            "filepath": src,
            **{k: str(fields.get(k, "") or "") for k in TAG_FIELDS},
            "cover": str(fields.get("cover") or "")})

    action = str(journal_action or "") or ACTION_TAG_WRITE
    batch_kind = str(batch_kind or "") or action
    notes = []
    begin_note = (f"CLI {KIND_TAG_WRITE}" if begin_note is None
                  else str(begin_note))
    try:
        batch_id = db.begin_batch(batch_kind, begin_note)
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"状态库开启批次失败：{exc}",
                           {"plan_id": plan.get("plan_id")}) from exc

    results = []
    ok = fail = 0
    backup_root = ""
    try:
        ops, skipped = build_write_plan(raw_edits, plan_root)
        if skipped:
            notes.append("apply 时重算跳过 %d 条：%s" % (
                len(skipped),
                "；".join(f"{Path(s.path).name}←{s.why}"
                          for s in skipped[:5])))
        base_root = plan_root or str(Path(items[0]["src"]).parent)
        backup_root = default_backup_root(base_root, batch_id)
        results = execute_write_plan(ops, backup_root)
        ok, fail = record_tag_writes(db, batch_id, results)
        for op, flag, _err in results:
            if flag:
                try:
                    refresh_track_cache(db, op.filepath)
                except Exception:  # noqa: BLE001 —— 缓存刷新失败不改已写入事实
                    pass
    except Exception as exc:  # noqa: BLE001 —— 原语不应抛；真抛了也要收口批次
        notes.append(f"执行阶段异常，已按整批失败记账：{type(exc).__name__}: {exc}")
        results = []
        ok, fail = 0, len(items)

    try:
        if callable(end_summary):
            summary = str(end_summary(ok, fail))
        elif end_summary is None:
            summary = f"CLI {KIND_TAG_WRITE}：成功 {ok}，失败 {fail}"
        else:
            summary = str(end_summary)
        db.end_batch(batch_id, summary)
    except sqlite3.Error as exc:
        notes.append(f"批次收尾失败：{exc}")

    failed_items = [{"src": str(op.filepath), "dst": str(op.filepath),
                     "error": str(err or "")}
                    for op, flag, err in results if not flag]
    reversible = action in REVERSIBLE_ACTIONS
    batch = int(batch_id or 0)
    result = {
        "plan_id": plan.get("plan_id"),
        "kind": KIND_TAG_WRITE,
        "batch_id": batch,
        "journal_action": action,
        "total": len(items),
        "applied": int(ok),
        "failed": int(fail),
        "failed_items": failed_items[:MAX_DETAIL_ITEMS],
        "failed_truncated": len(failed_items) > MAX_DETAIL_ITEMS,
        "reversible": bool(reversible),
        "db_backup": True,
        "safe_mode": False,
        "safe_root": "",
        "undo_hint": (f"undo {plan_root} {batch} --confirm"
                      if reversible and batch else ""),
        "notes": notes,
        "backup_root": backup_root,
    }
    if with_results:
        # tag-write 行额外带 backup（备份文件实路径）：GUI 逐条日志要展示
        # 「备份: …」，与旧 GUI 直调 execute_write_plan 的 op.backup_path 同口径
        result["results"] = [
            {"src": str(op.filepath), "dst": str(op.filepath),
             "kind": KIND_TAG_WRITE, "ok": bool(flag), "error": str(err or ""),
             "backup": str(op.backup_path or "")}
            for op, flag, err in results]
    return result


def _norm_path(path) -> str:
    try:
        return os.path.normcase(os.path.abspath(str(path)))
    except (OSError, ValueError):
        return str(path)


def _load_plan_for_write(root, plan_id) -> dict:
    """读计划 + 状态闸门（不存在 / 损坏 / 过期 / 已取消 / 已执行 / 已作废）。"""
    try:
        record = plan_store.load_plan(root, plan_id)
    except plan_store.PlanError as exc:
        raise WriteOpError(exc.code, exc.message,
                           dict(exc.details or {}, plan_id=str(plan_id))) from exc
    state = str(record.get("state") or "")
    if record.get("expired"):
        raise WriteOpError("E_PLAN_EXPIRED", f"计划已过期：{plan_id}",
                           {"plan_id": str(plan_id),
                            "expires_at": record.get("expires_at")})
    if state == plan_store.STATE_CANCELLED:
        raise WriteOpError("E_PLAN_CANCELLED", f"计划已取消：{plan_id}",
                           {"plan_id": str(plan_id)})
    if state == plan_store.STATE_APPLIED:
        raise WriteOpError("E_STATE_CONFLICT", f"计划已执行过：{plan_id}",
                           {"plan_id": str(plan_id), "plan_state": state,
                            "batch_id": record.get("batch_id")})
    if state == plan_store.STATE_CONFLICT:
        raise WriteOpError("E_STATE_CONFLICT",
                           f"计划已作废（前置校验冲突）：{plan_id}",
                           {"plan_id": str(plan_id), "plan_state": state})
    if state != plan_store.STATE_CREATED:
        raise WriteOpError("E_PLAN_INVALID", f"计划状态非法：{state!r}",
                           {"plan_id": str(plan_id), "state": state})
    return record


def _mark_conflict(root, plan_id, conflicts) -> None:
    """计划作废（apply 唯一允许的元数据写入）；写不进去也不影响「零写入」结论。"""
    try:
        plan_store.mark_conflict(root, plan_id,
                                 conflicts=list(conflicts)[:MAX_DETAIL_ITEMS])
    except plan_store.PlanError:
        pass


def _lock_error(exc) -> WriteOpError:
    if isinstance(exc, LockBusy):
        return WriteOpError(
            "E_LIB_LOCKED", "曲库正在被另一个写操作占用（稍后重试）",
            dict(getattr(exc, "details", {}) or {}), retryable=True)
    return WriteOpError(
        str(getattr(exc, "code", "") or "E_PATH_NOT_WRITABLE"),
        str(getattr(exc, "message", "") or "曲库锁目录不可用"),
        dict(getattr(exc, "details", {}) or {}))


def run_apply(root, plan_id, *, confirm=False, expect_digest="",
              safe_mode_override="auto", settings=None, db=None) -> dict:
    """按设计书 §3.6 的零写入顺序执行一份计划。

    设置 → 读计划 → ``--confirm`` / ``--expect-digest`` → 取锁 → 指纹全量校验
    → 开状态库 → ``begin_batch`` → 执行 → 记账 → ``end_batch`` → 放锁
    → 计划置 ``applied``。任何一步失败都保证**零文件写入**。
    """
    root = str(root)
    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    _inject_marks(settings)
    record = _load_plan_for_write(root, plan_id)
    kind = str(record.get("kind") or "")
    if safe_mode and kind != "rename":
        raise _safe_blocked(kind, stage="apply", plan_id=str(plan_id),
                            safe_source=safe_source)
    if not confirm:
        raise WriteOpError(
            "E_CONFIRM_REQUIRED",
            "写操作缺少 --confirm（先 show-plan 复核，再带 --confirm 执行）",
            {"plan_id": str(plan_id),
             "plan_digest": record.get("plan_digest"),
             "total": len(record.get("items") or [])})
    digest = str(record.get("plan_digest") or "")
    expect = str(expect_digest or "").strip().lower()
    if expect and expect != digest.lower():
        raise WriteOpError(
            "E_CONFIRM_MISMATCH",
            "确认摘要与计划不符（计划已变化，请重新 show-plan）",
            {"plan_id": str(plan_id), "expected": str(expect_digest),
             "actual": digest})

    notes = []
    plan_root = str(record.get("root") or "")
    if plan_root and _norm_path(plan_root) != _norm_path(root):
        notes.append(f"计划记录的曲库根与本次传入不一致：计划 {plan_root} / "
                     f"本次 {root}（按本次传入执行）")
    if bool(record.get("safe_mode")) != safe_mode:
        notes.append(f"计划生成时 safe_mode={bool(record.get('safe_mode'))}，"
                     f"本次执行按 safe_mode={safe_mode}"
                     f"（来源 {safe_source}）")

    eff_safe_root = safe_output_root(root) if safe_mode else ""
    result = None
    try:
        with library_write_lock(root, command="apply"):
            conflicts = verify_plan(record, safe_mode=safe_mode,
                                    safe_root=eff_safe_root, root=root)
            if conflicts:
                _mark_conflict(root, plan_id, conflicts)
                raise WriteOpError(
                    "E_STATE_CONFLICT",
                    "计划与磁盘现状不符，整批拒绝（零写入）；请重新运行 plan",
                    {"plan_id": str(plan_id),
                     "conflicts": conflicts[:MAX_DETAIL_ITEMS],
                     "counts": _count_kinds(conflicts),
                     "truncated": len(conflicts) > MAX_DETAIL_ITEMS,
                     "hint": "文件已变化，重新运行 plan"})
            own_db = db is None
            handle = db
            if own_db:
                try:
                    handle = LibraryDB(root).open()
                except sqlite3.Error as exc:
                    raise WriteOpError("E_INTERNAL",
                                       f"状态库打开失败：{exc}",
                                       {"root": root}) from exc
            try:
                result = apply_plan(handle, record, safe_mode=safe_mode,
                                    safe_root=eff_safe_root)
            finally:
                if own_db and handle is not None:
                    try:
                        handle.close()
                    except sqlite3.Error:
                        pass
    except (LockBusy, LockUnavailable) as exc:
        raise _lock_error(exc) from exc

    try:
        plan_store.mark_applied(root, plan_id, result["batch_id"])
        result["plan_state"] = plan_store.STATE_APPLIED
    except plan_store.PlanError as exc:
        result["plan_state"] = str(record.get("state") or "")
        result.setdefault("notes", []).append(
            f"计划状态回写失败（文件已执行，batch_id={result['batch_id']}）："
            f"{exc.message}")
    result["notes"] = list(result.get("notes") or []) + notes
    result["root"] = root
    result["safe_mode_source"] = safe_source
    return result


# ---------------------------------------------------------------- 撤销

def _decision_target(row) -> str:
    rel = str((row or {}).get("rel_path") or "")
    subject = str((row or {}).get("subject") or "")
    if rel:
        return rel
    if str((row or {}).get("kind") or "").startswith("mark_"):
        return f"标记 #{subject}"
    return f"决定对象 {subject}" if subject else "决定对象"


def _derive_skips(detail, will_undo, skipped, *, only_blocked=False) -> list:
    """整批请求时补齐「为什么没撤销」的明细（core 整批路径会静默丢掉这些条目）。

    - ``only_blocked=True``（执行路径）：只补**注定撤不了**的条目（已撤销 / 原条目
      失败 / 不可逆），避免与 ``failed`` 计数重复；
    - ``only_blocked=False``（预览路径）：四类全补，含「当前无法撤销」。
    """
    reported = {(str(s.get("source") or ""), int(s.get("entry_id") or 0))
                for s in skipped or []}
    targets = {str(s.get("target") or "") for s in skipped or []}
    planned = {(str(x.get("source") or ""), int(x.get("entry_id") or 0))
               for x in will_undo or []}
    out = [dict(s) for s in skipped or []]
    for e in getattr(detail, "entries", []) or []:
        token = (str(e.source), int(e.entry_id or 0))
        target = str(e.target or "")
        if token in planned or token in reported or (target and target in targets):
            continue
        if e.undone:
            reason = "该条目已撤销"
        elif not e.ok:
            reason = "原条目失败，不可撤销"
        elif not e.reversible:
            reason = "不可自动撤销（需人工处理）"
        elif only_blocked:
            continue
        else:
            reason = "当前无法撤销（文件冲突或不可逆）"
        out.append({"source": str(e.source), "entry_id": int(e.entry_id or 0),
                    "target": target, "reason": reason})
    return out


def _receipt_detail(db, batch_id):
    try:
        bid = int(batch_id)
    except (TypeError, ValueError):
        raise WriteOpError("E_BAD_ARGS", f"批次号必须是整数：{batch_id!r}",
                           {"batch_id": str(batch_id)}) from None
    try:
        detail = receipts_mod.receipt_detail(db, bid)
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"回执读取失败：{exc}",
                           {"batch_id": bid}) from exc
    if detail is None:
        raise WriteOpError("E_BATCH_NOT_FOUND", f"回执批次不存在：#{bid}",
                           {"batch_id": bid})
    return detail


def preview_undo(db, batch_id, entry_ids=None) -> dict:
    """只读预览：将要撤销的条目 + 将跳过的条目与原因（不写任何东西）。"""
    detail = _receipt_detail(db, batch_id)
    try:
        jplan, dplan, skipped = receipts_mod.build_receipt_undo_plan(
            db, int(batch_id), entry_ids=entry_ids)
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"撤销预览失败：{exc}",
                           {"batch_id": int(batch_id)}) from exc
    whole = not entry_ids
    will_undo = []
    for op in jplan:
        will_undo.append({
            "source": "journal",
            "entry_id": int(getattr(op, "journal_id", 0) or 0),
            "src": str(getattr(op, "src", "") or ""),
            "dst": str(getattr(op, "dst", "") or ""),
            "action": str(getattr(op, "action", "") or ""),
            "reason": str(getattr(op, "reason", "") or "")})
    for row in dplan:
        will_undo.append({
            "source": "decision",
            "entry_id": int((row or {}).get("id") or 0),
            "kind": str((row or {}).get("kind") or ""),
            "subject": str((row or {}).get("subject") or ""),
            "target": _decision_target(row)})
    skip_list = [dict(s) for s in skipped or []]
    if whole:
        skip_list = _derive_skips(detail, will_undo, skip_list)
    return {"batch_id": int(batch_id), "kind": str(detail.kind or ""),
            "kind_label": str(detail.kind_label or ""),
            "total": len(will_undo), "will_undo": will_undo,
            "skipped": skip_list,
            "undoable_count": int(detail.undoable_count or 0),
            "undone_count": int(detail.undone_count or 0)}


def prune_dedupe_restore_map(db, undo_batch_id: int,
                             selected_journal_ids=None) -> None:
    """撤销 dedupe / 隔离区批次后，清理 ``_待清除/.restore_map.json`` 死条目。

    v3.2.2：只看本次 undo 批次里 ``ok`` 且 ``action == ACTION_UNDO`` 的行，
    取 ``src`` 父目录名为 ``_待清除`` 的路径（即 manifest 的 key）按目录分组
    调 ``prune_restore_map``；``selected_journal_ids`` 给定时只处理
    ``undo_of`` 命中的条目（条目级撤销）。清理失败不影响已成功的撤销。
    """
    from core.deduper import CLEAR_DIR_NAME, prune_restore_map
    try:
        rows = db.journal_of_batch(int(undo_batch_id))
    except Exception:  # noqa: BLE001 —— 清理是尽力而为，不改判撤销结果
        return
    sel = (set(int(x) for x in selected_journal_ids)
           if selected_journal_ids is not None else None)
    by_dir = {}
    for e in rows:
        if not e.get("ok") or e.get("action") != ACTION_UNDO:
            continue
        if sel is not None and int(e.get("undo_of") or 0) not in sel:
            continue
        src = str(e.get("src") or "")
        if not src:
            continue
        p = Path(src)
        if p.parent.name != CLEAR_DIR_NAME:
            continue
        by_dir.setdefault(str(p.parent), []).append(src)
    for clear_dir, paths in by_dir.items():
        try:
            prune_restore_map(clear_dir, paths)
        except Exception:  # noqa: BLE001
            pass


def undo_batch(db, batch_id, entry_ids=None) -> dict:
    """执行撤销（**调用方保证已持锁**）；批次不存在 → 零写入。"""
    detail = _receipt_detail(db, batch_id)
    whole = not entry_ids
    try:
        ok, fail, skipped, undo_batch_id = receipts_mod.execute_receipt_undo(
            db, int(batch_id), entry_ids=entry_ids)
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"撤销执行失败：{exc}",
                           {"batch_id": int(batch_id)}) from exc
    if (undo_batch_id
            and str(detail.kind or "") in ("dedupe", "quarantine")):
        # v3.2.2：从 _待清除/ 移回原位的撤销（dedupe / 隔离区处置）清掉
        # restore_map 里对应死条目（部分撤销只清本次成功撤销的条目）。
        prune_dedupe_restore_map(db, int(undo_batch_id))
    skip_list = [dict(s) for s in skipped or []]
    if whole:
        skip_list = _derive_skips(detail, [], skip_list, only_blocked=True)
    return {"batch_id": int(batch_id),
            "undo_batch_id": int(undo_batch_id or 0),
            "total": int(ok) + int(fail), "ok": int(ok), "failed": int(fail),
            "skipped": skip_list}


@contextmanager
def readonly_db(root):
    """只读打开状态库（``undo --dry-run`` 预览用）。

    不建库、不建 ``-shm`` / ``-wal``、不 checkpoint、不加锁；带未 checkpoint 的
    WAL 时退回 ``mode=ro``（能看到最新数据）。只读句柄注入 ``LibraryDB`` 实例，
    仅供 ``receipts`` / ``journal`` 的读方法使用，退出时只关原生连接。
    """
    db = LibraryDB(str(root))
    path = db.db_path
    if not path.is_file():
        raise WriteOpError(
            "E_BATCH_NOT_FOUND",
            "该曲库没有状态库（未扫描或从未执行过写操作）",
            {"root": str(root), "db_path": str(path)})
    wal = path.with_name(path.name + "-wal")
    try:
        if wal.is_file() and wal.stat().st_size > 0:
            conn = LibraryDB._connect_readonly(path)  # noqa: SLF001
        else:
            conn = sqlite3.connect(f"{path.resolve().as_uri()}?immutable=1",
                                   uri=True, timeout=5)
            conn.row_factory = sqlite3.Row
    except sqlite3.Error as exc:
        raise WriteOpError("E_INTERNAL", f"状态库只读打开失败：{exc}",
                           {"db_path": str(path)}) from exc
    db._conn = conn  # noqa: SLF001 —— 只注入只读连接，绝不调用 db.close()
    try:
        yield db
    finally:
        db._conn = None  # noqa: SLF001
        try:
            conn.close()
        except sqlite3.Error:
            pass


def run_undo(root, batch_id, *, dry_run=False, entry_ids=None,
             safe_mode_override="auto", settings=None, db=None) -> dict:
    """撤销入口：``dry_run=True`` 只读预览；否则取锁后执行。

    安全模式开启时**拒绝执行**（撤销会把文件移回原位、修改曲库原文件），
    需显式 ``--safe-mode off`` 放行；``dry_run`` 预览不受限。
    """
    root = str(root)
    settings, safe_mode, safe_source = _resolve_settings(settings,
                                                         safe_mode_override)
    if dry_run:
        with readonly_db(root) as handle:
            result = preview_undo(handle, batch_id, entry_ids=entry_ids)
        result.update({
            "root": root, "dry_run": True, "safe_mode": safe_mode,
            "safe_mode_source": safe_source,
            "notes": ["只读预览：未加锁、未写状态库、未动任何文件"]})
        return result

    if safe_mode:
        raise WriteOpError(
            "E_STATE_CONFLICT",
            "安全模式已开启：撤销会把文件移回原位（修改曲库原文件），已拒绝；"
            "确认要撤销请显式 --safe-mode off",
            {"reason": REASON_SAFE_UNDO, "safe_mode_source": safe_source,
             "batch_id": str(batch_id)})
    try:
        with library_write_lock(root, command="undo"):
            own_db = db is None
            handle = db
            if own_db:
                try:
                    handle = LibraryDB(root).open()
                except sqlite3.Error as exc:
                    raise WriteOpError("E_INTERNAL",
                                       f"状态库打开失败：{exc}",
                                       {"root": root}) from exc
            try:
                result = undo_batch(handle, batch_id, entry_ids=entry_ids)
            finally:
                if own_db and handle is not None:
                    try:
                        handle.close()
                    except sqlite3.Error:
                        pass
    except (LockBusy, LockUnavailable) as exc:
        raise _lock_error(exc) from exc
    result.update({"root": root, "dry_run": False, "safe_mode": False,
                   "safe_mode_source": safe_source, "notes": []})
    return result


__all__ = [
    "POLICY_QUALITY", "POLICY_TITLE_ARTIST", "POLICY_ARTIST_TITLE",
    "RENAME_POLICIES", "JOURNAL_BY_POLICY", "SAFE_SUFFIX",
    "REASON_SETTINGS", "REASON_SAFE_ORGANIZE", "REASON_SAFE_UNDO",
    "CONFLICT_SRC_MISSING", "CONFLICT_SRC_CHANGED", "CONFLICT_DST_EXISTS",
    "CONFLICT_PARENT_CONFLICT", "MAX_DETAIL_ITEMS",
    "WriteOpError",
    "plan_rename", "plan_organize", "plan_dedupe", "plan_tag_write",
    "create_plan", "ops_to_items", "move_ops_to_items",
    "fingerprint_ops", "verify_plan", "safe_output_root", "safe_map",
    "apply_plan", "run_apply",
    "preview_undo", "undo_batch", "run_undo", "readonly_db",
]
