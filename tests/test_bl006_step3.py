#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.4.0 BL-006 Step 3 总验收：冻结 SonicCheckCLI.exe 的可选 LLM 建议层。

只用构建后的冻结包 `dist/SonicCheckCLI/SonicCheckCLI.exe`（不退回源码入口）：

1. 冻结包身份与 capabilities：协议 1.2、版本 3.4.0、双 flag、exit_codes 21、
   29 错误码、conventions.llm_advise 与 safety.llm_*；
2. 默认关闭契约：无 flag 时 0 网络、llm_advisory=null、规则结果不变；
   单 flag 冻结包同样在发请求前拒绝（exit 2 / E_BAD_ARGS）；
3. 本地回环 mock 成功：出站载荷白名单 + 不含路径 / 文件名 / 标签 / 证据 / key /
   原始响应体 canary；响应 suggestions / usage 白名单落盘且 advisory 不变；
4. 预检失败：disabled 配置 / 预算超限 → exit 21、0 请求、安全 fallback 提示；
5. 运行期 HTTP 500 + key / 路径 canary：exit 0、规则结果保留、
   llm_advisory=fallback、stdout / stderr / --out / --log-file 四通道无泄漏；
6. 无库 skip：NO_DATA 在配置读取前短路（0 请求、exit 0、rule-only 输出）。

联网仅限本进程启动的 127.0.0.1 回环 mock，不访问真实 Provider；配置目录全部隔离。
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

EXE = ROOT / "dist" / "SonicCheckCLI" / "SonicCheckCLI.exe"
TMP_ROOT = Path(tempfile.mkdtemp(prefix="sc_bl006_step3_"))

CANARY_ROOT = "BL006_S3_ROOT_9f2c"
CANARY_FILE = "TRACK_CANARY_S3_7a1d.flac"
CANARY_TAG = "TAG_CANARY_S3_33be"
CANARY_EVIDENCE = "EVIDENCE_CANARY_S3_8c4f"
CANARY_UNVERIFIED = "UNVERIFY_CANARY_S3_5d20.flac"
CANARY_KEY = "sk-KEY_CANARY_S3_6f1e9b"
CANARY_RAW_RESPONSE = "RAW_RESP_CANARY_S3_d4a7"

PASSED = []
FAILED = []
LOG_LINE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


def write_config(cfg_dir: Path, *, base_url="http://127.0.0.1:9/v1",
                 api_key=CANARY_KEY, enabled=True, model="mock-model",
                 timeout=5, max_tokens=5000) -> Path:
    cfg_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "base_url": base_url,
        "model": model,
        "api_key_encrypted": api_key,
        "timeout": int(timeout),
        "max_tokens": int(max_tokens),
        "batch_size": 25,
        "enabled": bool(enabled),
        "provider_type": "openai_compatible",
        "capabilities": {"vision": True},
        "config_version": 2,
    }
    (cfg_dir / "ai_config.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return cfg_dir


def _env_for(cfg_dir: Path):
    env = dict(os.environ)
    env.update({
        "SONICCHECK_CONFIG_DIR": str(cfg_dir),
        "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen",
    })
    return env


def run_exe(args, cfg_dir: Path, *, cwd: Path, timeout=60):
    return subprocess.run(
        [str(EXE), *args], cwd=str(cwd), env=_env_for(cfg_dir),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout)


def parse(proc):
    try:
        envelope = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(
            f"冻结 CLI stdout 不是单个 JSON（exit={proc.returncode}）：{exc}\n"
            f"stdout={proc.stdout[:500]!r}\nstderr={proc.stderr[-500:]!r}")
    return envelope


class MockServer:
    def __init__(self):
        outer = self
        self.requests = []
        self.responder = lambda req: (
            500, {"Content-Type": "application/json"},
            b'{"error":"no responder"}')

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                req = {
                    "method": self.command,
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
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


def respond_status(status, body=b"", headers=None):
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    if isinstance(body, str):
        body = body.encode("utf-8")
    return (int(status), hdrs, body)


def ok_reply_body(*, raw_canary=CANARY_RAW_RESPONSE):
    reply = {
        "summary": "聚合建议摘要：先人工复核高严重度规则命中。",
        "suggestions": [
            {
                "title": "先复核疑似假无损文件",
                "detail": "依据聚合计数，建议人工复核频谱与判定依据。",
                "priority": "high",
                "related_rule_ids": ["RULE_FAKE_LOSSLESS_REVIEW"],
                "confidence": 0.9,
            },
            {
                "title": "保持人工复核顺序",
                "detail": "先处理高风险规则，再按需整理曲库。",
                "priority": "low",
                "related_rule_ids": ["RULE_FAKE_LOSSLESS_REVIEW"],
                "confidence": 1.2,
            },
        ],
    }
    body = {
        "choices": [{"message": {
            "role": "assistant",
            "content": json.dumps(reply, ensure_ascii=False)}}],
        "usage": {
            "prompt_tokens": 12, "completion_tokens": 8,
            "total_tokens": 20, "ignored_extra": "DROP_ME"},
    }
    if raw_canary:
        body["raw_body_canary"] = raw_canary
    return (200, {"Content-Type": "application/json"},
            json.dumps(body, ensure_ascii=False).encode("utf-8"))


def build_scanned_lib() -> Path:
    """直接写状态库构造含规则命中的已扫描曲库（不依赖 ffmpeg / 扫描耗时）。"""
    from core.library_db import LibraryDB, to_rel

    lib = TMP_ROOT / CANARY_ROOT / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    rows = [
        # 假无损命中 + canary 证据 / 文件名 / 标签
        (CANARY_FILE, True, False, [CANARY_EVIDENCE], CANARY_TAG),
        # unverified canary 行
        (CANARY_UNVERIFIED, False, True, [], "UNRELATED_TITLE"),
    ]
    with LibraryDB(str(lib)) as db:
        for name, is_fake, insufficient, reasons, title in rows:
            path = lib / name
            path.write_bytes(b"\x00" * 128)
            st = path.stat()
            metrics = {"meta": {
                "title": title, "artist": "ARTIST_CANARY_S3",
                "album": "ALBUM_CANARY_S3", "track": 1}}
            if insufficient:
                metrics["insufficient"] = True
            db.upsert_track(
                rel_path=to_rel(str(lib), str(path)),
                size=st.st_size, mtime=st.st_mtime,
                quick_hash="quick_" + name,
                engine_version=1, analyze_seconds=3,
                is_fake=is_fake, insufficient=insufficient,
                score=70.0, fake_reasons=reasons, spectrum=None,
                metrics=metrics,
            )
    return lib


def main() -> int:
    if not EXE.is_file():
        print(f"SKIP：未找到冻结产物 {EXE}（先跑 PyInstaller 打包）")
        return 0

    print(f"[BL-006 Step 3] 冻结产物：{EXE}")
    cwd = TMP_ROOT / "run_cwd"
    cwd.mkdir(parents=True, exist_ok=True)
    empty_cfg = TMP_ROOT / "cfg_empty"
    empty_cfg.mkdir(parents=True, exist_ok=True)
    server = MockServer()
    try:
        # ---------------- §1 冻结身份 / capabilities ----------------
        proc = run_exe(["version"], empty_cfg, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        check("冻结 version：exit 0 / 协议 1.2 / APP_VERSION=3.4.0",
              proc.returncode == 0 and envelope.get("ok") is True
              and envelope.get("schema_version") == "1.2"
              and data.get("cli_schema_version") == "1.2"
              and data.get("app_version") == "3.4.0"
              and data.get("engine_version") == 1
              and data.get("schema_version") == 6,
              f"exit={proc.returncode} envelope={envelope}")
        check("冻结 version：stdout 无日志行污染",
              LOG_LINE.search(proc.stdout) is None)

        proc = run_exe(["capabilities"], empty_cfg, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        by_name = {c.get("name"): c for c in data.get("commands") or []}
        advise = by_name.get("advise") or {}
        params = {p.get("name"): p for p in advise.get("params") or []}
        errors = {e.get("code"): e for e in data.get("error_codes") or []}
        conv = data.get("conventions") or {}
        safety = data.get("safety") or {}
        check("冻结 capabilities：exit 0 / 协议 1.2 / 29 错误码 / 18 命令",
              proc.returncode == 0 and envelope.get("ok") is True
              and envelope.get("schema_version") == "1.2"
              and data.get("cli_schema_version") == "1.2"
              and len(data.get("error_codes") or []) == 29
              and len(data.get("commands") or []) == 18,
              f"exit={proc.returncode} schema={envelope.get('schema_version')} "
              f"errors={len(data.get('error_codes') or [])}")
        check("冻结 capabilities：advise 声明 --llm / --allow-network（默认 false）+ exit_codes 21",
              params.get("--llm", {}).get("default") is False
              and params.get("--allow-network", {}).get("default") is False
              and 21 in (advise.get("exit_codes") or [])
              and advise.get("read_only") is True
              and advise.get("writes") is False,
              f"params={list(params)} exit_codes={advise.get('exit_codes')}")
        check("冻结 capabilities：四个 LLM 错误码 / 退出码 21 / retryable 正确",
              all(code in errors for code in (
                  "E_LLM_UNAVAILABLE", "E_LLM_BUDGET_EXCEEDED",
                  "E_LLM_TRANSIENT", "E_LLM_RESPONSE_INVALID"))
              and all(errors[code].get("exit_code") == 21
                      for code in errors if code.startswith("E_LLM_"))
              and errors["E_LLM_UNAVAILABLE"].get("retryable") is False
              and errors["E_LLM_BUDGET_EXCEEDED"].get("retryable") is False
              and errors["E_LLM_TRANSIENT"].get("retryable") is True
              and errors["E_LLM_RESPONSE_INVALID"].get("retryable") is True,
              str([errors.get(c) for c in errors if c.startswith("E_LLM_")]))
        check("冻结 capabilities：conventions.llm_advise + safety.llm_* 声明完整",
              isinstance(conv.get("llm_advise"), str)
              and "--llm" in conv.get("llm_advise", "")
              and "--allow-network" in conv.get("llm_advise", "")
              and "exit 21" in conv.get("llm_advise", "")
              and safety.get("llm_opt_in_network") is True
              and safety.get("llm_never_writes") is True
              and safety.get("llm_no_verdict_effect") is True
              and "仅 LLM 层" in str(safety.get("llm_never_writes_note")),
              f"conv={str(conv.get('llm_advise'))[:80]} "
              f"safety={ {k: v for k, v in safety.items() if 'llm' in k} }")

        # ---------------- 夹具 + 默认关闭契约 ----------------
        lib = build_scanned_lib()
        cfg_closed = TMP_ROOT / "cfg_closed"
        write_config(cfg_closed, base_url=server.base_url)

        server.reset(lambda req: ok_reply_body())
        proc = run_exe(
            ["advise", str(lib), "--redact-paths"], cfg_closed, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        baseline_advisory = data.get("advisory") or []
        baseline_summary = data.get("summary") or {}
        check("冻结默认关闭：exit 0 / 协议 1.2 / llm_advisory=null / policy.llm_enabled=false",
              proc.returncode == 0 and envelope.get("ok") is True
              and envelope.get("schema_version") == "1.2"
              and data.get("llm_advisory") is None
              and (data.get("policy") or {}).get("llm_enabled") is False
              and data.get("root") == "<ROOT>"
              and len(baseline_advisory) == 1
              and baseline_summary.get("total") == 1
              and envelope.get("warnings") == [],
              f"exit={proc.returncode} data={str(data)[:300]}")
        check("冻结默认关闭：不读取配置 / 不联网（mock 0 请求）/ 输出无 key",
              len(server.requests) == 0
              and CANARY_KEY not in proc.stdout
              and CANARY_KEY not in proc.stderr,
              f"req={len(server.requests)}")

        # 单 flag：即使配置有效也不得发请求，必须先 E_BAD_ARGS
        single_cases = [
            ("--llm 单给", ["advise", str(lib), "--llm"]),
            ("--allow-network 单给", ["advise", str(lib), "--allow-network"]),
        ]
        for tag, args in single_cases:
            server.reset(lambda req: ok_reply_body())
            proc = run_exe(args, cfg_closed, cwd=cwd)
            envelope = parse(proc)
            err = envelope.get("error") or {}
            check(f"冻结单 flag（{tag}）：exit 2 / E_BAD_ARGS / 0 请求",
                  proc.returncode == 2 and envelope.get("ok") is False
                  and envelope.get("data") is None
                  and err.get("code") == "E_BAD_ARGS"
                  and len(server.requests) == 0,
                  f"exit={proc.returncode} err={err} req={len(server.requests)}")

        # ---------------- §2 预检失败 exit 21 / 0 请求 ----------------
        cfg_disabled = TMP_ROOT / "cfg_disabled"
        write_config(cfg_disabled, base_url=server.base_url, enabled=False)
        server.reset(lambda req: ok_reply_body())
        proc = run_exe(
            ["advise", str(lib), "--llm", "--allow-network"],
            cfg_disabled, cwd=cwd)
        envelope = parse(proc)
        err = envelope.get("error") or {}
        details = err.get("details") or {}
        fallback = details.get("fallback") or {}
        check("冻结预检 disabled：exit 21 / E_LLM_UNAVAILABLE / data=null / retryable=false",
              proc.returncode == 21 and envelope.get("ok") is False
              and envelope.get("schema_version") == "1.2"
              and envelope.get("data") is None
              and err.get("code") == "E_LLM_UNAVAILABLE"
              and err.get("retryable") is False
              and details.get("reason_code") == "LLM_DISABLED",
              f"exit={proc.returncode} err={err}")
        check("冻结预检 disabled：0 请求 + 安全 rule_only 回退提示 + 无 key 泄漏",
              len(server.requests) == 0
              and fallback.get("mode") == "rule_only"
              and fallback.get("exit_code") == 0
              and fallback.get("network_sent") is False
              and "同时去掉 --llm 与 --allow-network" in str(
                  fallback.get("hint") or "")
              and CANARY_KEY not in proc.stdout
              and CANARY_KEY not in proc.stderr,
              f"req={len(server.requests)} details={details}")

        cfg_budget = TMP_ROOT / "cfg_budget"
        write_config(cfg_budget, base_url=server.base_url, max_tokens=10)
        server.reset(lambda req: ok_reply_body())
        proc = run_exe(
            ["advise", str(lib), "--llm", "--allow-network"],
            cfg_budget, cwd=cwd)
        envelope = parse(proc)
        err = envelope.get("error") or {}
        details = err.get("details") or {}
        check("冻结预检预算超限：exit 21 / E_LLM_BUDGET_EXCEEDED / 0 请求",
              proc.returncode == 21 and envelope.get("ok") is False
              and envelope.get("data") is None
              and err.get("code") == "E_LLM_BUDGET_EXCEEDED"
              and err.get("retryable") is False
              and details.get("reason_code") == "BUDGET_EXCEEDED"
              and details.get("within_limit") is False
              and len(server.requests) == 0,
              f"exit={proc.returncode} err={err} req={len(server.requests)}")

        # ---------------- §3 成功路径：出站 / 响应 / 只读 ----------------
        cfg_ok = TMP_ROOT / "cfg_ok"
        write_config(cfg_ok, base_url=server.base_url)
        out_dir = TMP_ROOT / "out"
        out_dir.mkdir(exist_ok=True)
        out_ok = out_dir / "ok_envelope.json"
        log_ok = out_dir / "ok_log.txt"
        server.reset(lambda req: ok_reply_body())
        proc = run_exe(
            ["--log-file", str(log_ok), "advise", str(lib),
             "--llm", "--allow-network", "--redact-paths",
             "--out", str(out_ok)],
            cfg_ok, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        llm = data.get("llm_advisory") or {}
        check("冻结成功：exit 0 / llm_advisory.status=ok / suggestions 采纳 2 条",
              proc.returncode == 0 and envelope.get("ok") is True
              and envelope.get("schema_version") == "1.2"
              and llm.get("status") == "ok"
              and llm.get("schema") == "cli.advise.llm/1.0"
              and llm.get("source") == "llm"
              and llm.get("evidence_scope") == "aggregate_only"
              and len(llm.get("suggestions") or []) == 2
              and llm["suggestions"][0].get("title") == "先复核疑似假无损文件"
              and llm["suggestions"][0].get("confidence") == 0.9
              and llm["suggestions"][1].get("confidence") == 1.0,
              f"exit={proc.returncode} llm={str(llm)[:500]}")
        check("冻结成功：usage 仅三键白名单 / drop 未知键 / rule advisory 不变",
              llm.get("usage") == {
                  "prompt_tokens": 12, "completion_tokens": 8,
                  "total_tokens": 20}
              and data.get("advisory") == baseline_advisory
              and data.get("summary") == baseline_summary
              and data.get("root") == "<ROOT>"
              and envelope.get("warnings") == [],
              f"usage={llm.get('usage')} warnings={envelope.get('warnings')}")
        check("冻结成功：单次 POST /v1/chat/completions / Authorization 带 key",
              len(server.requests) == 1
              and server.requests[0]["method"] == "POST"
              and server.requests[0]["path"] == "/v1/chat/completions"
              and server.requests[0]["headers"].get("authorization")
              == f"Bearer {CANARY_KEY}",
              str([(r["method"], r["path"]) for r in server.requests]))

        raw_body = ""
        payload = {}
        if len(server.requests) == 1:
            raw_body = server.requests[0]["body"].decode("utf-8", "replace")
            outer = json.loads(raw_body)
            messages = outer.get("messages") or []
            user_content = messages[1]["content"] if len(messages) > 1 else ""
            try:
                payload = json.loads(user_content)
            except Exception:  # noqa: BLE001
                payload = {}
        outbound_canaries = [
            str(lib), CANARY_ROOT, CANARY_FILE, CANARY_TAG,
            CANARY_EVIDENCE, CANARY_UNVERIFIED, CANARY_KEY,
            CANARY_RAW_RESPONSE,
        ]
        outbound_hits = [c for c in outbound_canaries if c and c in raw_body]
        check("冻结成功：出站原始 body 无路径 / 文件名 / 标签 / 证据 / key / raw canary",
              len(server.requests) == 1 and not outbound_hits,
              f"hits={outbound_hits}")
        rule_rows = payload.get("rules") or []
        check("冻结成功：出站 user JSON 聚合白名单（kind/schema/scope/rule_summary/rules/unverified_count）",
              set(payload.keys()) == {
                  "kind", "schema", "scope", "rule_summary",
                  "rules", "unverified_count"}
              and payload.get("kind") == "soniccheck.advise_summary"
              and payload.get("schema") == "1.0"
              and payload.get("unverified_count") == 1
              and len(rule_rows) == 1
              and set(rule_rows[0].keys()) == {
                  "rule_id", "severity", "title", "count",
                  "suggested_action"}
              and rule_rows[0].get("rule_id") == "RULE_FAKE_LOSSLESS_REVIEW"
              and rule_rows[0].get("count") == 1,
              f"payload={str(payload)[:400]}")

        out_text = out_ok.read_text(encoding="utf-8") if out_ok.is_file() else ""
        log_text = log_ok.read_text(encoding="utf-8") if log_ok.is_file() else ""
        llm_json = json.dumps(llm, ensure_ascii=False)
        check("冻结成功：--out 落盘成功 envelope 且四通道无 key / raw / 根路径",
              out_ok.is_file()
              and json.loads(out_text).get("command") == "advise"
              and CANARY_KEY not in proc.stdout
              and CANARY_KEY not in proc.stderr
              and CANARY_RAW_RESPONSE not in proc.stdout
              and CANARY_RAW_RESPONSE not in proc.stderr
              and CANARY_KEY not in out_text
              and CANARY_RAW_RESPONSE not in out_text
              and CANARY_KEY not in log_text
              and CANARY_RAW_RESPONSE not in log_text
              and str(lib) not in proc.stdout
              and str(lib) not in proc.stderr
              and str(lib) not in out_text
              and str(lib) not in log_text,
              f"out_exists={out_ok.is_file()} stderr={proc.stderr[-300:]!r}")
        check("冻结成功：llm_advisory 无 key / raw / 根路径 / 文件名 / 标签 / 证据 canary",
              all(c not in llm_json for c in (
                  CANARY_KEY, CANARY_RAW_RESPONSE, str(lib),
                  CANARY_FILE, CANARY_TAG, CANARY_EVIDENCE,
                  CANARY_UNVERIFIED)),
              f"llm={llm_json[:400]}")

        # ---------------- §4 运行期 HTTP 500 + canary 回退 ----------------
        cfg_fail = TMP_ROOT / "cfg_http500"
        write_config(cfg_fail, base_url=server.base_url)
        out_fail = out_dir / "fallback_envelope.json"
        log_fail = out_dir / "fallback_log.txt"
        leak_body = (
            f"HTTP 500 body includes {CANARY_KEY} at {lib} "
            f"file {CANARY_FILE} tag {CANARY_TAG} evidence "
            f"{CANARY_EVIDENCE} unverified {CANARY_UNVERIFIED} "
            f"raw {CANARY_RAW_RESPONSE}")
        server.reset(lambda req: respond_status(500, leak_body))
        proc = run_exe(
            ["--log-file", str(log_fail), "advise", str(lib),
             "--llm", "--allow-network", "--redact-paths",
             "--out", str(out_fail)],
            cfg_fail, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        llm = data.get("llm_advisory") or {}
        err_obj = llm.get("error") or {}
        warnings = envelope.get("warnings") or []
        out_fail_text = (out_fail.read_text(encoding="utf-8")
                         if out_fail.is_file() else "")
        log_fail_text = (log_fail.read_text(encoding="utf-8")
                         if log_fail.is_file() else "")
        check("冻结 HTTP 500 回退：exit 0 / 规则结果保留 / llm_advisory.status=fallback",
              proc.returncode == 0 and envelope.get("ok") is True
              and envelope.get("schema_version") == "1.2"
              and len(server.requests) == 1
              and data.get("advisory") == baseline_advisory
              and data.get("summary") == baseline_summary
              and llm.get("status") == "fallback"
              and llm.get("schema") == "cli.advise.llm/1.0"
              and llm.get("suggestions") == []
              and data.get("root") == "<ROOT>",
              f"exit={proc.returncode} llm={str(llm)[:400]}")
        check("冻结 HTTP 500 回退：error=E_LLM_TRANSIENT / HTTP_500 / retryable=true + warning",
              err_obj == {
                  "code": "E_LLM_TRANSIENT",
                  "reason_code": "HTTP_500",
                  "message": "LLM 服务暂时不可用（HTTP 500）",
                  "retryable": True}
              and any("retryable=true" in str(w) and "规则" in str(w)
                      for w in warnings),
              f"error={err_obj} warnings={warnings}")
        leak_needles = [CANARY_KEY, CANARY_RAW_RESPONSE, str(lib)]
        check("冻结 HTTP 500 回退：stdout/stderr/--out/--log-file 四通道无 key / raw / 根路径",
              all(needle not in proc.stdout for needle in leak_needles)
              and all(needle not in proc.stderr for needle in leak_needles)
              and all(needle not in out_fail_text for needle in leak_needles)
              and all(needle not in log_fail_text for needle in leak_needles),
              f"stderr={proc.stderr[-300:]!r}")
        check("冻结 HTTP 500 回退：llm_advisory.error 与 warnings 无任何 canary / 根路径",
              all(c not in json.dumps(llm, ensure_ascii=False)
                  for c in [CANARY_KEY, CANARY_RAW_RESPONSE, str(lib),
                            CANARY_FILE, CANARY_TAG, CANARY_EVIDENCE,
                            CANARY_UNVERIFIED,
                            "ARTIST_CANARY_S3", "ALBUM_CANARY_S3"])
              and all(c not in json.dumps(warnings, ensure_ascii=False)
                      for c in [CANARY_KEY, CANARY_RAW_RESPONSE, str(lib),
                                CANARY_FILE, CANARY_TAG, CANARY_EVIDENCE,
                                CANARY_UNVERIFIED]),
              f"llm={str(llm)[:300]} warnings={warnings}")
        check("冻结 HTTP 500 回退：--out 仍写入成功 envelope / 日志无未预期异常",
              out_fail.is_file()
              and json.loads(out_fail_text).get("ok") is True
              and "Traceback" not in proc.stderr
              and "未预期异常" not in proc.stderr
              and "Traceback" not in log_fail_text,
              f"out_exists={out_fail.is_file()} stderr={proc.stderr[-300:]!r}")

        # ---------------- §5 无库 skip：NO_DATA 0 请求 ----------------
        unscanned = TMP_ROOT / "lib_unscanned"
        unscanned.mkdir(exist_ok=True)
        cfg_skip = TMP_ROOT / "cfg_skip"
        write_config(cfg_skip, base_url=server.base_url)
        server.reset(lambda req: ok_reply_body())
        proc = run_exe(
            ["advise", str(unscanned), "--llm", "--allow-network",
             "--redact-paths"],
            cfg_skip, cwd=cwd)
        envelope = parse(proc)
        data = envelope.get("data") or {}
        llm = data.get("llm_advisory") or {}
        check("冻结无库 skip：exit 0 / status=skipped / NO_DATA / 0 请求",
              proc.returncode == 0 and envelope.get("ok") is True
              and data.get("has_db") is False
              and llm.get("status") == "skipped"
              and llm.get("reason_code") == "NO_DATA"
              and (data.get("policy") or {}).get("llm_status") == "skipped"
              and len(server.requests) == 0,
              f"exit={proc.returncode} llm={str(llm)[:300]} req={len(server.requests)}")

    finally:
        server.stop()
        shutil.rmtree(TMP_ROOT, ignore_errors=True)

    print(f"\n通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
