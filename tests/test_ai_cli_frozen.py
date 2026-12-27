#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AC-P0-4：冻结目录子进程必须能捕获完整 stdout JSON（DEP-05）。

- exe 不存在时跳过（打印 SKIP、退出码 0），不阻塞 tests/run_all.py；
- exe 存在时严格校验：从**其它工作目录**调用 ``SonicCheckCLI.exe``，
  stdout 可完整解析为单个 JSON 对象、退出码 0、``ok:true``；
  stderr 允许有诊断日志，stdout 不得含日志行；
- 顺带校验冻结包里的 app_version 与源码单源一致（兜底常量没漂）；
- Phase 3 追加：capabilities 十八命令 + ``planned`` 清空 + 写命令面声明，
  并用**源解释器**造一个已扫描曲库，让冻结 exe 走完
  ``plan rename → plans → show-plan → apply（缺 --confirm 零写入）→
  apply --confirm → undo --dry-run → undo --confirm → plan organize →
  cancel-plan → plan dedupe`` 的写命令冒烟（不需要 ffmpeg）。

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


def parse(proc):
    """→ (stdout 是否单个 JSON, envelope, stdout 文本)。"""
    text = proc.stdout.decode("utf-8", "replace")
    try:
        return True, json.loads(proc.stdout.decode("utf-8")), text
    except Exception:  # noqa: BLE001
        return False, None, text


def biz_names(lib: Path):
    """曲库业务文件相对路径（排除 .soniccheck），正斜杠归一。"""
    return sorted(str(p.relative_to(lib)).replace("\\", "/")
                  for p in lib.rglob("*")
                  if p.is_file()
                  and ".soniccheck" not in p.relative_to(lib).parts)


def enable_portable(cfg: Path, ini_text: str) -> None:
    """在隔离配置目录里启用便携模式，让设置来源确定（不读真实注册表）。"""
    usb = cfg.parent / f"{cfg.name}_usb"
    cfg_dir = usb / ".soniccheck" / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "portable.json").write_text(
        json.dumps({"version": 1, "root": str(usb)}, ensure_ascii=False),
        encoding="utf-8")
    (cfg_dir / "settings.ini").write_text(ini_text, encoding="utf-8")
    (cfg / "portable_root.txt").write_text(str(usb), encoding="utf-8")


def build_scanned_lib(lib: Path) -> None:
    """源解释器造「已扫描」曲库：写文件 + 状态库行（不依赖 ffmpeg）。"""
    from core.library_db import LibraryDB, to_rel
    lib.mkdir(parents=True, exist_ok=True)
    specs = [("a.flac", False, 128), ("sub/b.flac", True, 256)]
    for rel, _is_fake, size in specs:
        path = lib / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
    db = LibraryDB(str(lib)).open()
    try:
        for rel, is_fake, _size in specs:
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
        check("冻结包 capabilities 列出十八个命令",
              names == ["capabilities", "version", "doctor", "scan", "query",
                        "report", "duplicates", "receipts", "advise",
                        "verify", "sentinel", "export", "plan", "plans",
                        "show-plan", "apply", "undo", "cancel-plan"],
              str(names))
        by_name = {item["name"]: item for item in data["commands"]}
        check("冻结包 planned 已清空 + 写命令面声明",
              data.get("planned") == []
              and by_name["plan"]["writes_plan_file"] is True
              and by_name["plan"]["writes_files"] is False
              and by_name["apply"]["writes_files"] is True
              and by_name["apply"]["writes_state_db"] is True
              and by_name["undo"]["writes_state_db"] is True
              and by_name["cancel-plan"]["writes_plan_file"] is True
              and by_name["plans"]["read_only"] is True
              and by_name["show-plan"]["read_only"] is True,
              str(data.get("planned")))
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

        # ---------------- Phase 3 写命令冻结冒烟 ----------------
        wcfg = tmp / "wcfg"
        wcfg.mkdir()
        enable_portable(wcfg, "[settings]\nsafe=false\n")
        wenv = {"SONICCHECK_CONFIG_DIR": str(wcfg)}
        wlib = tmp / "wlib"
        build_scanned_lib(wlib)
        names_before = biz_names(wlib)

        proc = run(["plan", "rename", str(wlib), "--redact-paths"], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        pdata = (envelope or {}).get("data") or {}
        plan_id = pdata.get("plan_id")
        digest = pdata.get("plan_digest")
        check("冻结 plan rename：exit 0 / 落计划 / 脱敏 / 无日志污染",
              proc.returncode == 0 and ok_json
              and (envelope or {}).get("ok") is True
              and pdata.get("saved") is True and bool(plan_id)
              and pdata.get("root") == "<ROOT>"
              and pdata.get("total") == 2
              and LOG_LINE.search(text) is None,
              f"exit={proc.returncode} stdout={text[:300]!r} "
              f"stderr={proc.stderr[:200]!r}")
        check("冻结 plan rename 只写计划文件",
              biz_names(wlib) == names_before
              and (wlib / ".soniccheck" / "ai" / "plans"
                   / f"{plan_id}.json").is_file(),
              str(biz_names(wlib)))
        expected = sorted(str(it["dst_rel"]).replace("\\", "/")
                          for it in pdata.get("items") or [])

        proc = run(["plans", str(wlib)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        ldata = (envelope or {}).get("data") or {}
        check("冻结 plans：exit 0 / 列出 created 计划",
              proc.returncode == 0 and ok_json and ldata.get("count") == 1
              and (ldata.get("plans") or [{}])[0].get("plan_id") == plan_id
              and (ldata.get("plans") or [{}])[0].get("state") == "created",
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["show-plan", str(wlib), str(plan_id)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        sdata = (envelope or {}).get("data") or {}
        check("冻结 show-plan：摘要一致 / 2 条目",
              proc.returncode == 0 and ok_json
              and sdata.get("plan_digest") == digest
              and sdata.get("total") == 2 and sdata.get("state") == "created",
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["apply", str(wlib), str(plan_id)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        err = (envelope or {}).get("error") or {}
        check("冻结 apply 缺 --confirm：exit 11 / 零写入",
              proc.returncode == 11 and ok_json
              and (envelope or {}).get("ok") is False
              and err.get("code") == "E_CONFIRM_REQUIRED"
              and (envelope or {}).get("data") is None
              and biz_names(wlib) == names_before,
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["apply", str(wlib), str(plan_id), "--confirm",
                    "--expect-digest", str(digest)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        adata = (envelope or {}).get("data") or {}
        batch_id = int(adata.get("batch_id") or 0)
        check("冻结 apply --confirm：exit 0 / 记账 / 落盘",
              proc.returncode == 0 and ok_json
              and (envelope or {}).get("ok") is True
              and adata.get("applied") == 2 and adata.get("failed") == 0
              and adata.get("journal_action") == "rename"
              and batch_id >= 1 and biz_names(wlib) == expected,
              f"exit={proc.returncode} stdout={text[:300]!r} "
              f"names={biz_names(wlib)}")

        proc = run(["undo", str(wlib), str(batch_id), "--dry-run"], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        udata = (envelope or {}).get("data") or {}
        check("冻结 undo --dry-run：exit 0 / 只读预览",
              proc.returncode == 0 and ok_json and udata.get("dry_run") is True
              and len(udata.get("will_undo") or []) == 2
              and biz_names(wlib) == expected,
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["undo", str(wlib), str(batch_id), "--confirm"], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        udata = (envelope or {}).get("data") or {}
        check("冻结 undo --confirm：exit 0 / 文件复原",
              proc.returncode == 0 and ok_json and udata.get("ok") == 2
              and udata.get("failed") == 0
              and biz_names(wlib) == names_before,
              f"exit={proc.returncode} stdout={text[:200]!r} "
              f"names={biz_names(wlib)}")

        proc = run(["plan", "organize", str(wlib)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        odata = (envelope or {}).get("data") or {}
        oplan = odata.get("plan_id")
        check("冻结 plan organize：exit 0 / 落计划",
              proc.returncode == 0 and ok_json and odata.get("saved") is True
              and bool(oplan) and biz_names(wlib) == names_before,
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["cancel-plan", str(wlib), str(oplan)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        cdata = (envelope or {}).get("data") or {}
        check("冻结 cancel-plan：exit 0 / state=cancelled",
              proc.returncode == 0 and ok_json
              and cdata.get("state") == "cancelled",
              f"exit={proc.returncode} stdout={text[:200]!r}")

        proc = run(["plan", "dedupe", str(wlib)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        err = (envelope or {}).get("error") or {}
        check("冻结 plan dedupe：exit 2 / E_NOT_IMPLEMENTED",
              proc.returncode == 2 and ok_json
              and err.get("code") == "E_NOT_IMPLEMENTED",
              f"exit={proc.returncode} stdout={text[:200]!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
