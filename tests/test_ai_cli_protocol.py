#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.2.0 Phase 0 协议契约测试。

覆盖：

1. import 审计（AST 静态 + 子进程运行时）：cli/ 不得拉进
   PyQt6 / widgets / main_window / app_controllers / main；
2. envelope 契约：stdout 只有单个 JSON 对象、顶层字段齐全、meta 六项、失败结构化；
3. AC-P0-1 capabilities / AC-P0-2 version / AC-P0-3 doctor（只读，不写业务数据）；
4. 退出码与错误码映射（含计划中命令、未知子命令 / 选项、路径类错误、jsonl 拒绝）；
5. 通道隔离：命令内 print 不污染 stdout；--quiet / --log-file / --pretty /
   --format text / --out；
6. 版本单源：CLI 解析值与兜底常量都等于 main_window.APP_VERSION。

AC-P0-4（冻结目录子进程捕获 stdout）由 tests/test_ai_cli_frozen.py 负责。
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ENVELOPE_KEYS = {"schema_version", "ok", "command", "data", "warnings",
                 "error", "meta"}
META_KEYS = ("app_version", "engine_version", "schema_version",
             "cli_schema_version", "started_at", "duration_ms")
LOG_LINE = re.compile(r"(?m)^(INFO|WARNING|ERROR) soniccheck\.cli:")

PASSED = []
FAILED = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name} {detail}")


def run_cli(args, *, env=None, module=True):
    cmd = ([sys.executable, "-m", "cli", *args] if module
           else [sys.executable, str(ROOT / "cli_main.py"), *args])
    child_env = dict(os.environ)
    child_env.setdefault("PYTHONIOENCODING", "utf-8")
    if env:
        child_env.update(env)
    return subprocess.run(cmd, cwd=str(ROOT), env=child_env,
                          capture_output=True, text=True, encoding="utf-8",
                          timeout=180)


def parse_envelope(stdout):
    """整段 stdout 必须能解析成一个 JSON 对象（多一个对象 / 多一行日志都算失败）。"""
    return json.loads(stdout)


def iso_with_tz(text):
    try:
        parsed = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return False
    return parsed.tzinfo is not None


# ---------------------------------------------------------------- §1 import 审计
def t_import_audit():
    print("\n[§1] import 审计")
    forbidden = {"PyQt6", "widgets", "main_window", "app_controllers", "main"}
    files = sorted((ROOT / "cli").rglob("*.py")) + [ROOT / "cli_main.py"]
    check("cli/ 与 cli_main.py 存在", len(files) >= 8, f"files={len(files)}")
    bad = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            for mod in mods:
                if mod.split(".")[0] in forbidden:
                    bad.append(f"{path.name}: {mod}")
    check("静态审计：无 PyQt6/widgets/main_window/app_controllers/main", not bad,
          str(bad))

    code = ("import json, sys, cli.app; "
            "bad=[m for m in sys.modules if m.split('.')[0] in "
            "('PyQt6','widgets','main_window','app_controllers','main')]; "
            "print(json.dumps(bad))")
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8",
                          timeout=120)
    loaded = json.loads(proc.stdout.strip() or "[]")
    check("运行时审计：import cli.app 后未加载 Qt 模块", proc.returncode == 0
          and not loaded, f"loaded={loaded} stderr={proc.stderr[:200]}")


# ---------------------------------------------------------------- §2 envelope
def t_envelope_contract(env, tmp):
    print("\n[§2] envelope 契约（AC-P0-1/2/3）")
    cases = ((["capabilities"], "capabilities"),
             (["version"], "version"),
             (["doctor", "--dir", str(tmp)], "doctor"))
    for args, command in cases:
        proc = run_cli(args, env=env)
        check(f"{command} 退出码 0", proc.returncode == 0,
              f"exit={proc.returncode} stderr={proc.stderr[:200]}")
        try:
            envelope = parse_envelope(proc.stdout)
        except Exception as exc:  # noqa: BLE001 —— 契约失败要报出来
            check(f"{command} stdout 只有单个 JSON 对象", False,
                  f"{type(exc).__name__}: {exc} stdout={proc.stdout[:200]}")
            continue
        check(f"{command} envelope 顶层字段齐全",
              set(envelope) == ENVELOPE_KEYS, str(sorted(envelope)))
        check(f"{command} schema_version/ok/command 正确",
              envelope["schema_version"] == "1.2" and envelope["ok"] is True
              and envelope["command"] == command)
        check(f"{command} error 为 null 且 warnings 是数组",
              envelope["error"] is None
              and isinstance(envelope["warnings"], list))
        meta = envelope.get("meta") or {}
        check(f"{command} meta 六项齐全",
              all(key in meta for key in META_KEYS), str(sorted(meta)))
        check(f"{command} started_at 是带时区 ISO 8601",
              iso_with_tz(meta.get("started_at")), str(meta.get("started_at")))
        check(f"{command} duration_ms 是非负整数",
              isinstance(meta.get("duration_ms"), int)
              and meta["duration_ms"] >= 0)
        check(f"{command} stdout 无日志行污染",
              LOG_LINE.search(proc.stdout) is None
              and "\n" not in proc.stdout.strip())
        check(f"{command} data 非空", bool(envelope.get("data")))


# ---------------------------------------------------------------- §3 版本单源
def t_version_single_source(env):
    print("\n[§3] 版本单源")
    import main_window as MW
    from core.analyzer import ENGINE_VERSION
    from core.library_db import SCHEMA_VERSION
    from cli import runtime as cli_runtime

    proc = run_cli(["version"], env=env)
    data = parse_envelope(proc.stdout)["data"]
    check("version.app_version == main_window.APP_VERSION",
          data["app_version"] == MW.APP_VERSION,
          f"{data['app_version']} != {MW.APP_VERSION}")
    check("兜底常量与单源一致",
          cli_runtime._FALLBACK_APP_VERSION == MW.APP_VERSION)
    check("resolve_app_version() 与单源一致",
          cli_runtime.resolve_app_version() == MW.APP_VERSION)
    check("engine_version 恒为 1（判定口径冻结）",
          data["engine_version"] == int(ENGINE_VERSION) == 1)
    check("schema_version 恒为 6",
          data["schema_version"] == int(SCHEMA_VERSION) == 6)
    check("cli_schema_version 独立于 app_version",
          data["cli_schema_version"] == "1.2"
          and data["cli_schema_version"] != data["app_version"])


# ---------------------------------------------------------------- §4 capabilities
def t_capabilities_content(env):
    print("\n[§4] capabilities 内容（AC-P0-1）")
    proc = run_cli(["capabilities"], env=env)
    data = parse_envelope(proc.stdout)["data"]

    names = [item["name"] for item in data["commands"]]
    check("列出十八个已实现命令（12 只读 + 6 写命令）",
          names == ["capabilities", "version", "doctor", "scan", "query",
                    "report", "duplicates", "receipts", "advise",
                    "verify", "sentinel", "export",
                    "plan", "plans", "show-plan", "apply", "undo",
                    "cancel-plan"], str(names))
    check("每个命令声明 params/output_schema/read_only/writes/exit_codes",
          all({"params", "output_schema", "read_only", "writes", "exit_codes"}
              <= set(item) for item in data["commands"]))
    doctor = next(item for item in data["commands"] if item["name"] == "doctor")
    check("doctor 声明 --dir 参数",
          any(param["name"] == "--dir" for param in doctor["params"]))
    check("只读命令不改任何东西；写命令按写入面标记",
          all(item["read_only"] and not item["writes"]
              and not item.get("writes_files")
              and not item.get("writes_plan_file")
              for item in data["commands"]
              if item["name"] not in ("plan", "apply", "undo", "cancel-plan"))
          and [item["name"] for item in data["commands"]
               if item.get("writes_state_db")] == ["scan", "sentinel",
                                                   "apply", "undo"]
          and [item["name"] for item in data["commands"]
               if item.get("writes_plan_file")] == ["plan", "apply",
                                                    "cancel-plan"]
          and [item["name"] for item in data["commands"]
               if item.get("writes_files")] == ["apply", "undo"],
          str({item["name"]: (item.get("writes_state_db"),
                              item.get("writes_plan_file"),
                              item.get("writes_files"))
               for item in data["commands"]}))
    by_name = {item["name"]: item for item in data["commands"]}
    check("scan/query/report 属 phase 1 且带输出 schema",
          all(by_name[name]["phase"] == 1
              and by_name[name]["output_schema"] == f"cli.{name}/1.0"
              for name in ("scan", "query", "report")))
    check("duplicates/receipts/advise/verify/sentinel/export 属 phase 2 且带输出 schema",
          all(by_name[name]["phase"] == 2
              and by_name[name]["output_schema"] == f"cli.{name}/1.0"
              for name in ("duplicates", "receipts", "advise",
                           "verify", "sentinel", "export")),
          str({k: by_name[k]["phase"] for k in
               ("duplicates", "receipts", "advise",
                "verify", "sentinel", "export")}))
    check("receipts 退出码含 10（E_BATCH_NOT_FOUND）",
          10 in by_name["receipts"]["exit_codes"]
          and by_name["duplicates"]["exit_codes"] == [0, 2, 13, 20]
          and by_name["advise"]["exit_codes"] == [0, 2, 13, 20, 21],
          str({k: by_name[k]["exit_codes"] for k in
               ("duplicates", "receipts", "advise")}))
    scan = by_name["scan"]
    threads = next(p for p in scan["params"] if p["name"] == "--threads")
    seconds = next(p for p in scan["params"] if p["name"] == "--seconds")
    check("scan 声明 dir 位置参数与 --threads 1..16 / --seconds 5..120",
          any(p["name"] == "dir" and p.get("positional") for p in scan["params"])
          and (threads["min"], threads["max"]) == (1, 16)
          and (seconds["min"], seconds["max"]) == (5, 120))
    check("scan 退出码含 0/2/3/4/6/13/20/130",
          {0, 2, 3, 4, 6, 13, 20, 130} <= set(scan["exit_codes"]),
          str(scan["exit_codes"]))

    planned = {item["name"]: item for item in data["planned"]}
    check("planned 为空（六命令已全部落地）",
          data["planned"] == [], str(sorted(planned)))
    check("planned_subcommands 已清空（BL-005 落地）",
          data.get("planned_subcommands") == {},
          str(data.get("planned_subcommands")))
    plan_entry = by_name["plan"]
    check("plan 声明二级子命令 rename / organize / dedupe / tag-write 且全部已实现",
          [s["name"] for s in plan_entry["subcommands"]]
          == ["rename", "organize", "dedupe", "tag-write"]
          and all(s["implemented"] for s in plan_entry["subcommands"]),
          str([(s["name"], s["implemented"]) for s in plan_entry["subcommands"]]))
    _sub_params = {s["name"]: {p["name"] for p in s["params"]}
                   for s in plan_entry["subcommands"]}
    check("plan dedupe 声明范围三件套 + --ttl-minutes；"
          "plan tag-write 声明 --edits-json + --ttl-minutes",
          {"--verdict", "--rel-path", "--search", "--ttl-minutes"}
          <= _sub_params.get("dedupe", set())
          and {"--edits-json", "--ttl-minutes"} <= _sub_params.get("tag-write", set()),
          str({k: sorted(v) for k, v in _sub_params.items()}))
    check("写操作已开放 rename / organize / dedupe / tag-write",
          data["write_operations"]["available"]
          == ["rename", "organize", "dedupe", "tag-write"]
          and data["write_operations"]["planned"] == []
          and data["write_operations"].get("not_implemented") == [],
          str(data["write_operations"].get("available")))
    apply_params = {p["name"]: p for p in by_name["apply"]["params"]}
    undo_params = {p["name"]: p for p in by_name["undo"]["params"]}
    rename_params = {p["name"]: p for s in plan_entry["subcommands"]
                     if s["name"] == "rename" for p in s["params"]}
    check("apply 声明 --confirm / --expect-digest / --safe-mode 与 plan_id 位置参数",
          apply_params.get("--confirm", {}).get("type") == "flag"
          and apply_params.get("--safe-mode", {}).get("choices")
          == ["auto", "on", "off"]
          and apply_params.get("plan_id", {}).get("positional") is True
          and apply_params.get("dir", {}).get("positional") is True,
          str(sorted(apply_params)))
    check("undo 声明 --confirm / --dry-run / --entry 与 batch_id 位置参数",
          undo_params.get("--dry-run", {}).get("type") == "flag"
          and undo_params.get("--entry", {}).get("type") == "string_list"
          and undo_params.get("batch_id", {}).get("positional") is True,
          str(sorted(undo_params)))
    check("plan rename 声明 --policy / 范围参数 / --ttl-minutes",
          rename_params.get("--policy", {}).get("choices")
          == ["quality", "title-artist", "artist-title"]
          and rename_params.get("--ttl-minutes", {}).get("min") == 5
          and rename_params.get("--ttl-minutes", {}).get("max") == 10080
          and {"--verdict", "--rel-path", "--search"} <= set(rename_params),
          str(sorted(rename_params)))
    check("写命令属 phase 3 且带输出 schema",
          all(by_name[name]["phase"] == 3
              and by_name[name]["output_schema"] == f"cli.{name}/1.0"
              for name in ("plan", "plans", "show-plan", "apply", "undo",
                           "cancel-plan")))
    check("写命令退出码矩阵",
          by_name["plan"]["exit_codes"] == [0, 2, 12, 13, 20]
          and by_name["plans"]["exit_codes"] == [0, 2, 13, 20]
          and by_name["show-plan"]["exit_codes"] == [0, 2, 10, 13, 20]
          and by_name["apply"]["exit_codes"]
          == [0, 2, 6, 10, 11, 12, 13, 14, 20, 130]
          and by_name["undo"]["exit_codes"]
          == [0, 2, 6, 10, 11, 12, 13, 14, 20, 130]
          and by_name["cancel-plan"]["exit_codes"] == [0, 2, 10, 12, 13, 20],
          str({k: by_name[k]["exit_codes"] for k in
               ("plan", "plans", "show-plan", "apply", "undo", "cancel-plan")}))
    check("安全红线：默认只读 / 无删除 / 无遥测 / 可撤销 / 写需确认",
          data["safety"]["read_only_default"] and data["safety"]["no_delete"]
          and data["safety"]["no_telemetry"] and data["safety"]["undoable"]
          and data["safety"]["write_requires_confirm"]
          and data["safety"]["lock_before_write"])

    exit_codes = {item["code"] for item in data["exit_codes"]}
    check("退出码表含 0/2/3/4/5/6/10/11/12/13/14/20/21/130",
          {0, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14, 20, 21, 130} <= exit_codes,
          str(sorted(exit_codes)))
    errors = {item["code"]: item for item in data["error_codes"]}
    check("错误码表含 E_BAD_ARGS/E_NOT_IMPLEMENTED/E_PATH_*/E_INTERNAL/E_PARTIAL_FAILED/E_BATCH_NOT_FOUND",
          {"E_BAD_ARGS", "E_NOT_IMPLEMENTED", "E_PATH_NOT_FOUND",
           "E_PATH_FORBIDDEN", "E_INTERNAL", "E_PARTIAL_FAILED",
           "E_BATCH_NOT_FOUND"} <= set(errors))
    check("Phase 2B 新错误码：E_NOTHING_TO_EXPORT=3 / E_MANIFEST_INVALID=13",
          errors["E_NOTHING_TO_EXPORT"]["exit_code"] == 3
          and errors["E_MANIFEST_INVALID"]["exit_code"] == 13,
          str({k: errors.get(k, {}).get("exit_code") for k in
               ("E_NOTHING_TO_EXPORT", "E_MANIFEST_INVALID")}))
    check("每个错误码带 exit_code 与 retryable",
          all(isinstance(item["exit_code"], int)
              and isinstance(item["retryable"], bool)
              for item in data["error_codes"]))
    check("E_BAD_ARGS=2 / E_PATH_NOT_FOUND=13 / E_INTERNAL=20",
          errors["E_BAD_ARGS"]["exit_code"] == 2
          and errors["E_PATH_NOT_FOUND"]["exit_code"] == 13
          and errors["E_INTERNAL"]["exit_code"] == 20)
    check("Q9~Q11：E_PARTIAL_FAILED=6 / E_FFMPEG_MISSING=13 / E_INTERRUPTED=130",
          errors["E_PARTIAL_FAILED"]["exit_code"] == 6
          and errors["E_FFMPEG_MISSING"]["exit_code"] == 13
          and errors["E_INTERRUPTED"]["exit_code"] == 130,
          str({k: errors[k]["exit_code"] for k in
               ("E_PARTIAL_FAILED", "E_FFMPEG_MISSING", "E_INTERRUPTED")}))
    check("Phase 3 新错误码：E_PLAN_INVALID=13",
          errors.get("E_PLAN_INVALID", {}).get("exit_code") == 13,
          str(errors.get("E_PLAN_INVALID")))
    check("BL-006：错误码总数 29，4 个 LLM 码退出码/retryable 正确",
          len(data["error_codes"]) == 29
          and errors["E_LLM_UNAVAILABLE"]["exit_code"] == 21
          and errors["E_LLM_UNAVAILABLE"]["retryable"] is False
          and errors["E_LLM_BUDGET_EXCEEDED"]["exit_code"] == 21
          and errors["E_LLM_BUDGET_EXCEEDED"]["retryable"] is False
          and errors["E_LLM_TRANSIENT"]["exit_code"] == 21
          and errors["E_LLM_TRANSIENT"]["retryable"] is True
          and errors["E_LLM_RESPONSE_INVALID"]["exit_code"] == 21
          and errors["E_LLM_RESPONSE_INVALID"]["retryable"] is True,
          str(len(data["error_codes"])))

    global_params = {item["name"] for item in data["global_params"]}
    check("全局参数表含 --format/--pretty/--out/--log-file/--quiet/--version/--redact-paths",
          {"--format", "--pretty", "--out", "--log-file", "--quiet",
           "--version", "--redact-paths"} <= global_params,
          str(sorted(global_params)))
    check("E_BATCH_NOT_FOUND=10", errors["E_BATCH_NOT_FOUND"]["exit_code"] == 10)
    check("capabilities 自带 cli_schema_version",
          data["cli_schema_version"] == "1.2")
    check("通道约定写明 stdout / stderr 与判读方式",
          {"stdout", "stderr", "judge_by"} <= set(data["conventions"]))


# ---------------------------------------------------------------- §5 错误路径
def t_error_paths(env, tmp):
    print("\n[§5] 错误路径与退出码")
    a_file = tmp / "not_a_dir.txt"
    a_file.write_text("x", encoding="utf-8")
    cases = [
        ([], 2, "E_BAD_ARGS", "缺少子命令"),
        (["bogus"], 2, "E_BAD_ARGS", "未知子命令"),
        (["plan"], 2, "E_BAD_ARGS", "plan 缺子命令"),
        (["plan", "bogus", str(tmp)], 2, "E_BAD_ARGS", "plan 未知子命令"),
        (["plan", "tag-write", str(tmp)], 2, "E_BAD_ARGS",
         "plan tag-write 缺 --edits-json"),
        (["apply", "--confirm", "x"], 2, "E_BAD_ARGS", "apply 缺 plan_id"),
        (["undo", str(tmp)], 2, "E_BAD_ARGS", "undo 缺 batch_id"),
        (["--format", "jsonl", "capabilities"], 2, "E_BAD_ARGS", "jsonl 拒绝"),
        (["--bogus", "capabilities"], 2, "E_BAD_ARGS", "未知全局选项"),
        (["doctor", "--bogus"], 2, "E_BAD_ARGS", "未知子命令选项"),
        (["doctor", "--dir", str(tmp / "不存在")], 13, "E_PATH_NOT_FOUND",
         "路径不存在"),
        (["doctor", "--dir", str(a_file)], 13, "E_PATH_NOT_DIR", "路径不是目录"),
        (["doctor", "--dir", str(tmp / ".." / "x")], 13, "E_PATH_FORBIDDEN",
         ".. 逃逸"),
    ]
    for args, code, err_code, label in cases:
        proc = run_cli(args, env=env)
        check(f"{label} → 退出码 {code}", proc.returncode == code,
              f"exit={proc.returncode} stderr={proc.stderr[:200]}")
        try:
            envelope = parse_envelope(proc.stdout)
        except Exception as exc:  # noqa: BLE001
            check(f"{label} → stdout 仍是单个 JSON", False,
                  f"{type(exc).__name__}: {exc} stdout={proc.stdout[:200]}")
            continue
        error = envelope.get("error") or {}
        check(f"{label} → ok:false + {err_code} + data:null",
              envelope["ok"] is False and error.get("code") == err_code
              and envelope["data"] is None
              and envelope["command"] in ("cli", "doctor", "capabilities",
                                          "plan", "apply", "undo"),
              f"got={error.get('code')} command={envelope.get('command')}")
        check(f"{label} → retryable 是布尔、details 是对象",
              isinstance(error.get("retryable"), bool)
              and isinstance(error.get("details"), dict)
              and bool(error.get("message")))
        check(f"{label} → stdout 无日志行污染",
              LOG_LINE.search(proc.stdout) is None)

    proc = run_cli(["plan", "tag-write", str(tmp)], env=env)
    details = parse_envelope(proc.stdout)["error"]["details"]
    check("plan tag-write 缺 --edits-json 带 param 与 usage",
          details.get("param") == "--edits-json"
          and "--edits-json" in str(details.get("usage") or ""), str(details))
    proc = run_cli(["bogus"], env=env)
    details = parse_envelope(proc.stdout)["error"]["details"]
    check("未知子命令带 available（planned 已清空）",
          "capabilities" in details.get("available", [])
          and "plan" in details.get("available", [])
          and details.get("planned") == [], str(details))


# ---------------------------------------------------------------- §6 通道隔离
def t_stdout_isolation():
    print("\n[§6] 通道隔离与错误映射（进程内）")
    from cli import app as cli_app
    from cli.errors import CliError

    def inproc(argv, commands):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_app.main(argv, commands=commands)
        return code, out.getvalue(), err.getvalue()

    def probe(ctx, ns):
        print("POLLUTION")
        ctx.warn("probe warning")
        return {"probe": True}

    code, out_text, err_text = inproc(["__probe__"], {"__probe__": probe})
    check("注入命令退出码 0", code == 0)
    check("命令内 print 未污染 stdout", "POLLUTION" not in out_text)
    check("print 改落 stderr", "POLLUTION" in err_text)
    envelope = json.loads(out_text)
    check("stdout 仍是单个 envelope 且 data 正确",
          envelope["command"] == "__probe__"
          and envelope["data"] == {"probe": True})
    check("ctx.warn 进 warnings 且落 stderr",
          envelope["warnings"] == ["probe warning"]
          and "probe warning" in err_text)

    def boom_locked(ctx, ns):
        raise CliError("E_LIB_LOCKED", "被占用", {"who": "test"})

    code, out_text, _ = inproc(["__locked__"], {"__locked__": boom_locked})
    error = json.loads(out_text)["error"]
    check("E_LIB_LOCKED → 退出码 14 且 retryable",
          code == 14 and error["code"] == "E_LIB_LOCKED"
          and error["retryable"] is True and error["details"] == {"who": "test"})

    def boom_internal(ctx, ns):
        raise RuntimeError("boom")

    code, out_text, err_text = inproc(["__boom__"], {"__boom__": boom_internal})
    envelope = json.loads(out_text)
    check("未预期异常 → E_INTERNAL / 退出码 20",
          code == 20 and envelope["ok"] is False
          and envelope["error"]["code"] == "E_INTERNAL")
    check("traceback 只落 stderr",
          "Traceback" in err_text and "Traceback" not in out_text)

    def boom_interrupt(ctx, ns):
        raise KeyboardInterrupt

    code, out_text, _ = inproc(["__int__"], {"__int__": boom_interrupt})
    check("Ctrl+C → E_INTERRUPTED / 退出码 130",
          code == 130
          and json.loads(out_text)["error"]["code"] == "E_INTERRUPTED")


# ---------------------------------------------------------------- §7 输出形态
def t_output_shapes(env, tmp):
    print("\n[§7] --pretty / --format text / --out / --log-file / --quiet")
    proc = run_cli(["--pretty", "version"], env=env)
    check("--pretty 多行且可解析",
          proc.returncode == 0 and "\n" in proc.stdout.strip()
          and json.loads(proc.stdout)["ok"] is True)

    proc = run_cli(["--format", "text", "version"], env=env)
    check("--format text 人类可读且退出码 0",
          proc.returncode == 0 and "[version] OK" in proc.stdout
          and "app_version" in proc.stdout)

    out_file = tmp / "envelope.json"
    proc = run_cli(["--out", str(out_file), "version"], env=env)
    envelope = json.loads(proc.stdout)
    meta_out = envelope["meta"].get("out") or {}
    check("--out 写文件且 meta.out 指向它",
          out_file.is_file()
          and Path(meta_out.get("path", "")) == out_file.resolve(),
          str(meta_out))
    payload = out_file.read_bytes()
    check("meta.out 的 size / sha256 与文件一致",
          meta_out.get("size") == len(payload)
          and meta_out.get("sha256") == hashlib.sha256(payload).hexdigest())
    check("--out 文件内容是完整 envelope",
          json.loads(payload.decode("utf-8"))["command"] == "version")

    log_file = tmp / "cli.log"
    proc = run_cli(["--log-file", str(log_file), "doctor", "--dir", str(tmp)],
                   env=env)
    check("--log-file 落诊断日志",
          proc.returncode == 0 and log_file.is_file()
          and "doctor:" in log_file.read_text(encoding="utf-8"))
    check("默认 stderr 有 INFO 进度", "command=doctor" in proc.stderr)

    proc = run_cli(["--quiet", "doctor", "--dir", str(tmp)], env=env)
    envelope = json.loads(proc.stdout)
    check("--quiet 抑制 stderr 进度但保留 envelope warnings",
          proc.returncode == 0 and LOG_LINE.search(proc.stderr) is None
          and envelope["ok"] is True and bool(envelope["warnings"]))


# ---------------------------------------------------------------- §8 doctor 只读
def t_doctor_readonly(env, tmp):
    print("\n[§8] doctor 只读与检查项（AC-P0-3）")
    from core.library_db import DB_DIR_NAME, LibraryDB

    lib = tmp / "lib"
    lib.mkdir()
    (lib / "a.mp3").write_bytes(b"fake-audio")
    db = LibraryDB(str(lib))
    db.open()
    db.close()

    state_dir = lib / DB_DIR_NAME

    def snapshot():
        return {item.name: (item.stat().st_size, item.stat().st_mtime_ns)
                for item in sorted(state_dir.iterdir()) if item.is_file()}

    before = snapshot()
    proc = run_cli(["doctor", "--dir", str(lib)], env=env)
    after = snapshot()
    check("doctor 退出码 0", proc.returncode == 0,
          f"exit={proc.returncode} stderr={proc.stderr[:200]}")
    check("doctor 不新增 / 不改写状态库文件", before == after,
          f"before={before} after={after}")

    data = parse_envelope(proc.stdout)["data"]
    by_id = {item["id"]: item for item in data["checks"]}
    expected = {"ffmpeg", "ffprobe", "config_dir", "portable", "library_root",
                "permissions", "state_db", "lock", "ai_config"}
    check("检查项覆盖 ffmpeg/ffprobe/config_dir/portable/曲库/权限/状态库/锁/ai_config",
          expected <= set(by_id), str(sorted(by_id)))
    check("state_db 报 ok、schema=6、integrity=ok",
          by_id["state_db"]["status"] == "ok"
          and by_id["state_db"]["schema_version"] == 6
          and by_id["state_db"]["integrity"] == "ok"
          and by_id["state_db"]["tracks"] == 0,
          str(by_id.get("state_db")))
    check("state_db 用 immutable 打开且无滞后风险",
          by_id["state_db"]["open_mode"] == "immutable"
          and by_id["state_db"]["stale_risk"] is False,
          str({key: by_id["state_db"].get(key)
               for key in ("open_mode", "stale_risk", "wal_present")}))
    check("permissions 报可读可写与磁盘余量",
          by_id["permissions"]["readable"] is True
          and by_id["permissions"]["writable"] is True
          and by_id["permissions"]["disk_free_bytes"] > 0)
    check("lock 已接线（DEP-03）：非破坏性探测报未占用",
          by_id["lock"]["status"] in ("absent", "free")
          and by_id["lock"].get("locked") is False
          and by_id["lock"].get("writes_blocked") is False,
          str(by_id.get("lock")))
    check("ffmpeg / ffprobe 报绝对路径",
          all(Path(by_id[name]["path"]).is_absolute()
              for name in ("ffmpeg", "ffprobe")))
    check("ffmpeg 状态为 ok 时路径真实存在",
          all(by_id[name]["status"] != "ok"
              or Path(by_id[name]["path"]).is_file()
              for name in ("ffmpeg", "ffprobe")))
    check("doctor 声明只读并给 healthy / summary",
          data["read_only"] is True and isinstance(data["healthy"], bool)
          and data["summary"]["total"] == len(data["checks"]))
    check("root 是绝对路径", Path(data["root"]).is_absolute())

    plain = tmp / "plain"
    plain.mkdir()
    proc = run_cli(["doctor", "--dir", str(plain)], env=env)
    envelope = parse_envelope(proc.stdout)
    by_id = {item["id"]: item for item in envelope["data"]["checks"]}
    check("未扫描曲库：state_db=missing、退出码 0 且有 warning",
          proc.returncode == 0 and envelope["ok"] is True
          and by_id["state_db"]["status"] == "missing"
          and any("状态库不存在" in warn for warn in envelope["warnings"]),
          str(envelope["warnings"]))
    check("未扫描曲库不创建 .soniccheck", not (plain / DB_DIR_NAME).exists())

    proc = run_cli(["doctor"], env=env)
    envelope = parse_envelope(proc.stdout)
    ids = [item["id"] for item in envelope["data"]["checks"]]
    check("省略 --dir：只做环境检查并给 warning",
          proc.returncode == 0 and envelope["data"]["root"] is None
          and "library_root" not in ids
          and any("--dir" in warn for warn in envelope["warnings"]),
          str(ids))

    missing_cfg = tmp / "cfg_absent"
    proc = run_cli(["doctor"],
                   env={"SONICCHECK_CONFIG_DIR": str(missing_cfg)})
    envelope = parse_envelope(proc.stdout)
    by_id = {item["id"]: item for item in envelope["data"]["checks"]}
    check("配置目录不存在但可创建：absent / ok / creatable 且不创建目录",
          proc.returncode == 0
          and by_id["config_dir"]["status"] == "absent"
          and by_id["config_dir"]["ok"] is True
          and by_id["config_dir"]["creatable"] is True
          and not missing_cfg.exists()
          and any("配置目录尚不存在" in warn for warn in envelope["warnings"]),
          str(by_id.get("config_dir")))


# ---------------------------------------------------------------- §9 入口与打包
def t_entry_and_spec(env):
    print("\n[§9] 入口等价与打包脚本")
    a = run_cli(["version"], env=env)
    b = run_cli(["version"], env=env, module=False)
    ea, eb = json.loads(a.stdout), json.loads(b.stdout)
    check("python -m cli 与 cli_main.py 等价",
          a.returncode == b.returncode == 0 and ea["data"] == eb["data"]
          and ea["command"] == eb["command"] == "version")

    spec = ROOT / "SonicCheckCLI.spec"
    text = spec.read_text(encoding="utf-8") if spec.is_file() else ""
    check("SonicCheckCLI.spec 存在、入口 cli_main.py、console=True",
          "'cli_main.py'" in text and "console=True" in text)
    check("spec 为 onedir 且 excludes tests",
          "excludes=['tests']" in text and "COLLECT(" in text)
    gui_spec = ROOT / "SonicCheck.spec"
    gui_text = gui_spec.read_text(encoding="utf-8") if gui_spec.is_file() else ""
    check("GUI 的 SonicCheck.spec 未被改动（console=False）",
          "console=False" in gui_text)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="soniccheck_cli_p0_"))
    cfg = tmp / "cfg"
    cfg.mkdir()
    env = {"SONICCHECK_CONFIG_DIR": str(cfg)}
    try:
        t_import_audit()
        t_envelope_contract(env, tmp)
        t_version_single_source(env)
        t_capabilities_content(env)
        t_error_paths(env, tmp)
        t_stdout_isolation()
        t_output_shapes(env, tmp)
        t_doctor_readonly(env, tmp)
        t_entry_and_spec(env)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
