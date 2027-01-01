#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.2.0 Phase 3 受控写操作验收测试（AC-P3-1~20，命令面侧）。

覆盖：

1. AC-P3-1 ``plan rename``：只写 ``.soniccheck/ai/plans/`` 计划文件，业务文件与状态库
   零改动；envelope 与计划文件摘要一致；``plans`` / ``show-plan`` 只读复核；
2. AC-P3-2 / P3-13 ``apply`` 门禁：缺 ``--confirm``（11）、``--expect-digest`` 不符（11）
   一律零写入；
3. AC-P3-3 / P3-20 指纹冲突：``src_changed`` / ``src_missing`` / ``dst_exists`` /
   ``parent_conflict`` → 12 + 零写入 + 计划置 ``conflict``（再 apply 仍 12）；
4. AC-P3-4 正常 ``apply``：``batch_id`` / ``journal_action`` / 落盘文件名与计划一致 /
   计划置 ``applied`` / ``receipts`` 记账 / ``undo_hint``；
5. AC-P3-5 / P3-14 / P3-15 ``undo``：``--dry-run`` 只读零写入、缺 ``--confirm``（11）、
   执行复原、条目级 ``--entry``、整批补齐跳过明细（Q-08）、重复撤销全跳过；
6. AC-P3-6 并发：父进程持锁 → 子进程 14 + 零写入 + ``doctor`` 非破坏性探测 ``held``；
   两进程竞争同一计划 → 恰好一个成功、无重复改名、无损坏；
7. AC-P3-7 / P3-16 / P3-17 安全模式：``plan organize`` 拒绝（12）、rename 全链路复制到
   ``<曲库父>/<曲库名>_安全输出``（源零改动 / ``copy`` / ``reversible=false``）、
   ``undo`` 执行被拒（Q-07）而预览与 ``--safe-mode off`` 放行、显式覆盖来源记 ``override``；
8. AC-P3-8 / P3-9 空计划：已扫描无可改名文件、未扫描曲库、过滤后为空 → exit 0 +
   ``plan_id=null`` + 不落计划文件 + warning；
9. AC-P3-10 / P3-11 / P3-12 计划状态机：已 applied 再 apply（12）、已取消 / 已过期
   （apply / cancel-plan → 10；``show-plan`` 为只读审计命令，仍 0 + warning +
   ``effective_state``）、计划损坏四种形态（13）+ ``plans --all`` 如实列 ``invalid``；
10. AC-P3-18 / P3-19 设置：设置读失败时 plan / apply 拒绝（12 + ``settings_unreadable``）
    且零写入、``--safe-mode off`` 显式放行；自定义质量标记（后缀 / 前缀）生效且
    ``data.marks_config`` / ``data.settings_source`` 如实声明；
11. 执行期单条失败 → ``E_PARTIAL_FAILED``（6）：明细在 ``error.details``、已成功条目
    不回滚、``undo`` 复原成功条目并把失败条目列入 skipped；
12. 附加：范围过滤（``--verdict`` / ``--rel-path`` / ``--search`` / 组合）、TTL 与
    ``--items-limit`` / ``--limit`` 边界、``--redact-paths`` 成功与失败路径、
    ``capabilities`` 写命令面、``doctor`` 锁三态、**观测退出码 ⊆ capabilities 声明**；
13. v3.2.1 BL-005 补充：``plan dedupe``（同源重复组 / 只清非保留项 / 已人工决定组
    不纳入 / 范围三件套只筛候选 / 安全模式拒绝 / apply→undo 复原）、
    ``plan tag-write``（``--edits-json`` 逐文件映射 / 省略字段保持原值 / 空串清空 /
    未知字段 2 / ``..`` 与库外路径 13 / 非对象 2 / 安全模式拒绝 / apply→undo 复原 /
    无变化进 skipped）。

素材全部在临时目录合成（直接写状态库行，不依赖 ffmpeg），配置目录用
``SONICCHECK_CONFIG_DIR`` + 便携指针隔离，不触碰用户真实配置、注册表与真实曲库。
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PY = sys.executable
TMP = Path(tempfile.mkdtemp(prefix="sc_phase3_")).resolve()

SAFE_OFF_INI = "[settings]\nsafe=false\n"
PLAN_ID_RE = re.compile(r"^pln_\d{14}_[0-9a-f]{8}$")

PASSED = []
FAILED = []
OBSERVED = []  # (command, exit_code)：用于「观测退出码 ⊆ capabilities 声明」


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


# ---------------------------------------------------------------- 运行与断言
def child_env(cfg=None):
    env = dict(os.environ)
    env.update({
        "SONICCHECK_CONFIG_DIR": str(cfg or CFG_DEFAULT),
        "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen",
    })
    return env


def run_cli(args, cfg=None):
    return subprocess.run([PY, "-m", "cli", *args], cwd=str(ROOT),
                          env=child_env(cfg), capture_output=True, text=True,
                          encoding="utf-8", timeout=600)


def run_json(args, cfg=None):
    proc = run_cli(args, cfg=cfg)
    try:
        envelope = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"stdout 不是单个 JSON（exit={proc.returncode}）：{exc}\n"
            f"args={args}\nstdout={proc.stdout[:400]}\nstderr={proc.stderr[:400]}")
    if envelope.get("ok") is False:
        OBSERVED.append((str(envelope.get("command") or ""),
                         int(proc.returncode)))
    return proc.returncode, envelope, proc


def expect_ok(rc, env, label):
    ok = (rc == 0 and env.get("ok") is True
          and isinstance(env.get("data"), dict))
    check(f"{label} → exit 0", ok,
          f"exit={rc} err={(env.get('error') or {}).get('code')}")
    return env.get("data") or {}


def expect_error(rc, env, exit_code, code, label):
    error = env.get("error") or {}
    ok = (rc == exit_code and env.get("ok") is False
          and error.get("code") == code and env.get("data") is None)
    check(f"{label} → exit {exit_code} / {code}", ok,
          f"exit={rc} code={error.get('code')} "
          f"data={'null' if env.get('data') is None else 'not null'}")
    return error.get("details") or {}


def warnings_of(env):
    return [str(w) for w in (env.get("warnings") or [])]


# ---------------------------------------------------------------- 夹具
def new_cfg(name, ini=SAFE_OFF_INI):
    """隔离配置目录 + 便携指针（便携 INI 生效，避免读到真实注册表设置）。"""
    cfg = TMP / f"cfg_{name}"
    cfg.mkdir(parents=True, exist_ok=True)
    usb = TMP / f"usb_{name}"
    cfg_dir = usb / ".soniccheck" / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "portable.json").write_text(
        json.dumps({"version": 1, "root": str(usb)}, ensure_ascii=False),
        encoding="utf-8")
    (cfg_dir / "settings.ini").write_text(ini, encoding="utf-8")
    (cfg / "portable_root.txt").write_text(str(usb), encoding="utf-8")
    return cfg


CFG_DEFAULT = new_cfg("default")


def build_lib(name, tracks, extra_files=()):
    """合成曲库：``tracks`` = [(相对路径, is_fake, 字节数)] 写文件 + 状态库行。"""
    from core.library_db import LibraryDB, to_rel
    lib = TMP / name
    lib.mkdir(parents=True, exist_ok=True)
    for rel in extra_files:
        path = lib / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"L" * 12)
    for rel, _is_fake, size in tracks:
        path = lib / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * int(size))
    db = LibraryDB(str(lib)).open()
    try:
        for rel, is_fake, _size in tracks:
            path = lib / rel
            st = path.stat()
            db.upsert_track(
                rel_path=to_rel(str(lib), str(path)),
                size=st.st_size, mtime=st.st_mtime,
                quick_hash="h_" + rel.replace("\\", "_").replace("/", "_"),
                engine_version=1, analyze_seconds=30,
                is_fake=bool(is_fake), insufficient=False, score=90.0,
                fake_reasons=[], spectrum=None,
                metrics={"meta": {"title": Path(rel).stem, "artist": "歌手",
                                  "album": "专辑", "track": 1}})
    finally:
        db.close()
    return lib


def rel_norm(text):
    return str(text or "").replace("\\", "/")


def file_names(root):
    """曲库业务文件（排除 .soniccheck）的相对路径集合。"""
    out = []
    root = Path(root)
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if rel.parts and rel.parts[0] == ".soniccheck":
            continue
        out.append(rel_norm(str(rel)))
    return sorted(out)


def snapshot(root, *, include_plans=True, include_state=True):
    """目录内全部文件的 (size, sha256) 快照。

    - ``include_plans=False``：排除 ``.soniccheck/ai/plans/``（冲突场景允许计划被置
      ``conflict``，属元数据写入）；
    - ``include_state=False``：排除整个 ``.soniccheck/``（安全模式 apply 会正常记账
      ``copy`` 批次并留整库 ``.bak``，AC-P3-17 只要求**源文件**零改动）；
    - 一律排除 ``.soniccheck/write.lock``（取锁必然创建锁文件，属协调产物，不算业务
      写入；锁是否释放另由 ``probe_write_lock`` 断言）与 sqlite 边车
      （``-wal`` / ``-shm`` / ``-journal``，只读连接可能创建 ``-shm``）。
    """
    out = {}
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = rel_norm(str(path.relative_to(root)))
        if rel.startswith(".soniccheck/"):
            if not include_state:
                continue
            if rel.startswith(".soniccheck/ai/plans/") and not include_plans:
                continue
            if rel == ".soniccheck/write.lock":
                continue
        if rel.endswith(("-wal", "-shm", "-journal")):
            continue
        out[rel] = (path.stat().st_size,
                    hashlib.sha256(path.read_bytes()).hexdigest())
    return out


def diff(before, after):
    keys = sorted(set(before) | set(after))
    parts = []
    for key in keys:
        if key not in before:
            parts.append(f"+{key}")
        elif key not in after:
            parts.append(f"-{key}")
        elif before[key] != after[key]:
            parts.append(f"~{key}")
    text = ", ".join(parts[:12])
    return text + (" …" if len(parts) > 12 else "")


def assert_zero_write(label, lib, before, *, include_plans=True,
                      include_state=True):
    after = snapshot(lib, include_plans=include_plans,
                     include_state=include_state)
    check(f"{label}：零写入", after == before, diff(before, after))


def lock_released(lib):
    """写锁是否已释放（非破坏性探测，不取锁）。"""
    from core.wlock import probe_write_lock
    info = probe_write_lock(str(lib))
    return bool(info.get("checked")) and not info.get("locked")


def plans_dir(lib):
    return Path(lib) / ".soniccheck" / "ai" / "plans"


def plan_file(lib, plan_id):
    return plans_dir(lib) / f"{plan_id}.json"


def force_expire(lib, plan_id):
    """把计划文件 expires_at 改到过去（digest 不含该字段，不会触发 E_PLAN_INVALID）。"""
    path = plan_file(lib, plan_id)
    record = json.loads(path.read_text(encoding="utf-8"))
    past = datetime.now().astimezone() - timedelta(minutes=1)
    record["expires_at"] = past.isoformat(timespec="seconds")
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def corrupt_plan(lib, plan_id, mode):
    path = plan_file(lib, plan_id)
    if mode == "json":
        path.write_text("{ 这不是 JSON", encoding="utf-8")
        return
    record = json.loads(path.read_text(encoding="utf-8"))
    if mode == "schema":
        record["schema"] = "cli.plan/9.9"
    elif mode == "digest":
        record["plan_digest"] = "0" * 64
    elif mode == "missing":
        record.pop("items", None)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def make_plan(lib, cfg, *, sub="rename", extra=()):
    rc, env, _ = run_json(["plan", sub, str(lib), *extra], cfg=cfg)
    data = expect_ok(rc, env, f"plan {sub}")
    return data


# ---------------------------------------------------------------- AC-P3-1
def t_plan_rename(cfg):
    print("\n[AC-P3-1] plan rename：只写计划文件，业务文件零改动")
    lib = build_lib("ac1", [("a.flac", False, 100), ("sub/b.flac", True, 200)],
                    extra_files=["a.lrc"])
    before = snapshot(lib, include_plans=False)
    data = make_plan(lib, cfg)
    plan_id = data["plan_id"]

    check("AC-P3-1 生成合法 plan_id",
          isinstance(plan_id, str) and bool(PLAN_ID_RE.match(plan_id or "")),
          str(plan_id))
    check("AC-P3-1 saved=True / state=created / kind=rename",
          data["saved"] is True and data["state"] == "created"
          and data["kind"] == "rename", str(data.get("state")))
    check("AC-P3-1 params 记录 policy=quality",
          data["params"] == {"policy": "quality"}, str(data["params"]))
    check("AC-P3-1 条目数 = 2 音频 + 1 伴随 lrc",
          data["total"] == 3 and len(data["items"]) == 3, str(data["total"]))
    dsts = {rel_norm(it["src_rel"]): rel_norm(it["dst_rel"])
            for it in data["items"]}
    check("AC-P3-1 目标名带默认质量标记",
          dsts.get("a.flac", "").endswith("a_真无损.flac")
          and dsts.get("sub/b.flac", "").endswith("b_假无损.flac"),
          str(dsts))
    check("AC-P3-1 伴随 lrc 进同一计划",
          any(rel_norm(it["src_rel"]).endswith(".lrc")
              and rel_norm(it["dst_rel"]).endswith(".lrc")
              for it in data["items"]), str(dsts))
    check("AC-P3-1 条目路径为相对曲库根",
          all(not Path(it["src_rel"]).is_absolute()
              and not Path(it["dst_rel"]).is_absolute()
              for it in data["items"]), str(data["items"][:1]))
    check("AC-P3-1 默认质量标记如实声明",
          data["marks_config"] == {"true": "_真无损", "fake": "_假无损",
                                   "position": "suffix"},
          str(data["marks_config"]))
    check("AC-P3-1 设置来源如实声明",
          data["settings_source"] == "portable-ini"
          and data["safe_mode"] is False
          and data["safe_mode_source"] == "portable-ini",
          f"{data.get('settings_source')} / {data.get('safe_mode_source')}")
    check("AC-P3-1 stats 口径（has_db / scanned / matched / missing_on_disk）",
          data["stats"]["has_db"] is True and data["stats"]["scanned"] == 2
          and data["stats"]["matched"] == 2
          and data["stats"]["missing_on_disk"] == 0, str(data["stats"]))
    check("AC-P3-1 filters 为空（含 BL-008 回显 verdict_group）",
          data["filters"] == {"verdict": [], "verdict_group": "",
                              "rel_path": [], "search": ""},
          str(data["filters"]))
    check("AC-P3-1 notes 提示 apply 复核",
          any("apply" in str(n) for n in data["notes"]), str(data["notes"]))

    path = plan_file(lib, plan_id)
    check("AC-P3-1 计划文件落盘", path.is_file(), str(path))
    check("AC-P3-1 plan_path_rel 指向计划文件",
          rel_norm(data["plan_path_rel"]).endswith(f"ai/plans/{plan_id}.json"),
          str(data["plan_path_rel"]))
    record = json.loads(path.read_text(encoding="utf-8"))
    check("AC-P3-1 计划文件摘要与 envelope 一致",
          record.get("plan_digest") == data["plan_digest"]
          and bool(record.get("plan_digest")), str(record.get("plan_digest")))
    check("AC-P3-1 计划文件条目用绝对路径",
          all(Path(str(it["src"])).is_absolute()
              and Path(str(it["dst"])).is_absolute()
              for it in record.get("items") or []), "items 非绝对路径")
    check("AC-P3-1 计划文件带指纹（size / mtime）",
          all(it.get("src_size") is not None and it.get("src_mtime") is not None
              for it in record.get("items") or []), "缺指纹")
    check("AC-P3-1 TTL 默认 1440 分钟",
          data["ttl_minutes"] == 1440 and record.get("ttl_minutes") == 1440,
          str(data["ttl_minutes"]))
    check("AC-P3-1 业务文件与状态库零改动",
          snapshot(lib, include_plans=False) == before,
          diff(before, snapshot(lib, include_plans=False)))
    check("AC-P3-1 只新增 1 个计划文件",
          len(list(plans_dir(lib).glob("*.json"))) == 1,
          str([p.name for p in plans_dir(lib).glob('*.json')]))

    rc, env, _ = run_json(["plans", str(lib)], cfg=cfg)
    pdata = expect_ok(rc, env, "plans")
    check("plans 列出该计划",
          pdata["count"] == 1
          and pdata["plans"][0].get("plan_id") == plan_id
          and pdata["plans"][0].get("state") == "created",
          str(pdata["plans"]))
    rc, env, _ = run_json(["show-plan", str(lib), plan_id], cfg=cfg)
    sdata = expect_ok(rc, env, "show-plan")
    check("show-plan 摘要与条目一致",
          sdata["plan_digest"] == data["plan_digest"] and sdata["total"] == 3
          and sdata["state"] == "created" and sdata["expired"] is False,
          str(sdata.get("state")))
    check("plans / show-plan 只读零改动",
          snapshot(lib, include_plans=False) == before,
          diff(before, snapshot(lib, include_plans=False)))


# ---------------------------------------------------------------- AC-P3-2 / 13
def t_apply_gates(cfg):
    print("\n[AC-P3-2 / P3-13] apply 门禁：缺 --confirm / 摘要不符一律零写入")
    lib = build_lib("ac2", [("a.flac", False, 100), ("b.flac", True, 200)])
    data = make_plan(lib, cfg)
    plan_id, digest = data["plan_id"], data["plan_digest"]
    before = snapshot(lib)

    rc, env, _ = run_json(["apply", str(lib), plan_id], cfg=cfg)
    det = expect_error(rc, env, 11, "E_CONFIRM_REQUIRED", "apply 缺 --confirm")
    check("AC-P3-2 details 给 plan_id / plan_digest / total",
          det.get("plan_id") == plan_id and det.get("plan_digest") == digest
          and det.get("total") == 2, str(det))
    check("AC-P3-2 缺 --confirm 不可重试",
          (env.get("error") or {}).get("retryable") is False)
    assert_zero_write("AC-P3-2 缺 --confirm", lib, before)

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm",
                           "--expect-digest", "0" * 64], cfg=cfg)
    det = expect_error(rc, env, 11, "E_CONFIRM_MISMATCH", "apply 摘要不符")
    check("AC-P3-13 details 给 expected / actual",
          det.get("expected") == "0" * 64 and det.get("actual") == digest,
          str(det))
    assert_zero_write("AC-P3-13 摘要不符", lib, before)

    rc, env, _ = run_json(["apply", str(lib)], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "apply 缺 plan_id")
    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm",
                           "--bogus"], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "apply 未知选项")
    assert_zero_write("apply 参数错误", lib, before)


# ---------------------------------------------------------------- AC-P3-4
def t_apply_success(cfg):
    print("\n[AC-P3-4] 正常 apply：记账 + 落盘 + 计划置 applied")
    lib = build_lib("ac4", [("a.flac", False, 100), ("sub/b.flac", True, 200)],
                    extra_files=["a.lrc"])
    data = make_plan(lib, cfg)
    plan_id, digest = data["plan_id"], data["plan_digest"]
    expected = {rel_norm(it["dst_rel"]) for it in data["items"]}

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm",
                           "--expect-digest", digest], cfg=cfg)
    adata = expect_ok(rc, env, "apply --confirm")
    batch_id = int(adata["batch_id"])
    check("AC-P3-4 schema / batch_id / journal_action",
          adata["schema"] == "cli.apply/1.0" and batch_id >= 1
          and adata["journal_action"] == "rename", str(adata.get("batch_id")))
    check("AC-P3-4 total / applied / failed",
          adata["total"] == 3 and adata["applied"] == 3
          and adata["failed"] == 0 and adata["failed_items"] == [],
          str({k: adata.get(k) for k in ("total", "applied", "failed")}))
    check("AC-P3-4 reversible=True + undo_hint 指向本批次",
          adata["reversible"] is True and str(batch_id) in adata["undo_hint"]
          and "--confirm" in adata["undo_hint"], str(adata["undo_hint"]))
    check("AC-P3-4 db_backup=True / 非安全模式",
          adata["db_backup"] is True and adata["safe_mode"] is False
          and adata["safe_root"] == "", str(adata.get("safe_root")))
    check("AC-P3-4 落盘文件名与计划 dst 一致",
          set(file_names(lib)) == expected,
          str(sorted(set(file_names(lib)) ^ expected)))

    rc, env, _ = run_json(["receipts", str(lib)], cfg=cfg)
    rdata = expect_ok(rc, env, "receipts")
    check("AC-P3-4 receipts 记 1 个批次 / 3 条可撤销",
          rdata["total_batches"] == 1
          and rdata["batches"][0]["batch_id"] == batch_id
          and rdata["batches"][0]["entry_count"] == 3
          and rdata["batches"][0]["undoable_count"] == 3,
          str(rdata["batches"][:1]))

    rc, env, _ = run_json(["show-plan", str(lib), plan_id], cfg=cfg)
    sdata = expect_ok(rc, env, "show-plan（已执行）")
    check("AC-P3-4 计划置 applied + 记 batch_id",
          sdata["state"] == "applied" and sdata["batch_id"] == batch_id,
          str(sdata.get("state")))
    check("AC-P3-4 show-plan 提示已执行",
          any("已执行" in w for w in warnings_of(env)), str(warnings_of(env)))
    rc, env, _ = run_json(["plans", str(lib)], cfg=cfg)
    check("plans 默认不再列已执行计划",
          expect_ok(rc, env, "plans（已执行）")["count"] == 0)
    rc, env, _ = run_json(["plans", str(lib), "--all"], cfg=cfg)
    pdata = expect_ok(rc, env, "plans --all（已执行）")
    check("plans --all 列已执行计划",
          pdata["count"] == 1 and pdata["plans"][0].get("state") == "applied",
          str(pdata["plans"]))


# ---------------------------------------------------------------- AC-P3-5 / 14 / 15
def t_undo(cfg):
    print("\n[AC-P3-5 / P3-14 / P3-15] undo：预览只读 / 缺确认拒绝 / 执行复原 / 条目级")
    lib = build_lib("ac5", [("a.flac", False, 100), ("sub/b.flac", True, 200)])
    original = set(file_names(lib))
    data = make_plan(lib, cfg)
    rc, env, _ = run_json(["apply", str(lib), data["plan_id"], "--confirm"],
                          cfg=cfg)
    adata = expect_ok(rc, env, "apply（undo 夹具）")
    batch_id = int(adata["batch_id"])
    before = snapshot(lib)

    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--dry-run"],
                          cfg=cfg)
    pdata = expect_ok(rc, env, "undo --dry-run")
    check("AC-P3-14 预览：dry_run=True / undo_batch_id=0",
          pdata["dry_run"] is True and pdata["undo_batch_id"] == 0
          and pdata["schema"] == "cli.undo/1.0", str(pdata.get("dry_run")))
    check("AC-P3-14 预览列出将撤销条目",
          len(pdata["will_undo"]) == 2 and pdata["undoable_count"] == 2
          and pdata["skipped"] == [], str(pdata["will_undo"])[:160])
    check("AC-P3-14 预览条目带 source / entry_id / 相对路径",
          all(w.get("source") == "journal" and int(w.get("entry_id") or 0) > 0
              and not Path(str(w.get("src_rel") or "x")).is_absolute()
              for w in pdata["will_undo"]), str(pdata["will_undo"])[:160])
    assert_zero_write("AC-P3-14 undo --dry-run", lib, before)

    rc, env, _ = run_json(["undo", str(lib), str(batch_id)], cfg=cfg)
    det = expect_error(rc, env, 11, "E_CONFIRM_REQUIRED", "undo 缺 --confirm")
    check("AC-P3-15 details 给 batch_id 与预览提示",
          str(det.get("batch_id")) == str(batch_id)
          and "--dry-run" in str(det.get("hint") or ""), str(det))
    assert_zero_write("AC-P3-15 undo 缺 --confirm", lib, before)

    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--dry-run",
                           "--confirm"], cfg=cfg)
    both = expect_ok(rc, env, "undo --dry-run --confirm")
    check("同时给 --dry-run 与 --confirm 以预览为准",
          both["dry_run"] is True
          and any("预览" in str(n) for n in both["notes"]),
          str(both["notes"]))
    assert_zero_write("undo --dry-run --confirm", lib, before)

    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--confirm"],
                          cfg=cfg)
    udata = expect_ok(rc, env, "undo --confirm")
    check("AC-P3-5 ok / failed / undo_batch_id",
          udata["ok"] == 2 and udata["failed"] == 0
          and int(udata["undo_batch_id"]) > batch_id, str(udata))
    check("AC-P3-5 文件全部复原", set(file_names(lib)) == original,
          str(sorted(set(file_names(lib)) ^ original)))
    rc, env, _ = run_json(["receipts", str(lib)], cfg=cfg)
    check("AC-P3-5 撤销批次已记账",
          expect_ok(rc, env, "receipts（撤销后）")["total_batches"] == 2)

    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--confirm"],
                          cfg=cfg)
    again = expect_ok(rc, env, "重复整批 undo")
    check("Q-08 重复撤销：ok=0 + 全部列入「该条目已撤销」",
          again["ok"] == 0 and len(again["skipped"]) == 2
          and all("已撤销" in str(s.get("reason") or "")
                  for s in again["skipped"]), str(again["skipped"]))
    check("Q-08 重复撤销不新建批次", int(again["undo_batch_id"]) == 0,
          str(again["undo_batch_id"]))
    check("Q-08 重复撤销文件不动", set(file_names(lib)) == original,
          str(sorted(set(file_names(lib)) ^ original)))

    # 条目级撤销
    lib2 = build_lib("ac5b", [("x.flac", False, 100), ("y.flac", True, 200)])
    original2 = set(file_names(lib2))
    data2 = make_plan(lib2, cfg)
    rc, env, _ = run_json(["apply", str(lib2), data2["plan_id"], "--confirm"],
                          cfg=cfg)
    adata2 = expect_ok(rc, env, "apply（条目级夹具）")
    batch2 = int(adata2["batch_id"])
    rc, env, _ = run_json(["undo", str(lib2), str(batch2), "--dry-run"],
                          cfg=cfg)
    pv = expect_ok(rc, env, "undo --dry-run（条目级）")
    first = pv["will_undo"][0]
    token = f"{first['source']}:{first['entry_id']}"
    rc, env, _ = run_json(["undo", str(lib2), str(batch2), "--confirm",
                           "--entry", token], cfg=cfg)
    one = expect_ok(rc, env, "undo --entry 单条")
    check("条目级撤销只撤一条",
          one["ok"] == 1 and one["entry_ids"] == [[first["source"],
                                                   int(first["entry_id"])]],
          str(one.get("entry_ids")))
    names2 = set(file_names(lib2))
    check("条目级撤销后一条复原、一条仍为新名",
          len(names2 & original2) == 1 and len(names2) == 2,
          str(sorted(names2)))
    rc, env, _ = run_json(["undo", str(lib2), str(batch2), "--confirm"],
                          cfg=cfg)
    rest = expect_ok(rc, env, "undo 整批（剩余）")
    check("整批撤销剩余：ok=1 + 已撤销条目进 skipped",
          rest["ok"] == 1 and len(rest["skipped"]) == 1
          and "已撤销" in str(rest["skipped"][0].get("reason") or ""),
          str(rest["skipped"]))
    check("整批撤销后全部复原", set(file_names(lib2)) == original2,
          str(sorted(set(file_names(lib2)) ^ original2)))

    rc, env, _ = run_json(["undo", str(lib2), str(batch2), "--confirm",
                           "--entry", "bogus:1"], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "非法 --entry")
    rc, env, _ = run_json(["undo", str(lib2), "999999", "--dry-run"], cfg=cfg)
    expect_error(rc, env, 10, "E_BATCH_NOT_FOUND", "批次不存在")
    plain = TMP / "ac5_plain"
    plain.mkdir(parents=True, exist_ok=True)
    (plain / "a.flac").write_bytes(b"x" * 32)
    rc, env, _ = run_json(["undo", str(plain), "1", "--dry-run"], cfg=cfg)
    det = expect_error(rc, env, 10, "E_BATCH_NOT_FOUND", "未扫描库 undo")
    check("未扫描库 details 说明没有状态库",
          "db_path" in det or "状态库" in json.dumps(det, ensure_ascii=False),
          str(det)[:160])
    check("未扫描库 undo 不建 .soniccheck", not (plain / ".soniccheck").exists())


# ---------------------------------------------------------------- AC-P3-3 / 20
def t_conflicts(cfg):
    print("\n[AC-P3-3 / P3-20] 指纹冲突：整批拒绝 + 零写入 + 计划置 conflict")
    # src_changed
    lib = build_lib("ac3a", [("a.flac", False, 100), ("b.flac", True, 200)])
    data = make_plan(lib, cfg)
    plan_id = data["plan_id"]
    (lib / "a.flac").write_bytes(b"y" * 150)
    before = snapshot(lib, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "src_changed")
    kinds = [str(c.get("kind")) for c in det.get("conflicts") or []]
    check("AC-P3-20 冲突类型 src_changed", kinds == ["src_changed"], str(kinds))
    check("AC-P3-20 冲突给 expected / actual",
          bool(det["conflicts"][0].get("expected"))
          and bool(det["conflicts"][0].get("actual")),
          str(det["conflicts"][:1]))
    check("AC-P3-20 counts 汇总", det.get("counts", {}).get("src_changed") == 1,
          str(det.get("counts")))
    check("AC-P3-20 冲突明细给相对路径（path_rel）",
          bool(det["conflicts"][0].get("path_rel"))
          and not Path(str(det["conflicts"][0]["path_rel"])).is_absolute(),
          str(det["conflicts"][:1]))
    check("AC-P3-20 details 不泄漏绝对路径",
          str(lib) not in json.dumps(det, ensure_ascii=False),
          json.dumps(det, ensure_ascii=False)[:200])
    check("AC-P3-20 失败后写锁已释放", lock_released(lib))
    assert_zero_write("AC-P3-20 src_changed", lib, before, include_plans=False)
    rc, env, _ = run_json(["show-plan", str(lib), plan_id], cfg=cfg)
    sdata = expect_ok(rc, env, "show-plan（已作废）")
    check("AC-P3-20 计划置 conflict + 保留冲突明细",
          sdata["state"] == "conflict" and len(sdata["conflicts"]) >= 1,
          str(sdata.get("state")))
    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "已作废计划再 apply")
    check("AC-P3-20 再 apply 报 plan_state=conflict",
          det.get("plan_state") == "conflict", str(det))
    assert_zero_write("AC-P3-20 已作废再 apply", lib, before,
                      include_plans=False)

    # src_missing
    lib2 = build_lib("ac3b", [("a.flac", False, 100), ("b.flac", True, 200)])
    data2 = make_plan(lib2, cfg)
    (lib2 / "a.flac").unlink()
    before2 = snapshot(lib2, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib2), data2["plan_id"], "--confirm"],
                          cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "src_missing")
    kinds = [str(c.get("kind")) for c in det.get("conflicts") or []]
    check("AC-P3-20 冲突类型 src_missing", kinds == ["src_missing"], str(kinds))
    check("AC-P3-20 src_missing 失败后写锁已释放", lock_released(lib2))
    assert_zero_write("AC-P3-20 src_missing", lib2, before2,
                      include_plans=False)

    # dst_exists
    lib3 = build_lib("ac3c", [("a.flac", False, 100)])
    data3 = make_plan(lib3, cfg)
    dst_rel = data3["items"][0]["dst_rel"]
    (lib3 / dst_rel).write_bytes(b"z" * 10)
    before3 = snapshot(lib3, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib3), data3["plan_id"], "--confirm"],
                          cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "dst_exists")
    kinds = [str(c.get("kind")) for c in det.get("conflicts") or []]
    check("AC-P3-20 冲突类型 dst_exists", kinds == ["dst_exists"], str(kinds))
    check("AC-P3-20 dst_exists 给目标路径（dst_rel 相对曲库根）",
          bool(det["conflicts"][0].get("dst_rel"))
          and not Path(str(det["conflicts"][0]["dst_rel"])).is_absolute(),
          str(det["conflicts"][:1]))
    check("AC-P3-20 dst_exists 失败后写锁已释放", lock_released(lib3))
    assert_zero_write("AC-P3-20 dst_exists", lib3, before3,
                      include_plans=False)

    # parent_conflict（organize 计划 + 用文件顶替目标父目录）
    lib4 = build_lib("ac3d", [("a.flac", False, 100)])
    odata = make_plan(lib4, cfg, sub="organize")
    plan4 = odata["plan_id"]
    first_part = Path(odata["items"][0]["dst_rel"]).parts[0]
    (lib4 / first_part).write_bytes(b"block")
    before4 = snapshot(lib4, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib4), plan4, "--confirm"], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "parent_conflict")
    kinds = [str(c.get("kind")) for c in det.get("conflicts") or []]
    check("AC-P3-20 冲突类型 parent_conflict",
          kinds == ["parent_conflict"], str(kinds))
    check("AC-P3-20 parent_conflict 失败后写锁已释放", lock_released(lib4))
    assert_zero_write("AC-P3-20 parent_conflict", lib4, before4,
                      include_plans=False)


# ---------------------------------------------------------------- AC-P3-6
def t_concurrency(cfg):
    print("\n[AC-P3-6] 并发：持锁独占 + 竞争只允许一个成功")
    from core.wlock import library_write_lock

    lib = build_lib("ac6", [(f"t{i:02d}.flac", False, 100) for i in range(6)])
    data = make_plan(lib, cfg)
    plan_id = data["plan_id"]

    with library_write_lock(str(lib), command="phase3-test"):
        before = snapshot(lib)
        rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"],
                              cfg=cfg)
        det = expect_error(rc, env, 14, "E_LIB_LOCKED", "持锁时 apply")
        check("AC-P3-6 E_LIB_LOCKED 可重试",
              (env.get("error") or {}).get("retryable") is True)
        check("AC-P3-6 details 给出持有者",
              str((det.get("holder") or {}).get("command") or "")
              == "phase3-test", str(det)[:200])
        assert_zero_write("AC-P3-6 持锁时 apply", lib, before)
        rc, env, _ = run_json(["doctor", "--dir", str(lib)], cfg=cfg)
        ddata = expect_ok(rc, env, "doctor（持锁）")
        lock = next((c for c in ddata["checks"] if c.get("id") == "lock"), {})
        check("AC-P3-6 doctor 非破坏性探测 held + writes_blocked",
              lock.get("status") == "held" and lock.get("locked") is True
              and lock.get("writes_blocked") is True and lock.get("ok") is True,
              str(lock))
        assert_zero_write("AC-P3-6 doctor 探测", lib, before)

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    adata = expect_ok(rc, env, "放锁后 apply")
    check("AC-P3-6 放锁后成功", adata["applied"] == 6 and adata["failed"] == 0,
          str({k: adata.get(k) for k in ("applied", "failed")}))

    # 两进程竞争同一计划
    lib2 = build_lib("ac6r", [(f"r{i:02d}.flac", False, 100)
                              for i in range(40)])
    data2 = make_plan(lib2, cfg)
    plan2 = data2["plan_id"]
    expected = {rel_norm(it["dst_rel"]) for it in data2["items"]}
    cmd = [PY, "-m", "cli", "apply", str(lib2), plan2, "--confirm"]
    procs = [subprocess.Popen(cmd, cwd=str(ROOT), env=child_env(cfg),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding="utf-8") for _ in range(2)]
    outs = []
    for proc in procs:
        out, _err = proc.communicate(timeout=600)
        outs.append((proc.returncode, out))
    rcs = [rc for rc, _ in outs]
    check("AC-P3-6 恰好一个进程成功",
          rcs.count(0) == 1 and all(rc in (0, 12, 14) for rc in rcs),
          str(rcs))
    loser_code = ""
    for rc, out in outs:
        if rc == 0:
            continue
        try:
            loser_code = str((json.loads(out).get("error") or {}).get("code"))
        except Exception:  # noqa: BLE001
            loser_code = "unparsed"
    check("AC-P3-6 落败者报 E_LIB_LOCKED / E_STATE_CONFLICT",
          loser_code in ("E_LIB_LOCKED", "E_STATE_CONFLICT"), loser_code)
    names = set(file_names(lib2))
    check("AC-P3-6 竞争后每个文件只改名一次",
          names == expected, str(sorted(names ^ expected))[:200])
    rc, env, _ = run_json(["receipts", str(lib2)], cfg=cfg)
    rdata = expect_ok(rc, env, "receipts（竞争后）")
    check("AC-P3-6 只记一个批次 / 40 条",
          rdata["total_batches"] == 1
          and rdata["batches"][0]["entry_count"] == 40,
          str(rdata["batches"][:1]))
    rc, env, _ = run_json(["show-plan", str(lib2), plan2], cfg=cfg)
    check("AC-P3-6 计划最终为 applied",
          expect_ok(rc, env, "show-plan（竞争后）")["state"] == "applied")


# ---------------------------------------------------------------- AC-P3-7 / 16 / 17
def t_safe_mode():
    print("\n[AC-P3-7 / P3-16 / P3-17 + Q-07] 安全模式")
    cfg = new_cfg("safe", ini="[settings]\nsafe=true\n")
    lib = build_lib("ac7", [("a.flac", False, 100), ("sub/b.flac", True, 200)])
    before = snapshot(lib, include_plans=False)
    src_before = snapshot(lib, include_state=False)

    rc, env, _ = run_json(["plan", "organize", str(lib)], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "安全模式 plan organize")
    check("AC-P3-16 reason=safe_mode_blocks_organize",
          det.get("reason") == "safe_mode_blocks_organize", str(det))
    check("AC-P3-16 不建计划文件",
          not plans_dir(lib).exists()
          or not list(plans_dir(lib).glob("*.json")), str(plans_dir(lib)))
    assert_zero_write("AC-P3-16 安全模式 organize", lib, before,
                      include_plans=False)

    data = make_plan(lib, cfg)
    check("AC-P3-17 计划声明 safe_mode=True / 来源 portable-ini",
          data["safe_mode"] is True
          and data["safe_mode_source"] == "portable-ini",
          str(data.get("safe_mode_source")))
    check("AC-P3-17 notes 提示安全输出",
          any("安全输出" in str(n) for n in data["notes"]), str(data["notes"]))
    plan_id = data["plan_id"]
    items = data["items"]

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    adata = expect_ok(rc, env, "安全模式 apply")
    batch_id = int(adata["batch_id"])
    check("AC-P3-17 journal_action=copy / reversible=False",
          adata["journal_action"] == "copy" and adata["reversible"] is False,
          str(adata.get("journal_action")))
    check("AC-P3-17 undo_hint 提示人工处理",
          "人工" in str(adata["undo_hint"]), str(adata["undo_hint"]))
    safe_root = Path(str(adata["safe_root"]))
    check("AC-P3-17 safe_root = <曲库父>/<曲库名>_安全输出",
          safe_root.resolve()
          == (lib.parent / f"{lib.name}_安全输出").resolve(), str(safe_root))
    assert_zero_write("AC-P3-17 源文件零改动（状态库记账 copy 属预期）", lib,
                      src_before, include_state=False)
    check("AC-P3-17 副本落在安全输出目录",
          all((safe_root / it["dst_rel"]).is_file() for it in items),
          str([str(safe_root / it["dst_rel"]) for it in items][:2]))

    before2 = snapshot(lib, include_plans=False)
    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--confirm"],
                          cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "安全模式 undo 执行")
    check("Q-07 reason=safe_mode_blocks_undo",
          det.get("reason") == "safe_mode_blocks_undo", str(det))
    assert_zero_write("Q-07 安全模式 undo 拒绝", lib, before2,
                      include_plans=False)
    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--dry-run"],
                          cfg=cfg)
    pdata = expect_ok(rc, env, "安全模式 undo --dry-run")
    check("Q-07 预览不受安全模式限制",
          pdata["dry_run"] is True and pdata["safe_mode"] is True,
          str(pdata.get("safe_mode")))
    rc, env, _ = run_json(["undo", str(lib), str(batch_id), "--confirm",
                           "--safe-mode", "off"], cfg=cfg)
    udata = expect_ok(rc, env, "--safe-mode off 放行 undo")
    check("Q-07 放行后副本批次不可自动撤销（ok=0 + skipped）",
          udata["ok"] == 0 and len(udata["skipped"]) >= 1
          and all("不可" in str(s.get("reason") or "")
                  for s in udata["skipped"]), str(udata["skipped"]))
    check("Q-07 放行后源与副本都没动",
          snapshot(lib, include_state=False) == src_before
          and all((safe_root / it["dst_rel"]).is_file() for it in items))

    # 显式覆盖：设置关 + --safe-mode on
    cfg_off = new_cfg("safeoff")
    lib2 = build_lib("ac7b", [("x.flac", False, 100)])
    src_before3 = snapshot(lib2, include_state=False)
    data2 = make_plan(lib2, cfg_off)
    rc, env, _ = run_json(["apply", str(lib2), data2["plan_id"], "--confirm",
                           "--safe-mode", "on"], cfg=cfg_off)
    adata2 = expect_ok(rc, env, "--safe-mode on 显式覆盖")
    check("显式 --safe-mode on 生效且来源记 override",
          adata2["safe_mode"] is True
          and adata2["safe_mode_source"] == "override"
          and adata2["journal_action"] == "copy",
          str(adata2.get("safe_mode_source")))
    assert_zero_write("显式 --safe-mode on 源零改动", lib2, src_before3,
                      include_state=False)

    # organize 计划在安全模式下 apply 也被拒
    lib3 = build_lib("ac7c", [("y.flac", False, 100)])
    before4 = snapshot(lib3, include_plans=False)
    odata = make_plan(lib3, cfg_off, sub="organize")
    rc, env, _ = run_json(["apply", str(lib3), odata["plan_id"], "--confirm",
                           "--safe-mode", "on"], cfg=cfg_off)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT",
                       "安全模式 apply organize")
    check("AC-P3-16 apply 侧同样拒绝 organize",
          det.get("reason") == "safe_mode_blocks_organize", str(det))
    assert_zero_write("安全模式 apply organize", lib3, before4,
                      include_plans=False)


# ---------------------------------------------------------------- AC-P3-8 / 9
def t_empty_and_unscanned(cfg):
    print("\n[AC-P3-8 / P3-9] 空计划：已扫描无可改名 / 未扫描 / 过滤后为空")
    lib = build_lib("ac8", [("x_真无损.flac", False, 100)])
    before = snapshot(lib)
    data = make_plan(lib, cfg)
    check("AC-P3-8 空计划：plan_id=null / saved=false / items=[]",
          data["plan_id"] is None and data["saved"] is False
          and data["items"] == [] and data["total"] == 0,
          str(data.get("plan_id")))
    check("AC-P3-8 不建计划文件",
          not plans_dir(lib).exists()
          or not list(plans_dir(lib).glob("*.json")))
    check("AC-P3-8 skipped 给出「已是目标名」原因",
          len(data["skipped"]) == 1
          and "已是目标名" in str(data["skipped"][0].get("why") or ""),
          str(data["skipped"]))
    rc, env, _ = run_json(["plan", "rename", str(lib)], cfg=cfg)
    check("AC-P3-8 warning 提示空计划",
          any("空计划" in w for w in warnings_of(env)), str(warnings_of(env)))
    assert_zero_write("AC-P3-8 空计划", lib, before)

    plain = TMP / "ac9_plain"
    plain.mkdir(parents=True, exist_ok=True)
    (plain / "a.flac").write_bytes(b"x" * 50)
    before2 = snapshot(plain)
    rc, env, _ = run_json(["plan", "rename", str(plain)], cfg=cfg)
    data2 = expect_ok(rc, env, "未扫描库 plan rename")
    check("AC-P3-9 空计划 + exit 0",
          data2["plan_id"] is None and data2["saved"] is False
          and data2["total"] == 0, str(data2.get("plan_id")))
    check("AC-P3-9 stats.has_db=false",
          data2["stats"]["has_db"] is False, str(data2["stats"]))
    check("AC-P3-9 warning 提示先 scan",
          any("scan" in w for w in warnings_of(env)), str(warnings_of(env)))
    check("AC-P3-9 不建 .soniccheck",
          not (plain / ".soniccheck").exists() and snapshot(plain) == before2)

    lib3 = build_lib("ac9b", [("a.flac", False, 100), ("b.flac", True, 200)])
    rc, env, _ = run_json(["plan", "rename", str(lib3), "--verdict", "drm"],
                          cfg=cfg)
    data3 = expect_ok(rc, env, "过滤后为空")
    check("过滤后为空 → 空计划 + exit 0",
          data3["plan_id"] is None and data3["saved"] is False
          and data3["total"] == 0, str(data3.get("plan_id")))


# ---------------------------------------------------------------- AC-P3-10 / 11 / 12
def t_plan_states(cfg):
    print("\n[AC-P3-10 / P3-11 / P3-12] 计划状态机与损坏")
    lib = build_lib("ac10", [("a.flac", False, 100), ("b.flac", True, 200)])
    data = make_plan(lib, cfg)
    plan_id = data["plan_id"]
    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    adata = expect_ok(rc, env, "apply（状态机夹具）")
    before = snapshot(lib)

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "AC-P3-10 已 applied 再 apply")
    check("AC-P3-10 details.plan_state=applied",
          det.get("plan_state") == "applied", str(det))
    assert_zero_write("AC-P3-10 已 applied 再 apply", lib, before)
    rc, env, _ = run_json(["cancel-plan", str(lib), plan_id], cfg=cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "cancel-plan 已 applied")
    check("cancel-plan 已 applied 报 plan_state=applied",
          det.get("plan_state") == "applied", str(det))

    # 已取消
    lib2 = build_lib("ac11", [("a.flac", False, 100)])
    data2 = make_plan(lib2, cfg)
    plan2 = data2["plan_id"]
    before2 = snapshot(lib2, include_plans=False)
    rc, env, _ = run_json(["cancel-plan", str(lib2), plan2], cfg=cfg)
    cdata = expect_ok(rc, env, "cancel-plan")
    check("AC-P3-11 取消后 state=cancelled + 计划文件保留",
          cdata["state"] == "cancelled" and plan_file(lib2, plan2).is_file(),
          str(cdata.get("state")))
    assert_zero_write("cancel-plan 不动业务文件", lib2, before2,
                      include_plans=False)
    rc, env, _ = run_json(["apply", str(lib2), plan2, "--confirm"], cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_CANCELLED", "AC-P3-11 apply 已取消计划")
    rc, env, _ = run_json(["cancel-plan", str(lib2), plan2], cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_CANCELLED", "重复 cancel-plan")
    rc, env, _ = run_json(["show-plan", str(lib2), plan2], cfg=cfg)
    sdata = expect_ok(rc, env, "show-plan（已取消）")
    check("AC-P3-11 show-plan 只读审计：仍 0 + state=cancelled + warning",
          sdata["state"] == "cancelled"
          and any("已取消" in w for w in warnings_of(env)),
          str(warnings_of(env)))
    rc, env, _ = run_json(["plans", str(lib2)], cfg=cfg)
    check("plans 默认不列已取消",
          expect_ok(rc, env, "plans（已取消）")["count"] == 0)
    rc, env, _ = run_json(["plans", str(lib2), "--all"], cfg=cfg)
    pdata = expect_ok(rc, env, "plans --all（已取消）")
    check("plans --all 列已取消",
          pdata["count"] == 1
          and pdata["plans"][0].get("state") == "cancelled",
          str(pdata["plans"]))

    # 已过期
    lib3 = build_lib("ac11b", [("a.flac", False, 100)])
    data3 = make_plan(lib3, cfg)
    plan3 = data3["plan_id"]
    force_expire(lib3, plan3)
    before3 = snapshot(lib3, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib3), plan3, "--confirm"], cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_EXPIRED", "AC-P3-11 apply 已过期计划")
    rc, env, _ = run_json(["cancel-plan", str(lib3), plan3], cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_EXPIRED", "cancel-plan 已过期计划")
    rc, env, _ = run_json(["show-plan", str(lib3), plan3], cfg=cfg)
    sdata3 = expect_ok(rc, env, "show-plan（已过期）")
    check("AC-P3-11 show-plan 过期仍 0 + expired + effective_state",
          sdata3["expired"] is True
          and sdata3["effective_state"] == "expired"
          and any("过期" in w for w in warnings_of(env)),
          str(warnings_of(env)))
    assert_zero_write("AC-P3-11 过期路径", lib3, before3, include_plans=False)
    rc, env, _ = run_json(["plans", str(lib3)], cfg=cfg)
    check("plans 默认不列已过期",
          expect_ok(rc, env, "plans（已过期）")["count"] == 0)
    rc, env, _ = run_json(["plans", str(lib3), "--all"], cfg=cfg)
    pdata3 = expect_ok(rc, env, "plans --all（已过期）")
    check("plans --all 列已过期",
          pdata3["count"] == 1 and pdata3["plans"][0].get("expired") is True,
          str(pdata3["plans"]))

    # 损坏（AC-P3-12）
    for mode in ("json", "digest", "schema", "missing"):
        lib4 = build_lib(f"ac12_{mode}", [("a.flac", False, 100)])
        data4 = make_plan(lib4, cfg)
        plan4 = data4["plan_id"]
        corrupt_plan(lib4, plan4, mode)
        before4 = snapshot(lib4, include_plans=False)
        rc, env, _ = run_json(["show-plan", str(lib4), plan4], cfg=cfg)
        expect_error(rc, env, 13, "E_PLAN_INVALID", f"AC-P3-12 show-plan（{mode}）")
        rc, env, _ = run_json(["apply", str(lib4), plan4, "--confirm"], cfg=cfg)
        expect_error(rc, env, 13, "E_PLAN_INVALID", f"AC-P3-12 apply（{mode}）")
        rc, env, _ = run_json(["cancel-plan", str(lib4), plan4], cfg=cfg)
        expect_error(rc, env, 13, "E_PLAN_INVALID",
                     f"AC-P3-12 cancel-plan（{mode}）")
        assert_zero_write(f"AC-P3-12 损坏（{mode}）", lib4, before4,
                          include_plans=False)
        rc, env, _ = run_json(["plans", str(lib4), "--all"], cfg=cfg)
        pdata4 = expect_ok(rc, env, f"plans --all（{mode}）")
        check(f"AC-P3-12 plans --all 如实列 invalid（{mode}）",
              pdata4["count"] == 1
              and pdata4["plans"][0].get("state") == "invalid"
              and bool(pdata4["plans"][0].get("error")),
              str(pdata4["plans"]))

    lib5 = build_lib("ac12_none", [("a.flac", False, 100)])
    rc, env, _ = run_json(["show-plan", str(lib5), "pln_20260101000000_deadbeef"],
                          cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_NOT_FOUND", "show-plan 计划不存在")
    rc, env, _ = run_json(["apply", str(lib5), "pln_20260101000000_deadbeef",
                           "--confirm"], cfg=cfg)
    expect_error(rc, env, 10, "E_PLAN_NOT_FOUND", "apply 计划不存在")
    rc, env, _ = run_json(["show-plan", str(lib5), "not-a-plan-id"], cfg=cfg)
    expect_error(rc, env, 13, "E_PLAN_INVALID", "show-plan plan_id 格式非法")


# ---------------------------------------------------------------- AC-P3-18 / 19
def t_settings():
    print("\n[AC-P3-18 / P3-19] 设置读失败拒绝执行 + 自定义质量标记")
    cfg_bad = new_cfg("bad", ini="safe=true\n")  # 无段头 → 解析失败
    lib = build_lib("ac18", [("a.flac", False, 100), ("b.flac", True, 200)])
    before = snapshot(lib, include_plans=False)

    rc, env, _ = run_json(["plan", "rename", str(lib)], cfg=cfg_bad)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "AC-P3-18 设置读失败 plan")
    check("AC-P3-18 reason=settings_unreadable",
          det.get("reason") == "settings_unreadable", str(det))
    check("AC-P3-18 details 给 settings_error / settings_path",
          bool(det.get("settings_error")) and bool(det.get("settings_path")),
          str(det)[:200])
    check("AC-P3-18 hint 提示 --safe-mode",
          "--safe-mode" in str(det.get("hint") or ""), str(det.get("hint")))
    check("AC-P3-18 plan 零写入且不建计划文件",
          snapshot(lib, include_plans=False) == before
          and (not plans_dir(lib).exists()
               or not list(plans_dir(lib).glob("*.json"))),
          diff(before, snapshot(lib, include_plans=False)))

    cfg_ok = new_cfg("ok18")
    data = make_plan(lib, cfg_ok)
    plan_id = data["plan_id"]
    expected = {rel_norm(it["dst_rel"]) for it in data["items"]}
    before2 = snapshot(lib, include_plans=False)
    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm"],
                          cfg=cfg_bad)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "AC-P3-18 设置读失败 apply")
    check("AC-P3-18 apply 同样报 settings_unreadable",
          det.get("reason") == "settings_unreadable", str(det))
    assert_zero_write("AC-P3-18 设置读失败 apply", lib, before2,
                      include_plans=False)

    rc, env, _ = run_json(["apply", str(lib), plan_id, "--confirm",
                           "--safe-mode", "off"], cfg=cfg_bad)
    adata = expect_ok(rc, env, "AC-P3-18 --safe-mode off 显式放行")
    check("显式放行后 safe_mode=False / 来源 override",
          adata["safe_mode"] is False
          and adata["safe_mode_source"] == "override",
          str(adata.get("safe_mode_source")))
    check("显式放行后文件已改名", set(file_names(lib)) == expected,
          str(sorted(set(file_names(lib)) ^ expected)))

    # 自定义标记（后缀）
    cfg_marks = new_cfg("marks", ini=("[settings]\n"
                                      "safe=false\n"
                                      "marks\\true=【真】\n"
                                      "marks\\fake=【假】\n"
                                      "marks\\position=suffix\n"))
    lib2 = build_lib("ac19", [("a.flac", False, 100), ("b.flac", True, 200)])
    rc, env, _ = run_json(["plan", "rename", str(lib2)], cfg=cfg_marks)
    mdata = expect_ok(rc, env, "AC-P3-19 自定义标记 plan")
    check("AC-P3-19 marks_config 如实声明",
          mdata["marks_config"] == {"true": "【真】", "fake": "【假】",
                                    "position": "suffix"},
          str(mdata["marks_config"]))
    check("AC-P3-19 settings_source=portable-ini",
          mdata["settings_source"] == "portable-ini",
          str(mdata.get("settings_source")))
    dsts = {rel_norm(it["src_rel"]): rel_norm(it["dst_rel"])
            for it in mdata["items"]}
    check("AC-P3-19 计划用自定义标记文本",
          dsts.get("a.flac", "").endswith("a【真】.flac")
          and dsts.get("b.flac", "").endswith("b【假】.flac"), str(dsts))
    rc, env, _ = run_json(["apply", str(lib2), mdata["plan_id"], "--confirm"],
                          cfg=cfg_marks)
    expect_ok(rc, env, "AC-P3-19 自定义标记 apply")
    check("AC-P3-19 落盘文件名用自定义标记",
          set(file_names(lib2)) == {"a【真】.flac", "b【假】.flac"},
          str(file_names(lib2)))

    # 自定义标记（前缀）
    cfg_prefix = new_cfg("marks_prefix",
                         ini=("[settings]\nsafe=false\n"
                              "marks\\true=[T]\nmarks\\fake=[F]\n"
                              "marks\\position=prefix\n"))
    lib3 = build_lib("ac19b", [("c.flac", False, 100)])
    rc, env, _ = run_json(["plan", "rename", str(lib3)], cfg=cfg_prefix)
    pdata = expect_ok(rc, env, "AC-P3-19 前缀标记 plan")
    dst3 = rel_norm(pdata["items"][0]["dst_rel"])
    check("AC-P3-19 position=prefix 标记在前", dst3.endswith("[T]c.flac"), dst3)


# ---------------------------------------------------------------- 执行期部分失败
def t_partial_failure(cfg):
    print("\n[执行期单条失败] E_PARTIAL_FAILED（6）：明细在 details，成功条目不回滚")
    lib = build_lib("acpf", [("a.flac", False, 100), ("b.flac", True, 200),
                             ("c.flac", False, 300)])
    original = set(file_names(lib))
    data = make_plan(lib, cfg)
    handle = open(lib / "b.flac", "rb")  # Windows 共享冲突 → 该条执行失败
    try:
        rc, env, _ = run_json(["apply", str(lib), data["plan_id"], "--confirm"],
                              cfg=cfg)
    finally:
        handle.close()
    det = expect_error(rc, env, 6, "E_PARTIAL_FAILED", "apply 部分失败")
    check("details 给 applied / failed / batch_id",
          det.get("applied") == 2 and det.get("failed") == 1
          and int(det.get("batch_id") or 0) >= 1, str(det)[:200])
    check("details.failed_items 指明失败条目与原因",
          len(det.get("failed_items") or []) == 1
          and rel_norm(det["failed_items"][0].get("src_rel")) == "b.flac"
          and bool(det["failed_items"][0].get("error")),
          str(det.get("failed_items"))[:200])
    check("details 给 undo_hint", bool(det.get("undo_hint")),
          str(det.get("undo_hint")))
    names = set(file_names(lib))
    check("成功条目已落盘、失败条目原样",
          "b.flac" in names and len(names & original) == 1 and len(names) == 3,
          str(sorted(names)))
    rc, env, _ = run_json(["show-plan", str(lib), data["plan_id"]], cfg=cfg)
    check("部分失败后计划仍置 applied",
          expect_ok(rc, env, "show-plan（部分失败）")["state"] == "applied")

    rc, env, _ = run_json(["undo", str(lib), str(det["batch_id"]), "--confirm"],
                          cfg=cfg)
    udata = expect_ok(rc, env, "undo（部分失败批次）")
    check("undo 复原成功条目 + 失败条目进 skipped",
          udata["ok"] == 2 and udata["failed"] == 0
          and len(udata["skipped"]) == 1
          and any(("失败" in str(s.get("reason") or ""))
                  or ("不可撤销" in str(s.get("reason") or ""))
                  for s in udata["skipped"]), str(udata["skipped"]))
    check("undo 后文件全部复原", set(file_names(lib)) == original,
          str(sorted(set(file_names(lib)) ^ original)))


# ---------------------------------------------------------------- 附加
def t_filters_and_extras(cfg):
    print("\n[附加] 范围过滤 / 边界 / --redact-paths / capabilities / doctor")
    lib = build_lib("acx", [("a.flac", False, 100), ("sub/b.flac", True, 200),
                            ("sub/deep/c.flac", False, 300)])
    rc, env, _ = run_json(["plan", "rename", str(lib), "--verdict",
                           "fake_lossless"], cfg=cfg)
    d = expect_ok(rc, env, "plan --verdict")
    check("--verdict 过滤生效",
          d["total"] == 1
          and rel_norm(d["items"][0]["src_rel"]) == "sub/b.flac"
          and d["filters"]["verdict"] == ["fake_lossless"], str(d["filters"]))
    rc, env, _ = run_json(["plan", "rename", str(lib), "--verdict",
                           "true_lossless,fake_lossless"], cfg=cfg)
    check("--verdict 逗号多值",
          expect_ok(rc, env, "plan --verdict 多值")["total"] == 3)
    rc, env, _ = run_json(["plan", "rename", str(lib), "--rel-path", "sub"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan --rel-path 目录前缀")
    check("--rel-path 目录前缀",
          d["total"] == 2
          and all(rel_norm(i["src_rel"]).startswith("sub/")
                  for i in d["items"]), str(d["items"])[:160])
    rc, env, _ = run_json(["plan", "rename", str(lib), "--rel-path", "a.flac"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan --rel-path 精确路径")
    check("--rel-path 精确路径",
          d["total"] == 1 and rel_norm(d["items"][0]["src_rel"]) == "a.flac",
          str(d["items"])[:160])
    rc, env, _ = run_json(["plan", "rename", str(lib), "--search", "deep"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan --search")
    check("--search 子串匹配",
          d["total"] == 1 and "deep" in rel_norm(d["items"][0]["src_rel"]),
          str(d["items"])[:160])
    rc, env, _ = run_json(["plan", "rename", str(lib), "--verdict",
                           "fake_lossless", "--rel-path", "a.flac"], cfg=cfg)
    d = expect_ok(rc, env, "plan 组合过滤为空")
    check("组合过滤为空 → 空计划",
          d["plan_id"] is None and d["saved"] is False, str(d.get("plan_id")))
    rc, env, _ = run_json(["plan", "rename", str(lib), "--verdict", "bogus"],
                          cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "非法 --verdict")
    rc, env, _ = run_json(["plan", "rename", str(lib), "--ttl-minutes", "4"],
                          cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "--ttl-minutes 4 越界")
    rc, env, _ = run_json(["plan", "rename", str(lib), "--ttl-minutes",
                           "10081"], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "--ttl-minutes 10081 越界")
    rc, env, _ = run_json(["plan", "rename", str(lib), "--ttl-minutes", "5"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan --ttl-minutes 5")
    check("--ttl-minutes 5 生效", d["ttl_minutes"] == 5,
          str(d.get("ttl_minutes")))
    pid = d["plan_id"]
    rc, env, _ = run_json(["show-plan", str(lib), pid, "--items-limit", "1"],
                          cfg=cfg)
    sd = expect_ok(rc, env, "show-plan --items-limit 1")
    check("show-plan --items-limit 截断（total 给全量）",
          sd["total"] == 3 and sd["items_returned"] == 1
          and sd["items_truncated"] is True and sd["items_limit"] == 1,
          str({k: sd.get(k) for k in ("total", "items_returned")}))
    rc, env, _ = run_json(["show-plan", str(lib), pid, "--items-limit", "0"],
                          cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "--items-limit 0 越界")
    rc, env, _ = run_json(["plans", str(lib), "--limit", "0"], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "plans --limit 0 越界")
    rc, env, _ = run_json(["plans", str(lib), "--limit", "501"], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "plans --limit 501 越界")
    rc, env, _ = run_json(["plans", str(lib), "--limit", "1"], cfg=cfg)
    pd = expect_ok(rc, env, "plans --limit 1")
    check("plans --limit 生效", pd["limit"] == 1 and pd["count"] <= 1,
          str(pd.get("count")))

    rc, env, _ = run_json(["show-plan", str(lib), pid, "--redact-paths"],
                          cfg=cfg)
    rd = expect_ok(rc, env, "show-plan --redact-paths")
    blob = json.dumps(rd, ensure_ascii=False)
    check("--redact-paths 成功路径脱敏",
          rd["root"] == "<ROOT>" and str(lib) not in blob, blob[:160])
    rc, env, _ = run_json(["show-plan", str(lib), "pln_20260101000000_deadbeef",
                           "--redact-paths"], cfg=cfg)
    det = expect_error(rc, env, 10, "E_PLAN_NOT_FOUND",
                       "show-plan --redact-paths（失败路径）")
    blob = json.dumps(det, ensure_ascii=False)
    check("--redact-paths 失败路径不泄漏曲库根",
          str(lib) not in blob
          and ("path" not in det
               or str(det.get("path") or "").startswith("<ROOT>")), blob[:160])

    rc, env, _ = run_json(["capabilities"], cfg=cfg)
    cd = expect_ok(rc, env, "capabilities")
    by_name = {c["name"]: c for c in cd["commands"]}
    check("capabilities 18 命令", len(cd["commands"]) == 18,
          str(len(cd["commands"])))
    check("planned 已清空 + 未实现子命令清空（BL-005 落地）",
          cd["planned"] == [] and cd.get("planned_subcommands") == {},
          str(cd.get("planned_subcommands")))
    check("写命令面声明（写入面 / 子命令）",
          by_name["plan"]["writes"] is True
          and by_name["plan"]["writes_files"] is False
          and by_name["plan"]["writes_plan_file"] is True
          and by_name["apply"]["writes_files"] is True
          and by_name["apply"]["writes_state_db"] is True
          and by_name["undo"]["writes_files"] is True
          and by_name["cancel-plan"]["writes_plan_file"] is True
          and by_name["plans"]["read_only"] is True
          and by_name["show-plan"]["read_only"] is True,
          str({k: by_name[k].get("writes") for k in ("plan", "apply", "undo")}))
    check("plan 子命令声明 rename / organize / dedupe / tag-write（全部已实现）",
          {"rename", "organize", "dedupe", "tag-write"}
          <= {s.get("name") for s in by_name["plan"]["subcommands"]}
          and all(s.get("implemented")
                  for s in by_name["plan"]["subcommands"]),
          str(by_name["plan"]["subcommands"])[:160])
    rc, env, _ = run_json(["plan", "dedupe", str(lib)], cfg=cfg)
    dd = expect_ok(rc, env, "plan dedupe（夹具库无重复组）")
    check("plan dedupe 已接线：kind=dedupe / 无重复组 → 空计划 exit 0",
          dd.get("subcommand") == "dedupe" and dd.get("kind") == "dedupe"
          and dd.get("saved") is False and dd.get("plan_id") is None
          and dd.get("stats", {}).get("groups_total") == 0,
          str(dd.get("stats")))

    lib_d = build_lib("acdoc", [("a.flac", False, 100)])
    rc, env, _ = run_json(["doctor", "--dir", str(lib_d)], cfg=cfg)
    dd = expect_ok(rc, env, "doctor（无锁文件）")
    lock = next((c for c in dd["checks"] if c.get("id") == "lock"), {})
    check("doctor lock=absent",
          lock.get("status") == "absent" and lock.get("locked") is False,
          str(lock))
    data_d = make_plan(lib_d, cfg)
    rc, env, _ = run_json(["apply", str(lib_d), data_d["plan_id"], "--confirm"],
                          cfg=cfg)
    expect_ok(rc, env, "apply（doctor 夹具）")
    rc, env, _ = run_json(["doctor", "--dir", str(lib_d)], cfg=cfg)
    dd = expect_ok(rc, env, "doctor（放锁后）")
    lock = next((c for c in dd["checks"] if c.get("id") == "lock"), {})
    check("doctor lock=free（放锁后不清空锁文件）",
          lock.get("status") == "free" and lock.get("locked") is False
          and lock.get("writes_blocked") is False, str(lock))

    bad = []
    for cmd, code in sorted(set(OBSERVED)):
        entry = by_name.get(cmd)
        if entry is None:
            continue
        if code not in entry["exit_codes"]:
            bad.append(f"{cmd}={code}")
    check("观测到的退出码都在 capabilities 声明内", not bad, ", ".join(bad))
    covered = {cmd for cmd, _code in OBSERVED}
    check("本次覆盖六个写命令的错误码",
          {"plan", "plans", "show-plan", "apply", "undo",
           "cancel-plan"} <= covered, str(sorted(covered)))


# ---------------------------------------------------------------- BL-005（v3.2.1）
def _build_titled_lib(name, specs):
    """合成带自定义标签的曲库：``specs`` = [(rel, title, artist, size, score)]。"""
    from core.library_db import LibraryDB, to_rel
    lib = TMP / name
    lib.mkdir(parents=True, exist_ok=True)
    db = LibraryDB(str(lib)).open()
    try:
        for rel, title, artist, size, score in specs:
            path = lib / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x" * int(size))
            st = path.stat()
            db.upsert_track(
                rel_path=to_rel(str(lib), str(path)),
                size=st.st_size, mtime=st.st_mtime,
                quick_hash="h_" + rel.replace("\\", "_").replace("/", "_"),
                engine_version=1, analyze_seconds=30,
                is_fake=False, insufficient=False, score=float(score),
                fake_reasons=[], spectrum=None,
                metrics={"meta": {"title": title, "artist": artist,
                                  "album": "专辑", "track": 1}})
    finally:
        db.close()
    return lib


def _writes_edits(name, payload):
    path = TMP / name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return str(path)


def t_bl005_dedupe(cfg):
    print("\n[BL-005] plan dedupe：重复组清除计划 / 已决定组排除 / 范围过滤 / 安全模式")
    lib = _build_titled_lib("bl005dup", [
        ("晴天.flac", "晴天", "周杰伦", 120, 95.0),
        ("晴天 (1).flac", "晴天", "周杰伦", 120, 80.0),
        ("稻香.flac", "稻香", "周杰伦", 60, 90.0),
    ])
    before = snapshot(lib, include_plans=False)
    rc, env, _ = run_json(["plan", "dedupe", str(lib)], cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe（1 个重复组）")
    items = d.get("items") or []
    check("plan dedupe：kind=dedupe / 只清非保留项 / dst 在 _待清除/",
          d.get("subcommand") == "dedupe" and d.get("kind") == "dedupe"
          and d.get("params") == {"keep_strategy": "score"}
          and d.get("saved") is True and len(items) == 1
          and rel_norm(items[0]["src_rel"]) == "晴天 (1).flac"
          and rel_norm(items[0]["dst_rel"]) == "_待清除/晴天 (1).flac"
          and "晴天.flac" in str(items[0]["reason"]),
          str(items)[:220])
    check("plan dedupe：stats（groups_total / planned）",
          (d.get("stats") or {}).get("groups_total") == 1
          and (d.get("stats") or {}).get("groups_planned") == 1
          and (d.get("stats") or {}).get("skipped_decided") == 0
          and (d.get("stats") or {}).get("skipped_no_candidate") == 0,
          str(d.get("stats")))
    check("plan dedupe 不碰任何业务文件",
          snapshot(lib, include_plans=False) == before,
          diff(before, snapshot(lib, include_plans=False)))
    pid, digest = d.get("plan_id"), d.get("plan_digest")
    rc, env, _ = run_json(["show-plan", str(lib), str(pid)], cfg=cfg)
    sp = expect_ok(rc, env, "show-plan dedupe")
    check("show-plan dedupe：摘要一致 / total=1 / state=created",
          sp.get("plan_digest") == digest and sp.get("kind") == "dedupe"
          and sp.get("total") == 1 and sp.get("state") == "created",
          str({k: sp.get(k) for k in ("kind", "total", "state")}))

    rc, env, _ = run_json(["apply", str(lib), str(pid), "--confirm",
                           "--expect-digest", str(digest)], cfg=cfg)
    a = expect_ok(rc, env, "apply dedupe")
    check("apply dedupe：applied=1 / journal_action=move / reversible / plan_state=applied",
          a.get("kind") == "dedupe" and a.get("applied") == 1
          and a.get("failed") == 0 and a.get("journal_action") == "move"
          and a.get("reversible") is True and a.get("plan_state") == "applied",
          str({k: a.get(k) for k in ("kind", "applied", "failed",
                                     "journal_action", "plan_state")}))
    clear = lib / "_待清除"
    check("apply dedupe：文件落 _待清除/ + 还原清单写入（保留项不动）",
          (clear / "晴天 (1).flac").is_file()
          and not (lib / "晴天 (1).flac").exists()
          and (lib / "晴天.flac").is_file()
          and (lib / "稻香.flac").is_file()
          and (clear / ".restore_map.json").is_file(),
          str(file_names(lib))[:200])
    rc, env, _ = run_json(["undo", str(lib), str(a.get("batch_id")), "--confirm"],
                          cfg=cfg)
    u = expect_ok(rc, env, "undo dedupe")
    check("undo dedupe：文件移回原位",
          u.get("ok") == 1 and u.get("failed") == 0
          and (lib / "晴天 (1).flac").is_file()
          and not (clear / "晴天 (1).flac").exists(),
          str(file_names(lib))[:200])
    check("undo dedupe：还原清单同步清理（全空删除 .restore_map.json）",
          not (clear / ".restore_map.json").exists(),
          str(file_names(clear))[:200])

    # ---------------- 范围三件套只筛被清除的候选文件 ----------------
    lib2 = _build_titled_lib("bl005scope", [
        ("x.flac", "晴天", "周杰伦", 100, 95.0),
        ("x (1).flac", "晴天", "周杰伦", 100, 80.0),
        ("sub/z.flac", "七里香", "周杰伦", 50, 95.0),
        ("sub/z (1).flac", "七里香", "周杰伦", 50, 80.0),
    ])

    rc, env, _ = run_json(["plan", "dedupe", str(lib2), "--search", "x (1)"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe --search（命中候选）")
    its = d.get("items") or []
    check("dedupe --search 只筛候选：只清命中的候选，另一组跳过",
          len(its) == 1 and rel_norm(its[0]["src_rel"]) == "x (1).flac"
          and (d.get("stats") or {}).get("groups_total") == 2
          and (d.get("stats") or {}).get("groups_planned") == 1
          and (d.get("stats") or {}).get("skipped_no_candidate") == 1,
          str(d.get("stats")))

    rc, env, _ = run_json(["plan", "dedupe", str(lib2), "--search", "x.flac"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe --search（只命中保留项）")
    check("dedupe --search 只命中保留项 → 空计划（保留项不被拉进计划）",
          d.get("saved") is False and d.get("plan_id") is None
          and d.get("total") == 0
          and (d.get("stats") or {}).get("skipped_no_candidate") == 2
          and bool(warnings_of(env)), str(d.get("stats")))

    rc, env, _ = run_json(["plan", "dedupe", str(lib2), "--rel-path", "sub"],
                          cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe --rel-path sub")
    its = d.get("items") or []
    check("dedupe --rel-path 目录前缀：只清 sub/ 下的候选",
          len(its) == 1 and rel_norm(its[0]["src_rel"]) == "sub/z (1).flac"
          and (d.get("stats") or {}).get("skipped_no_candidate") == 1,
          str(its)[:160])

    rc, env, _ = run_json(["plan", "dedupe", str(lib2), "--verdict",
                           "true_lossless"], cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe --verdict true_lossless")
    check("dedupe --verdict true_lossless：两组候选都命中",
          d.get("total") == 2 and (d.get("stats") or {}).get("groups_planned") == 2,
          str(d.get("stats")))

    rc, env, _ = run_json(["plan", "dedupe", str(lib2), "--verdict",
                           "fake_lossless"], cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe --verdict fake_lossless")
    check("dedupe --verdict 不命中 → 空计划 exit 0 + warning",
          d.get("saved") is False and d.get("total") == 0
          and (d.get("stats") or {}).get("skipped_no_candidate") == 2
          and bool(warnings_of(env)), str(d.get("stats")))

    # ---------------- 已人工决定（keep / ignored）的组不纳入 ----------------
    from core.library_db import DB_DIR_NAME, DB_FILE_NAME, to_rel
    from core.marks import group_key_of
    lib3 = _build_titled_lib("bl005dec", [
        ("a.flac", "晴天", "周杰伦", 100, 95.0),
        ("a (1).flac", "晴天", "周杰伦", 100, 80.0),
        ("b.flac", "稻香", "周杰伦", 60, 95.0),
        ("b (1).flac", "稻香", "周杰伦", 60, 80.0),
    ])
    gk = group_key_of([to_rel(str(lib3), str(lib3 / "a.flac")),
                       to_rel(str(lib3), str(lib3 / "a (1).flac"))])
    import sqlite3
    conn = sqlite3.connect(str(lib3 / DB_DIR_NAME / DB_FILE_NAME))
    try:
        conn.execute(
            "INSERT INTO marks (rel_path, kind, severity, reason, group_key,"
            " suggestion, status, created) VALUES (?,?,?,?,?,?,?,?)",
            ("a (1).flac", "duplicate", "medium", "", gk, "", "keep",
             "2026-12-29T00:00:00"))
        conn.commit()
    finally:
        conn.close()
    rc, env, _ = run_json(["plan", "dedupe", str(lib3)], cfg=cfg)
    d = expect_ok(rc, env, "plan dedupe（一组已人工决定）")
    its = d.get("items") or []
    check("dedupe：已人工决定 keep 的组不纳入（只计划另一组）",
          len(its) == 1 and rel_norm(its[0]["src_rel"]) == "b (1).flac"
          and (d.get("stats") or {}).get("groups_total") == 2
          and (d.get("stats") or {}).get("skipped_decided") == 1
          and (d.get("stats") or {}).get("groups_planned") == 1,
          str({"items": its, "stats": d.get("stats")})[:240])

    # ---------------- 安全模式：dedupe 拒绝生成计划 ----------------
    safe_cfg = new_cfg("bl005safe", ini="[settings]\nsafe=true\n")
    snap_before = snapshot(lib3, include_plans=False)
    rc, env, _ = run_json(["plan", "dedupe", str(lib3)], cfg=safe_cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "安全模式 plan dedupe 拒绝")
    check("安全模式 dedupe：reason=safe_mode_blocks_dedupe / 零写入",
          det.get("reason") == "safe_mode_blocks_dedupe"
          and snapshot(lib3, include_plans=False) == snap_before, str(det))


def t_bl005_tag_write(cfg):
    print("\n[BL-005] plan tag-write：--edits-json / 省略保持原值 / 清空 / 错误面 / 安全模式")
    from core.ffmpeg_locator import find_ffmpeg
    from core.tag_writer import read_tags
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("  - 未找到 ffmpeg，跳过 tag-write CLI 断言")
        return
    out = TMP / "bl005tags"
    out.mkdir(parents=True, exist_ok=True)
    song = out / "song.flac"
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anoisesrc=color=pink:duration=0.8:sample_rate=44100:amplitude=0.2",
         "-c:a", "flac",
         "-metadata", "title=旧歌名", "-metadata", "artist=旧歌手",
         "-metadata", "album=旧专辑", str(song)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not song.is_file():
        print(f"  - 生成样本失败，跳过 tag-write CLI 断言：{r.stderr[:120]}")
        return
    tags0 = read_tags(str(song))
    check("夹具：合成 flac 初始标签（旧歌名 / 旧歌手 / 旧专辑）",
          tags0.get("title") == "旧歌名" and tags0.get("artist") == "旧歌手"
          and tags0.get("album") == "旧专辑", str(tags0))
    sha0 = hashlib.sha256(song.read_bytes()).hexdigest()

    edits_title = _writes_edits("bl005_edits_title.json",
                                {"song.flac": {"title": "晴天"}})
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           edits_title], cfg=cfg)
    d = expect_ok(rc, env, "plan tag-write（只给 title）")
    items = d.get("items") or []
    ed = (d.get("params") or {}).get("edits") or {}
    ekey = next(iter(ed), "")
    check("plan tag-write：kind=tag-write / 原地改写（dst == src）/ saved",
          d.get("subcommand") == "tag-write" and d.get("kind") == "tag-write"
          and d.get("saved") is True and len(items) == 1
          and rel_norm(items[0]["src_rel"]) == "song.flac"
          and rel_norm(items[0]["dst_rel"]) == "song.flac",
          str(items)[:200])
    check("tag-write 省略字段保持原值（title 改 / artist、album 从现有标签补齐）",
          bool(ekey) and os.path.normcase(ekey) == os.path.normcase(str(song))
          and ed.get(ekey, {}).get("title") == "晴天"
          and ed.get(ekey, {}).get("artist") == "旧歌手"
          and ed.get(ekey, {}).get("album") == "旧专辑", str(ed)[:220])
    check("plan tag-write：未扫描曲库照常出计划 + has_db=false",
          (d.get("stats") or {}).get("has_db") is False
          and (d.get("stats") or {}).get("scanned") == 1, str(d.get("stats")))
    check("plan tag-write 不改动音频文件",
          hashlib.sha256(song.read_bytes()).hexdigest() == sha0)

    pid, digest = d.get("plan_id"), d.get("plan_digest")
    rc, env, _ = run_json(["show-plan", str(out), str(pid)], cfg=cfg)
    sp = expect_ok(rc, env, "show-plan tag-write")
    check("show-plan tag-write：摘要一致 / total=1",
          sp.get("plan_digest") == digest and sp.get("total") == 1
          and sp.get("kind") == "tag-write", str(sp.get("kind")))

    rc, env, _ = run_json(["apply", str(out), str(pid), "--confirm",
                           "--expect-digest", str(digest)], cfg=cfg)
    a = expect_ok(rc, env, "apply tag-write")
    check("apply tag-write：applied=1 / journal_action=tag_write / reversible",
          a.get("kind") == "tag-write" and a.get("applied") == 1
          and a.get("failed") == 0 and a.get("journal_action") == "tag_write"
          and a.get("reversible") is True and a.get("plan_state") == "applied",
          str({k: a.get(k) for k in ("kind", "applied", "failed",
                                     "journal_action", "plan_state")}))
    tags = read_tags(str(song))
    check("apply tag-write：标签写入文件（title=晴天 / 其余保持）",
          tags.get("title") == "晴天" and tags.get("artist") == "旧歌手"
          and tags.get("album") == "旧专辑", str(tags))
    bdir = out / ".soniccheck" / "tag_backups" / f"batch_{a.get('batch_id')}"
    check("apply tag-write：备份批次目录存在",
          bdir.is_dir() and any(bdir.iterdir()), str(bdir))

    rc, env, _ = run_json(["undo", str(out), str(a.get("batch_id")),
                           "--confirm"], cfg=cfg)
    u = expect_ok(rc, env, "undo tag-write")
    tags2 = read_tags(str(song))
    check("undo tag-write：撤销后标签复原（从备份恢复）",
          u.get("ok") == 1 and u.get("failed") == 0
          and tags2.get("title") == "旧歌名" and tags2.get("artist") == "旧歌手"
          and tags2.get("album") == "旧专辑", str(u)[:160])

    # ---------------- 显式空串 = 清空字段 ----------------
    edits_clear = _writes_edits("bl005_edits_clear.json",
                                {"song.flac": {"album": ""}})
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           edits_clear], cfg=cfg)
    d2 = expect_ok(rc, env, "plan tag-write（清空 album）")
    ed2 = (d2.get("params") or {}).get("edits") or {}
    k2 = next(iter(ed2), "")
    check("tag-write 显式空串 = 清空；未给的 title 仍取自当前标签",
          d2.get("saved") is True and len(d2.get("items") or []) == 1
          and ed2.get(k2, {}).get("album") == ""
          and ed2.get(k2, {}).get("title") == "旧歌名", str(ed2)[:200])
    rc, env, _ = run_json(["apply", str(out), str(d2.get("plan_id")),
                           "--confirm"], cfg=cfg)
    a2 = expect_ok(rc, env, "apply tag-write（清空 album）")
    tags3 = read_tags(str(song))
    check("apply 清空：album 变空 / title 保持",
          a2.get("applied") == 1 and not tags3.get("album")
          and tags3.get("title") == "旧歌名", str(tags3))
    rc, env, _ = run_json(["undo", str(out), str(a2.get("batch_id")),
                           "--confirm"], cfg=cfg)
    u2 = expect_ok(rc, env, "undo tag-write（清空 album）")
    tags4 = read_tags(str(song))
    check("undo 清空：album 复原为旧专辑",
          u2.get("ok") == 1 and tags4.get("album") == "旧专辑"
          and tags4.get("title") == "旧歌名", str(tags4))

    # ---------------- 标签无变化 → 进 skipped，空计划 exit 0 ----------------
    edits_same = _writes_edits("bl005_edits_same.json",
                               {"song.flac": {"title": "旧歌名"}})
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           edits_same], cfg=cfg)
    ds = expect_ok(rc, env, "plan tag-write（标签无变化）")
    sk = ds.get("skipped") or []
    check("tag-write 标签无变化：空计划 exit 0 + skipped 记文件 + warning",
          ds.get("saved") is False and ds.get("plan_id") is None
          and ds.get("total") == 0 and len(sk) == 1
          and rel_norm(sk[0]["path_rel"]) == "song.flac"
          and bool(warnings_of(env)), str(sk)[:200])

    # ---------------- 错误面 ----------------
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_bad_field.json",
                                         {"song.flac": {"genre": "rock"}})],
                          cfg=cfg)
    det = expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 未知字段")
    check("未知字段 details：unknown_fields=['genre'] / allowed 含 title",
          det.get("unknown_fields") == ["genre"]
          and "title" in (det.get("allowed") or []), str(det))

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_escape.json",
                                         {"../escape.flac": {"title": "x"}})],
                          cfg=cfg)
    expect_error(rc, env, 13, "E_PATH_FORBIDDEN", "tag-write .. 逃逸")

    outside = str(TMP / "outside.flac")
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_outside.json",
                                         {outside: {"title": "x"}})],
                          cfg=cfg)
    expect_error(rc, env, 13, "E_PATH_FORBIDDEN", "tag-write 库外绝对路径")

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_nonobj.json",
                                         {"song.flac": "晴天"})], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 值不是对象")

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_emptyobj.json",
                                         {"song.flac": {}})], cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 空字段映射")

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_bool.json",
                                         {"song.flac": {"title": True}})],
                          cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 布尔值")

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           _writes_edits("bl005_dupe.json",
                                         {"song.flac": {"title": "A"},
                                          "./song.flac": {"title": "B"}})],
                          cfg=cfg)
    expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 同一文件重复出现")

    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           str(TMP / "bl005_nope.json")], cfg=cfg)
    expect_error(rc, env, 13, "E_PATH_NOT_FOUND", "tag-write 清单不存在")

    rc, env, _ = run_json(["plan", "tag-write", str(out)], cfg=cfg)
    det = expect_error(rc, env, 2, "E_BAD_ARGS", "tag-write 缺 --edits-json")
    check("缺 --edits-json details 给 param / usage",
          det.get("param") == "--edits-json"
          and "tag-write" in str(det.get("usage") or ""), str(det))

    # ---------------- 安全模式：tag-write 拒绝生成计划 ----------------
    safe_cfg = new_cfg("bl005twsafe", ini="[settings]\nsafe=true\n")
    rc, env, _ = run_json(["plan", "tag-write", str(out), "--edits-json",
                           edits_title], cfg=safe_cfg)
    det = expect_error(rc, env, 12, "E_STATE_CONFLICT", "安全模式 plan tag-write 拒绝")
    check("安全模式 tag-write：reason=safe_mode_blocks_tag_write / 音频零改动",
          det.get("reason") == "safe_mode_blocks_tag_write"
          and hashlib.sha256(song.read_bytes()).hexdigest() == sha0,
          str(det))


# ---------------------------------------------------------------- main
def main():
    print(f"素材目录：{TMP}")
    cfg = CFG_DEFAULT
    t_plan_rename(cfg)
    t_apply_gates(cfg)
    t_apply_success(cfg)
    t_undo(cfg)
    t_conflicts(cfg)
    t_concurrency(cfg)
    t_safe_mode()
    t_empty_and_unscanned(cfg)
    t_plan_states(cfg)
    t_settings()
    t_partial_failure(cfg)
    t_bl005_dedupe(cfg)
    t_bl005_tag_write(cfg)
    t_filters_and_extras(cfg)

    print("\n" + "=" * 56)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        for name in FAILED:
            print(f"  ✗ {name}")
    try:
        shutil.rmtree(TMP, ignore_errors=True)
    except OSError:
        pass
    return 0 if not FAILED else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
