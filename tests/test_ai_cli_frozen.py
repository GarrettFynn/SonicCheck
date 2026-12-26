#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AC-P0-4：冻结目录子进程必须能捕获完整 stdout JSON（DEP-05）。

- exe 不存在时跳过（打印 SKIP、退出码 0），不阻塞 tests/run_all.py；
- exe 存在时严格校验：从**其它工作目录**调用 ``SonicCheckCLI.exe``，
  stdout 可完整解析为单个 JSON 对象、退出码 0、``ok:true``；
  stderr 允许有诊断日志，stdout 不得含日志行；
- 顺带校验冻结包里的 app_version 与源码单源一致（兜底常量没漂）。

打包命令：``python -m PyInstaller --noconfirm SonicCheckCLI.spec``
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EXE = ROOT / "dist" / "SonicCheckCLI" / "SonicCheckCLI.exe"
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


def run(args, cwd, env):
    child_env = dict(os.environ)
    child_env.setdefault("PYTHONIOENCODING", "utf-8")
    child_env.update(env)
    return subprocess.run([str(EXE), *args], cwd=str(cwd), env=child_env,
                          capture_output=True, timeout=180)


def main() -> int:
    if not EXE.is_file():
        print(f"SKIP：未找到冻结产物 {EXE}（先跑 PyInstaller 打包）")
        return 0

    print(f"[AC-P0-4] 冻结产物：{EXE}")
    from cli.runtime import resolve_app_version

    tmp = Path(tempfile.mkdtemp(prefix="soniccheck_cli_frozen_"))
    cfg = tmp / "cfg"
    cfg.mkdir()
    lib = tmp / "lib"
    lib.mkdir()
    env = {"SONICCHECK_CONFIG_DIR": str(cfg)}
    try:
        for args, command in ((["capabilities"], "capabilities"),
                              (["version"], "version"),
                              (["doctor", "--dir", str(lib)], "doctor")):
            proc = run(args, tmp, env)  # cwd 故意不是项目根
            check(f"冻结 {command} 退出码 0", proc.returncode == 0,
                  f"exit={proc.returncode} stderr={proc.stderr[:300]!r}")
            try:
                envelope = json.loads(proc.stdout.decode("utf-8"))
            except Exception as exc:  # noqa: BLE001
                check(f"冻结 {command} stdout 可完整解析为单个 JSON", False,
                      f"{type(exc).__name__}: {exc} stdout={proc.stdout[:300]!r}")
                continue
            check(f"冻结 {command} stdout 可完整解析为单个 JSON", True)
            check(f"冻结 {command} ok:true 且 command 正确",
                  envelope.get("ok") is True
                  and envelope.get("command") == command
                  and envelope.get("schema_version") == "1.0",
                  str({k: envelope.get(k) for k in ("ok", "command")}))
            check(f"冻结 {command} stdout 无日志行污染",
                  LOG_LINE.search(proc.stdout.decode("utf-8", "replace")) is None)

        proc = run(["version"], tmp, env)
        data = json.loads(proc.stdout.decode("utf-8"))["data"]
        check("冻结包 app_version 与源码单源一致",
              data["app_version"] == resolve_app_version(),
              f"{data['app_version']} != {resolve_app_version()}")
        check("冻结包 engine/schema 版本不变",
              data["engine_version"] == 1 and data["schema_version"] == 6)

        proc = run(["capabilities"], tmp, env)
        data = json.loads(proc.stdout.decode("utf-8"))["data"]
        names = [item["name"] for item in data["commands"]]
        check("冻结包 capabilities 列出十二个命令",
              names == ["capabilities", "version", "doctor", "scan", "query",
                        "report", "duplicates", "receipts", "advise",
                        "verify", "sentinel", "export"], str(names))
        for command in ("duplicates", "receipts", "advise"):
            proc = run([command, str(lib), "--redact-paths"], tmp, env)
            ok_json = False
            envelope = None
            try:
                envelope = json.loads(proc.stdout.decode("utf-8"))
                ok_json = True
            except Exception:  # noqa: BLE001
                pass
            data = (envelope or {}).get("data") or {}
            check(f"冻结 {command} 未扫描库只读返回空结果 + 脱敏",
                  proc.returncode == 0 and ok_json and envelope.get("ok") is True
                  and data.get("has_db") is False and data.get("root") == "<ROOT>"
                  and "\\" not in str(data.get("root"))
                  and LOG_LINE.search(proc.stdout.decode("utf-8", "replace")) is None,
                  f"exit={proc.returncode} stdout={proc.stdout[:200]!r} "
                  f"stderr={proc.stderr[:200]!r}")
            check(f"冻结 {command} 不创建 .soniccheck",
                  not (lib / ".soniccheck").exists())

        # Phase 2B 只读余项：verify（空清单）/ sentinel dry-run / export 空库错误
        manifest = tmp / "manifest.json"
        manifest.write_text(json.dumps(
            {"format_version": 1, "files": [], "file_count": 0,
             "total_bytes": 0, "generated_at": "2026-12-27T00:00:00+08:00",
             "tool_version": "test"}, ensure_ascii=False), encoding="utf-8")
        proc = run(["verify", str(lib), "--manifest", str(manifest),
                    "--redact-paths"], tmp, env)
        ok_json = False
        envelope = None
        try:
            envelope = json.loads(proc.stdout.decode("utf-8"))
            ok_json = True
        except Exception:  # noqa: BLE001
            pass
        data = (envelope or {}).get("data") or {}
        check("冻结 verify 空清单对空库：exit 0 / ok true / checked 0 / 脱敏",
              proc.returncode == 0 and ok_json and envelope.get("ok") is True
              and data.get("schema") == "cli.verify/1.0"
              and data.get("ok") is True and data.get("checked") == 0
              and data.get("root") == "<ROOT>"
              and data.get("counts", {}).get("missing") == 0
              and LOG_LINE.search(proc.stdout.decode("utf-8", "replace")) is None,
              f"exit={proc.returncode} stdout={proc.stdout[:300]!r} "
              f"stderr={proc.stderr[:200]!r}")

        proc = run(["sentinel", str(lib), "--redact-paths"], tmp, env)
        ok_json = False
        envelope = None
        try:
            envelope = json.loads(proc.stdout.decode("utf-8"))
            ok_json = True
        except Exception:  # noqa: BLE001
            pass
        data = (envelope or {}).get("data") or {}
        check("冻结 sentinel dry-run 空库：exit 0 / has_db false / 脱敏",
              proc.returncode == 0 and ok_json and envelope.get("ok") is True
              and data.get("schema") == "cli.sentinel/1.0"
              and data.get("mode") == "dry_run" and data.get("dry_run") is True
              and data.get("has_db") is False and data.get("root") == "<ROOT>"
              and data.get("new_count") == 0
              and any("尚未扫描" in w for w in envelope.get("warnings") or [])
              and LOG_LINE.search(proc.stdout.decode("utf-8", "replace")) is None,
              f"exit={proc.returncode} stdout={proc.stdout[:300]!r} "
              f"stderr={proc.stderr[:200]!r}")

        out_csv = tmp / "frozen_export.csv"
        proc = run(["export", str(lib), "--format", "csv", "--out", str(out_csv),
                    "--redact-paths"], tmp, env)
        ok_json = False
        envelope = None
        try:
            envelope = json.loads(proc.stdout.decode("utf-8"))
            ok_json = True
        except Exception:  # noqa: BLE001
            pass
        err = (envelope or {}).get("error") or {}
        check("冻结 export 空库：exit 3 / E_NOTHING_TO_EXPORT / 不写 --out",
              proc.returncode == 3 and ok_json and envelope.get("ok") is False
              and err.get("code") == "E_NOTHING_TO_EXPORT"
              and envelope.get("data") is None
              and (err.get("details") or {}).get("root") == "<ROOT>"
              and not out_csv.exists(),
              f"exit={proc.returncode} stdout={proc.stdout[:300]!r} "
              f"stderr={proc.stderr[:200]!r}")
        check("冻结 verify / sentinel / export 不创建 .soniccheck",
              not (lib / ".soniccheck").exists())

        proc = run(["doctor", "--dir", str(lib)], tmp, env)
        data = json.loads(proc.stdout.decode("utf-8"))["data"]
        by_id = {item["id"]: item for item in data["checks"]}
        check("冻结包 doctor 报出 ffmpeg / 状态库 / 权限且只读",
              {"ffmpeg", "ffprobe", "state_db", "permissions"} <= set(by_id)
              and data["read_only"] is True, str(sorted(by_id)))
        check("冻结包 ffmpeg 状态为 ok 时路径真实存在",
              all(by_id[name]["status"] != "ok"
                  or Path(by_id[name]["path"]).is_file()
                  for name in ("ffmpeg", "ffprobe")),
                  str({name: by_id[name].get("path")
                       for name in ("ffmpeg", "ffprobe")}))
        check("冻结包 doctor 不创建 .soniccheck",
              not (lib / ".soniccheck").exists())
        bundled = sorted(p.name for p in (ROOT / "dist" / "SonicCheckCLI").rglob(
            "ffmpeg.exe")) + sorted(p.name for p in
            (ROOT / "dist" / "SonicCheckCLI").rglob("ffprobe.exe"))
        check("Q8：冻结 CLI 包不带 ffmpeg / ffprobe（改找同包 GUI 的）",
              not bundled, str(bundled[:4]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
