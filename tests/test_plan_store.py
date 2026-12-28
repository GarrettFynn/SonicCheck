#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""core/plan_store.py 回归（Phase 3 Step 1 / DEP-02 配套）。

A. 常量 / plan_id / 路径；B. build_record 校验与摘要；C. save/load 往返 + 原子写 + 规范化；
D. 损坏与防路径穿越；E. TTL 懒过期；F. 状态机；G. list_plans；H. 只写 plans 目录 + 扫描器排除。
运行: python tests/test_plan_store.py
"""

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import plan_store as ps  # noqa: E402

PASS = FAIL = 0
_TMP = ""


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name} {detail}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def _lib(name: str) -> Path:
    p = Path(_TMP) / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def _items(n: int = 2) -> list:
    return [{"src": f"D:/lib/a{i}.flac", "dst": f"D:/lib/b{i}.flac",
             "kind": "rename", "reason": "规则命中",
             "src_size": 100 + i, "src_mtime": 1700000000.0 + i}
            for i in range(n)]


def _mk(root, **kw) -> dict:
    params = dict(kw.pop("params", {"template": "{artist}/{title}"}))
    items = kw.pop("items", None) or _items()
    return ps.build_record(root=root, kind=kw.pop("kind", "rename"),
                           params=params, items=items, **kw)


def _expect(exc_type, fn, *a, **kw):
    """跑 fn，期望抛 exc_type；返回异常对象（没抛返回 None）。"""
    try:
        fn(*a, **kw)
    except exc_type as exc:
        return exc
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def section_a() -> None:
    print("\n[A] 常量 / plan_id / 路径")
    lib = _lib("lib_a")
    check("A1 schema = cli.plan/1.0", ps.PLAN_SCHEMA == "cli.plan/1.0")
    check("A2 状态常量",
          (ps.STATE_CREATED, ps.STATE_APPLIED, ps.STATE_CANCELLED,
           ps.STATE_CONFLICT, ps.STATE_EXPIRED, ps.STATE_INVALID)
          == ("created", "applied", "cancelled", "conflict", "expired", "invalid"))
    check("A3 TTL 边界 5 / 1440 / 10080",
          (ps.MIN_TTL_MINUTES, ps.DEFAULT_TTL_MINUTES, ps.MAX_TTL_MINUTES)
          == (5, 1440, 10080))
    check("A4 plans 目录 = <root>/.soniccheck/ai/plans",
          ps.plans_dir(lib) == lib / ".soniccheck" / "ai" / "plans",
          str(ps.plans_dir(lib)))

    now = datetime(2026, 12, 27, 10, 30, 15).astimezone()
    pid = ps.new_plan_id(now)
    check("A5 plan_id 格式 pln_<14 位时间>_<8 位 hex>",
          bool(re.match(r"^pln_\d{14}_[0-9a-f]{8}$", pid))
          and pid.startswith("pln_20261227103015_"), pid)
    check("A6 plan_id 不重复", len({ps.new_plan_id() for _ in range(200)}) == 200)
    check("A7 plan_path 用 plan_id 拼文件名",
          ps.plan_path(lib, pid) == ps.plans_dir(lib) / f"{pid}.json")


def section_b() -> None:
    print("\n[B] build_record 校验与摘要")
    lib = _lib("lib_b")
    rec = _mk(lib, safe_mode=True, safe_mode_source="portable-ini",
              marks_config={"true": "[T]", "fake": "[F]", "position": "suffix"},
              skipped=[{"path": "x.flac", "why": "无变化"}],
              stats={"total": 2, "will_change": 2},
              versions={"app_version": "3.1.0", "engine_version": 1,
                        "schema_version": 6})
    check("B1 默认字段齐全",
          rec["schema"] == ps.PLAN_SCHEMA and rec["state"] == ps.STATE_CREATED
          and rec["batch_id"] is None and rec["applied_at"] is None
          and rec["conflicts"] == [] and rec["ttl_minutes"] == 1440)
    check("B2 items 归一化（保留指纹字段）",
          len(rec["items"]) == 2
          and set(rec["items"][0]) == {"src", "dst", "kind", "reason",
                                       "src_size", "src_mtime"},
          str(sorted(rec["items"][0])))
    check("B3 versions 原样带上（不升 schema）",
          rec["app_version"] == "3.1.0" and rec["engine_version"] == 1
          and rec["schema_version"] == 6)
    check("B4 created_at / expires_at 相差 TTL",
          (ps._to_dt(rec["expires_at"]) - ps._to_dt(rec["created_at"]))
          == timedelta(minutes=1440))
    check("B5 摘要 = 64 位 hex", bool(re.match(r"^[0-9a-f]{64}$",
                                              rec["plan_digest"])))

    same = _mk(lib, safe_mode=True, safe_mode_source="portable-ini",
               marks_config={"true": "[T]", "fake": "[F]", "position": "suffix"},
               skipped=[{"path": "x.flac", "why": "无变化"}],
               stats={"total": 2, "will_change": 2},
               versions={"app_version": "3.1.0", "engine_version": 1,
                         "schema_version": 6})
    check("B6 同内容同摘要（与 plan_id / 时间无关）",
          same["plan_digest"] == rec["plan_digest"])

    changed = _mk(lib, items=[{"src": "D:/lib/a0.flac", "dst": "D:/lib/ZZZ.flac",
                               "kind": "rename"}])
    check("B7 改 dst → 摘要变化", changed["plan_digest"] != rec["plan_digest"])

    re_finger = _mk(lib, items=[{"src": "D:/lib/a0.flac", "dst": "D:/lib/b0.flac",
                                 "kind": "rename", "src_size": 1,
                                 "src_mtime": 2.0},
                                {"src": "D:/lib/a1.flac", "dst": "D:/lib/b1.flac",
                                 "kind": "rename", "src_size": 3,
                                 "src_mtime": 4.0}])
    plain = _mk(lib, items=[{"src": "D:/lib/a0.flac", "dst": "D:/lib/b0.flac",
                             "kind": "rename"},
                            {"src": "D:/lib/a1.flac", "dst": "D:/lib/b1.flac",
                             "kind": "rename"}])
    check("B8 指纹（size/mtime）不进摘要",
          re_finger["plan_digest"] == plain["plan_digest"])

    for bad_ttl in (4, 10081, 0, -1):
        exc = _expect(ValueError, _mk, lib, ttl_minutes=bad_ttl)
        check(f"B9 ttl_minutes={bad_ttl} 被拒", isinstance(exc, ValueError),
              type(exc).__name__)
    check("B9b ttl_minutes 非整数被拒",
          isinstance(_expect(ValueError, _mk, lib, ttl_minutes="abc"), ValueError))
    check("B10 未知 kind 被拒",
          isinstance(_expect(ValueError, _mk, lib, kind="bogus"), ValueError))
    check("B10b dedupe / tag-write 已是合法 kind",
          ps.ALLOWED_KINDS == ("rename", "organize", "dedupe", "tag-write"),
          str(ps.ALLOWED_KINDS))
    exc = _expect(ps.PlanInvalidError, _mk, lib,
                  items=[{"src": "a", "kind": "rename"}])
    check("B11 item 缺 dst → PlanInvalidError",
          isinstance(exc, ps.PlanInvalidError) and exc.code == "E_PLAN_INVALID")
    check("B12 items 不是对象 → PlanInvalidError",
          isinstance(_expect(ps.PlanInvalidError, _mk, lib, items=["x"]),
                     ps.PlanInvalidError))
    check("B13 非法 plan_id 被拒",
          isinstance(_expect(ps.PlanInvalidError, _mk, lib, plan_id="pln_bad"),
                     ps.PlanInvalidError))


def section_c() -> None:
    print("\n[C] save / load 往返")
    lib = _lib("lib_c")
    rec = _mk(lib, safe_mode=False)
    path = ps.save_plan(lib, rec)
    check("C1 落在 plans 目录、文件名 = plan_id",
          path == ps.plans_dir(lib) / f"{rec['plan_id']}.json" and path.is_file())
    raw = path.read_text(encoding="utf-8")
    check("C2 文件是 UTF-8 JSON、以换行结尾", raw.endswith("\n")
          and json.loads(raw)["plan_id"] == rec["plan_id"])
    leftovers = [p.name for p in ps.plans_dir(lib).iterdir() if ".tmp-" in p.name]
    check("C3 原子写不留临时文件", not leftovers, str(leftovers))

    loaded = ps.load_plan(lib, rec["plan_id"])
    check("C4 往返字段一致",
          all(loaded[k] == rec[k] for k in ("plan_id", "kind", "params", "items",
                                            "plan_digest", "state", "created_at",
                                            "expires_at")))
    check("C5 派生字段：未过期 + effective_state=created",
          loaded["expired"] is False
          and loaded["effective_state"] == ps.STATE_CREATED)
    check("C6 落盘记录不含派生字段",
          "expired" not in json.loads(raw)
          and "effective_state" not in json.loads(raw))

    # 缩进 / 键序 / 行尾不同，摘要与内容仍一致
    payload = json.loads(raw)
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                               indent=8) + "\r\n", encoding="utf-8")
    again = ps.load_plan(lib, rec["plan_id"])
    check("C7 重新排版不影响摘要校验",
          again["plan_digest"] == rec["plan_digest"])

    # 保存前校验：坏记录不落盘
    bad = dict(rec)
    bad["items"] = [{"src": "a", "dst": "b", "kind": "rename"}]
    exc = _expect(ps.PlanInvalidError, ps.save_plan, lib, bad)
    check("C8 摘要对不上的记录不落盘",
          isinstance(exc, ps.PlanInvalidError)
          and not (ps.plans_dir(lib) / f"{rec['plan_id']}.json").read_text(
              encoding="utf-8").count('"dst": "D:/lib/ZZZ'))


def section_d() -> None:
    print("\n[D] 损坏与防路径穿越")
    lib = _lib("lib_d")
    pid = ps.new_plan_id()

    exc = _expect(ps.PlanNotFoundError, ps.load_plan, lib, pid)
    check("D1 不存在 → PlanNotFoundError / E_PLAN_NOT_FOUND",
          isinstance(exc, ps.PlanNotFoundError)
          and exc.code == "E_PLAN_NOT_FOUND" and exc.details["plan_id"] == pid)

    for bad_id in ("../evil", "..\\evil", "pln_20260101000000_abcdef12/../x",
                   "", "PLN_20260101000000_ABCDEF12", "pln_2026010100000_abcdef12"):
        exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, bad_id)
        check(f"D2 非法 plan_id 被拒：{bad_id!r}",
              isinstance(exc, ps.PlanInvalidError)
              and exc.code == "E_PLAN_INVALID")
    check("D3 路径穿越不会在库外建文件",
          not (Path(_TMP) / "evil.json").exists()
          and not (lib.parent / "evil.json").exists())

    def _write(name: str, text: str) -> Path:
        p = ps.plans_dir(lib) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    _write(f"{pid}.json", "{不是 JSON")
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D4 JSON 损坏 → PlanInvalidError",
          isinstance(exc, ps.PlanInvalidError) and "JSON" in exc.message)

    _write(f"{pid}.json", json.dumps({"schema": "cli.plan/0.9"},
                                     ensure_ascii=False))
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D5 schema 不符 → PlanInvalidError（带 expected）",
          isinstance(exc, ps.PlanInvalidError)
          and exc.details.get("expected") == ps.PLAN_SCHEMA)

    good = _mk(lib, plan_id=pid)
    other = _mk(lib, plan_id=ps.new_plan_id())
    _write(f"{pid}.json", json.dumps({k: v for k, v in good.items()
                                      if k != "plan_digest"},
                                     ensure_ascii=False))
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D6 缺字段 → PlanInvalidError（列出 missing）",
          isinstance(exc, ps.PlanInvalidError)
          and "plan_digest" in exc.details.get("missing", []))

    tampered = json.loads(json.dumps(good))
    tampered["items"][0]["dst"] = "D:/lib/偷偷改.flac"
    _write(f"{pid}.json", json.dumps(tampered, ensure_ascii=False))
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D7 内容被改（摘要不符）→ PlanInvalidError + actual",
          isinstance(exc, ps.PlanInvalidError)
          and exc.details.get("actual") == ps.compute_digest(tampered))

    _write(f"{pid}.json", json.dumps(other, ensure_ascii=False))   # id 与文件名不符
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D8 文件名与 plan_id 不一致 → PlanInvalidError",
          isinstance(exc, ps.PlanInvalidError)
          and exc.details.get("expected") == pid
          and exc.details.get("plan_id") == other["plan_id"])

    _write(f"{pid}.json", json.dumps({**good, "state": "done"},
                                     ensure_ascii=False))
    exc = _expect(ps.PlanInvalidError, ps.load_plan, lib, pid)
    check("D9 非法 state → PlanInvalidError",
          isinstance(exc, ps.PlanInvalidError)
          and exc.details.get("state") == "done")

    _write(f"{pid}.json", json.dumps({**good, "created_at": "不是时间"},
                                     ensure_ascii=False))
    check("D10 时间字段损坏 → PlanInvalidError",
          isinstance(_expect(ps.PlanInvalidError, ps.load_plan, lib, pid),
                     ps.PlanInvalidError))


def section_e() -> None:
    print("\n[E] TTL 懒过期")
    lib = _lib("lib_e")
    created = datetime.now().astimezone() - timedelta(hours=3)
    rec = _mk(lib, created_at=created, ttl_minutes=60)
    ps.save_plan(lib, rec)

    fresh = ps.load_plan(lib, rec["plan_id"], now=created + timedelta(minutes=30))
    check("E1 未到点：created / expired=False",
          fresh["expired"] is False
          and fresh["effective_state"] == ps.STATE_CREATED)

    edge = ps.load_plan(lib, rec["plan_id"], now=created + timedelta(minutes=60))
    check("E2 正好到点即过期（含等号）",
          edge["expired"] is True
          and edge["effective_state"] == ps.STATE_EXPIRED)

    late = ps.load_plan(lib, rec["plan_id"], now=created + timedelta(minutes=61))
    check("E3 过期后 state 仍为 created（过期是派生，不改盘）",
          late["state"] == ps.STATE_CREATED and late["expired"] is True)

    on_disk = json.loads(ps.plan_path(lib, rec["plan_id"]).read_text(
        encoding="utf-8"))
    check("E4 过期不改写文件（懒判定、无后台清理）",
          on_disk["state"] == ps.STATE_CREATED
          and "expired" not in on_disk)

    check("E5 默认 now 用当前时间（该计划早已过期）",
          ps.load_plan(lib, rec["plan_id"])["expired"] is True)

    exc = _expect(ps.PlanExpiredError, ps.mark_applied, lib, rec["plan_id"], 1,
                  now=created + timedelta(minutes=61))
    check("E6 过期计划 apply → PlanExpiredError / E_PLAN_EXPIRED",
          isinstance(exc, ps.PlanExpiredError) and exc.code == "E_PLAN_EXPIRED")
    exc = _expect(ps.PlanExpiredError, ps.mark_cancelled, lib, rec["plan_id"],
                  now=created + timedelta(minutes=61))
    check("E7 过期计划 cancel → PlanExpiredError",
          isinstance(exc, ps.PlanExpiredError))


def section_f() -> None:
    print("\n[F] 状态机")
    lib = _lib("lib_f")

    r1 = _mk(lib)
    ps.save_plan(lib, r1)
    applied = ps.mark_applied(lib, r1["plan_id"], 42)
    check("F1 created → applied（记 batch_id / applied_at）",
          applied["state"] == ps.STATE_APPLIED and applied["batch_id"] == 42
          and bool(applied["applied_at"]))
    check("F2 迁移后摘要不变",
          applied["plan_digest"] == r1["plan_digest"])
    check("F3 终态文件保留",
          ps.plan_path(lib, r1["plan_id"]).is_file())

    exc = _expect(ps.PlanStateError, ps.mark_applied, lib, r1["plan_id"], 43)
    check("F4 重复 apply → PlanStateError / E_STATE_CONFLICT",
          isinstance(exc, ps.PlanStateError)
          and exc.code == "E_STATE_CONFLICT"
          and exc.details.get("plan_state") == ps.STATE_APPLIED)
    check("F5 applied 后 cancel / conflict 都被拒",
          isinstance(_expect(ps.PlanStateError, ps.mark_cancelled, lib,
                             r1["plan_id"]), ps.PlanStateError)
          and isinstance(_expect(ps.PlanStateError, ps.mark_conflict, lib,
                                 r1["plan_id"]), ps.PlanStateError))
    check("F6 重复 apply 没改坏 batch_id",
          ps.load_plan(lib, r1["plan_id"])["batch_id"] == 42)

    r2 = _mk(lib)
    ps.save_plan(lib, r2)
    cancelled = ps.mark_cancelled(lib, r2["plan_id"])
    check("F7 created → cancelled（文件保留）",
          cancelled["state"] == ps.STATE_CANCELLED
          and bool(cancelled["cancelled_at"])
          and ps.plan_path(lib, r2["plan_id"]).is_file())
    exc = _expect(ps.PlanCancelledError, ps.mark_applied, lib, r2["plan_id"], 1)
    check("F8 已取消再 apply → PlanCancelledError / E_PLAN_CANCELLED",
          isinstance(exc, ps.PlanCancelledError)
          and exc.code == "E_PLAN_CANCELLED")
    check("F9 已取消再 cancel → PlanCancelledError",
          isinstance(_expect(ps.PlanCancelledError, ps.mark_cancelled, lib,
                             r2["plan_id"]), ps.PlanCancelledError))
    check("F10 cancel_plan 是 mark_cancelled 的别名",
          ps.cancel_plan is ps.mark_cancelled)

    r3 = _mk(lib)
    ps.save_plan(lib, r3)
    conflicts = [{"path": "a.flac", "kind": "src_changed"}]
    conflicted = ps.mark_conflict(lib, r3["plan_id"], conflicts=conflicts)
    check("F11 created → conflict（记冲突清单）",
          conflicted["state"] == ps.STATE_CONFLICT
          and conflicted["conflicts"] == conflicts
          and bool(conflicted["conflict_at"]))
    exc = _expect(ps.PlanStateError, ps.mark_applied, lib, r3["plan_id"], 1)
    check("F12 conflict 后 apply → PlanStateError",
          isinstance(exc, ps.PlanStateError)
          and exc.details.get("plan_state") == ps.STATE_CONFLICT)

    exc = _expect(ps.PlanNotFoundError, ps.mark_applied, lib, ps.new_plan_id(), 1)
    check("F13 对不存在的计划迁移 → PlanNotFoundError",
          isinstance(exc, ps.PlanNotFoundError))
    exc = _expect(ps.PlanInvalidError, ps.mark_cancelled, lib, "../x")
    check("F14 非法 plan_id 迁移 → PlanInvalidError",
          isinstance(exc, ps.PlanInvalidError))


def section_g() -> None:
    print("\n[G] list_plans")
    lib = _lib("lib_g")
    base = datetime(2026, 12, 27, 8, 0, 0).astimezone()
    old = _mk(lib, created_at=base)
    new = _mk(lib, created_at=base + timedelta(minutes=30))
    applied = _mk(lib, created_at=base + timedelta(minutes=10))
    cancelled = _mk(lib, created_at=base + timedelta(minutes=20))
    stale = _mk(lib, created_at=base - timedelta(days=3), ttl_minutes=60)
    for rec in (old, new, applied, cancelled, stale):
        ps.save_plan(lib, rec)
    ps.mark_applied(lib, applied["plan_id"], 7,
                    now=base + timedelta(minutes=11))
    ps.mark_cancelled(lib, cancelled["plan_id"], now=base + timedelta(minutes=21))
    now = base + timedelta(minutes=40)

    default = ps.list_plans(lib, now=now)
    ids = [s["plan_id"] for s in default]
    check("G1 默认只列未过期的 created",
          ids == [new["plan_id"], old["plan_id"]], str(len(ids)))
    check("G2 摘要字段齐全（不含 items 明细）",
          set(default[0]) >= {"plan_id", "kind", "state", "effective_state",
                              "created_at", "expires_at", "total", "plan_digest",
                              "path", "safe_mode", "batch_id"}
          and "items" not in default[0] and default[0]["total"] == 2)

    every = ps.list_plans(lib, include_terminal=True, now=now)
    states = {s["plan_id"]: s["effective_state"] for s in every}
    check("G3 --all 连终态与过期一起列",
          len(every) == 5
          and states[applied["plan_id"]] == ps.STATE_APPLIED
          and states[cancelled["plan_id"]] == ps.STATE_CANCELLED
          and states[stale["plan_id"]] == ps.STATE_EXPIRED, str(states))
    check("G4 按 created_at 倒序",
          [s["plan_id"] for s in every]
          == [new["plan_id"], cancelled["plan_id"], applied["plan_id"],
              old["plan_id"], stale["plan_id"]])

    check("G5 limit 生效", len(ps.list_plans(lib, limit=1, now=now)) == 1)
    check("G6 空目录 / 无目录 → []",
          ps.list_plans(_lib("lib_g_empty"), now=now) == []
          and ps.list_plans(Path(_TMP) / "no_such_lib", now=now) == [])

    bad_pid = ps.new_plan_id()
    (ps.plans_dir(lib) / f"{bad_pid}.json").write_text("{{{", encoding="utf-8")
    (ps.plans_dir(lib) / "随手记.json").write_text("{}", encoding="utf-8")
    with_bad = ps.list_plans(lib, now=now)
    invalid = [s for s in with_bad if s["state"] == ps.STATE_INVALID]
    check("G7 损坏文件如实列出（state=invalid + error）",
          len(invalid) == 2
          and all(s.get("error") for s in invalid)
          and {s["plan_id"] for s in invalid} == {bad_pid, "随手记"},
          str([s["plan_id"] for s in invalid]))
    check("G8 损坏条目排在有效条目之后",
          [s["state"] for s in with_bad][-2:] == [ps.STATE_INVALID,
                                                  ps.STATE_INVALID])
    check("G9 损坏文件在 --all 里也在",
          len([s for s in ps.list_plans(lib, include_terminal=True, now=now)
               if s["state"] == ps.STATE_INVALID]) == 2)


def section_h() -> None:
    print("\n[H] 只写 plans 目录 + 扫描器排除")
    lib = _lib("lib_h")
    (lib / "keep.flac").write_bytes(b"x")
    before = sorted(str(p.relative_to(lib)) for p in lib.rglob("*"))

    rec = _mk(lib)
    ps.save_plan(lib, rec)
    ps.mark_applied(lib, rec["plan_id"], 1)
    ps.list_plans(lib, include_terminal=True)

    after = sorted(str(p.relative_to(lib)) for p in lib.rglob("*"))
    added = [p for p in after if p not in before]
    added_files = [p for p in added if (lib / p).is_file()]
    prefix = os.sep.join([".soniccheck", "ai", "plans"]) + os.sep
    check("H1 只新增 .soniccheck/ai/plans 下的文件",
          bool(added_files)
          and all(p.startswith(prefix) for p in added_files)
          and all(p.split(os.sep)[0] == ".soniccheck" for p in added),
          str(added))
    check("H2 既有文件未被改动",
          (lib / "keep.flac").read_bytes() == b"x")
    check("H3 无临时文件残留",
          not [p for p in ps.plans_dir(lib).iterdir() if ".tmp-" in p.name])

    try:
        from core import scanner
        ok = (scanner.is_excluded_dirname(".soniccheck") is True
              and scanner.is_excluded_dirname("_安全输出") is True
              and scanner.is_excluded_dirname("Music") is False)
        detail = "scanner.is_excluded_dirname"
    except Exception as exc:  # noqa: BLE001 —— 只影响本条核对方式
        src = (ROOT / "core" / "scanner.py").read_text(encoding="utf-8")
        ok = '".soniccheck"' in src and '"_安全输出"' in src
        detail = f"静态核对（import 失败：{type(exc).__name__}）"
    check("H4 扫描器排除 .soniccheck（计划不会被当音频扫出）", ok, detail)


def main() -> int:
    global _TMP
    _TMP = tempfile.mkdtemp(prefix="sc_plan_store_")
    os.environ["SONICCHECK_CONFIG_DIR"] = _TMP
    try:
        section_a()
        section_b()
        section_c()
        section_d()
        section_e()
        section_f()
        section_g()
        section_h()
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
