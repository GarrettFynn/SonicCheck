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
  cancel-plan → plan dedupe`` 的写命令冒烟（不需要 ffmpeg）；
- v3.2.1 BL-005 追加：冻结 exe 的 ``plan dedupe``（空组 → 重复组 →
  apply → undo）与 ``plan tag-write``（需本机 ffmpeg 合成 flac；
  找不到 ffmpeg 时打印跳过说明）链路。

打包命令：``python -m PyInstaller --noconfirm SonicCheckCLI.spec``
"""

import hashlib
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


def build_dup_lib(lib: Path) -> None:
    """源解释器造含 1 个重复组的曲库（同歌名/歌手，评分 95 vs 80 → 保留 95）。"""
    from core.library_db import LibraryDB, to_rel
    lib.mkdir(parents=True, exist_ok=True)
    specs = [("晴天.flac", "晴天", "周杰伦", 120, 95.0),
             ("晴天 (1).flac", "晴天", "周杰伦", 120, 80.0),
             ("稻香.flac", "稻香", "周杰伦", 60, 90.0)]
    db = LibraryDB(str(lib)).open()
    try:
        for rel, title, artist, size, score in specs:
            path = lib / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x" * size)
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
                  and envelope.get("schema_version") == "1.2",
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
        plan_subs = {s.get("name"): s.get("implemented")
                     for s in by_name["plan"].get("subcommands") or []}
        check("冻结包 BL-005：plan dedupe / tag-write 已声明为已实现、未实现清单清空",
              data.get("planned_subcommands") == {}
              and plan_subs.get("dedupe") is True
              and plan_subs.get("tag-write") is True
              and (data.get("write_operations") or {}).get("not_implemented") == []
              and "dedupe" in ((data.get("write_operations") or {}).get("available") or [])
              and "tag-write" in ((data.get("write_operations") or {}).get("available") or []),
              f"planned_subcommands={data.get('planned_subcommands')} subs={plan_subs}")
        exp_params = {p.get("name"): p
                      for p in by_name["export"].get("params") or []}
        q_params = {p.get("name"): p
                    for p in by_name["query"].get("params") or []}
        check("冻结包 BL-008：export 声明 --verdict-csv / query 声明 --verdict-group",
              (exp_params.get("--verdict-csv") or {}).get("choices")
              == ["legacy", "six"]
              and (exp_params.get("--verdict-csv") or {}).get("default")
              == "legacy"
              and (q_params.get("--verdict-group") or {}).get("choices")
              == ["true_side", "fake_side"]
              and "verdict_groups" in (data.get("conventions") or {}),
              f"export={exp_params.get('--verdict-csv')} "
              f"query={q_params.get('--verdict-group')}")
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

        six_lib = tmp / "six_lib"
        if str(ROOT / "tests") not in sys.path:
            sys.path.insert(0, str(ROOT / "tests"))
        from golden_verdict_fixture import build_library as build_six_lib
        build_six_lib(six_lib)
        frozen_six = tmp / "frozen_six.csv"
        proc = run(["export", str(six_lib), "--format", "csv", "--out",
                    str(frozen_six), "--verdict-csv", "six"], tmp, wenv)
        ok_json, six_env, _text = parse(proc)
        six_ok = False
        six_n = 0
        try:
            import csv as _csv
            import io as _io
            with open(frozen_six, newline="", encoding="utf-8-sig") as _f:
                _rd = _csv.DictReader(_f)
                six_cols = list(_rd.fieldnames or [])
                six_rows = list(_rd)
            six_n = len(six_rows)
            six_ok = (
                proc.returncode == 0 and ok_json
                and (six_env or {}).get("ok") is True
                and six_cols == [
                    "文件名", "格式", "编码", "采样率", "位深度", "比特率_kb",
                    "截止_40dB", "截止_60dB", "截止_80dB", "动态范围_dB",
                    "立体声相关", "假无损", "假无损原因", "疑似升频", "综合评分",
                    "完整路径", "DRM/建议获取渠道",
                    "verdict_key", "verdict_label", "verdict_group"]
                and six_n >= 1
                and all(r.get("verdict_key") and r.get("verdict_label")
                        for r in six_rows)
                and all(r.get("verdict_group") in ("", "true_side", "fake_side")
                        for r in six_rows))
        except Exception:  # noqa: BLE001
            six_ok = False
        check("冻结 export --verdict-csv six：20 列 + 追加三列有值 / group 合法",
              six_ok, f"exit={proc.returncode} rows={six_n}")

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

        # ---------------- BL-005（v3.2.1）：dedupe / tag-write 冻结链路 ----------------
        proc = run(["plan", "dedupe", str(wlib)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        ddata = (envelope or {}).get("data") or {}
        check("冻结 plan dedupe（无重复组）：exit 0 / 空计划 / 不落计划文件",
              proc.returncode == 0 and ok_json
              and (envelope or {}).get("ok") is True
              and ddata.get("kind") == "dedupe"
              and ddata.get("saved") is False and ddata.get("plan_id") is None
              and (ddata.get("stats") or {}).get("groups_total") == 0
              and biz_names(wlib) == names_before
              and LOG_LINE.search(text) is None,
              f"exit={proc.returncode} stdout={text[:300]!r} "
              f"stderr={proc.stderr[:200]!r}")

        dlib = tmp / "dlib"
        build_dup_lib(dlib)
        dnames_before = biz_names(dlib)
        proc = run(["plan", "dedupe", str(dlib)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        ddata = (envelope or {}).get("data") or {}
        dplan, ddigest = ddata.get("plan_id"), ddata.get("plan_digest")
        ditems = ddata.get("items") or []
        check("冻结 plan dedupe：exit 0 / 只清非保留项 / dst 在 _待清除/",
              proc.returncode == 0 and ok_json and ddata.get("saved") is True
              and bool(dplan) and len(ditems) == 1
              and str(ditems[0].get("src_rel")).replace("\\", "/") == "晴天 (1).flac"
              and str(ditems[0].get("dst_rel")).replace("\\", "/") == "_待清除/晴天 (1).flac"
              and biz_names(dlib) == dnames_before
              and LOG_LINE.search(text) is None,
              f"exit={proc.returncode} stdout={text[:300]!r}")

        proc = run(["apply", str(dlib), str(dplan), "--confirm",
                    "--expect-digest", str(ddigest)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        adata = (envelope or {}).get("data") or {}
        dbatch = int(adata.get("batch_id") or 0)
        check("冻结 apply dedupe：exit 0 / move / 文件落 _待清除/ + 还原清单",
              proc.returncode == 0 and ok_json and adata.get("applied") == 1
              and adata.get("failed") == 0
              and adata.get("journal_action") == "move"
              and adata.get("reversible") is True and dbatch >= 1
              and (dlib / "_待清除" / "晴天 (1).flac").is_file()
              and not (dlib / "晴天 (1).flac").exists()
              and (dlib / "晴天.flac").is_file()
              and (dlib / "_待清除" / ".restore_map.json").is_file(),
              f"exit={proc.returncode} stdout={text[:300]!r} names={biz_names(dlib)}")

        proc = run(["receipts", str(dlib), "--batch-id", str(dbatch)], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        rb = ((envelope or {}).get("data") or {}).get("batch") or {}
        check("冻结 receipts dedupe：批次 kind=dedupe / 标签「去重清除」",
              proc.returncode == 0 and ok_json
              and rb.get("kind") == "dedupe"
              and rb.get("kind_label") == "去重清除",
              f"exit={proc.returncode} stdout={text[:300]!r}")

        proc = run(["undo", str(dlib), str(dbatch), "--confirm"], tmp, wenv)
        ok_json, envelope, text = parse(proc)
        udata = (envelope or {}).get("data") or {}
        # 还原清单 `_待清除/.restore_map.json` 是持久记账：undo 不回删（死条目由
        # GUI「还原清除」打开时 build_restore_plan 自动清理），故对比时排除它
        dnames_after = [n for n in biz_names(dlib)
                        if n != "_待清除/.restore_map.json"]
        check("冻结 undo dedupe：文件移回原位",
              proc.returncode == 0 and ok_json and udata.get("ok") == 1
              and udata.get("failed") == 0
              and (dlib / "晴天 (1).flac").is_file()
              and not (dlib / "_待清除" / "晴天 (1).flac").exists()
              and dnames_after == dnames_before,
              f"exit={proc.returncode} stdout={text[:200]!r} names={biz_names(dlib)}")

        # ---------------- tag-write（需本机 ffmpeg 合成 flac；找不到就跳过） ----------------
        from core.ffmpeg_locator import find_ffmpeg
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            print("  - 未找到 ffmpeg，跳过冻结 tag-write 链路")
        else:
            tlib = tmp / "tlib"
            tlib.mkdir()
            song = tlib / "song.flac"
            mk = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f",
                 "lavfi", "-i",
                 "anoisesrc=color=pink:duration=0.8:sample_rate=44100:amplitude=0.2",
                 "-c:a", "flac", "-metadata", "title=旧歌名",
                 "-metadata", "artist=旧歌手", "-metadata", "album=旧专辑",
                 str(song)],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
            if mk.returncode != 0 or not song.is_file():
                print(f"  - 生成样本失败，跳过冻结 tag-write 链路：{mk.stderr[:120]}")
            else:
                from core.tag_writer import read_tags
                edits = tmp / "t_edits.json"
                edits.write_text(json.dumps(
                    {"song.flac": {"title": "晴天"}}, ensure_ascii=False),
                    encoding="utf-8")
                sha0 = hashlib.sha256(song.read_bytes()).hexdigest()
                proc = run(["plan", "tag-write", str(tlib), "--edits-json",
                            str(edits)], tmp, wenv)
                ok_json, envelope, text = parse(proc)
                tdata = (envelope or {}).get("data") or {}
                tplan, tdigest = tdata.get("plan_id"), tdata.get("plan_digest")
                titems = tdata.get("items") or []
                ted = (tdata.get("params") or {}).get("edits") or {}
                tkey = next(iter(ted), "")
                check("冻结 plan tag-write：exit 0 / 原地改写 / 省略字段保持原值 / 音频未动",
                      proc.returncode == 0 and ok_json
                      and tdata.get("kind") == "tag-write"
                      and tdata.get("saved") is True and len(titems) == 1
                      and str(titems[0].get("src_rel")).replace("\\", "/") == "song.flac"
                      and str(titems[0].get("dst_rel")).replace("\\", "/") == "song.flac"
                      and ted.get(tkey, {}).get("title") == "晴天"
                      and ted.get(tkey, {}).get("artist") == "旧歌手"
                      and ted.get(tkey, {}).get("album") == "旧专辑"
                      and hashlib.sha256(song.read_bytes()).hexdigest() == sha0
                      and LOG_LINE.search(text) is None,
                      f"exit={proc.returncode} stdout={text[:300]!r} edits={str(ted)[:160]}")

                proc = run(["apply", str(tlib), str(tplan), "--confirm",
                            "--expect-digest", str(tdigest)], tmp, wenv)
                ok_json, envelope, text = parse(proc)
                tapply = (envelope or {}).get("data") or {}
                tbatch = int(tapply.get("batch_id") or 0)
                tags = read_tags(str(song))
                check("冻结 apply tag-write：exit 0 / tag_write / 标签写入文件",
                      proc.returncode == 0 and ok_json
                      and tapply.get("applied") == 1 and tapply.get("failed") == 0
                      and tapply.get("journal_action") == "tag_write"
                      and tapply.get("reversible") is True and tbatch >= 1
                      and tags.get("title") == "晴天"
                      and tags.get("artist") == "旧歌手"
                      and tags.get("album") == "旧专辑",
                      f"exit={proc.returncode} stdout={text[:300]!r} tags={tags}")

                proc = run(["undo", str(tlib), str(tbatch), "--confirm"], tmp, wenv)
                ok_json, envelope, text = parse(proc)
                tundo = (envelope or {}).get("data") or {}
                tags2 = read_tags(str(song))
                check("冻结 undo tag-write：标签从备份复原",
                      proc.returncode == 0 and ok_json and tundo.get("ok") == 1
                      and tundo.get("failed") == 0
                      and tags2.get("title") == "旧歌名"
                      and tags2.get("artist") == "旧歌手"
                      and tags2.get("album") == "旧专辑",
                      f"exit={proc.returncode} stdout={text[:200]!r} tags={tags2}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
