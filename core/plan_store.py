#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写操作计划文件存储（DEP-02 配套）—— Phase 3 Step 1。

计划文件：``<root>/.soniccheck/ai/plans/<plan_id>.json``（文件式、不入库，
``SCHEMA_VERSION`` 不变）。

- ``plan_id`` = ``pln_<YYYYMMDDHHMMSS>_<8 位随机 hex>``（时间可读 + 不可预测，不含路径）；
- 原子写（临时文件 + ``os.replace``），失败不留半成品；
- ``schema = "cli.plan/1.0"``；JSON 损坏 / 版本不符 / 缺字段 / 摘要对不上 → ``PlanInvalidError``;
- ``plan_digest`` = 对 ``{kind, params, items(src/dst/kind), safe_mode, marks_config}``
  规范化 JSON 的 sha256（**不含**指纹字段：``src_size`` / ``src_mtime`` 由 apply 前单独校验）;
- TTL：``created_at`` + ``expires_at``，读取时**懒判定**过期（不后台清理）；
- 状态机：``created`` → ``applied`` / ``cancelled`` / ``conflict``；``expired`` 是读取时的
  派生状态；终态文件保留（审计链），``list_plans`` 默认只列未过期的 ``created``，
  损坏文件以 ``state="invalid"`` 如实列出（不静默丢弃）。

异常都带 ``code``（与 CLI 错误码同名），Step 2 / Step 3 直接映射：

===============================  =======================
异常                              code
===============================  =======================
``PlanNotFoundError``            ``E_PLAN_NOT_FOUND``
``PlanInvalidError``             ``E_PLAN_INVALID``
``PlanExpiredError``             ``E_PLAN_EXPIRED``
``PlanCancelledError``           ``E_PLAN_CANCELLED``
``PlanStateError``               ``E_STATE_CONFLICT``
===============================  =======================
"""

import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

PLAN_SCHEMA = "cli.plan/1.0"
PLAN_ID_RE = re.compile(r"^pln_\d{14}_[0-9a-f]{8}$")
PLANS_DIR_PARTS = (".soniccheck", "ai", "plans")

STATE_CREATED = "created"
STATE_APPLIED = "applied"
STATE_CANCELLED = "cancelled"
STATE_CONFLICT = "conflict"
STATE_EXPIRED = "expired"          # 派生状态，不落盘
STATE_INVALID = "invalid"          # 仅 list_plans 的损坏条目使用
KNOWN_STATES = (STATE_CREATED, STATE_APPLIED, STATE_CANCELLED, STATE_CONFLICT)
TERMINAL_STATES = (STATE_APPLIED, STATE_CANCELLED, STATE_CONFLICT)

ALLOWED_KINDS = ("rename", "organize", "dedupe", "tag-write")

DEFAULT_TTL_MINUTES = 1440
MIN_TTL_MINUTES = 5
MAX_TTL_MINUTES = 10080

_REQUIRED_KEYS = ("schema", "plan_id", "root", "kind", "params", "items",
                  "state", "created_at", "expires_at", "plan_digest")


class PlanError(Exception):
    """计划相关错误基类；``code`` 与 CLI 错误码同名。"""

    code = "E_INTERNAL"

    def __init__(self, message: str, details=None):
        super().__init__(message)
        self.message = str(message)
        self.details = dict(details or {})


class PlanNotFoundError(PlanError):
    code = "E_PLAN_NOT_FOUND"


class PlanInvalidError(PlanError):
    code = "E_PLAN_INVALID"


class PlanExpiredError(PlanError):
    code = "E_PLAN_EXPIRED"


class PlanCancelledError(PlanError):
    code = "E_PLAN_CANCELLED"


class PlanStateError(PlanError):
    code = "E_STATE_CONFLICT"


# ---------------------------------------------------------------- 时间

def _now() -> datetime:
    return datetime.now().astimezone()


def _to_dt(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value))
        except (TypeError, ValueError) as exc:
            raise PlanInvalidError(f"时间字段无法解析：{value!r}",
                                   {"value": str(value)}) from exc
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


# ---------------------------------------------------------------- 路径与 id

def plans_dir(root) -> Path:
    """``<root>/.soniccheck/ai/plans``"""
    return Path(root).joinpath(*PLANS_DIR_PARTS)


def new_plan_id(now=None) -> str:
    dt = _to_dt(now) if now is not None else _now()
    return f"pln_{dt.strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}"


def _check_plan_id(plan_id) -> str:
    text = str(plan_id or "")
    if not PLAN_ID_RE.match(text):
        raise PlanInvalidError(
            f"plan_id 格式非法：{text!r}（应为 pln_<14 位时间>_<8 位 hex>）",
            {"plan_id": text})
    return text


def plan_path(root, plan_id) -> Path:
    return plans_dir(root) / f"{_check_plan_id(plan_id)}.json"


# ---------------------------------------------------------------- 摘要

def _canonical(payload) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def compute_digest(record: dict) -> str:
    """对 ``{kind, params, items(src/dst/kind), safe_mode, marks_config}`` 取 sha256。"""
    items = [{"src": it.get("src"), "dst": it.get("dst"), "kind": it.get("kind")}
             for it in (record.get("items") or [])]
    payload = {
        "kind": record.get("kind"),
        "params": record.get("params") or {},
        "items": items,
        "safe_mode": bool(record.get("safe_mode")),
        "marks_config": record.get("marks_config") or {},
    }
    return hashlib.sha256(_canonical(payload)).hexdigest()


# ---------------------------------------------------------------- 构建

def _normalize_items(items) -> list:
    out = []
    for idx, raw in enumerate(items or []):
        if not isinstance(raw, dict):
            raise PlanInvalidError(f"items[{idx}] 不是对象", {"index": idx})
        for key in ("src", "dst", "kind"):
            if not raw.get(key):
                raise PlanInvalidError(f"items[{idx}] 缺少 {key}",
                                       {"index": idx, "missing": key})
        out.append({
            "src": str(raw["src"]),
            "dst": str(raw["dst"]),
            "kind": str(raw["kind"]),
            "reason": str(raw.get("reason") or ""),
            "src_size": raw.get("src_size"),
            "src_mtime": raw.get("src_mtime"),
        })
    return out


def build_record(*, root, kind, params, items, safe_mode=False,
                 safe_mode_source="", marks_config=None, skipped=None,
                 stats=None, ttl_minutes=DEFAULT_TTL_MINUTES, created_at=None,
                 plan_id=None, versions=None) -> dict:
    """组装一份计划记录（不落盘）。``ttl_minutes`` 越界 / ``kind`` 未知抛 ``ValueError``。"""
    kind = str(kind or "")
    if kind not in ALLOWED_KINDS:
        raise ValueError(f"kind 只支持 {ALLOWED_KINDS}，收到：{kind!r}")
    try:
        ttl = int(ttl_minutes)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"ttl_minutes 必须是整数：{ttl_minutes!r}") from exc
    if not (MIN_TTL_MINUTES <= ttl <= MAX_TTL_MINUTES):
        raise ValueError(
            f"ttl_minutes 需在 {MIN_TTL_MINUTES}~{MAX_TTL_MINUTES} 之间，收到：{ttl}")
    created = _to_dt(created_at) if created_at is not None else _now()
    pid = _check_plan_id(plan_id) if plan_id else new_plan_id(created)
    record = {
        "schema": PLAN_SCHEMA,
        "plan_id": pid,
        "root": str(root),
        "kind": kind,
        "params": dict(params or {}),
        "safe_mode": bool(safe_mode),
        "safe_mode_source": str(safe_mode_source or ""),
        "marks_config": dict(marks_config or {}),
        "items": _normalize_items(items),
        "skipped": [dict(s) for s in (skipped or [])],
        "stats": dict(stats or {}),
        "state": STATE_CREATED,
        "created_at": _iso(created),
        "expires_at": _iso(created + timedelta(minutes=ttl)),
        "ttl_minutes": ttl,
        "batch_id": None,
        "applied_at": None,
        "cancelled_at": None,
        "conflict_at": None,
        "conflicts": [],
    }
    for key, value in (versions or {}).items():
        record.setdefault(key, value)
    record["plan_digest"] = compute_digest(record)
    return record


# ---------------------------------------------------------------- 落盘与读取

def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(path))
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def save_plan(root, record: dict) -> Path:
    """原子写计划文件，返回路径。写前做结构与摘要校验（不写坏文件）。"""
    if not isinstance(record, dict):
        raise PlanInvalidError("计划记录不是对象")
    _validate_record(record, expect_plan_id=record.get("plan_id"))
    path = plan_path(root, record["plan_id"])
    _atomic_write_json(path, record)
    return path


def _validate_record(record, *, expect_plan_id=None) -> None:
    if not isinstance(record, dict):
        raise PlanInvalidError("计划文件内容不是 JSON 对象")
    schema = record.get("schema")
    if schema != PLAN_SCHEMA:
        raise PlanInvalidError(
            f"计划 schema 不符：{schema!r}（期望 {PLAN_SCHEMA}）",
            {"schema": str(schema), "expected": PLAN_SCHEMA})
    pid = _check_plan_id(record.get("plan_id"))
    if expect_plan_id is not None and pid != str(expect_plan_id):
        raise PlanInvalidError(
            f"计划文件里的 plan_id 与文件名不一致：{pid} != {expect_plan_id}",
            {"plan_id": pid, "expected": str(expect_plan_id)})
    missing = [k for k in _REQUIRED_KEYS if k not in record]
    if missing:
        raise PlanInvalidError(f"计划文件缺字段：{missing}", {"missing": missing})
    if record.get("kind") not in ALLOWED_KINDS:
        raise PlanInvalidError(f"计划 kind 非法：{record.get('kind')!r}",
                               {"kind": str(record.get("kind"))})
    if record.get("state") not in KNOWN_STATES:
        raise PlanInvalidError(f"计划 state 非法：{record.get('state')!r}",
                               {"state": str(record.get("state"))})
    items = record.get("items")
    if not isinstance(items, list):
        raise PlanInvalidError("计划 items 不是数组")
    _normalize_items(items)          # 逐条结构校验（不改动原记录）
    _to_dt(record.get("created_at"))
    _to_dt(record.get("expires_at"))
    digest = record.get("plan_digest")
    actual = compute_digest(record)
    if str(digest) != actual:
        raise PlanInvalidError(
            "计划摘要与内容不符（文件被改过或已损坏）",
            {"plan_digest": str(digest), "actual": actual})


def load_plan(root, plan_id, *, now=None) -> dict:
    """读计划并校验；返回记录 + 派生字段 ``expired`` / ``effective_state``。"""
    path = plan_path(root, plan_id)
    if not path.is_file():
        raise PlanNotFoundError(f"计划不存在：{plan_id}",
                                {"plan_id": str(plan_id), "path": str(path)})
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PlanInvalidError(f"计划文件读取失败：{exc}",
                               {"plan_id": str(plan_id)}) from exc
    try:
        record = json.loads(raw)
    except ValueError as exc:
        raise PlanInvalidError(f"计划文件不是合法 JSON：{exc}",
                               {"plan_id": str(plan_id)}) from exc
    _validate_record(record, expect_plan_id=plan_id)
    moment = _to_dt(now) if now is not None else _now()
    expired = (_to_dt(record["expires_at"]) <= moment
               and record.get("state") == STATE_CREATED)
    record = dict(record)
    record["expired"] = bool(expired)
    record["effective_state"] = STATE_EXPIRED if expired else record["state"]
    return record


def summarize(record: dict) -> dict:
    """列表用的摘要（不含 items 明细）。"""
    items = record.get("items") or []
    return {
        "plan_id": record.get("plan_id"),
        "kind": record.get("kind"),
        "state": record.get("state"),
        "effective_state": record.get("effective_state", record.get("state")),
        "expired": bool(record.get("expired")),
        "created_at": record.get("created_at"),
        "expires_at": record.get("expires_at"),
        "ttl_minutes": record.get("ttl_minutes"),
        "params": record.get("params") or {},
        "safe_mode": bool(record.get("safe_mode")),
        "safe_mode_source": record.get("safe_mode_source", ""),
        "total": len(items),
        "skipped": len(record.get("skipped") or []),
        "batch_id": record.get("batch_id"),
        "plan_digest": record.get("plan_digest"),
        "root": record.get("root"),
    }


def list_plans(root, *, include_terminal: bool = False, limit: int = 50,
              now=None) -> list:
    """列计划摘要。

    - 默认只列「未过期且仍为 ``created``」的计划；``include_terminal=True``（CLI ``--all``）
      连同 ``applied`` / ``cancelled`` / ``conflict`` / 已过期一起列；
    - 损坏文件以 ``state="invalid"`` + ``error`` 如实列出（不静默丢弃），并占 ``limit`` 名额；
    - 排序：按 ``created_at`` 倒序，损坏条目（无有效时间）排在最后。
    """
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, 500))
    directory = plans_dir(root)
    if not directory.is_dir():
        return []
    moment = _to_dt(now) if now is not None else _now()
    valid, invalid = [], []
    for path in sorted(directory.glob("*.json")):
        stem = path.stem
        if not PLAN_ID_RE.match(stem):
            invalid.append({"plan_id": stem, "state": STATE_INVALID,
                            "error": "plan_id 文件名格式非法", "path": str(path)})
            continue
        try:
            record = load_plan(root, stem, now=moment)
        except PlanError as exc:
            invalid.append({"plan_id": stem, "state": STATE_INVALID,
                            "error": exc.message, "path": str(path),
                            "code": exc.code})
            continue
        summary = summarize(record)
        summary["path"] = str(path)
        if include_terminal or summary["effective_state"] == STATE_CREATED:
            valid.append(summary)
    valid.sort(key=lambda s: str(s.get("created_at") or ""), reverse=True)
    return (valid + invalid)[:limit]


# ---------------------------------------------------------------- 状态迁移

def _require_created(record: dict, action: str) -> None:
    state = record.get("state")
    pid = record.get("plan_id")
    if record.get("expired"):
        raise PlanExpiredError(f"计划已过期（{action}）：{pid}",
                               {"plan_id": pid, "expires_at": record.get("expires_at")})
    if state == STATE_CANCELLED:
        raise PlanCancelledError(f"计划已取消（{action}）：{pid}", {"plan_id": pid})
    if state == STATE_APPLIED:
        raise PlanStateError(f"计划已执行过（{action}）：{pid}",
                            {"plan_id": pid, "plan_state": STATE_APPLIED,
                             "batch_id": record.get("batch_id")})
    if state == STATE_CONFLICT:
        raise PlanStateError(f"计划已作废（{action}）：{pid}",
                            {"plan_id": pid, "plan_state": STATE_CONFLICT})
    if state != STATE_CREATED:
        raise PlanInvalidError(f"计划状态非法（{action}）：{state!r}",
                               {"plan_id": pid, "state": str(state)})


def _persist_transition(root, record: dict, *, now=None) -> dict:
    """把状态迁移写回文件（保留原 created_at / plan_digest 等不变）。"""
    stored = {k: v for k, v in record.items()
              if k not in ("expired", "effective_state")}
    _validate_record(stored, expect_plan_id=stored.get("plan_id"))
    save_plan(root, stored)
    return load_plan(root, stored["plan_id"], now=now)


def mark_applied(root, plan_id, batch_id, *, now=None) -> dict:
    """``created`` → ``applied``（记录 ``batch_id`` / ``applied_at``）。"""
    record = load_plan(root, plan_id, now=now)
    _require_created(record, "apply")
    record["state"] = STATE_APPLIED
    record["batch_id"] = int(batch_id)
    record["applied_at"] = _iso(_to_dt(now) if now is not None else _now())
    return _persist_transition(root, record, now=now)


def mark_cancelled(root, plan_id, *, now=None) -> dict:
    """``created`` → ``cancelled``（文件保留，审计链不丢）。"""
    record = load_plan(root, plan_id, now=now)
    _require_created(record, "cancel")
    record["state"] = STATE_CANCELLED
    record["cancelled_at"] = _iso(_to_dt(now) if now is not None else _now())
    return _persist_transition(root, record, now=now)


def mark_conflict(root, plan_id, *, conflicts=None, now=None) -> dict:
    """``created`` → ``conflict``（apply 前置校验失败，计划作废、需重新 plan）。"""
    record = load_plan(root, plan_id, now=now)
    _require_created(record, "conflict")
    record["state"] = STATE_CONFLICT
    record["conflict_at"] = _iso(_to_dt(now) if now is not None else _now())
    record["conflicts"] = list(conflicts or [])
    return _persist_transition(root, record, now=now)


#: CLI ``cancel-plan`` 的入口名
cancel_plan = mark_cancelled


__all__ = [
    "PLAN_SCHEMA", "STATE_CREATED", "STATE_APPLIED", "STATE_CANCELLED",
    "STATE_CONFLICT", "STATE_EXPIRED", "STATE_INVALID", "ALLOWED_KINDS",
    "DEFAULT_TTL_MINUTES", "MIN_TTL_MINUTES", "MAX_TTL_MINUTES",
    "PlanError", "PlanNotFoundError", "PlanInvalidError", "PlanExpiredError",
    "PlanCancelledError", "PlanStateError", "plans_dir", "plan_path",
    "new_plan_id", "compute_digest", "build_record", "save_plan", "load_plan",
    "summarize", "list_plans", "mark_applied", "mark_cancelled",
    "mark_conflict", "cancel_plan",
]
