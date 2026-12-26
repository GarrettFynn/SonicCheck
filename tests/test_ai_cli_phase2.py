#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.2.0 Phase 2 只读命令验收测试（duplicates / receipts / advise / --redact-paths）。

覆盖：

1. AC-P2-1 duplicates：库内重复组与证据（内容签名 / 标签 / 声纹缓存 / 全文件哈希 /
   文件名+签名），--min-score / --limit / --include-ignored，音频与状态库零修改；
2. AC-P2-2 receipts：批次列表 / --batch-id 明细 / 可撤销状态 / 安全模式复制条目
   reversible=false 如实标注 / 已撤销批次 / E_BATCH_NOT_FOUND（10）/ 只读零修改；
3. AC-P2-3 advise：规则建议带 rule_id/evidence/source=rule，排序与编号，
   --min-severity / --limit，llm_advisory=null，干净库 advisory=[]，
   数据不足行进 unverified；
4. AC-P2-4 --redact-paths：data / warnings / report 正文（md/json 文件）/ scan jsonl
   事件根路径替换为 <ROOT>，命令前后位置都生效，默认输出不变；
5. AC-P2-5 EX-13 损坏库只读自愈 + warning、EX-14 未扫描库空结果 + warning；
6. 参数与路径错误（2 / 13 / 10）、--format text、只读只改状态库之外的断言。

素材在临时目录合成，配置目录隔离；不触碰用户真实配置与真实曲库。
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ENVELOPE_KEYS = {"schema_version", "ok", "command", "data", "warnings",
                 "error", "meta"}
META_KEYS = ("app_version", "engine_version", "schema_version",
             "cli_schema_version", "started_at", "duration_ms")
ROW_KEYS = {"name", "rel_path", "path", "format", "sample_rate", "bit_depth",
            "duration_sec", "size", "mtime", "score", "verdict",
            "verdict_label", "tone", "is_fake", "insufficient",
            "fake_reasons", "cutoff_60db", "dr", "upscale_hint", "summary",
            "error", "marks", "cached"}
ADVISORY_KEYS = {"id", "rule_id", "severity", "subject", "title", "evidence",
                 "suggested_action", "confidence", "source"}

PASSED = []
FAILED = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


TMP_ROOT = Path(tempfile.mkdtemp(prefix="sc_phase2_"))
CFG_DIR = TMP_ROOT / "cfg"
CFG_DIR.mkdir()
ENV = {"SONICCHECK_CONFIG_DIR": str(CFG_DIR), "PYTHONIOENCODING": "utf-8"}


def run_cli(args, env=None):
    child_env = dict(os.environ)
    child_env.update(ENV)
    if env:
        child_env.update(env)
    return subprocess.run([sys.executable, "-m", "cli", *args],
                          cwd=str(ROOT), env=child_env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300)


def run_json(args, env=None):
    proc = run_cli(args, env=env)
    try:
        envelope = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"stdout 不是单个 JSON（exit={proc.returncode}）：{exc}\n"
            f"stdout={proc.stdout[:400]!r}\nstderr={proc.stderr[-400:]!r}")
    return proc.returncode, envelope, proc


def expect_error(rc, envelope, exit_code, err_code, tag):
    err = envelope.get("error") or {}
    check(f"{tag} → 退出码 {exit_code} / {err_code}",
          rc == exit_code and envelope.get("ok") is False
          and err.get("code") == err_code and envelope.get("data") is None,
          f"exit={rc} code={err.get('code')} msg={err.get('message')}")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root: Path, *, include_state: bool = False) -> dict:
    snap = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if not include_state and ".soniccheck" in path.parts:
            continue
        st = path.stat()
        snap[str(path.relative_to(root))] = (
            st.st_size, st.st_mtime_ns, sha256_of(path))
    return snap


# ---------------------------------------------------------------- 素材
def make_audio(ffmpeg, out_path, src, extra):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", src, *extra, str(out_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"合成音频失败 {out_path.name}: {proc.stderr[-300:]}")


def recipes(seconds=6):
    return {
        "01_true_lossless.flac": (
            f"anoisesrc=color=pink:duration={seconds}:sample_rate=48000:"
            "amplitude=0.5", ["-c:a", "flac", "-sample_fmt", "s16"]),
        "02_fake_lossless.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.9", ["-af", "volume=8", "-c:a", "flac",
                              "-sample_fmt", "s32"]),
        "03_lossy_transcode.mp3": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=44100:"
            "amplitude=0.3", ["-c:a", "libmp3lame", "-b:a", "32k"]),
        "04_suspected_upscale.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.99", ["-c:a", "flac", "-sample_fmt", "s32",
                               "-bits_per_raw_sample", "24"]),
    }


def fake_fingerprint_words() -> bytes:
    """128 个互不相同的 uint32 词（≤ WORD_COMMON_CAP，不触发非信息字剔除）。"""
    values = [(i * 2654435761 + 12345) % (2 ** 32) for i in range(128)]
    return struct.pack("<128I", *values)


def build_lib(base: Path, ffmpeg) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    for name, (src, extra) in recipes().items():
        make_audio(ffmpeg, base / name, src, extra)
    # 同内容副本（不同目录 / 不同文件名）→ 内容签名 + 声纹 + 哈希线索
    (base / "sub").mkdir()
    shutil.copy2(base / "01_true_lossless.flac",
                 base / "sub" / "01_true_lossless_copy.flac")
    # 同标签不同内容 → 标签线索（sine 440 / 880，标题歌手相同）
    meta = ["-metadata", "title=测试同标签", "-metadata", "artist=测试歌手",
            "-c:a", "flac", "-sample_fmt", "s16"]
    make_audio(ffmpeg, base / "sine_a.flac",
               "sine=frequency=440:duration=6:sample_rate=48000", meta)
    make_audio(ffmpeg, base / "sine_b.flac",
               "sine=frequency=880:duration=6:sample_rate=48000", meta)
    # DRM
    (base / "locked.m4p").write_bytes(b"\x00\x00\x00\x18ftypM4P " + b"\x00" * 64)
    return base


def seed_dupe_caches(lib: Path):
    """扫描后给库写声纹 / 哈希缓存（夹具写入，之后命令必须只读）。"""
    from core.fingerprint import FINGERPRINT_VERSION
    from core.library_db import LibraryDB
    from core.manifest import HASH_ALGO, file_hash

    fp_words = fake_fingerprint_words()
    with LibraryDB(str(lib)) as db:
        for rel in ("01_true_lossless.flac",
                    "sub/01_true_lossless_copy.flac"):
            row = db.get_track(rel)
            assert row is not None, rel
            abs_path = str(lib / Path(rel))
            size = int(row["size"])
            mtime = float(row["mtime"])
            db.set_fingerprint(rel, fp_words, size, mtime, FINGERPRINT_VERSION)
            hv = file_hash(abs_path)
            db.set_content_hash(rel, hv, size, mtime, HASH_ALGO)
    return fp_words


def seed_receipts(lib: Path) -> dict:
    """写两批历史回执（夹具写入）：batch1 可撤 + 安全模式复制不可撤 + 失败条目；
    batch2 已撤销。"""
    from core.library_db import LibraryDB
    ids = {}
    with LibraryDB(str(lib)) as db:
        b1 = db.begin_batch("rename", "测试改名批次", backup=False)
        ids["j1"] = db.append_journal(
            b1, "rename", src="a.flac", dst="A.flac", reason="统一大小写",
            ok=True, reversible=True)
        ids["j2"] = db.append_journal(
            b1, "copy", src="b.flac", dst="safe_out/b.flac",
            reason="安全模式复制 [audio]", ok=True, reversible=False)
        ids["j3"] = db.append_journal(
            b1, "rename", src="c.flac", dst="C.flac", reason="冲突", ok=False,
            error="目标已被占用", reversible=True)
        db.end_batch(b1, "完成 1 条，失败 1 条")
        b2 = db.begin_batch("dedupe", "测试去重批次", backup=False)
        ids["j4"] = db.append_journal(
            b2, "move", src="dup.flac", dst="_待清除/dup.flac",
            reason="保留 a.flac", ok=True, reversible=True)
        db.end_batch(b2, "移入隔离区 1 条")
        with db.conn:
            db.conn.execute("UPDATE journal SET undone=1 WHERE id=?",
                            (ids["j4"],))
        ids["b1"], ids["b2"] = int(b1), int(b2)
    return ids


# ---------------------------------------------------------------- §1 duplicates
def t_duplicates(lib: Path):
    print("\n[§1] AC-P2-1 duplicates：重复组与证据、只读")
    audio_before = snapshot(lib)
    state_before = snapshot(lib, include_state=True)

    rc, env, _ = run_json(["duplicates", str(lib)])
    check("duplicates 退出码 0 / ok=true", rc == 0 and env.get("ok") is True,
          f"exit={rc} err={env.get('error')}")
    check("duplicates：envelope 顶层与 meta 六项齐全",
          ENVELOPE_KEYS <= set(env)
          and all(k in (env.get("meta") or {}) for k in META_KEYS))
    data = env.get("data") or {}
    check("duplicates：schema / has_db / 字段齐全",
          data.get("schema") == "cli.duplicates/1.0"
          and data.get("has_db") is True
          and {"root", "filters", "limit", "total_tracks", "total_groups",
               "filtered_groups", "returned", "truncated", "cache",
               "groups"} <= set(data), str(sorted(data)))
    check("duplicates：total_tracks=7（tracks 表 7 条）",
          data.get("total_tracks") == 7, str(data.get("total_tracks")))
    check("duplicates：cache 统计声纹 2 / 哈希 2",
          data.get("cache", {}).get("with_fingerprint") == 2
          and data.get("cache", {}).get("with_hash") == 2,
          str(data.get("cache")))
    groups = data.get("groups") or []
    by_members = {frozenset(m["rel_path"] for m in g["members"]): g
                  for g in groups}
    copy_key = frozenset({"01_true_lossless.flac",
                          "sub/01_true_lossless_copy.flac"})
    tag_key = frozenset({"sine_a.flac", "sine_b.flac"})
    check("duplicates：发现 2 个重复组（同内容副本 + 同标签对）",
          len(groups) == 2 and copy_key in by_members
          and tag_key in by_members,
          str(sorted(by_members.keys())))
    g_copy = by_members.get(copy_key) or {}
    kinds = {e.get("kind") for e in (g_copy.get("evidence") or [])}
    check("AC-P2-1 同内容组证据含 content_signature / fingerprint / "
          "content_hash",
          {"content_signature", "fingerprint", "content_hash"} <= kinds,
          str(sorted(kinds)))
    check("duplicates：声纹组 fp_note 标注且哈希证据带 value",
          "声纹相似" in str(g_copy.get("fp_note") or "")
          and any(e.get("kind") == "content_hash" and e.get("value")
                  for e in (g_copy.get("evidence") or [])),
          f"fp_note={g_copy.get('fp_note')!r}")
    check("duplicates：每组有 group_key / 保留项 / 成员角色 / decision_state",
          all(g.get("group_key") and g.get("keep_rel_path")
              and g.get("member_count") == len(g.get("members") or [])
              and sum(1 for m in g["members"] if m.get("role") == "keep") == 1
              and all(m.get("role") in ("keep", "candidate")
                      for m in g["members"])
              and g.get("decision_state") == "none"
              and g.get("decided") is False
              for g in groups))
    check("duplicates：成员行沿用 23 字段口径且 cached=true",
          all(ROW_KEYS <= set(m) and m.get("cached") is True
              for g in groups for m in g["members"]))
    g_tag = by_members.get(tag_key) or {}
    tag_kinds = {e.get("kind") for e in (g_tag.get("evidence") or [])}
    check("duplicates：同标签组证据含 tag（同 title+artist）",
          "tag" in tag_kinds and all(e.get("detail") for e in g_tag["evidence"]),
          str(sorted(tag_kinds)))
    check("duplicates：证据无空项、成员路径均在曲库下",
          all(e.get("kind") and e.get("detail")
              for g in groups for e in g["evidence"])
          and all(m["path"].startswith(str(lib.resolve()))
                  for g in groups for m in g["members"]))

    # --min-score：按保留项评分过滤
    keep_scores = [next(m["score"] for m in g["members"]
                        if m["role"] == "keep") for g in groups]
    top = max(keep_scores)
    rc2, env2, _ = run_json(["duplicates", str(lib), "--min-score",
                             f"{min(top + 0.5, 100.0)}"])
    d2 = env2.get("data") or {}
    check("duplicates --min-score：低于阈值的保留项组被过滤",
          rc2 == 0 and d2.get("filtered_groups") == 0
          and d2.get("returned") == 0 and d2.get("truncated") is False
          and d2.get("total_groups") == 2,
          f"top={top} filtered={d2.get('filtered_groups')}")
    rc3, env3, _ = run_json(["duplicates", str(lib), "--limit", "1"])
    d3 = env3.get("data") or {}
    check("duplicates --limit 1：只回 1 组并标 truncated",
          rc3 == 0 and d3.get("returned") == 1
          and d3.get("filtered_groups") == 2 and d3.get("truncated") is True
          and d3["groups"][0]["label"].lower()
          <= groups[1]["label"].lower())

    proc4 = run_cli(["duplicates", str(lib), "--format", "text"])
    check("duplicates --format text：退出码 0 且含 [duplicates] OK",
          proc4.returncode == 0 and "[duplicates] OK" in proc4.stdout,
          proc4.stdout[:160])

    check("AC-P2-1 只读：duplicates 前后音频文件哈希不变",
          snapshot(lib) == audio_before)
    check("AC-P2-1 只读：duplicates 前后状态库字节不变",
          snapshot(lib, include_state=True) == state_before)
    return groups, copy_key


# ---------------------------------------------------------------- §2 已决标记
def t_duplicate_decision(lib: Path, groups, copy_key):
    print("\n[§2] duplicates --include-ignored / advise 跳过已决重复组")
    from cli.library import is_decided_state  # noqa: F401 —— 同步导入检查
    from core.library_db import LibraryDB

    target = next(g for g in groups
                  if frozenset(m["rel_path"] for m in g["members"]) == copy_key)
    cand = next(m for m in target["members"] if m["role"] == "candidate")
    with LibraryDB(str(lib)) as db:
        mid = db.upsert_mark(
            cand["rel_path"], "duplicate", "high",
            f"与「{Path(target['keep_rel_path']).name}」重复（声纹相似 100%）",
            group_key=target["group_key"],
            suggestion=f"建议移入隔离区，保留 {Path(target['keep_rel_path']).name}")
        db.set_mark_status(mid, "ignored")

    rc, env, _ = run_json(["duplicates", str(lib)])
    d = env.get("data") or {}
    check("已决重复组默认隐藏：total_groups=2 / filtered_groups=1 / returned=1",
          rc == 0 and d.get("total_groups") == 2
          and d.get("filtered_groups") == 1 and d.get("returned") == 1
          and d["groups"][0]["group_key"] != target["group_key"],
          str({k: d.get(k) for k in ("total_groups", "filtered_groups")}))
    rc2, env2, _ = run_json(["duplicates", str(lib), "--include-ignored"])
    d2 = env2.get("data") or {}
    shown = {g["group_key"]: g for g in d2.get("groups") or []}
    check("--include-ignored：返回 2 组且已决组标 decision_state=ignored",
          rc2 == 0 and d2.get("returned") == 2
          and target["group_key"] in shown
          and shown[target["group_key"]]["decision_state"] == "ignored"
          and shown[target["group_key"]]["decided"] is True,
          str({k: (v.get("decision_state"), v.get("decided"))
               for k, v in shown.items()}))

    rc3, env3, _ = run_json(["advise", str(lib)])
    d3 = env3.get("data") or {}
    dup_adv = [a for a in (d3.get("advisory") or [])
               if a["rule_id"] == "RULE_DUPLICATE_GROUP_REVIEW"]
    check("advise：已决重复组不再出 RULE_DUPLICATE_GROUP_REVIEW（其余组仍出）",
          rc3 == 0 and len(dup_adv) == 1
          and "sine" in dup_adv[0]["subject"].lower()
          and dup_adv[0]["subject"] != target["keep_rel_path"],
          str([a["subject"] for a in dup_adv]))


# ---------------------------------------------------------------- §3 receipts
def t_receipts(lib: Path):
    print("\n[§3] AC-P2-2 receipts：批次回执与可撤销状态（只读）")
    ids = seed_receipts(lib)
    state_before = snapshot(lib, include_state=True)

    rc, env, _ = run_json(["receipts", str(lib)])
    check("receipts 退出码 0 / ok=true", rc == 0 and env.get("ok") is True,
          f"exit={rc} err={env.get('error')}")
    data = env.get("data") or {}
    check("receipts：schema / mode=list / has_db / 字段齐全",
          data.get("schema") == "cli.receipts/1.0"
          and data.get("mode") == "list" and data.get("has_db") is True
          and {"root", "limit", "total_batches", "returned", "truncated",
               "batches"} <= set(data), str(sorted(data)))
    batches = data.get("batches") or []
    check("receipts：按批次倒序返回（夹具 2 批 + scan 批次，total_batches=3）",
          data.get("total_batches") == 3 and data.get("returned") == 3
          and [b["batch_id"] for b in batches][:2] == [ids["b2"], ids["b1"]]
          and batches[-1]["kind"] == "scan",
          str([(b.get("batch_id"), b.get("kind")) for b in batches]))
    b1 = next(b for b in batches if b["batch_id"] == ids["b1"])
    b2 = next(b for b in batches if b["batch_id"] == ids["b2"])
    check("receipts：batch1（rename）3 条条目 / 1 条可撤 / reversible=true",
          b1.get("kind") == "rename" and b1.get("kind_label") == "一键重命名"
          and b1.get("entry_count") == 3 and b1.get("undoable_count") == 1
          and b1.get("undone_count") == 0 and b1.get("reversible") is True
          and b1.get("is_finished") is True
          and "undo" in str(b1.get("undo_hint") or ""), str(b1))
    check("receipts：batch2（dedupe）已撤销：undoable=0 / undone=1 / "
          "reversible=false",
          b2.get("kind") == "dedupe" and b2.get("entry_count") == 1
          and b2.get("undoable_count") == 0 and b2.get("undone_count") == 1
          and b2.get("reversible") is False and b2.get("undo_hint") == "",
          str(b2))

    rc2, env2, _ = run_json(["receipts", str(lib), "--batch-id", str(ids["b1"])])
    d2 = env2.get("data") or {}
    batch = d2.get("batch") or {}
    entries = batch.get("entries") or []
    check("receipts --batch-id：mode=detail 返回单批次明细",
          rc2 == 0 and d2.get("mode") == "detail"
          and d2.get("batch_id") == ids["b1"] and len(entries) == 3,
          f"exit={rc2} entries={len(entries)}")
    check("receipts 条目字段齐全且带 undoable",
          all({"source", "entry_id", "action", "label", "target", "ok",
               "reversible", "undone", "undoable", "reason"} <= set(e)
              for e in entries))
    e1 = next(e for e in entries if e["entry_id"] == ids["j1"])
    e2 = next(e for e in entries if e["entry_id"] == ids["j2"])
    e3 = next(e for e in entries if e["entry_id"] == ids["j3"])
    check("receipts：可撤条目 undoable=true（source=journal / 动作标签）",
          e1["source"] == "journal" and e1["ok"] is True
          and e1["reversible"] is True and e1["undoable"] is True
          and e1["action"] == "rename" and "a.flac" in e1["target"])
    check("receipts：安全模式复制条目 reversible=false / undoable=false 如实标注",
          e2["ok"] is True and e2["reversible"] is False
          and e2["undoable"] is False and e2["action"] == "copy"
          and "安全模式复制" in e2["reason"], str(e2))
    check("receipts：失败条目 ok=false / reversible=false / 带错误原因",
          e3["ok"] is False and e3["reversible"] is False
          and e3["undoable"] is False and "占用" in e3["reason"], str(e3))

    rc3, env3, _ = run_json(["receipts", str(lib), "--batch-id", str(ids["b2"])])
    ents2 = ((env3.get("data") or {}).get("batch") or {}).get("entries") or []
    check("receipts --batch-id 已撤销批次：undone=true / undoable=false",
          rc3 == 0 and len(ents2) == 1 and ents2[0]["undone"] is True
          and ents2[0]["undoable"] is False
          and ents2[0]["reversible"] is True, str(ents2))

    rc4, env4, _ = run_json(["receipts", str(lib), "--batch-id", "99999"])
    expect_error(rc4, env4, 10, "E_BATCH_NOT_FOUND", "不存在批次")
    det = (env4.get("error") or {}).get("details") or {}
    check("E_BATCH_NOT_FOUND：details 带 batch_id / has_db / hint",
          det.get("batch_id") == 99999 and det.get("has_db") is True
          and bool(det.get("hint")), str(det))

    rc5, env5, _ = run_json(["receipts", str(lib), "--limit", "1"])
    d5 = env5.get("data") or {}
    check("receipts --limit 1：returned=1 / total_batches=3 / truncated=true",
          rc5 == 0 and d5.get("returned") == 1
          and d5.get("total_batches") == 3 and d5.get("truncated") is True,
          str({k: d5.get(k) for k in ("returned", "total_batches", "truncated")}))

    check("AC-P2-2 只读：receipts 前后状态库字节不变",
          snapshot(lib, include_state=True) == state_before)
    return ids


# ---------------------------------------------------------------- §4 advise
def t_advise(lib: Path):
    print("\n[§4] AC-P2-3 advise：规则建议、证据与排序")
    state_before = snapshot(lib, include_state=True)
    rc, env, _ = run_json(["advise", str(lib)])
    check("advise 退出码 0 / ok=true", rc == 0 and env.get("ok") is True,
          f"exit={rc} err={env.get('error')}")
    data = env.get("data") or {}
    check("advise：schema / has_db / 字段齐全",
          data.get("schema") == "cli.advise/1.0"
          and data.get("has_db") is True
          and {"root", "generated_at", "filters", "policy", "summary",
               "advisory", "llm_advisory", "unverified", "notes"}
          <= set(data), str(sorted(data)))
    check("advise：llm_advisory=null 且 policy.llm_enabled=false",
          data.get("llm_advisory") is None
          and data["policy"].get("llm_enabled") is False
          and data["policy"].get("low_score_threshold") == 60.0)
    advisory = data.get("advisory") or []
    from cli.commands.advise import RULES
    check("AC-P2-3：每条 advisory 带 rule_id / evidence / source=rule",
          bool(advisory) and all(
              ADVISORY_KEYS <= set(a) and a["source"] == "rule"
              and a["rule_id"] in RULES
              and isinstance(a["evidence"], list) and a["evidence"]
              and all(isinstance(x, str) and x.strip() for x in a["evidence"])
              and a["severity"] in ("high", "medium", "low")
              and isinstance(a["confidence"], (int, float))
              and 0 < float(a["confidence"]) <= 1
              for a in advisory), str(advisory[:1]))
    rules = {a["rule_id"] for a in advisory}
    check("advise：假无损 / 有损 / 升频 / DRM / 重复组五类规则均命中",
          {"RULE_FAKE_LOSSLESS_REVIEW", "RULE_LOSSY_TRANSCODE_REVIEW",
           "RULE_SUSPECTED_UPSCALE_REVIEW", "RULE_DRM_PROTECTED",
           "RULE_DUPLICATE_GROUP_REVIEW"} <= rules, str(sorted(rules)))
    rank = {"high": 0, "medium": 1, "low": 2}
    keys = [(rank[a["severity"]], a["id"]) for a in advisory]
    check("advise：按严重度排序且 id 连续 adv_001…",
          [a["id"] for a in advisory] ==
          [f"adv_{i:03d}" for i in range(1, len(advisory) + 1)]
          and all(rank[advisory[i]["severity"]]
                  <= rank[advisory[i + 1]["severity"]]
                  for i in range(len(advisory) - 1)), str(keys[:6]))
    summary = data.get("summary") or {}
    by_sev = summary.get("by_severity") or {}
    act_sev = {s: sum(1 for a in advisory if a["severity"] == s)
               for s in ("high", "medium", "low")}
    check("advise：summary.total/returned/by_severity/by_rule 与列表一致",
          summary.get("total") == len(advisory)
          and summary.get("returned") == len(advisory)
          and by_sev == act_sev
          and sum((summary.get("by_rule") or {}).values()) == len(advisory),
          f"summary={summary} act={act_sev}")
    fake = next(a for a in advisory
                if a["rule_id"] == "RULE_FAKE_LOSSLESS_REVIEW")
    check("advise：假无损证据含截止频率与评分",
          any("截止" in x for x in fake["evidence"])
          and any("评分" in x for x in fake["evidence"]),
          str(fake["evidence"]))
    drm = next(a for a in advisory if a["rule_id"] == "RULE_DRM_PROTECTED")
    check("advise：DRM 建议仅合规提示（不提供绕过）",
          "官方" in drm["suggested_action"]
          and "不建议" in drm["suggested_action"], drm["suggested_action"])
    dup = next(a for a in advisory
               if a["rule_id"] == "RULE_DUPLICATE_GROUP_REVIEW")
    check("advise：重复组建议证据带成员数与证据类别",
          any("共 " in x for x in dup["evidence"])
          and any(x.startswith("证据[") for x in dup["evidence"]),
          str(dup["evidence"]))

    rc2, env2, _ = run_json(["advise", str(lib), "--min-severity", "high"])
    d2 = env2.get("data") or {}
    check("advise --min-severity high：只返回 high 建议",
          rc2 == 0 and d2["advisory"]
          and all(a["severity"] == "high" for a in d2["advisory"])
          and d2["summary"]["total"] == len(d2["advisory"]),
          str([a["severity"] for a in d2["advisory"]]))

    total = len(advisory)
    rc3, env3, _ = run_json(["advise", str(lib), "--limit", "1"])
    d3 = env3.get("data") or {}
    check("advise --limit 1：returned=1 / total 仍为过滤后总数",
          rc3 == 0 and len(d3["advisory"]) == 1
          and d3["summary"]["total"] == total
          and d3["summary"]["returned"] == 1, str(d3["summary"]))

    check("advise 只读：前后状态库字节不变",
          snapshot(lib, include_state=True) == state_before)


def t_advise_clean_and_unverified():
    print("\n[§5] AC-P2-3 干净库 advisory=[] / 数据不足进 unverified")
    from core.library_db import LibraryDB
    clean = TMP_ROOT / "lib_clean"
    clean.mkdir()
    shutil.copy2(TMP_ROOT / "lib_dup" / "01_true_lossless.flac",
                 clean / "only.flac")
    rc, env, _ = run_json(["scan", str(clean), "--seconds", "5", "--threads", "1"])
    check("干净库 scan 成功", rc == 0 and env.get("ok") is True,
          f"exit={rc} err={env.get('error')}")
    rc1, env1, _ = run_json(["advise", str(clean)])
    d1 = env1.get("data") or {}
    check("AC-P2-3 干净库：无证据时 advisory=[] 且不编造",
          rc1 == 0 and d1.get("advisory") == []
          and d1["summary"]["total"] == 0
          and d1.get("unverified") == [], str(d1.get("advisory")))

    with LibraryDB(str(clean)) as db:
        row = db.get_track("only.flac")
        metrics = json.loads(row["metrics"])
        metrics["insufficient"] = True
        db.upsert_track(
            "only.flac", int(row["size"]), float(row["mtime"]),
            row["quick_hash"], int(row["engine_version"]),
            int(row["analyze_seconds"]), bool(row["is_fake"]), True, 0.0, [],
            metrics)
    rc2, env2, _ = run_json(["advise", str(clean)])
    d2 = env2.get("data") or {}
    check("advise：数据不足行进 unverified，不生成低分建议",
          rc2 == 0 and d2.get("advisory") == []
          and len(d2.get("unverified") or []) == 1
          and d2["unverified"][0]["rel_path"] == "only.flac"
          and "数据不足" in d2["unverified"][0]["reason"],
          f"adv={d2.get('advisory')} unv={d2.get('unverified')}")
    rc3, env3, _ = run_json(["duplicates", str(clean)])
    check("单文件库 duplicates：无重复组（0 组）",
          rc3 == 0 and env3["data"]["total_groups"] == 0
          and env3["data"]["groups"] == [])
    rc4, env4, _ = run_json(["receipts", str(clean)])
    check("仅扫描过的库 receipts：只返回 scan 批次（无业务写批次）",
          rc4 == 0 and env4["data"]["total_batches"] == 1
          and len(env4["data"]["batches"]) == 1
          and env4["data"]["batches"][0]["kind"] == "scan"
          and env4["data"]["batches"][0]["reversible"] is False,
          str(env4["data"].get("batches")))


# ---------------------------------------------------------------- §6 脱敏
def t_redact_paths(lib: Path):
    print("\n[§6] AC-P2-4 --redact-paths 脱敏")
    (TMP_ROOT / "out").mkdir(exist_ok=True)
    root_str = str(lib.resolve())
    rc, env, _ = run_json(["duplicates", str(lib)])
    check("默认输出不脱敏：data.root 为实际根路径",
          rc == 0 and env["data"]["root"] == root_str)
    default_text = json.dumps(env["data"], ensure_ascii=False)
    check("默认输出包含实际路径（未开启 --redact-paths）",
          root_str.replace("\\", "\\\\") in default_text
          or root_str in default_text)

    rc1, env1, _ = run_json(["duplicates", str(lib), "--redact-paths"])
    d1 = env1.get("data") or {}
    blob1 = json.dumps(d1, ensure_ascii=False)
    check("duplicates --redact-paths：root=<ROOT> 且 data 不含真实根路径",
          rc1 == 0 and d1.get("root") == "<ROOT>"
          and root_str.lower() not in blob1.lower()
          and root_str.replace("\\", "/").lower() not in blob1.lower(),
          str(d1.get("root")))
    check("duplicates --redact-paths：成员路径与保留项路径均以 <ROOT> 开头",
          bool(d1.get("groups")) and all(
              m["path"].startswith("<ROOT>")
              and m["rel_path"] and "/" not in m["path"][len("<ROOT>"):len("<ROOT>") + 1]
              for g in d1["groups"] for m in g["members"])
          and all(g["keep_path"].startswith("<ROOT>")
                  for g in d1["groups"]))

    rc2, env2, _ = run_json(["--redact-paths", "advise", str(lib)])
    d2 = env2.get("data") or {}
    blob2 = json.dumps(d2, ensure_ascii=False)
    check("--redact-paths 写在命令前也生效（advise）",
          rc2 == 0 and d2.get("root") == "<ROOT>"
          and root_str.lower() not in blob2.lower())

    rc3, env3, _ = run_json(["receipts", str(lib), "--redact-paths"])
    d3 = env3.get("data") or {}
    check("receipts --redact-paths：root=<ROOT>",
          rc3 == 0 and d3.get("root") == "<ROOT>"
          and root_str.lower() not in json.dumps(d3, ensure_ascii=False).lower())

    # report：md 正文文件与 envelope 都脱敏，meta.out 保留实际路径
    out_md = TMP_ROOT / "out" / "redacted_report.md"
    rc4, env4, _ = run_json(["report", str(lib), "--format", "md",
                             "--out", str(out_md), "--redact-paths"])
    d4 = env4.get("data") or {}
    md_text = out_md.read_text(encoding="utf-8") if out_md.is_file() else ""
    meta_out = (env4.get("meta") or {}).get("out") or {}
    check("report --redact-paths：md 正文文件不含真实根路径且含 <ROOT>",
          rc4 == 0 and out_md.is_file() and root_str.lower() not in md_text.lower()
          and "<ROOT>" in md_text, md_text[:200])
    check("report --redact-paths：envelope.data 脱敏，meta.out.path 保留实际路径",
          d4.get("scope", {}).get("root") == "<ROOT>"
          and root_str.lower() not in json.dumps(d4, ensure_ascii=False).lower()
          and meta_out.get("path") == str(out_md.resolve())
          and not str(meta_out.get("path")).startswith("<ROOT>"),
          str(meta_out))
    out_json = TMP_ROOT / "out" / "redacted_report.json"
    rc5, env5, _ = run_json(["report", str(lib), "--format", "json",
                             "--out", str(out_json), "--redact-paths"])
    jtext = out_json.read_text(encoding="utf-8") if out_json.is_file() else ""
    check("report --format json --out --redact-paths：落盘 JSON 已脱敏",
          rc5 == 0 and jtext and root_str.lower() not in jtext.lower()
          and "<ROOT>" in jtext)

    rc6, env6, _ = run_json(["query", str(lib), "--redact-paths"])
    d6 = env6.get("data") or {}
    check("query --redact-paths：行路径脱敏",
          rc6 == 0 and d6.get("root") == "<ROOT>"
          and all(r["path"].startswith("<ROOT>") for r in d6.get("rows") or [])
          and root_str.lower() not in json.dumps(d6, ensure_ascii=False).lower())

    # scan --format jsonl --redact-paths（干净缓存库，不重算）
    clean = TMP_ROOT / "lib_clean"
    proc7 = run_cli(["scan", str(clean), "--format", "jsonl", "--seconds", "5",
                     "--threads", "1", "--redact-paths"])
    lines = [l for l in proc7.stdout.strip().splitlines() if l.strip()]
    evs = []
    ok_jsonl = True
    for line in lines:
        try:
            evs.append(json.loads(line))
        except Exception:  # noqa: BLE001
            ok_jsonl = False
    clean_root = str(clean.resolve())
    check("scan --format jsonl --redact-paths：事件全部可解析且根路径脱敏",
          proc7.returncode == 0 and ok_jsonl and evs
          and evs[0].get("event") == "started"
          and evs[0].get("root") == "<ROOT>"
          and evs[-1].get("event") == "result"
          and evs[-1]["data"].get("root") == "<ROOT>"
          and clean_root.lower() not in proc7.stdout.lower()
          and str(clean).lower() not in proc7.stdout.lower(),
          f"exit={proc7.returncode} events={[e.get('event') for e in evs]}")

    from cli.protocol import redact_paths as _rp
    got = _rp({"a": r"C:\Users\Me\Music\a.flac",
               "b": "c:/users/me/music/sub/b.flac",
               "n": 3, "list": [r"D:\Other\x"]},
              [r"C:\Users\Me\Music"])
    check("protocol.redact_paths：大小写不敏感 + 正/反斜杠变体 + 非根不动",
          got["a"] == r"<ROOT>\a.flac"
          and got["b"] == "<ROOT>/sub/b.flac"
          and got["n"] == 3 and got["list"] == [r"D:\Other\x"], str(got))


# ---------------------------------------------------------------- §7 EX-13/14 与错误
def t_edges_and_errors():
    print("\n[§7] EX-13 / EX-14 / 参数与路径错误")
    empty = TMP_ROOT / "lib_empty"
    empty.mkdir()
    rc, env, _ = run_json(["duplicates", str(empty)])
    check("EX-14 未扫描目录 duplicates：exit 0 / has_db=false / 空组 + warning",
          rc == 0 and env["ok"] is True and env["data"]["has_db"] is False
          and env["data"]["groups"] == []
          and any("尚未扫描" in w and "scan" in w for w in env["warnings"]),
          str(env.get("warnings")))
    rc2, env2, _ = run_json(["advise", str(empty)])
    check("EX-14 未扫描目录 advise：exit 0 / advisory=[] / llm_advisory=null",
          rc2 == 0 and env2["ok"] is True and env2["data"]["advisory"] == []
          and env2["data"]["llm_advisory"] is None
          and any("尚未扫描" in w for w in env2["warnings"]))
    rc3, env3, _ = run_json(["receipts", str(empty)])
    check("EX-14 未扫描目录 receipts：exit 0 / 空批次 + warning",
          rc3 == 0 and env3["data"]["batches"] == []
          and env3["data"]["has_db"] is False
          and any("尚未扫描" in w for w in env3["warnings"]))
    rc4, env4, _ = run_json(["receipts", str(empty), "--batch-id", "1"])
    expect_error(rc4, env4, 10, "E_BATCH_NOT_FOUND", "未扫描库查批次明细")
    det = (env4.get("error") or {}).get("details") or {}
    check("未扫描库 E_BATCH_NOT_FOUND：has_db=false", det.get("has_db") is False)

    corrupt = TMP_ROOT / "lib_corrupt"
    (corrupt / ".soniccheck").mkdir(parents=True)
    (corrupt / ".soniccheck" / "library.db").write_bytes(
        b"not a sqlite database " * 400)
    rc5, env5, _ = run_json(["duplicates", str(corrupt)])
    d5 = env5.get("data") or {}
    warn5 = " ".join(env5.get("warnings") or [])
    check("EX-13 损坏库 duplicates：exit 0 / 只读自愈 warning / 空结果",
          rc5 == 0 and env5["ok"] is True and d5.get("has_db") is False
          and d5.get("groups") == [] and "重建" in warn5
          and any((corrupt / ".soniccheck").glob("*.corrupt-*")),
          f"exit={rc5} warnings={env5.get('warnings')}")
    rc6, env6, _ = run_json(["advise", str(corrupt)])
    check("EX-13 损坏库 advise：exit 0 / advisory=[]（不崩）",
          rc6 == 0 and env6["ok"] is True
          and env6["data"]["advisory"] == [], str(env6.get("error")))
    rc7, env7, _ = run_json(["receipts", str(corrupt)])
    check("EX-13 损坏库 receipts：exit 0 / 不崩",
          rc7 == 0 and env7["ok"] is True, str(env7.get("error")))

    bad_cases = [
        (["duplicates", str(TMP_ROOT / "不存在")], 13, "E_PATH_NOT_FOUND",
         "duplicates 路径不存在"),
        (["duplicates", str(TMP_ROOT / ".." / "x")], 13, "E_PATH_FORBIDDEN",
         "duplicates .. 逃逸"),
        (["receipts", str(TMP_ROOT / "不存在")], 13, "E_PATH_NOT_FOUND",
         "receipts 路径不存在"),
        (["advise", str(TMP_ROOT / ".." / "x")], 13, "E_PATH_FORBIDDEN",
         "advise .. 逃逸"),
        (["duplicates", str(empty), "--limit", "0"], 2, "E_BAD_ARGS",
         "duplicates --limit 越界"),
        (["duplicates", str(empty), "--min-score", "101"], 2, "E_BAD_ARGS",
         "duplicates --min-score 越界"),
        (["receipts", str(empty), "--batch-id", "0"], 2, "E_BAD_ARGS",
         "receipts --batch-id 越界"),
        (["receipts", str(empty), "--limit", "501"], 2, "E_BAD_ARGS",
         "receipts --limit 越界"),
        (["advise", str(empty), "--min-severity", "urgent"], 2, "E_BAD_ARGS",
         "advise --min-severity 非法"),
        (["advise", str(empty), "--limit", "0"], 2, "E_BAD_ARGS",
         "advise --limit 越界"),
        (["duplicates"], 2, "E_BAD_ARGS", "duplicates 缺必填 dir"),
        (["advise"], 2, "E_BAD_ARGS", "advise 缺必填 dir"),
    ]
    for args, code, err_code, label in bad_cases:
        rc_b, env_b, _ = run_json(args)
        expect_error(rc_b, env_b, code, err_code, label)
    proc = run_cli(["duplicates", str(empty), "--bogus"])
    check("新命令未知选项 → 2 E_BAD_ARGS",
          proc.returncode == 2
          and json.loads(proc.stdout)["error"]["code"] == "E_BAD_ARGS")


# ---------------------------------------------------------------- main
def main():
    from core.ffmpeg_locator import find_ffmpeg
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("✗ 本机找不到 ffmpeg，无法合成测试音频")
        return 1
    print(f"素材目录：{TMP_ROOT}（ffmpeg={ffmpeg}）")
    lib = build_lib(TMP_ROOT / "lib_dup", ffmpeg)
    rc, env, proc = run_json(["scan", str(lib), "--seconds", "5",
                              "--threads", "4"])
    check("夹具库 scan 成功（7 条入库 + 1 DRM）",
          rc == 0 and env["ok"] is True
          and env["data"]["summary"]["ok"] == 8
          and env["data"]["summary"]["analyzed"] == 7
          and env["data"]["summary"]["drm"] == 1,
          f"exit={rc} summary={(env.get('data') or {}).get('summary')} "
          f"err={env.get('error')}")
    seed_dupe_caches(lib)

    groups, copy_key = t_duplicates(lib)
    t_duplicate_decision(lib, groups, copy_key)
    t_receipts(lib)
    t_advise(lib)
    t_advise_clean_and_unverified()
    t_redact_paths(lib)
    t_edges_and_errors()

    print("\n" + "=" * 56)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        for name in FAILED:
            print(f"  ✗ {name}")
    try:
        shutil.rmtree(TMP_ROOT, ignore_errors=True)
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