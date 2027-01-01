#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.4.0 BL-006 Step 2 验收测试：advise 可选 LLM 建议层（CLI 接线 / 契约 / 回退）。

覆盖任务书 §7 Step 2 第 1~13 项：
1. 默认无 flag：零配置读取 / 零凭据解密 / trap 0 请求；旧 golden 一致；
2. 单 flag：E_BAD_ARGS（2）且 connect_readonly / load / decrypt 均未调用；非法目录 E_PATH_* 优先；
3. 预检失败（未配置 / 禁用 / 缺 key / 非法 URL / OpenAI + 锁定保险箱）→ exit 21；Ollama + 锁定保险箱成功；
4. 预算超限 → exit 21 E_LLM_BUDGET_EXCEEDED，0 请求；
5. OpenAI mock 成功：出站载荷递归白名单 + 唯一 canary + headers / raw body；llm_advisory 白名单与 usage；
6. Ollama 成功：无 Authorization，key 可空，锁定保险箱不影响，仍需双 flag；
7. 运行期失败分类：超时 / 429 / 503 / 401 / 400 / 302 双 trap / 非法 JSON / schema / >5 / 0 条；
8. 泄漏：key / 原始响应体 / 根路径 / --redact-paths / 例行 stderr 无 root / 原始 AIError 不逃逸；
9. 健康库只读：曲库全文件 + 配置目录字节 / mtime 不变；
10. 损坏库相对基线（M-8）：默认 vs LLM 双副本差异集合一致，LLM 不新增写入；
11. 空库 / 干净库 skip：NO_DATA 与 NO_RULE_FINDINGS，零配置读取、0 请求；
12. capabilities 验收：协议 1.2 / 两 flag / exit_codes 21 / 29 错误码 / conventions / safety；
13. 旧 CLI 默认行为回归由验收流程另行执行五个旧套件（本文件不重复拉起耗时全量）。

素材在临时目录合成，配置目录全部隔离；不触碰用户真实配置与真实曲库。
"""

import contextlib
import copy
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PASSED = []
FAILED = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


TMP_ROOT = Path(tempfile.mkdtemp(prefix="sc_bl006_step2_"))
CANARY_ROOT_TAG = "BL006_ROOT_7c1a"
CANARY_FILE = "TRACK_CANARY_82d1"
CANARY_TAG = "TAG_CANARY_44b7"
CANARY_EVIDENCE = "EVIDENCE_CANARY_9b2e"
CANARY_UNVERIFIED = "UNVERIFIED_CANARY_5c3d"
CANARY_KEY = "sk-KEY_CANARY_7e4f6a21"
CANARY_RAW_RESPONSE = "RAW_RESP_CANARY_d3e9"
OLLAMA_KEY = "sk-OLLAMA_MUST_NOT_SEND_af31"


# ---------------------------------------------------------------- helpers
def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_tree(root: Path, *, include_state=True) -> dict:
    snap = {}
    root = Path(root)
    if not root.exists():
        return snap
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if not include_state and ".soniccheck" in path.parts:
            continue
        st = path.stat()
        rel = str(path.relative_to(root)).replace("\\", "/")
        snap[rel] = (st.st_size, st.st_mtime_ns, sha256_of(path))
    return snap


def norm_envelope(env: dict) -> dict:
    out = copy.deepcopy(env)
    meta = out.get("meta")
    if isinstance(meta, dict):
        meta.pop("started_at", None)
        meta.pop("duration_ms", None)
    data = out.get("data")
    if isinstance(data, dict):
        data.pop("generated_at", None)
    return out


def new_cfg_dir(name: str) -> Path:
    path = TMP_ROOT / "cfg" / name
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_config(cfg_dir: Path, *, provider="openai_compatible",
                 base_url="http://127.0.0.1:9/v1", api_key=CANARY_KEY,
                 enabled=True, model="mock-model", timeout=5,
                 max_tokens=5000, extra=None) -> Path:
    cfg_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "base_url": base_url,
        "model": model,
        "api_key_encrypted": api_key,
        "timeout": int(timeout),
        "max_tokens": int(max_tokens),
        "batch_size": 25,
        "enabled": bool(enabled),
        "provider_type": provider,
        "capabilities": {"vision": True},
        "config_version": 2,
    }
    if extra:
        data.update(extra)
    (cfg_dir / "ai_config.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return cfg_dir


def make_portable_locked(base: Path, *, name: str, provider="openai_compatible",
                         base_url="http://127.0.0.1:9/v1",
                         api_key="") -> Path:
    """构造便携锁定保险箱夹具：pointer_dir 作为 SONICCHECK_CONFIG_DIR。"""
    base = Path(base)
    portable_root = base / f"portable_root_{name}"
    cfg_dir = portable_root / ".soniccheck" / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "portable.json").write_text(
        json.dumps({"version": 1}, ensure_ascii=False), encoding="utf-8")
    write_config(cfg_dir, provider=provider, base_url=base_url,
                 api_key=api_key, enabled=True)
    (cfg_dir / "credential_vault.json").write_text(
        json.dumps({"version": 1}, ensure_ascii=False), encoding="utf-8")
    pointer_dir = base / f"pointer_cfg_{name}"
    pointer_dir.mkdir(parents=True, exist_ok=True)
    (pointer_dir / "portable_root.txt").write_text(
        str(portable_root), encoding="utf-8")
    return pointer_dir


def _env_for(cfg_dir: Path, extra_env=None):
    env = dict(os.environ)
    env.update({
        "SONICCHECK_CONFIG_DIR": str(cfg_dir),
        "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen",
    })
    if extra_env:
        env.update(extra_env)
    return env


def run_cli(args, cfg_dir: Path, *, extra_env=None, timeout=60):
    return subprocess.run(
        [sys.executable, "-m", "cli", *args],
        cwd=str(ROOT), env=_env_for(cfg_dir, extra_env),
        capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def run_json(args, cfg_dir: Path, **kwargs):
    proc = run_cli(args, cfg_dir, **kwargs)
    try:
        envelope = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"stdout 不是单个 JSON（exit={proc.returncode}）：{exc}\n"
            f"stdout={proc.stdout[:500]!r}\nstderr={proc.stderr[-500:]!r}")
    return proc.returncode, envelope, proc


def run_inproc(args, cfg_dir: Path, *, patches=None, extra_env=None):
    """同进程执行 cli.app.main（仅 spy / 边界测试用），捕获 stdout / stderr。"""
    import cli.app as cli_app
    env = _env_for(cfg_dir, extra_env)
    keys = ("SONICCHECK_CONFIG_DIR", "PYTHONIOENCODING", "QT_QPA_PLATFORM")
    if extra_env:
        keys += tuple(extra_env)
    old = {key: os.environ.get(key) for key in keys}
    os.environ.update({key: env[key] for key in keys})
    old_stdout, old_stderr = sys.stdout, sys.stderr
    out_buf, err_buf = io.StringIO(), io.StringIO()
    sys.stdout, sys.stderr = out_buf, err_buf
    try:
        with contextlib.ExitStack() as stack:
            for target, replacement in patches or []:
                stack.enter_context(mock.patch(target, replacement))
            rc = cli_app.main(list(args))
    finally:
        sys.stdout, sys.stderr = old_stdout, old_stderr
        for key, val in old.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val
    text = out_buf.getvalue()
    try:
        envelope = json.loads(text)
    except Exception:  # noqa: BLE001
        envelope = None
    return {"rc": rc, "env": envelope, "stdout": text,
            "stderr": err_buf.getvalue()}


def deep_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(key, str):
                yield key
            yield from deep_strings(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from deep_strings(item)


def contains_any(text: str, needles) -> list:
    return [needle for needle in needles if needle and needle in text]


# ---------------------------------------------------------------- mock server
class MockServer:
    def __init__(self, responder=None):
        outer = self
        self.requests = []
        self.responder = responder or (
            lambda req: (500, {"Content-Type": "application/json"},
                         b'{"error":"no responder"}'))

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                req = {
                    "method": self.command,
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "raw_headers": list(self.headers.items()),
                    "body": body,
                }
                outer.requests.append(req)
                try:
                    status, headers, resp_body = outer.responder(req)
                except Exception as exc:  # noqa: BLE001
                    status, headers, resp_body = (
                        500, {"Content-Type": "text/plain"},
                        str(exc).encode("utf-8"))
                if isinstance(resp_body, str):
                    resp_body = resp_body.encode("utf-8")
                headers = dict(headers or {})
                headers.setdefault("Content-Length", str(len(resp_body)))
                try:
                    self.send_response(int(status))
                    for key, value in headers.items():
                        self.send_header(key, str(value))
                    self.end_headers()
                    if resp_body:
                        self.wfile.write(resp_body)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            do_POST = _handle
            do_GET = _handle

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05},
            daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def reset(self, responder=None):
        self.requests.clear()
        if responder is not None:
            self.responder = responder

    def stop(self):
        try:
            self.httpd.shutdown()
        finally:
            self.httpd.server_close()
            self.thread.join(timeout=2)


def ok_reply_body(*, content=None, reply=None, usage=None,
                  raw_canary=CANARY_RAW_RESPONSE):
    if content is None:
        if reply is None:
            reply = {
                "summary": "聚合建议摘要：先人工复核高严重度规则命中。",
                "suggestions": [
                    {
                        "title": "先复核疑似假无损文件",
                        "detail": "依据聚合计数，建议人工复核频谱与判定依据。",
                        "priority": "high",
                        "related_rule_ids": [
                            "RULE_FAKE_LOSSLESS_REVIEW",
                            "RULE_NOT_ALLOWED",
                        ],
                        "confidence": 0.9,
                    },
                    {
                        "title": "人工确认重复组保留项",
                        "detail": "核对重复组证据后人工确认保留项。",
                        "priority": "low",
                        "related_rule_ids": ["RULE_DUPLICATE_GROUP_REVIEW"],
                        "confidence": 1.2,
                    },
                ],
            }
        content = json.dumps(reply, ensure_ascii=False)
    body = {
        "choices": [{"message": {"role": "assistant", "content": content}}],
        "usage": usage if usage is not None else {
            "prompt_tokens": 12, "completion_tokens": 8,
            "total_tokens": 20, "ignored_extra": "DROP_ME"},
    }
    if raw_canary:
        body["raw_body_canary"] = raw_canary
    return (200, {"Content-Type": "application/json"},
            json.dumps(body, ensure_ascii=False).encode("utf-8"))


def respond_ok(*args, **kwargs):
    """返回一个 responder，每次请求都回合法 OpenAI 兼容响应。"""
    return lambda req: ok_reply_body(*args, **kwargs)


def respond_status(status, body=b"", headers=None):
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    if isinstance(body, str):
        body = body.encode("utf-8")
    return (int(status), hdrs, body)


# ---------------------------------------------------------------- 素材与夹具
def make_audio(ffmpeg, out_path: Path, src: str, extra):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", src, *extra, str(out_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(
            f"合成音频失败 {out_path.name}: {proc.stderr[-300:]}")


def fake_fingerprint_words() -> bytes:
    values = [(i * 2654435761 + 12345) % (2 ** 32) for i in range(128)]
    return struct.pack("<128I", *values)


def build_main_lib(base: Path, ffmpeg) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    seconds = 5
    recipes = {
        "01_true_lossless.flac": (
            f"anoisesrc=color=pink:duration={seconds}:sample_rate=48000:"
            "amplitude=0.5", ["-c:a", "flac", "-sample_fmt", "s16"]),
        f"{CANARY_FILE}_fake_lossless.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.9", ["-af", "volume=8", "-c:a", "flac",
                              "-sample_fmt", "s32"]),
        f"{CANARY_FILE}_lossy.mp3": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=44100:"
            "amplitude=0.3", ["-c:a", "libmp3lame", "-b:a", "32k"]),
        f"{CANARY_FILE}_upscale.flac": (
            f"anoisesrc=color=white:duration={seconds}:sample_rate=48000:"
            "amplitude=0.99", ["-c:a", "flac", "-sample_fmt", "s32",
                               "-bits_per_raw_sample", "24"]),
    }
    for name, (src, extra) in recipes.items():
        make_audio(ffmpeg, base / name, src, extra)
    dup_dir = base / "CANARY_DUP_DIR_3a1c"
    dup_dir.mkdir()
    shutil.copy2(base / "01_true_lossless.flac", dup_dir / "copy.flac")
    shutil.copy2(base / "01_true_lossless.flac",
                 base / f"{CANARY_UNVERIFIED}.flac")
    meta = ["-metadata", f"title={CANARY_TAG}_title",
            "-metadata", f"artist={CANARY_TAG}_artist",
            "-c:a", "flac", "-sample_fmt", "s16"]
    make_audio(ffmpeg, base / "sine_a.flac",
               "sine=frequency=440:duration=5:sample_rate=48000", meta)
    make_audio(ffmpeg, base / "sine_b.flac",
               "sine=frequency=880:duration=5:sample_rate=48000", meta)
    (base / "locked.m4p").write_bytes(
        b"\x00\x00\x00\x18ftypM4P " + b"\x00" * 64)
    return base


def seed_dupe_caches(lib: Path):
    from core.fingerprint import FINGERPRINT_VERSION
    from core.library_db import LibraryDB
    from core.manifest import HASH_ALGO, file_hash

    fp_words = fake_fingerprint_words()
    with LibraryDB(str(lib)) as db:
        for rel in ("01_true_lossless.flac",
                    "CANARY_DUP_DIR_3a1c/copy.flac"):
            row = db.get_track(rel)
            assert row is not None, rel
            abs_path = str(lib / Path(rel))
            size = int(row["size"])
            mtime = float(row["mtime"])
            db.set_fingerprint(rel, fp_words, size, mtime, FINGERPRINT_VERSION)
            hv = file_hash(abs_path)
            db.set_content_hash(rel, hv, size, mtime, HASH_ALGO)


def seed_canaries(lib: Path):
    """夹具写入：假无损证据 canary + 一条 unverified canary（不写音频）。"""
    from core.library_db import LibraryDB

    with LibraryDB(str(lib)) as db:
        fake = db.conn.execute(
            "SELECT rel_path, fake_reasons FROM tracks"
            " WHERE is_fake=1 ORDER BY rel_path LIMIT 1").fetchone()
        assert fake is not None, "夹具缺 is_fake 行"
        reasons = json.loads(fake["fake_reasons"] or "[]")
        if not isinstance(reasons, list):
            reasons = []
        reasons = list(reasons) + [CANARY_EVIDENCE]
        with db.conn:
            db.conn.execute(
                "UPDATE tracks SET fake_reasons=? WHERE rel_path=?",
                (json.dumps(reasons, ensure_ascii=False), fake["rel_path"]))
        u = db.get_track(f"{CANARY_UNVERIFIED}.flac")
        assert u is not None, "夹具缺 unverified 行"
        metrics = json.loads(u["metrics"] or "{}")
        metrics["insufficient"] = True
        with db.conn:
            db.conn.execute(
                "UPDATE tracks SET insufficient=1, metrics=? WHERE rel_path=?",
                (json.dumps(metrics, ensure_ascii=False), u["rel_path"]))


def build_clean_lib(dest: Path, source_true: Path):
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_true, dest / "only.flac")
    return dest


def make_empty_db_lib(dest: Path):
    from core.library_db import LibraryDB
    dest.mkdir(parents=True, exist_ok=True)
    with LibraryDB(str(dest)):
        pass
    return dest


# ---------------------------------------------------------------- test sections
def t_default_and_spies(lib: Path, trap: MockServer):
    print("\n[§1] 默认无 flag：零配置读取 / 零凭据解密 / 0 请求 / 旧 golden")
    cfg_trap = new_cfg_dir("trap_default")
    write_config(cfg_trap, base_url=trap.base_url)
    trap.reset(respond_ok())
    load_spy = mock.MagicMock(side_effect=AssertionError("load() 不得调用"))
    decrypt_spy = mock.MagicMock(side_effect=AssertionError("decrypt() 不得调用"))
    res = run_inproc(
        ["advise", str(lib)], cfg_trap,
        patches=[("core.ai_config.load", load_spy),
                 ("core.dpapi.decrypt", decrypt_spy)])
    env = res["env"] or {}
    data = env.get("data") or {}
    check("默认 advise 退出码 0 / ok=true / schema_version 1.2",
          res["rc"] == 0 and env.get("ok") is True
          and env.get("schema_version") == "1.2",
          f"rc={res['rc']} env={str(env)[:200]} err={res['stderr'][-300:]}")
    check("默认关闭：load() / dpapi.decrypt() 均未调用",
          load_spy.call_count == 0 and decrypt_spy.call_count == 0,
          f"load={load_spy.call_count} decrypt={decrypt_spy.call_count}")
    check("默认关闭：trap 0 请求", len(trap.requests) == 0,
          str(len(trap.requests)))
    check("默认关闭：llm_advisory=null，policy 不加新键",
          data.get("llm_advisory") is None
          and data.get("policy") == {
              "low_score_threshold": 60.0,
              "rule_ids": data.get("policy", {}).get("rule_ids"),
              "llm_enabled": False}
          and set(data.get("policy", {})) == {
              "low_score_threshold", "rule_ids", "llm_enabled"},
          str(data.get("policy")))
    check("默认关闭：notes 保持旧三条（含 llm_advisory 恒为 null）",
          data.get("notes") == [
              "纯规则建议：不改变六态判定与评分，不改任何文件",
              "每条建议带 rule_id / evidence / source=rule；没有证据不出建议",
              "llm_advisory 恒为 null（网络 / LLM 默认关闭，不读取也不输出凭据）",
          ], str(data.get("notes")))
    check("夹具具备 canary 证据 / unverified / 命中规则",
          any(CANARY_EVIDENCE in " ".join(a.get("evidence") or [])
              for a in data.get("advisory") or [])
          and any(CANARY_UNVERIFIED in str(u.get("rel_path") or "")
                  for u in data.get("unverified") or [])
          and any(CANARY_FILE in str(a.get("subject") or "")
                  for a in data.get("advisory") or []),
          str(data.get("summary")))

    cfg_empty = new_cfg_dir("empty_default")
    rc2, env2, proc2 = run_json(["advise", str(lib)], cfg_empty)
    check("子进程默认 advise 成功且无 warning / 无 stderr 报错",
          rc2 == 0 and env2.get("ok") is True
          and not env2.get("warnings")
          and "Traceback" not in proc2.stderr,
          f"rc={rc2} warnings={env2.get('warnings')} err={proc2.stderr[-200:]}")
    check("默认 golden：同进程（有配置但未读）与子进程（无配置）输出一致（忽略时间）",
          norm_envelope(env) == norm_envelope(env2),
          "envelope 差异")
    return data


def t_single_flag(lib: Path, trap: MockServer):
    print("\n[§2] 单 flag：E_BAD_ARGS / 对称 details / 零底库连接与零读取；非法目录优先")
    cfg_trap = new_cfg_dir("trap_single")
    write_config(cfg_trap, base_url=trap.base_url)
    trap.reset(respond_ok())
    for only, expected in (("--llm", {"param": "--allow-network", "requires": "--llm"}),
                           ("--allow-network", {"param": "--llm", "requires": "--allow-network"})):
        trap.requests.clear()
        connect_spy = mock.MagicMock(
            side_effect=AssertionError("connect_readonly() 不得调用"))
        load_spy = mock.MagicMock(side_effect=AssertionError("load() 不得调用"))
        decrypt_spy = mock.MagicMock(
            side_effect=AssertionError("decrypt() 不得调用"))
        res = run_inproc(
            ["advise", str(lib), only], cfg_trap,
            patches=[("cli.library.connect_readonly", connect_spy),
                     ("core.ai_config.load", load_spy),
                     ("core.dpapi.decrypt", decrypt_spy)])
        env = res["env"] or {}
        err = env.get("error") or {}
        details = err.get("details") or {}
        check(f"合法目录仅给 {only} → exit 2 E_BAD_ARGS / data=null",
              res["rc"] == 2 and env.get("ok") is False
              and env.get("data") is None and err.get("code") == "E_BAD_ARGS",
              f"rc={res['rc']} err={err}")
        check(f"仅给 {only} 的 details 对称且五键完整",
              details == {
                  "param": expected["param"],
                  "requires": expected["requires"],
                  "missing": True,
                  "network_sent": False,
                  "credentials_read": False,
              }, str(details))
        check(f"仅给 {only}：connect_readonly / load / decrypt 均未调用，0 请求",
              connect_spy.call_count == 0 and load_spy.call_count == 0
              and decrypt_spy.call_count == 0 and len(trap.requests) == 0,
              f"connect={connect_spy.call_count} load={load_spy.call_count} "
              f"decrypt={decrypt_spy.call_count} req={len(trap.requests)}")

    bad_dir = lib / "does_not_exist"
    connect_spy = mock.MagicMock(side_effect=AssertionError("不得调用"))
    load_spy = mock.MagicMock(side_effect=AssertionError("不得调用"))
    res = run_inproc(
        ["advise", str(bad_dir), "--llm"], cfg_trap,
        patches=[("cli.library.connect_readonly", connect_spy),
                 ("core.ai_config.load", load_spy)])
    env = res["env"] or {}
    err = env.get("error") or {}
    check("非法目录 + 单 flag → E_PATH_*（13）优先，不进入参数组合校验",
          res["rc"] == 13 and env.get("ok") is False
          and str(err.get("code") or "").startswith("E_PATH_")
          and err.get("code") != "E_BAD_ARGS"
          and connect_spy.call_count == 0 and load_spy.call_count == 0,
          f"rc={res['rc']} err={err}")


def t_preflight(lib: Path, trap: MockServer):
    print("\n[§3] 预检失败 exit 21 / 正确 reason_code / 0 网络 / fallback 提示")
    cases = []
    # 未配置（无 ai_config.json）
    cases.append(("未配置", new_cfg_dir("pf_missing_cfg"), "LLM_DISABLED"))
    cfg_disabled = new_cfg_dir("pf_disabled")
    write_config(cfg_disabled, base_url=trap.base_url, enabled=False)
    cases.append(("enabled=false", cfg_disabled, "LLM_DISABLED"))
    cfg_nokey = new_cfg_dir("pf_nokey")
    write_config(cfg_nokey, base_url=trap.base_url, api_key="")
    cases.append(("OpenAI 缺 key", cfg_nokey, "MISSING_API_KEY"))
    cfg_badurl = new_cfg_dir("pf_badurl")
    write_config(cfg_badurl, base_url="ftp://invalid.example/v1",
                 api_key=CANARY_KEY)
    cases.append(("非法 base_url", cfg_badurl, "INVALID_BASE_URL"))
    cfg_vault = make_portable_locked(
        TMP_ROOT / "portable", name="openai_locked",
        provider="openai_compatible", base_url=trap.base_url, api_key="")
    cases.append(("OpenAI + 锁定保险箱", cfg_vault, "PORTABLE_VAULT_LOCKED"))

    for tag, cfg_dir, expected_reason in cases:
        trap.reset(lambda req: respond_status(500, b"unexpected network call"))
        rc, env, proc = run_json(
            ["advise", str(lib), "--llm", "--allow-network"], cfg_dir)
        err = env.get("error") or {}
        details = err.get("details") or {}
        fallback = details.get("fallback") or {}
        check(f"{tag} → exit 21 E_LLM_UNAVAILABLE retryable=false",
              rc == 21 and env.get("ok") is False and env.get("data") is None
              and err.get("code") == "E_LLM_UNAVAILABLE"
              and err.get("retryable") is False,
              f"rc={rc} err={err}")
        check(f"{tag} → reason_code={expected_reason} + details 安全字段",
              details.get("reason_code") == expected_reason
              and "provider_type" in details and "model" in details
              and fallback.get("mode") == "rule_only"
              and fallback.get("exit_code") == 0
              and "同时去掉 --llm 与 --allow-network" in str(
                  fallback.get("hint") or "")
              and fallback.get("network_sent") is False,
              str(details))
        check(f"{tag} → trap 0 请求，stdout/stderr 无 key 泄漏",
              len(trap.requests) == 0
              and CANARY_KEY not in proc.stdout
              and CANARY_KEY not in proc.stderr,
              f"req={len(trap.requests)}")
        if expected_reason == "PORTABLE_VAULT_LOCKED":
            check("锁定保险箱提示含 Ollama（无需 key）与去掉两 flag 提示",
                  "Ollama（无需 key）" in str(err.get("message") or "")
                  and "同时去掉 --llm 与 --allow-network" in str(
                      err.get("message") or ""),
                  str(err.get("message")))

    # 预算超限
    cfg_budget = new_cfg_dir("pf_budget")
    write_config(cfg_budget, base_url=trap.base_url, api_key=CANARY_KEY,
                 max_tokens=10)
    trap.reset(lambda req: respond_status(500, b"unexpected network call"))
    rc, env, proc = run_json(
        ["advise", str(lib), "--llm", "--allow-network"], cfg_budget)
    err = env.get("error") or {}
    details = err.get("details") or {}
    check("预算超限 → exit 21 E_LLM_BUDGET_EXCEEDED / retryable=false",
          rc == 21 and env.get("ok") is False and env.get("data") is None
          and err.get("code") == "E_LLM_BUDGET_EXCEEDED"
          and err.get("retryable") is False
          and details.get("reason_code") == "BUDGET_EXCEEDED",
          f"rc={rc} err={err}")
    check("预算超限 details 含 token 估算 / limit / within_limit=false",
          isinstance(details.get("est_prompt_tokens"), int)
          and details.get("est_reply_tokens") == 1200
          and details.get("limit") == 10
          and details.get("within_limit") is False
          and (details.get("fallback") or {}).get("mode") == "rule_only"
          and len(trap.requests) == 0,
          str(details))


def t_success_openai(lib: Path, trap: MockServer, baseline: dict):
    print("\n[§4] OpenAI mock 成功：出站白名单 / canary / headers / usage / 隔离")
    cfg = new_cfg_dir("success_openai")
    write_config(cfg, base_url=trap.base_url, api_key=CANARY_KEY,
                 model="mock-model", timeout=5, max_tokens=5000)
    trap.reset(respond_ok())
    rc, env, proc = run_json(
        ["advise", str(lib), "--llm", "--allow-network"], cfg)
    data = env.get("data") or {}
    llm = data.get("llm_advisory") or {}
    check("成功路径 exit 0 / ok=true / llm_advisory.status=ok",
          rc == 0 and env.get("ok") is True and llm.get("status") == "ok",
          f"rc={rc} err={env.get('error')} llm={str(llm)[:200]}")
    check("成功路径只发 1 次 POST 到 /v1/chat/completions",
          len(trap.requests) == 1
          and trap.requests[0]["method"] == "POST"
          and trap.requests[0]["path"] == "/v1/chat/completions",
          str([(r['method'], r['path']) for r in trap.requests]))
    if len(trap.requests) != 1:
        return
    req = trap.requests[0]
    headers = req["headers"]
    raw_body = req["body"].decode("utf-8")
    outer = json.loads(raw_body)
    messages = outer.get("messages") or []
    user_content = messages[1]["content"] if len(messages) > 1 else ""
    try:
        payload = json.loads(user_content)
    except Exception:  # noqa: BLE001
        payload = {}

    check("请求头：仅 Authorization 带预期 key；Ollama 外无其他 key 泄漏",
          headers.get("authorization") == f"Bearer {CANARY_KEY}"
          and headers.get("content-type", "").startswith("application/json")
          and all(CANARY_KEY not in str(v)
                  for k, v in headers.items() if k != "authorization"),
          str(headers))
    outbound_canaries = [
        str(lib), CANARY_FILE, CANARY_TAG, CANARY_EVIDENCE,
        CANARY_UNVERIFIED, CANARY_KEY, CANARY_RAW_RESPONSE,
    ]
    body_hits = contains_any(raw_body, outbound_canaries)
    payload_strings = list(deep_strings(outer)) + list(deep_strings(payload))
    nested_hits = [c for c in outbound_canaries
                   if any(c in s for s in payload_strings)]
    header_hits = [c for c in outbound_canaries[:-2]  # key checked separately
                   if any(c in str(v) for v in headers.values())]
    check("原始请求 body / 解析后 payload / headers 均无业务 canary 与 key",
          not body_hits and not nested_hits and not header_hits,
          f"body={body_hits} nested={nested_hits} headers={header_hits}")
    check("出站外层：model / max_tokens=1200 / temperature=0.2 / 两条 messages",
          outer.get("model") == "mock-model"
          and outer.get("max_tokens") == 1200
          and outer.get("temperature") == 0.2
          and len(messages) == 2
          and messages[0].get("role") == "system"
          and messages[1].get("role") == "user"
          and messages[0].get("content") == __import__(
              "core.ai_advise", fromlist=["SYSTEM_PROMPT"]).SYSTEM_PROMPT,
          str({k: outer.get(k) for k in ("model", "max_tokens", "temperature")}))
    check("出站聚合载荷 key 集合严格白名单",
          set(payload) == {
              "kind", "schema", "scope", "rule_summary", "rules",
              "unverified_count"}
          and payload.get("kind") == "soniccheck.advise_summary"
          and payload.get("schema") == "1.0"
          and payload.get("scope") == {"min_severity": "low", "limit": 100}
          and isinstance(payload.get("unverified_count"), int)
          and payload.get("unverified_count") == len(
              baseline.get("unverified") or []),
          str(payload)[:300])
    summary_out = payload.get("rule_summary") or {}
    check("出站 rule_summary 仅 total/returned/by_severity/by_rule 且与 CLI 一致",
          set(summary_out) == {"total", "returned", "by_severity", "by_rule"}
          and summary_out.get("total") == baseline["summary"]["total"]
          and summary_out.get("returned") == baseline["summary"]["returned"]
          and summary_out.get("by_severity") ==
          baseline["summary"]["by_severity"]
          and summary_out.get("by_rule") == baseline["summary"]["by_rule"],
          str(summary_out)[:300])
    rules_out = payload.get("rules") or []
    from cli.commands.advise import RULES, RULE_ORDER
    expected_ids = [rid for rid in sorted(
        RULES, key=lambda r: RULE_ORDER[r])
        if (baseline["summary"].get("by_rule") or {}).get(rid, 0) > 0]
    check("出站 rules[] 只含 count>0 静态目录，字段白名单且按 RULE_ORDER 排序",
          [r.get("rule_id") for r in rules_out] == expected_ids
          and all(set(r) == {"rule_id", "severity", "title", "count",
                             "suggested_action"} for r in rules_out)
          and all(r["severity"] == RULES[r["rule_id"]]["severity"]
                  and r["title"] == RULES[r["rule_id"]]["title"]
                  and r["count"] == baseline["summary"]["by_rule"][r["rule_id"]]
                  and r["suggested_action"] ==
                  RULES[r["rule_id"]]["suggested_action"]
                  for r in rules_out),
          str(rules_out)[:300])

    check("成功 llm_advisory 顶层字段 / schema / evidence_scope / provider",
          llm.get("schema") == "cli.advise.llm/1.0"
          and llm.get("source") == "llm"
          and llm.get("evidence_scope") == "aggregate_only"
          and llm.get("provider_type") == "openai_compatible"
          and llm.get("model") == "mock-model"
          and isinstance(llm.get("summary"), str) and llm.get("summary"),
          str(llm)[:300])
    suggestions = llm.get("suggestions") or []
    check("回复解析：suggestions 1~5 条 / id 连续 / 过滤无关规则 / 置信度 clamp",
          len(suggestions) == 2
          and [s.get("id") for s in suggestions] == ["llm_001", "llm_002"]
          and all(s.get("source") == "llm"
                  and s.get("priority") in ("high", "medium", "low")
                  and isinstance(s.get("title"), str) and s.get("title")
                  and isinstance(s.get("detail"), str)
                  and isinstance(s.get("related_rule_ids"), list)
                  and 0.0 <= float(s.get("confidence")) <= 1.0
                  for s in suggestions)
          and suggestions[0]["priority"] == "high"
          and suggestions[0]["related_rule_ids"] ==
          ["RULE_FAKE_LOSSLESS_REVIEW"]
          and suggestions[1]["related_rule_ids"] ==
          ["RULE_DUPLICATE_GROUP_REVIEW"]
          and suggestions[1]["confidence"] == 1.0,
          str(suggestions))
    usage = llm.get("usage") or {}
    budget = llm.get("budget") or {}
    check("usage 三键白名单（额外字段丢弃）/ budget 字段正确",
          set(usage) == {"prompt_tokens", "completion_tokens",
                         "total_tokens"}
          and usage == {"prompt_tokens": 12, "completion_tokens": 8,
                        "total_tokens": 20}
          and budget.get("calls") == 1
          and budget.get("limit") == 5000
          and budget.get("within_limit") is True
          and isinstance(budget.get("est_prompt_tokens"), int)
          and budget.get("est_reply_tokens") == 1200,
          f"usage={usage} budget={budget}")
    check("policy 启用字段齐全 / notes 更新 / llm_advisory 独立隔离",
          data.get("policy", {}).get("llm_enabled") is True
          and data.get("policy", {}).get("llm_network_authorized") is True
          and data.get("policy", {}).get("llm_status") == "ok"
          and data.get("policy", {}).get("llm_budget_limit") == 5000
          and data.get("policy", {}).get("llm_max_reply_tokens") == 1200
          and len(data.get("notes") or []) == 3
          and any("llm_advisory 仅建议、不参与判定评分、不改文件" in n
                  for n in data.get("notes") or [])
          and data.get("advisory") == baseline.get("advisory")
          and data.get("summary") == baseline.get("summary")
          and data.get("unverified") == baseline.get("unverified"),
          f"policy={data.get('policy')} notes={data.get('notes')}")
    llm_text = json.dumps(llm, ensure_ascii=False)
    check("成功输出：llm_advisory 无业务 canary / 原始响应 canary / key；"
          "stdout 无 key / 原始响应 canary",
          not contains_any(llm_text, outbound_canaries)
          and CANARY_KEY not in proc.stdout
          and CANARY_RAW_RESPONSE not in proc.stdout
          and CANARY_KEY not in proc.stderr
          and "Traceback" not in proc.stderr,
          "泄漏检测")


def t_success_ollama(lib: Path, trap: MockServer, baseline: dict):
    print("\n[§5] Ollama 成功：无 Authorization / key 可空 / 锁定保险箱不影响 / 仍需双 flag")
    trap.reset(respond_ok())
    cfg_locked = make_portable_locked(
        TMP_ROOT / "portable", name="ollama_locked", provider="ollama",
        base_url=trap.base_url, api_key="")
    rc, env, proc = run_json(
        ["advise", str(lib), "--llm", "--allow-network"], cfg_locked)
    data = env.get("data") or {}
    llm = data.get("llm_advisory") or {}
    req = trap.requests[0] if trap.requests else {}
    check("Ollama + 锁定保险箱 + 空 key → 成功 exit 0 / llm ok",
          rc == 0 and env.get("ok") is True and llm.get("status") == "ok"
          and llm.get("provider_type") == "ollama",
          f"rc={rc} err={env.get('error')} llm={str(llm)[:200]}")
    check("Ollama 请求无 Authorization 头，且只请求 1 次",
          len(trap.requests) == 1
          and "authorization" not in (req.get("headers") or {}),
          str(req.get("headers")))

    # Ollama 即使配置里残留 key，也不应发送 Authorization
    trap.reset(respond_ok())
    cfg_key = new_cfg_dir("ollama_with_key")
    write_config(cfg_key, provider="ollama", base_url=trap.base_url,
                 api_key=OLLAMA_KEY)
    rc2, env2, proc2 = run_json(
        ["advise", str(lib), "--llm", "--allow-network"], cfg_key)
    req2 = trap.requests[0] if trap.requests else {}
    check("Ollama 配置含残留 key 仍不发 Authorization / 不进 body",
          rc2 == 0 and env2.get("ok") is True
          and len(trap.requests) == 1
          and "authorization" not in (req2.get("headers") or {})
          and OLLAMA_KEY not in (req2.get("body") or b"").decode(
              "utf-8", errors="replace"),
          str(req2.get("headers")))
    # 仍需 --allow-network
    trap.requests.clear()
    connect_spy = mock.MagicMock(side_effect=AssertionError("不得调用"))
    res = run_inproc(["advise", str(lib), "--llm"], cfg_key,
                     patches=[("cli.library.connect_readonly", connect_spy)])
    check("Ollama 仍受双闸约束：仅 --llm → E_BAD_ARGS（2）且 0 请求",
          res["rc"] == 2 and (res["env"] or {}).get("ok") is False
          and ((res["env"] or {}).get("error") or {}).get("code") ==
          "E_BAD_ARGS"
          and connect_spy.call_count == 0 and len(trap.requests) == 0,
          f"rc={res['rc']} req={len(trap.requests)}")


def assert_fallback(lib, cfg, server, tag, expected_code, expected_reason,
                    expected_retryable, baseline, expected_requests=1,
                    cfg_limit=5000):
    rc, env, proc = run_json(
        ["advise", str(lib), "--llm", "--allow-network"], cfg)
    data = env.get("data") or {}
    llm = data.get("llm_advisory") or {}
    err = llm.get("error") or {}
    warnings = env.get("warnings") or []
    expected_warning = (
        f"LLM 调用失败（{expected_code}/{expected_reason}，"
        f"retryable={'true' if expected_retryable else 'false'}），"
        "已回退到规则建议")
    check(f"{tag} → exit 0 / ok=true / llm fallback",
          rc == 0 and env.get("ok") is True
          and llm.get("status") == "fallback",
          f"rc={rc} err={env.get('error')} llm={str(llm)[:200]}")
    check(f"{tag} → error 四键 {expected_code}/{expected_reason}/"
          f"retryable={expected_retryable} + warning 显式回退",
          set(err) == {"code", "reason_code", "message", "retryable"}
          and err.get("code") == expected_code
          and err.get("reason_code") == expected_reason
          and err.get("retryable") is expected_retryable
          and isinstance(err.get("message"), str) and err.get("message")
          and expected_warning in warnings,
          f"error={err} warnings={warnings}")
    check(f"{tag} → 规则结果保留 / policy.llm_status=fallback_rule_only / 只请求 1 次",
          data.get("advisory") == baseline.get("advisory")
          and data.get("summary") == baseline.get("summary")
          and data.get("unverified") == baseline.get("unverified")
          and data.get("policy", {}).get("llm_status") ==
          "fallback_rule_only"
          and data.get("policy", {}).get("llm_budget_limit") == cfg_limit
          and llm.get("summary") == ""
          and llm.get("suggestions") == []
          and llm.get("usage") is None
          and llm.get("evidence_scope") == "aggregate_only"
          and len(server.requests) == expected_requests,
          f"req={len(server.requests)} policy={data.get('policy')}")
    check(f"{tag} → 运行期错误码不触发进程 21 / 无未预期异常 / 无 key 泄漏",
          rc != 21 and "未预期异常" not in proc.stderr
          and "Traceback" not in proc.stderr
          and CANARY_KEY not in proc.stdout
          and CANARY_KEY not in proc.stderr,
          f"rc={rc} stderr={proc.stderr[-200:]}")


def t_runtime_failures(lib: Path, trap: MockServer, baseline: dict):
    print("\n[§6] 运行期失败分类（含真实双 trap 302）→ exit 0 规则回退")
    cfg = new_cfg_dir("runtime_openai")
    write_config(cfg, base_url=trap.base_url, api_key=CANARY_KEY,
                 model="mock-model", timeout=1, max_tokens=5000)

    # 超时
    def slow_handler(req):
        time.sleep(2.2)
        return ok_reply_body()
    trap.reset(slow_handler)
    assert_fallback(lib, cfg, trap, "超时", "E_LLM_TRANSIENT", "TIMEOUT",
                    True, baseline)

    # HTTP 分类
    http_cases = [
        (503, "E_LLM_TRANSIENT", "HTTP_503", True),
        (429, "E_LLM_TRANSIENT", "HTTP_429", True),
        (401, "E_LLM_UNAVAILABLE", "HTTP_401", False),
        (400, "E_LLM_UNAVAILABLE", "HTTP_400", False),
    ]
    for status, code, reason, retryable in http_cases:
        trap.reset(lambda req, s=status: respond_status(
            s, f"error body {CANARY_KEY} RAW_RESP_CANARY"))
        assert_fallback(lib, cfg, trap, f"HTTP {status}", code, reason,
                        retryable, baseline)

    # 真实双 trap 302
    target = MockServer(lambda req: respond_status(
        200, b'{"choices":[{"message":{"content":"{}"}}]}'))
    try:
        redirector = MockServer(lambda req: respond_status(
            302, b"", {"Location": target.base_url + "/chat/completions"}))
        try:
            redirector.reset(lambda req: respond_status(
                302, b"", {"Location": target.base_url + "/chat/completions"}))
            cfg302 = new_cfg_dir("runtime_302")
            write_config(cfg302, base_url=redirector.base_url,
                         api_key=CANARY_KEY, model="mock-model",
                         timeout=5, max_tokens=5000)
            assert_fallback(lib, cfg302, redirector, "302 双 trap",
                            "E_LLM_UNAVAILABLE", "HTTP_302", False,
                            baseline, expected_requests=1)
            check("302 双 trap：B 端点 0 请求（未跟随重定向）",
                  len(target.requests) == 0, str(len(target.requests)))
        finally:
            redirector.stop()
    finally:
        target.stop()

    # 解析类失败
    parse_cases = [
        ("非法 JSON", lambda req: respond_status(200, b"not-json-at-all"),
         "MALFORMED_JSON"),
        ("schema 非法（summary 非字符串）",
         lambda req: ok_reply_body(content=json.dumps(
             {"summary": 123, "suggestions": []}, ensure_ascii=False)),
         "SCHEMA_INVALID"),
        ("suggestions >5",
         lambda req: ok_reply_body(reply={
             "summary": "ok",
             "suggestions": [
                 {"title": f"t{i}", "detail": "d", "priority": "high",
                  "related_rule_ids": []} for i in range(6)
             ]}), "SCHEMA_INVALID"),
        ("suggestions 0 条",
         lambda req: ok_reply_body(reply={"summary": "ok",
                                          "suggestions": []}),
         "EMPTY_SUGGESTIONS"),
    ]
    for tag, responder, reason in parse_cases:
        trap.reset(responder)
        assert_fallback(lib, cfg, trap, tag, "E_LLM_RESPONSE_INVALID",
                        reason, True, baseline)


def t_leak_and_redaction(lib: Path, trap: MockServer, baseline: dict):
    print("\n[§7] 泄漏与脱敏：key / 原始响应体 / 根路径 / --redact-paths / 边界")
    cfg = new_cfg_dir("leak")
    write_config(cfg, base_url=trap.base_url, api_key=CANARY_KEY,
                 model="mock-model", timeout=5, max_tokens=5000)
    leak_body = (f"HTTP 500 body includes {CANARY_KEY} at {lib} "
                 f"and {CANARY_RAW_RESPONSE}")
    trap.reset(lambda req: respond_status(500, leak_body))
    out_dir = TMP_ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "leak_envelope.json"
    log_file = out_dir / "leak_log.txt"
    rc, env, proc = run_json(
        ["--log-file", str(log_file), "advise", str(lib),
         "--llm", "--allow-network", "--out", str(out_file)], cfg)
    data = env.get("data") or {}
    llm = data.get("llm_advisory") or {}
    out_text = out_file.read_text(encoding="utf-8")
    log_text = log_file.read_text(encoding="utf-8")
    check("500 泄漏测试：exit 0 / fallback / 输出四通道无 key、无原始响应体",
          rc == 0 and env.get("ok") is True
          and llm.get("status") == "fallback"
          and CANARY_KEY not in proc.stdout
          and CANARY_KEY not in proc.stderr
          and CANARY_RAW_RESPONSE not in proc.stdout
          and CANARY_RAW_RESPONSE not in proc.stderr
          and CANARY_KEY not in out_text
          and CANARY_RAW_RESPONSE not in out_text
          and CANARY_KEY not in log_text
          and CANARY_RAW_RESPONSE not in log_text,
          f"rc={rc} err={env.get('error')}")
    check("500 泄漏测试：llm_advisory.error / warnings 安全且无 key/根路径",
          CANARY_KEY not in json.dumps(llm, ensure_ascii=False)
          and CANARY_RAW_RESPONSE not in json.dumps(llm, ensure_ascii=False)
          and str(lib) not in json.dumps(llm, ensure_ascii=False)
          and all(CANARY_KEY not in w and str(lib) not in w
                  for w in env.get("warnings") or []),
          str(env.get("warnings")))
    check("默认例行 stderr 与 --log-file 均不含 root 绝对路径 / 未预期异常",
          str(lib) not in proc.stderr
          and str(lib) not in log_text
          and "未预期异常" not in proc.stderr
          and "Traceback" not in proc.stderr,
          f"stderr={proc.stderr[-300:]}")
    check("默认 meta.out 保留实际路径；--out 文件包含成功 envelope",
          (env.get("meta") or {}).get("out", {}).get("path") is not None
          and Path(env["meta"]["out"]["path"]).resolve() == out_file.resolve()
          and json.loads(out_text).get("command") == "advise",
          f"meta={env.get('meta')} out_cmd={json.loads(out_text).get('command')!r}")

    # --redact-paths：根路径替换 <ROOT>；meta.out 是唯一例外
    trap.reset(lambda req: respond_status(500, leak_body))
    out_file2 = out_dir / "redact_envelope.json"
    log_file2 = out_dir / "redact_log.txt"
    rc2, env2, proc2 = run_json(
        ["--log-file", str(log_file2), "advise", str(lib),
         "--llm", "--allow-network", "--redact-paths",
         "--out", str(out_file2)], cfg)
    data2 = env2.get("data") or {}
    out_text2 = out_file2.read_text(encoding="utf-8")
    log_text2 = log_file2.read_text(encoding="utf-8")
    check("--redact-paths：data.root=<ROOT>，stdout/out 不出现根路径，meta.out 保留",
          rc2 == 0 and data2.get("root") == "<ROOT>"
          and str(lib) not in proc2.stdout
          and str(lib) not in out_text2
          and (env2.get("meta") or {}).get("out", {}).get("path") is not None
          and Path(env2["meta"]["out"]["path"]).resolve() ==
          out_file2.resolve()
          and CANARY_KEY not in proc2.stdout
          and CANARY_RAW_RESPONSE not in proc2.stdout,
          f"rc={rc2} meta={env2.get('meta')}")
    check("--redact-paths：warnings 无根路径 / 例行 stderr 与日志无根路径",
          all(str(lib) not in w for w in env2.get("warnings") or [])
          and str(lib) not in proc2.stderr
          and str(lib) not in log_text2
          and "未预期异常" not in proc2.stderr,
          f"warnings={env2.get('warnings')} stderr={proc2.stderr[-300:]}")
    check("--redact-paths：fallback 仍保留规则结果（advisory 一致）且不触发 21",
          data2.get("advisory") == baseline.get("advisory")
          and data2.get("llm_advisory", {}).get("status") == "fallback"
          and rc2 == 0)

    # CLI 边界：即使核心抛出带 secret 的原始 AIError，也不逃逸到未预期异常日志
    from core.ai_client import AIError
    secret = "RAW_AIERROR_SECRET_91f2 " + str(lib) + " " + CANARY_KEY
    boom = mock.MagicMock(side_effect=AIError(secret, kind="network",
                                              reason_code="NETWORK_ERROR"))
    trap.reset(respond_ok())
    res = run_inproc(
        ["advise", str(lib), "--llm", "--allow-network"], cfg,
        patches=[("core.ai_advise.run_llm_advisory", boom)])
    env3 = res["env"] or {}
    err3 = env3.get("error") or {}
    details3 = err3.get("details") or {}
    check("原始 AIError 边界拦截：exit 21 E_LLM_UNAVAILABLE，不落到 E_INTERNAL",
          res["rc"] == 21 and env3.get("ok") is False
          and env3.get("data") is None
          and err3.get("code") == "E_LLM_UNAVAILABLE"
          and details3.get("reason_code") == "UNKNOWN_ERROR"
          and (details3.get("fallback") or {}).get("mode") == "rule_only",
          f"rc={res['rc']} err={err3}")
    check("原始 AIError 不逃逸：stderr/stdout 无异常原文 / secret / 未预期异常",
          "未预期异常" not in res["stderr"]
          and "Traceback" not in res["stderr"]
          and secret not in res["stderr"]
          and secret not in res["stdout"]
          and CANARY_KEY not in res["stderr"],
          f"stderr={res['stderr'][-300:]}")


def t_readonly_and_corrupt(lib: Path, trap: MockServer, baseline: dict):
    print("\n[§8] 只读基线：健康库全文件 + 配置不变；损坏库双副本相对基线")
    cfg = new_cfg_dir("readonly_success")
    write_config(cfg, base_url=trap.base_url, api_key=CANARY_KEY,
                 model="mock-model", timeout=5, max_tokens=5000)
    trap.reset(respond_ok())
    lib_before = snapshot_tree(lib, include_state=True)
    cfg_before = snapshot_tree(cfg, include_state=True)
    out_dir = TMP_ROOT / "out_readonly"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "ro.json"
    rc, env, proc = run_json(
        ["advise", str(lib), "--llm", "--allow-network", "--out",
         str(out_file)], cfg)
    check("健康库只读：LLM 成功且前后曲库全部文件字节/mtime 不变",
          rc == 0 and env.get("ok") is True
          and snapshot_tree(lib, include_state=True) == lib_before,
          f"rc={rc} err={env.get('error')}")
    check("健康库只读：配置目录全部文件字节/mtime 不变（未 save/encrypt）",
          snapshot_tree(cfg, include_state=True) == cfg_before)

    # 损坏库双副本：默认 vs LLM，比较新增差异集合
    corrupt_src = TMP_ROOT / "corrupt_src"
    state = corrupt_src / ".soniccheck"
    state.mkdir(parents=True, exist_ok=True)
    (state / "library.db").write_bytes(b"definitely not a sqlite database")
    copy_default = TMP_ROOT / "corrupt_default"
    copy_llm = TMP_ROOT / "corrupt_llm"
    shutil.copytree(corrupt_src, copy_default)
    shutil.copytree(corrupt_src, copy_llm)
    before_default = snapshot_tree(copy_default, include_state=True)
    before_llm = snapshot_tree(copy_llm, include_state=True)

    cfg_c_default = new_cfg_dir("corrupt_default_cfg")
    cfg_c_llm = new_cfg_dir("corrupt_llm_cfg")
    write_config(cfg_c_llm, base_url=trap.base_url, api_key=CANARY_KEY,
                 model="mock-model", timeout=5, max_tokens=5000)
    cfg_c_llm_before = snapshot_tree(cfg_c_llm, include_state=True)
    trap.reset(respond_ok())
    rc_d, env_d, proc_d = run_json(["advise", str(copy_default)],
                                   cfg_c_default)
    rc_l, env_l, proc_l = run_json(
        ["advise", str(copy_llm), "--llm", "--allow-network"], cfg_c_llm)

    def diff_keys(before, after):
        keys = set(before) | set(after)
        changed = {k for k in keys if before.get(k) != after.get(k)}
        return {re.sub(r"\.corrupt-[0-9_]+", ".corrupt-<ts>", k)
                for k in changed}

    diff_default = diff_keys(before_default,
                             snapshot_tree(copy_default, include_state=True))
    diff_llm = diff_keys(before_llm,
                         snapshot_tree(copy_llm, include_state=True))
    check("损坏库：默认与 LLM 都 exit 0 且自愈（双副本）",
          rc_d == 0 and env_d.get("ok") is True
          and rc_l == 0 and env_l.get("ok") is True
          and bool(diff_default) and bool(diff_llm),
          f"rc_d={rc_d} rc_l={rc_l} diff_d={diff_default} diff_l={diff_llm}")
    check("M-8 损坏库：LLM 不产生默认模式之外的新增差异（归一化时间戳后一致）",
          diff_llm - diff_default == set(),
          f"default={sorted(diff_default)} llm={sorted(diff_llm)}")
    check("损坏库：LLM 模式未发请求（skip NO_DATA）且未改配置",
          len(trap.requests) == 0
          and snapshot_tree(cfg_c_llm, include_state=True) ==
          cfg_c_llm_before,
          f"req={len(trap.requests)}")
    check("损坏库：LLM 输出为 skipped/NO_DATA（规则空结果 + warning）",
          ((env_l.get("data") or {}).get("llm_advisory") or {}).get("status")
          == "skipped"
          and ((env_l.get("data") or {}).get("llm_advisory") or {}).get(
              "reason_code") == "NO_DATA"
          and ((env_l.get("data") or {}).get("policy") or {}).get(
              "llm_status") == "skipped",
          str((env_l.get("data") or {}).get("llm_advisory")))


def t_skip(lib: Path, trap: MockServer):
    print("\n[§9] 空库 / 干净库 skip：NO_DATA / NO_RULE_FINDINGS，零读取 0 请求")
    cfg = new_cfg_dir("skip_cfg")
    write_config(cfg, base_url=trap.base_url, api_key=CANARY_KEY)

    # 无库（未扫描）
    unscanned = TMP_ROOT / "lib_unscanned"
    unscanned.mkdir(exist_ok=True)
    for tag, target in (
            ("未扫描无库", unscanned),
            ("已扫描空库", make_empty_db_lib(TMP_ROOT / "lib_empty_db"))):
        trap.reset(ok_reply_body())
        load_spy = mock.MagicMock(side_effect=AssertionError("load() 不得调用"))
        decrypt_spy = mock.MagicMock(side_effect=AssertionError("decrypt() 不得调用"))
        res = run_inproc(
            ["advise", str(target), "--llm", "--allow-network"], cfg,
            patches=[("core.ai_config.load", load_spy),
                     ("core.dpapi.decrypt", decrypt_spy)])
        env = res["env"] or {}
        data = env.get("data") or {}
        llm = data.get("llm_advisory") or {}
        check(f"{tag} → skip NO_DATA / exit 0 / 不读配置凭据 / 0 请求",
              res["rc"] == 0 and env.get("ok") is True
              and llm.get("status") == "skipped"
              and llm.get("reason_code") == "NO_DATA"
              and llm.get("schema") == "cli.advise.llm/1.0"
              and llm.get("source") == "llm"
              and llm.get("evidence_scope") == "aggregate_only"
              and llm.get("provider_type") is None
              and llm.get("model") is None
              and llm.get("summary") == ""
              and llm.get("suggestions") == []
              and llm.get("budget") is None
              and llm.get("usage") is None
              and "error" not in llm
              and data.get("policy", {}).get("llm_status") == "skipped"
              and data.get("policy", {}).get("llm_budget_limit") is None
              and load_spy.call_count == 0 and decrypt_spy.call_count == 0
              and len(trap.requests) == 0,
              f"rc={res['rc']} llm={llm} load={load_spy.call_count}")

    # 干净库（有行但无规则命中）→ NO_RULE_FINDINGS
    clean = build_clean_lib(TMP_ROOT / "lib_clean",
                            lib / "01_true_lossless.flac")
    cfg_clean = new_cfg_dir("clean_scan_cfg")
    rc0, env0, proc0 = run_json(
        ["scan", str(clean), "--seconds", "5", "--threads", "1"], cfg_clean)
    check("干净库夹具 scan 成功", rc0 == 0 and env0.get("ok") is True,
          f"rc={rc0} err={env0.get('error')}")
    trap.reset(ok_reply_body())
    load_spy = mock.MagicMock(side_effect=AssertionError("load() 不得调用"))
    decrypt_spy = mock.MagicMock(side_effect=AssertionError("decrypt() 不得调用"))
    res = run_inproc(
        ["advise", str(clean), "--llm", "--allow-network"], cfg,
        patches=[("core.ai_config.load", load_spy),
                 ("core.dpapi.decrypt", decrypt_spy)])
    env = res["env"] or {}
    data = env.get("data") or {}
    llm = data.get("llm_advisory") or {}
    check("干净库 → summary.total=0 / skip NO_RULE_FINDINGS / 不读配置 / 0 请求",
          res["rc"] == 0 and env.get("ok") is True
          and (data.get("summary") or {}).get("total") == 0
          and llm.get("status") == "skipped"
          and llm.get("reason_code") == "NO_RULE_FINDINGS"
          and data.get("policy", {}).get("llm_status") == "skipped"
          and data.get("policy", {}).get("llm_budget_limit") is None
          and load_spy.call_count == 0 and decrypt_spy.call_count == 0
          and len(trap.requests) == 0,
          f"rc={res['rc']} summary={data.get('summary')} llm={llm}")


def t_capabilities():
    print("\n[§10] capabilities / version 验收：协议 1.2 / 两 flag / 21 / 29 码 / safety")
    cfg = new_cfg_dir("cap_cfg")
    rc, env, proc = run_json(["capabilities"], cfg)
    data = env.get("data") or {}
    check("capabilities 协议 1.2 且 envelope meta 同步",
          rc == 0 and env.get("schema_version") == "1.2"
          and data.get("cli_schema_version") == "1.2"
          and (env.get("meta") or {}).get("cli_schema_version") == "1.2",
          f"rc={rc} schema={env.get('schema_version')} data={data.get('cli_schema_version')}")
    cmds = {c.get("name"): c for c in data.get("commands") or []}
    adv = cmds.get("advise") or {}
    params = {p.get("name"): p for p in adv.get("params") or []}
    check("advise 参数声明 --llm / --allow-network（flag，默认 false）",
          params.get("--llm", {}).get("type") == "flag"
          and params.get("--llm", {}).get("default") is False
          and params.get("--allow-network", {}).get("type") == "flag"
          and params.get("--allow-network", {}).get("default") is False,
          str(params.get("--llm")) + str(params.get("--allow-network")))
    exit_table = data.get("exit_codes") or []
    meaning_21 = next((item.get("meaning") for item in exit_table
                       if isinstance(item, dict) and item.get("code") == 21),
                      "")
    check("advise exit_codes 含 21；退出码表 21 含义更新",
          adv.get("exit_codes") == [0, 2, 13, 20, 21]
          and "LLM" in str(meaning_21),
          f"exit_codes={adv.get('exit_codes')} table={meaning_21}")
    error_list = data.get("error_codes") or []
    errors = {item.get("code"): item for item in error_list
              if isinstance(item, dict)}
    check("错误码 29 总数 + 4 个 LLM 码退出码/retryable",
          len(error_list) == 29
          and errors.get("E_LLM_UNAVAILABLE", {}).get("exit_code") == 21
          and errors.get("E_LLM_UNAVAILABLE", {}).get("retryable") is False
          and errors.get("E_LLM_BUDGET_EXCEEDED", {}).get("exit_code") == 21
          and errors.get("E_LLM_BUDGET_EXCEEDED", {}).get("retryable") is False
          and errors.get("E_LLM_TRANSIENT", {}).get("exit_code") == 21
          and errors.get("E_LLM_TRANSIENT", {}).get("retryable") is True
          and errors.get("E_LLM_RESPONSE_INVALID", {}).get("exit_code") == 21
          and errors.get("E_LLM_RESPONSE_INVALID", {}).get("retryable") is True,
          f"n={len(error_list)} llm={[errors.get(k) for k in ('E_LLM_UNAVAILABLE','E_LLM_BUDGET_EXCEEDED','E_LLM_TRANSIENT','E_LLM_RESPONSE_INVALID')]}")
    conventions = data.get("conventions") or {}
    llm_conv = str(conventions.get("llm_advise") or "")
    check("conventions.llm_advise 写明失败分层与运行期错误位置",
          all(token in llm_conv for token in (
              "--llm", "--allow-network", "exit 21", "E_LLM_UNAVAILABLE",
              "E_LLM_BUDGET_EXCEEDED", "E_LLM_TRANSIENT",
              "E_LLM_RESPONSE_INVALID", "llm_advisory.error", "预检",
              "回退", "不联网")),
          llm_conv[:300])
    safety = data.get("safety") or {}
    check("safety 新增 llm_opt_in_network / llm_never_writes / llm_no_verdict_effect 及说明",
          safety.get("llm_opt_in_network") is True
          and safety.get("llm_never_writes") is True
          and safety.get("llm_no_verdict_effect") is True
          and "既有损坏库自愈" in str(safety.get("llm_never_writes_note") or ""),
          str({k: safety.get(k) for k in (
              "llm_opt_in_network", "llm_never_writes",
              "llm_no_verdict_effect", "llm_never_writes_note")}))
    rc2, env2, proc2 = run_json(["version"], cfg)
    check("version 命令也报 cli_schema_version=1.2",
          rc2 == 0 and (env2.get("data") or {}).get("cli_schema_version") == "1.2",
          str(env2.get("data")))


# ---------------------------------------------------------------- main
def main():
    from core.ffmpeg_locator import find_ffmpeg
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("✗ 本机找不到 ffmpeg，无法合成测试音频")
        return 1
    root_dir = TMP_ROOT / f"lib_main_{CANARY_ROOT_TAG}"
    print(f"素材目录：{TMP_ROOT}（ffmpeg={ffmpeg}）")
    handle = None
    try:
        lib = build_main_lib(root_dir, ffmpeg)
        cfg_scan = new_cfg_dir("scan_main")
        rc, env, proc = run_json(
            ["scan", str(lib), "--seconds", "5", "--threads", "4"], cfg_scan)
        check("主夹具库 scan 成功",
              rc == 0 and env.get("ok") is True
              and (env.get("data") or {}).get("summary", {}).get("drm") == 1,
              f"rc={rc} summary={(env.get('data') or {}).get('summary')} "
              f"err={env.get('error')}")
        seed_dupe_caches(lib)
        seed_canaries(lib)

        trap = MockServer(respond_ok())
        handle = trap
        baseline = t_default_and_spies(lib, trap)
        t_single_flag(lib, trap)
        t_preflight(lib, trap)
        t_success_openai(lib, trap, baseline)
        t_success_ollama(lib, trap, baseline)
        t_runtime_failures(lib, trap, baseline)
        t_leak_and_redaction(lib, trap, baseline)
        t_readonly_and_corrupt(lib, trap, baseline)
        t_skip(lib, trap)
        t_capabilities()
    finally:
        if handle is not None:
            handle.stop()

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
