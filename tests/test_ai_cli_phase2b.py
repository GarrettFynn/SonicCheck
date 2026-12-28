#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.2.0 Phase 2B 只读余项验收测试（verify / sentinel / export）。

覆盖：

1. AC-P2B-1 verify 一致：exit 0 / schema cli.verify/1.0 / counts 全 0 /
   manifest 摘要 / 只读零修改 / 不建 .soniccheck；
2. AC-P2B-2 verify 不一致：exit 5 E_VERIFY_MISMATCH，details 结构化差异
   （missing / size_mismatch / hash_mismatch / extra 仅提示）、--limit 截断、
   一致但有 extra 时 exit 0 + warning；
3. AC-P2B-3 verify 错误：缺 --manifest（2）/ 清单不存在（13 E_PATH_NOT_FOUND）/
   .. 逃逸（13）/ 非法 JSON / 版本不符（13 E_MANIFEST_INVALID）；
4. AC-P2B-4 sentinel dry-run：只读零写入、未扫描库全列候选、新增文件列出；
   --write 写「新歌」标记 + 快照，音频零改动，再 dry-run 归零；
   写入失败 → 13 E_PATH_NOT_WRITABLE；
5. AC-P2B-5 export：csv / md / json / html 四格式 + 默认 json，原子写（无残留
   临时文件）、rows_exported / verdict_counts / meta.out，空库或未扫描 →
   E_NOTHING_TO_EXPORT（3）且不写 --out，缺 --out → 2，父目录不存在 → 13；
6. AC-P2B-6 capabilities：十八命令（Phase 3 六写命令落地后）、
   writes_state_db=["scan","sentinel","apply","undo"]、
   verify / sentinel / export 的 schema 与退出码；planned 已清空、
   plan 声明 rename / organize + 两个未实现子命令；
7. 只读红线：verify / export / sentinel(dry-run) 前后音频与状态库快照一致。

素材在临时目录合成，配置目录隔离；不触碰用户真实配置与真实曲库。
"""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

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


TMP_ROOT = Path(tempfile.mkdtemp(prefix="sc_phase2b_"))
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
    if not root.exists():
        return snap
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


def recipes(seconds=5):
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


def build_lib(base: Path, ffmpeg) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    for name, (src, extra) in recipes().items():
        make_audio(ffmpeg, base / name, src, extra)
    (base / "sub").mkdir()
    shutil.copy2(base / "01_true_lossless.flac",
                 base / "sub" / "01_true_lossless_copy.flac")
    make_audio(ffmpeg, base / "sine_a.flac",
               "sine=frequency=440:duration=5:sample_rate=48000",
               ["-c:a", "flac", "-sample_fmt", "s16"])
    (base / "locked.m4p").write_bytes(b"\x00\x00\x00\x18ftypM4P " + b"\x00" * 64)
    return base


def build_manifest_file(lib: Path, out_dir: Path) -> Path:
    from core.library_db import LibraryDB
    from core.manifest import build_manifest, write_manifest
    db = LibraryDB(str(lib)).open()
    try:
        manifest = build_manifest(db, str(lib), tool_version="test-2b")
    finally:
        db.close()
    return Path(write_manifest(manifest, str(out_dir / "manifest.json")))


def copy_media(src: Path, dst: Path, *, drop_drm: bool = True) -> Path:
    shutil.copytree(src, dst,
                    ignore=shutil.ignore_patterns(".soniccheck"))
    if drop_drm and (dst / "locked.m4p").exists():
        (dst / "locked.m4p").unlink()
    return dst


# ---------------------------------------------------------------- §1 verify 一致
def t_verify_ok(lib: Path, manifest_path: Path):
    print("\n[§1] AC-P2B-1 verify 一致（只读）")
    media = copy_media(lib, TMP_ROOT / "media_ok", drop_drm=True)
    before = snapshot(media)
    rc, env, proc = run_json(["verify", str(media),
                              "--manifest", str(manifest_path)])
    check("verify 一致：退出码 0 / ok=true", rc == 0 and env.get("ok") is True,
          f"exit={rc} err={env.get('error')}")
    data = env.get("data") or {}
    check("verify 一致：schema cli.verify/1.0 且字段齐全",
          data.get("schema") == "cli.verify/1.0"
          and {"root", "manifest", "ok", "checked", "total_bytes", "limit",
               "counts", "truncated", "missing", "extra", "size_mismatch",
               "hash_mismatch", "notes"} <= set(data), str(sorted(data)))
    check("verify 一致：checked=6 / counts 全 0 / ok true",
          data.get("checked") == 6 and data.get("ok") is True
          and data.get("counts") == {"missing": 0, "extra": 0,
                                     "size_mismatch": 0, "hash_mismatch": 0}
          and data.get("missing") == [] and data.get("extra") == []
          and data.get("size_mismatch") == []
          and data.get("hash_mismatch") == [],
          f"checked={data.get('checked')} ok={data.get('ok')} lens="
          f"{[len(data.get(k) or []) for k in ('missing','extra','size_mismatch','hash_mismatch')]}")
    check("verify 一致：truncated 四键全 False",
          data.get("truncated") == {"missing": False, "extra": False,
                                    "size_mismatch": False, "hash_mismatch": False})
    m = data.get("manifest") or {}
    check("verify：manifest 摘要含 path / format_version / file_count",
          m.get("path") == str(manifest_path.resolve())
          and m.get("format_version") == 1
          and m.get("file_count") == 6
          and m.get("tool_version") == "test-2b", str(m))
    check("verify：清单里的相对 POSIX 路径（无绝对根、无反斜杠）",
          all(not p.startswith("/") and "\\" not in p
              for p in (data.get("missing") or []) + (data.get("extra") or [])))
    check("verify 只读：目标目录快照完全一致且未创建 .soniccheck",
          snapshot(media) == before and not (media / ".soniccheck").exists())
    check("verify：stdout 单个 JSON envelope 含 meta 六项",
          all(k in (env.get("meta") or {})
              for k in ("app_version", "engine_version", "schema_version",
                        "cli_schema_version", "started_at", "duration_ms")))

    # 一致但有额外文件 → extra 仅提示，exit 0 + warning
    media_extra = copy_media(lib, TMP_ROOT / "media_extra", drop_drm=True)
    (media_extra / "stray.flac").write_bytes(b"not in manifest")
    rc2, env2, _ = run_json(["verify", str(media_extra),
                             "--manifest", str(manifest_path)])
    d2 = env2.get("data") or {}
    check("verify 一致 + extra：exit 0 / counts.extra=1 / warning 提示多余",
          rc2 == 0 and d2.get("ok") is True
          and d2.get("counts", {}).get("extra") == 1
          and d2.get("extra") == ["stray.flac"]
          and any("多余" in w for w in env2.get("warnings") or []),
          f"exit={rc2} data={d2.get('counts')} w={env2.get('warnings')}")


# ---------------------------------------------------------------- §2 verify 不一致
def t_verify_mismatch(lib: Path, manifest_path: Path):
    print("\n[§2] AC-P2B-2 verify 不一致（exit 5 / 截断）")
    bad = copy_media(lib, TMP_ROOT / "media_bad", drop_drm=True)
    (bad / "02_fake_lossless.flac").unlink()                 # missing
    with open(bad / "03_lossy_transcode.mp3", "ab") as fh:   # size_mismatch
        fh.write(b"XXXX")
    p = bad / "01_true_lossless.flac"                        # hash_mismatch（同大小）
    raw = bytearray(p.read_bytes())
    raw[-1] = raw[-1] ^ 0xFF
    p.write_bytes(bytes(raw))
    (bad / "stray.flac").write_bytes(b"extra")               # extra
    before = snapshot(bad)

    rc, env, _ = run_json(["verify", str(bad),
                           "--manifest", str(manifest_path)])
    expect_error(rc, env, 5, "E_VERIFY_MISMATCH", "verify 不一致")
    det = (env.get("error") or {}).get("details") or {}
    counts = det.get("counts") or {}
    check("E_VERIFY_MISMATCH details：schema / ok=false / counts 四类各 1",
          det.get("schema") == "cli.verify/1.0" and det.get("ok") is False
          and counts == {"missing": 1, "extra": 1,
                         "size_mismatch": 1, "hash_mismatch": 1},
          str(counts))
    check("E_VERIFY_MISMATCH details：四类列表按相对 POSIX 路径给出",
          det.get("missing") == ["02_fake_lossless.flac"]
          and det.get("size_mismatch") == ["03_lossy_transcode.mp3"]
          and det.get("hash_mismatch") == ["01_true_lossless.flac"]
          and det.get("extra") == ["stray.flac"],
          f"{det.get('missing')} {det.get('size_mismatch')} "
          f"{det.get('hash_mismatch')} {det.get('extra')}")
    check("E_VERIFY_MISMATCH details：带 hint 且 root 为实际目录 / data=null",
          bool(det.get("hint")) and det.get("root") == str(bad.resolve())
          and env.get("data") is None, str(det.get("root")))
    check("verify 不一致只读：目标目录快照未被改动",
          snapshot(bad) == before)

    # --limit 截断：missing 2 条只列 1 条，counts 仍给全量
    bad2 = copy_media(lib, TMP_ROOT / "media_bad2", drop_drm=True)
    (bad2 / "01_true_lossless.flac").unlink()
    (bad2 / "02_fake_lossless.flac").unlink()
    rc2, env2, _ = run_json(["verify", str(bad2),
                             "--manifest", str(manifest_path),
                             "--limit", "1"])
    det2 = (env2.get("error") or {}).get("details") or {}
    check("verify --limit 1：missing 列出 1 条 / counts.missing=2 / truncated=true",
          rc2 == 5 and det2.get("limit") == 1
          and det2.get("counts", {}).get("missing") == 2
          and len(det2.get("missing") or []) == 1
          and det2.get("truncated", {}).get("missing") is True
          and det2.get("truncated", {}).get("extra") is False,
          f"exit={rc2} det={det2.get('counts')} {det2.get('truncated')}")


# ---------------------------------------------------------------- §3 verify 错误
def t_verify_errors(lib: Path, manifest_path: Path, manifest_dir: Path):
    print("\n[§3] AC-P2B-3 verify 参数 / 清单错误")
    media = TMP_ROOT / "media_ok"
    bad_json = manifest_dir / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    wrong_ver = manifest_dir / "wrong_version.json"
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    m["format_version"] = 99
    wrong_ver.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    no_files = manifest_dir / "no_files.json"
    no_files.write_text(json.dumps({"format_version": 1}),
                        encoding="utf-8")

    cases = [
        (["verify", str(media)], 2, "E_BAD_ARGS", "verify 缺 --manifest"),
        (["verify", str(media), "--manifest", str(manifest_dir / "缺失.json")],
         13, "E_PATH_NOT_FOUND", "verify 清单不存在"),
        (["verify", str(media), "--manifest", str(manifest_dir)], 13,
         "E_PATH_NOT_FOUND", "verify 清单是目录不是文件"),
        (["verify", str(media), "--manifest",
          str(manifest_dir / ".." / ".." / "x" / "manifest.json")],
         13, "E_PATH_FORBIDDEN", "verify 清单路径 .. 逃逸"),
        (["verify", str(media), "--manifest", str(bad_json)], 13,
         "E_MANIFEST_INVALID", "verify 清单不是合法 JSON"),
        (["verify", str(media), "--manifest", str(wrong_ver)], 13,
         "E_MANIFEST_INVALID", "verify 清单 format_version 不符"),
        (["verify", str(media), "--manifest", str(no_files)], 13,
         "E_MANIFEST_INVALID", "verify 清单缺 files"),
        (["verify", str(TMP_ROOT / "不存在"), "--manifest", str(manifest_path)],
         13, "E_PATH_NOT_FOUND", "verify 目标目录不存在"),
        (["verify", str(media) + "\\f", "--manifest", str(manifest_path)],
         13, "E_PATH_NOT_FOUND", "verify 目标是文件不是目录"),
        (["verify", str(media), "--manifest", str(manifest_path),
          "--limit", "0"], 2, "E_BAD_ARGS", "verify --limit 越界（0）"),
        (["verify", str(media), "--manifest", str(manifest_path),
          "--limit", "10001"], 2, "E_BAD_ARGS", "verify --limit 越界（10001）"),
        (["verify", str(TMP_ROOT / ".." / "x"), "--manifest",
          str(manifest_path)], 13, "E_PATH_FORBIDDEN", "verify 目录 .. 逃逸"),
    ]
    for args, code, err_code, label in cases:
        rc, env, _ = run_json(args)
        expect_error(rc, env, code, err_code, label)
        if label == "verify 清单不存在":
            det = (env.get("error") or {}).get("details") or {}
            check("缺清单 E_PATH_NOT_FOUND：details.param=--manifest",
                  det.get("param") == "--manifest", str(det))
        if label == "verify 清单 format_version 不符":
            det = (env.get("error") or {}).get("details") or {}
            check("E_MANIFEST_INVALID：details 带 path 与 reason",
                  det.get("path") == str(wrong_ver.resolve())
                  and bool(det.get("reason")), str(det))


# ---------------------------------------------------------------- §4 sentinel
def t_sentinel(lib: Path, ffmpeg):
    print("\n[§4] AC-P2B-4 sentinel dry-run / --write")
    snap_file = lib.resolve() / ".soniccheck" / "sentinel_snapshot.json"
    state_before = snapshot(lib, include_state=True)

    rc, env, _ = run_json(["sentinel", str(lib), "--seconds", "5"])
    d = env.get("data") or {}
    check("sentinel dry-run：exit 0 / schema cli.sentinel/1.0 / 字段齐全",
          rc == 0 and env.get("ok") is True
          and d.get("schema") == "cli.sentinel/1.0"
          and {"root", "mode", "dry_run", "has_db", "scanned",
               "skipped_outside", "skipped_dirs", "new_count",
               "changed_count", "cache_hits", "enqueued", "snapshot_path",
               "new_songs", "notes"} <= set(d), str(sorted(d)))
    check("sentinel dry-run：mode=dry_run / dry_run=true / has_db=true / enqueued=0",
          d.get("mode") == "dry_run" and d.get("dry_run") is True
          and d.get("has_db") is True and d.get("enqueued") == 0,
          f"mode={d.get('mode')} db={d.get('has_db')} enq={d.get('enqueued')}")
    rels = [e.get("rel_path") for e in d.get("new_songs") or []]
    base_new = int(d.get("new_count") or 0)
    check("sentinel dry-run：已入 tracks 的曲目不报新增（new_count == 列表长度）",
          "01_true_lossless.flac" not in rels
          and "sub/01_true_lossless_copy.flac" not in rels
          and base_new == len(d.get("new_songs") or [])
          and d.get("scanned") == 7, f"rels={rels} scanned={d.get('scanned')}")
    check("sentinel dry-run 零写入：状态库 / 音频 / 快照前后完全一致",
          snapshot(lib, include_state=True) == state_before
          and not snap_file.exists())

    # 新增一首歌 → dry-run 列出（change=new）
    new_song = lib / "05_new_song.flac"
    shutil.copy2(lib / "sine_a.flac", new_song)
    audio_before = snapshot(lib)
    state_before2 = snapshot(lib, include_state=True)
    rc2, env2, _ = run_json(["sentinel", str(lib), "--seconds", "5"])
    d2 = env2.get("data") or {}
    entries = {e.get("rel_path"): e for e in d2.get("new_songs") or []}
    e = entries.get("05_new_song.flac") or {}
    check("sentinel dry-run 发现新歌：rel_path / name / size / change=new",
          rc2 == 0 and "05_new_song.flac" in entries
          and e.get("name") == "05_new_song.flac"
          and e.get("size") == new_song.stat().st_size
          and e.get("change") == "new"
          and isinstance(e.get("cached"), bool)
          and isinstance(e.get("mtime"), (int, float))
          and {"rel_path", "name", "size", "mtime", "cached", "change"} <= set(e),
          str(e))
    check("sentinel dry-run 发现新歌：new_count=基数+1 / enqueued=0 / 仍零写入",
          d2.get("new_count") == base_new + 1 and d2.get("enqueued") == 0
          and d2.get("dry_run") is True
          and snapshot(lib, include_state=True) == state_before2
          and not snap_file.exists(), f"new={d2.get('new_count')} base={base_new}")

    # 未扫描库 dry-run：全部候选按新增列出，warning 尚未扫描，不建 .soniccheck
    unscanned = TMP_ROOT / "uns_sentinel"
    unscanned.mkdir()
    shutil.copy2(lib / "sine_a.flac", unscanned / "only.flac")
    rc3, env3, _ = run_json(["sentinel", str(unscanned), "--seconds", "5"])
    d3 = env3.get("data") or {}
    check("sentinel dry-run 未扫描库：exit 0 / has_db=false / 全列新增 + warning",
          rc3 == 0 and d3.get("has_db") is False
          and d3.get("new_count") == 1
          and [x.get("rel_path") for x in d3.get("new_songs") or []] == ["only.flac"]
          and any("尚未扫描" in w for w in env3.get("warnings") or [])
          and not (unscanned / ".soniccheck").exists(),
          f"exit={rc3} d={d3.get('new_count')} w={env3.get('warnings')}")

    # --write：写入 marks + 快照
    rc4, env4, _ = run_json(["sentinel", str(lib), "--write", "--seconds", "5"])
    d4 = env4.get("data") or {}
    write_rels = {e.get("rel_path") for e in d4.get("new_songs") or []}
    check("sentinel --write：exit 0 / mode=write / dry_run=false / enqueued=new_count",
          rc4 == 0 and d4.get("mode") == "write" and d4.get("dry_run") is False
          and d4.get("enqueued") == d4.get("new_count")
          and d4.get("enqueued") == len(write_rels)
          and "05_new_song.flac" in write_rels,
          f"enq={d4.get('enqueued')} rels={sorted(write_rels)}")
    check("sentinel --write：哨兵快照已写且 snapshot_path 指向它",
          snap_file.is_file()
          and d4.get("snapshot_path") == str(snap_file))
    check("sentinel --write：音频文件零改动",
          snapshot(lib) == audio_before)
    conn = sqlite3.connect(f"file:{snap_file.parent / 'library.db'}?mode=ro",
                           uri=True)
    try:
        marks = conn.execute(
            "SELECT rel_path, kind, status FROM marks WHERE kind='new_song'"
        ).fetchall()
    finally:
        conn.close()
    check("sentinel --write：marks 表写入 new_song 标记（pending，与 enqueued 对应）",
          {m[0] for m in marks} == write_rels
          and all(m[1] == "new_song" and m[2] == "pending" for m in marks),
          str(marks))

    # 写后再 dry-run → 归零
    state_after_write = snapshot(lib, include_state=True)
    rc5, env5, _ = run_json(["sentinel", str(lib), "--seconds", "5"])
    d5 = env5.get("data") or {}
    check("sentinel --write 后再 dry-run：new_count=0 / 快照不再变",
          rc5 == 0 and d5.get("new_count") == 0 and d5.get("new_songs") == []
          and snapshot(lib, include_state=True) == state_after_write,
          f"new={d5.get('new_count')}")

    # --write 快照写不进 → 13 E_PATH_NOT_WRITABLE
    blocked = TMP_ROOT / "uns_writable"
    blocked.mkdir()
    shutil.copy2(lib / "sine_a.flac", blocked / "a.flac")
    (blocked / ".soniccheck" / "sentinel_snapshot.json").mkdir(parents=True)
    rc6, env6, _ = run_json(["sentinel", str(blocked), "--write",
                             "--seconds", "5"])
    expect_error(rc6, env6, 13, "E_PATH_NOT_WRITABLE", "sentinel --write 快照不可写")

    # 参数错误
    rc7, env7, _ = run_json(["sentinel", str(lib), "--seconds", "3"])
    expect_error(rc7, env7, 2, "E_BAD_ARGS", "sentinel --seconds 越界（3）")
    rc8, env8, _ = run_json(["sentinel", str(lib), "--seconds", "121"])
    expect_error(rc8, env8, 2, "E_BAD_ARGS", "sentinel --seconds 越界（121）")
    rc9, env9, _ = run_json(["sentinel", str(TMP_ROOT / "不存在")])
    expect_error(rc9, env9, 13, "E_PATH_NOT_FOUND", "sentinel 目录不存在")


# ---------------------------------------------------------------- §5 export
def t_export(lib: Path):
    print("\n[§5] AC-P2B-5 export（csv / md / json / html + 原子写 + 脱敏）")
    out_dir = TMP_ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    root_str = str(lib.resolve())
    state_before = snapshot(lib, include_state=True)
    audio_before = snapshot(lib)

    def no_tmp(directory: Path):
        return not any(p.name.startswith(".")
                       for p in directory.iterdir())

    # csv
    out_csv = out_dir / "export.csv"
    rc, env, _ = run_json(["export", str(lib), "--format", "csv",
                           "--out", str(out_csv)])
    d = env.get("data") or {}
    meta_out = (env.get("meta") or {}).get("out") or {}
    check("export csv：exit 0 / schema cli.export/1.0 / rows_exported=7",
          rc == 0 and env.get("ok") is True
          and d.get("schema") == "cli.export/1.0"
          and d.get("format") == "csv" and d.get("rows_exported") == 7
          and d.get("has_db") is True
          and d.get("scope") == {"include_rows": True, "top": 10}
          and {"schema", "root", "format", "rows_exported", "has_db",
               "verdict_counts", "scope", "notes"} <= set(d), str(d))
    raw = out_csv.read_bytes() if out_csv.is_file() else b""
    text_csv = raw.decode("utf-8-sig")
    lines = [l for l in text_csv.splitlines() if l.strip()]
    check("export csv：UTF-8 BOM + 表头 + 7 行（6 曲目 + 1 DRM）",
          raw.startswith(b"\xef\xbb\xbf") and len(lines) == 8
          and lines[0].startswith("文件名,")
          and any("locked.m4p" in l for l in lines)
          and any("01_true_lossless.flac" in l for l in lines),
          f"lines={len(lines)} head={lines[:1]}")
    check("export csv：meta.out 三元组（path/size/sha256）与文件一致",
          meta_out.get("path") == str(out_csv.resolve())
          and meta_out.get("size") == len(raw)
          and meta_out.get("sha256") == hashlib.sha256(raw).hexdigest()
          and no_tmp(out_dir), str(meta_out))
    check("export csv：verdict_counts 合计=7 且六态键齐全",
          sum(d.get("verdict_counts", {}).values()) == 7
          and {"fake_lossless", "lossy_transcode", "suspected_upscale",
               "true_lossless", "drm", "error"} <= set(d.get("verdict_counts") or {}),
          str(d.get("verdict_counts")))
    check("export csv：stdout 是 envelope JSON（不是 csv 正文）",
          env.get("command") == "export" and "schema_version" in env)

    # md
    out_md = out_dir / "export.md"
    rc2, env2, _ = run_json(["export", str(lib), "--format", "md",
                             "--out", str(out_md)])
    d2 = env2.get("data") or {}
    md_text = out_md.read_text(encoding="utf-8") if out_md.is_file() else ""
    check("export md：exit 0 / rows_exported=7 / 含全部明细与 DRM",
          rc2 == 0 and d2.get("format") == "md"
          and d2.get("rows_exported") == 7 and len(md_text) > 300
          and "01_true_lossless.flac" in md_text
          and "locked.m4p" in md_text and "| " in md_text,
          f"exit={rc2} len={len(md_text)}")

    # json（默认格式）
    out_json = out_dir / "export.json"
    rc3, env3, _ = run_json(["export", str(lib), "--out", str(out_json)])
    d3 = env3.get("data") or {}
    jtext = out_json.read_text(encoding="utf-8") if out_json.is_file() else ""
    doc = json.loads(jtext) if jtext else {}
    check("export 默认 json：format=json / 落盘文档 include_rows=true / rows=7",
          rc3 == 0 and d3.get("format") == "json"
          and d3.get("rows_exported") == 7
          and doc.get("report") == "soniccheck.report/1.0"
          and doc.get("scope", {}).get("include_rows") is True
          and len(doc.get("rows") or []) == 7,
          f"exit={rc3} rows={len(doc.get('rows') or [])}")

    # html
    out_html = out_dir / "export.html"
    rc4, env4, _ = run_json(["export", str(lib), "--format", "html",
                             "--out", str(out_html)])
    d4 = env4.get("data") or {}
    html_text = out_html.read_text(encoding="utf-8") if out_html.is_file() else ""
    check("export html：exit 0 / 含 DOCTYPE / 明细 / 扫描目录",
          rc4 == 0 and d4.get("format") == "html"
          and d4.get("rows_exported") == 7
          and html_text.lstrip().startswith("<!DOCTYPE html>")
          and "01_true_lossless.flac" in html_text
          and "locked.m4p" in html_text and "扫描目录" in html_text,
          f"exit={rc4} len={len(html_text)} err={env4.get('error')}")
    check("export 原子写：四格式后目录只剩四个成品（无临时文件残留）",
          sorted(p.name for p in out_dir.iterdir())
          == ["export.csv", "export.html", "export.json", "export.md"],
          str(sorted(p.name for p in out_dir.iterdir())))

    # --redact-paths：落盘正文脱敏，meta.out 保留实际路径
    out_rcsv = out_dir / "r.csv"
    rc5, env5, _ = run_json(["export", str(lib), "--format", "csv",
                             "--out", str(out_rcsv), "--redact-paths"])
    rtext = out_rcsv.read_text(encoding="utf-8-sig") if out_rcsv.is_file() else ""
    meta5 = (env5.get("meta") or {}).get("out") or {}
    check("export csv --redact-paths：正文含 <ROOT> 无真实根 / meta.out 保留实际路径",
          rc5 == 0 and "<ROOT>" in rtext
          and root_str.lower() not in rtext.lower()
          and meta5.get("path") == str(out_rcsv.resolve()),
          rtext[:200])
    out_rmd = out_dir / "r.md"
    rc6, env6, _ = run_json(["export", str(lib), "--format", "md",
                             "--out", str(out_rmd), "--redact-paths"])
    rmd = out_rmd.read_text(encoding="utf-8") if out_rmd.is_file() else ""
    d6 = env6.get("data") or {}
    check("export md --redact-paths：落盘正文与 envelope.data 均脱敏",
          rc6 == 0 and "<ROOT>" in rmd
          and root_str.lower() not in rmd.lower()
          and d6.get("root") == "<ROOT>"
          and root_str.lower() not in json.dumps(d6, ensure_ascii=False).lower(),
          rmd[:160])
    out_rhtml = out_dir / "r.html"
    rc7, env7, _ = run_json(["export", str(lib), "--format", "html",
                             "--out", str(out_rhtml), "--redact-paths"])
    rhtml = out_rhtml.read_text(encoding="utf-8") if out_rhtml.is_file() else ""
    check("export html --redact-paths：落盘 HTML 不含真实根路径",
          rc7 == 0 and rhtml and "<ROOT>" in rhtml
          and root_str.lower() not in rhtml.lower(), f"exit={rc7}")

    # 只读红线：export 全程不改状态库与音频
    check("export 全程只读：状态库 / 哨兵快照 / 音频零改动",
          snapshot(lib, include_state=True) == state_before
          and snapshot(lib) == audio_before)


# ---------------------------------------------------------------- §6 export 错误
def t_export_errors(lib: Path):
    print("\n[§6] AC-P2B-5 export 错误与空库")
    out_dir = TMP_ROOT / "out_err"
    out_dir.mkdir(exist_ok=True)

    rc, env, _ = run_json(["export", str(lib), "--format", "csv"])
    expect_error(rc, env, 2, "E_BAD_ARGS", "export 缺 --out")
    det = (env.get("error") or {}).get("details") or {}
    check("export 缺 --out：details.param=--out", det.get("param") == "--out")

    proc2 = run_cli(["export", str(lib), "--format", "text",
                     "--out", str(out_dir / "x.txt")])
    check("export --format text 不支持 → 退出码 2 / E_BAD_ARGS",
          proc2.returncode == 2 and "E_BAD_ARGS" in proc2.stdout
          and not (out_dir / "x.txt").exists(),
          f"exit={proc2.returncode} out={proc2.stdout[:120]!r}")

    rc3, env3, _ = run_json(["export", str(lib), "--format", "csv",
                             "--out", str(out_dir / "不存在目录" / "x.csv")])
    expect_error(rc3, env3, 13, "E_PATH_NOT_WRITABLE", "export 父目录不存在")
    check("export 父目录不存在：不创建目录 / 不写文件",
          not (out_dir / "不存在目录").exists())

    rc4, env4, _ = run_json(["export", str(lib), "--format", "html",
                             "--out", str(out_dir / "缺目录" / "x.html")])
    expect_error(rc4, env4, 13, "E_PATH_NOT_WRITABLE", "export html 父目录不存在")

    # 空目录 / 未扫描目录 → E_NOTHING_TO_EXPORT(3)，不写 --out、不覆盖已有文件
    empty = TMP_ROOT / "lib_empty_ex"
    empty.mkdir()
    existing = out_dir / "keep.csv"
    existing.write_text("keep", encoding="utf-8")
    rc5, env5, _ = run_json(["export", str(empty), "--format", "csv",
                             "--out", str(existing)])
    expect_error(rc5, env5, 3, "E_NOTHING_TO_EXPORT", "export 未扫描空目录")
    det5 = (env5.get("error") or {}).get("details") or {}
    check("E_NOTHING_TO_EXPORT details：has_db=false / hint 指向 scan",
          det5.get("has_db") is False and "scan" in str(det5.get("hint")),
          str(det5))
    check("export 失败不写 --out：已有文件保持原内容", 
          existing.read_text(encoding="utf-8") == "keep")
    new_target = out_dir / "never.csv"
    rc6, env6, _ = run_json(["export", str(empty), "--format", "csv",
                             "--out", str(new_target)])
    check("export 失败不创建 --out 文件", rc6 == 3 and not new_target.exists())

    proc_r = run_cli(["export", str(empty), "--format", "csv", "--out",
                      str(out_dir / "r_never.csv"), "--redact-paths"])
    env_r = json.loads(proc_r.stdout)
    det_r = (env_r.get("error") or {}).get("details") or {}
    check("export --redact-paths 失败：details.root=<ROOT> 且 warning 不含真实根路径",
          proc_r.returncode == 3 and det_r.get("root") == "<ROOT>"
          and str(empty.resolve()).lower() not in proc_r.stdout.lower(),
          proc_r.stdout[:200])

    unscanned = TMP_ROOT / "uns_export"
    unscanned.mkdir()
    shutil.copy2(lib / "sine_a.flac", unscanned / "a.flac")
    rc7, env7, _ = run_json(["export", str(unscanned), "--out",
                             str(out_dir / "u.json")])
    expect_error(rc7, env7, 3, "E_NOTHING_TO_EXPORT", "export 有音频但未扫描")
    check("export 有音频但未扫描：不建 .soniccheck / 不留临时文件",
          not (unscanned / ".soniccheck").exists()
          and not any(p.name.startswith(".sc-export-")
                      for p in out_dir.iterdir()))

    rc8, env8, _ = run_json(["export", str(TMP_ROOT / ".." / "x"), "--out",
                             str(out_dir / "f.json")])
    expect_error(rc8, env8, 13, "E_PATH_FORBIDDEN", "export 目录 .. 逃逸")

    rc9, env9, _ = run_json(["export", str(lib), "--out", str(out_dir / "a.json"),
                             "--bogus"])
    expect_error(rc9, env9, 2, "E_BAD_ARGS", "export 未知选项")


# ---------------------------------------------------------------- §7 capabilities
def t_capabilities():
    print("\n[§7] AC-P2B-6 capabilities：十八命令 / planned / 退出码")
    rc, env, _ = run_json(["capabilities"])
    data = env.get("data") or {}
    names = [c.get("name") for c in data.get("commands") or []]
    check("capabilities：列出十八个已实现命令（固定顺序）",
          rc == 0 and names == ["capabilities", "version", "doctor", "scan",
                                "query", "report", "duplicates", "receipts",
                                "advise", "verify", "sentinel", "export",
                                "plan", "plans", "show-plan", "apply", "undo",
                                "cancel-plan"],
          str(names))
    by_name = {c["name"]: c for c in data.get("commands") or []}
    check("capabilities：writes_state_db 为 scan / sentinel / apply / undo；其余只读",
          [n for n, c in by_name.items() if c.get("writes_state_db")]
          == ["scan", "sentinel", "apply", "undo"]
          and all(c.get("read_only") and not c.get("writes")
                  and not c.get("writes_files")
                  for c in data.get("commands") or []
                  if c["name"] not in ("plan", "apply", "undo", "cancel-plan")),
          str([n for n, c in by_name.items() if c.get("writes_state_db")]))
    check("capabilities：verify / sentinel / export 的 schema 与退出码",
          by_name["verify"]["output_schema"] == "cli.verify/1.0"
          and by_name["sentinel"]["output_schema"] == "cli.sentinel/1.0"
          and by_name["export"]["output_schema"] == "cli.export/1.0"
          and by_name["verify"]["exit_codes"] == [0, 2, 5, 13, 20]
          and by_name["sentinel"]["exit_codes"] == [0, 2, 13, 20]
          and by_name["export"]["exit_codes"] == [0, 2, 3, 13, 20],
          str({k: by_name[k]["exit_codes"] for k in
               ("verify", "sentinel", "export")}))
    pv = {p.get("name"): p for p in by_name["verify"].get("params") or []}
    ps = {p.get("name"): p for p in by_name["sentinel"].get("params") or []}
    pe = {p.get("name"): p for p in by_name["export"].get("params") or []}
    check("capabilities：verify --manifest 必填 / --limit 默认 200",
          pv.get("--manifest", {}).get("required") is True
          and pv.get("--limit", {}).get("default") == 200
          and pv.get("--limit", {}).get("max") == 10000, str(sorted(pv)))
    check("capabilities：sentinel --write 旗标 / --seconds 默认 30",
          ps.get("--write", {}).get("type") == "flag"
          and ps.get("--seconds", {}).get("default") == 30
          and ps.get("--seconds", {}).get("min") == 5
          and ps.get("--seconds", {}).get("max") == 120, str(sorted(ps)))
    check("capabilities：export --format 共用全局参数且取值 csv/html/md/json",
          pe.get("--format", {}).get("shared_global") is True
          and set(pe.get("--format", {}).get("choices") or [])
          == {"json", "md", "html", "csv"}, str(pe.get("--format")))
    planned = {p.get("name"): p for p in data.get("planned") or []}
    check("capabilities：planned 已清空（六命令落地）",
          data.get("planned") == [] and not planned,
          str(sorted(planned)))
    check("capabilities：plan 声明 rename / organize / dedupe / tag-write 且全部已实现",
          [s.get("name") for s in by_name["plan"].get("subcommands") or []]
          == ["rename", "organize", "dedupe", "tag-write"]
          and all(s.get("implemented") for s
                  in by_name["plan"].get("subcommands") or [])
          and data.get("planned_subcommands") == {},
          str(by_name["plan"].get("subcommands"))[:160])
    errs = {e["code"]: e for e in data.get("error_codes") or []}
    check("capabilities：错误码表含 E_NOTHING_TO_EXPORT(3) / E_MANIFEST_INVALID(13)",
          errs.get("E_NOTHING_TO_EXPORT", {}).get("exit_code") == 3
          and errs.get("E_MANIFEST_INVALID", {}).get("exit_code") == 13
          and errs.get("E_VERIFY_MISMATCH", {}).get("exit_code") == 5,
          str(errs.get("E_NOTHING_TO_EXPORT")))
    conv = data.get("conventions") or {}
    check("capabilities：conventions 文案已覆盖 export / sentinel / verify",
          "sentinel" in conv.get("state_db", "")
          and "export" in conv.get("jsonl", "")
          and "校验不一致" in conv.get("exit_codes", ""),
          str(conv.get("state_db"))[:80])
    rc2, env2, _ = run_json(["plan", "dedupe", str(TMP_ROOT)])
    d2 = env2.get("data") or {}
    check("plan dedupe 已接线：未扫描目录 → exit 0 / 空计划（saved=false）",
          rc2 == 0 and env2.get("ok") is True
          and d2.get("subcommand") == "dedupe" and d2.get("saved") is False
          and d2.get("plan_id") is None and d2.get("total") == 0,
          f"exit={rc2} err={env2.get('error')}")


# ---------------------------------------------------------------- main
def main():
    from core.ffmpeg_locator import find_ffmpeg
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("✗ 本机找不到 ffmpeg，无法合成测试音频")
        return 1
    print(f"素材目录：{TMP_ROOT}（ffmpeg={ffmpeg}）")
    lib = build_lib(TMP_ROOT / "lib2b", ffmpeg)
    rc, env, _ = run_json(["scan", str(lib), "--seconds", "5",
                           "--threads", "4"])
    check("夹具库 scan 成功（6 条入库 + 1 DRM）",
          rc == 0 and env["ok"] is True
          and env["data"]["summary"]["ok"] == 7
          and env["data"]["summary"]["analyzed"] == 6
          and env["data"]["summary"]["drm"] == 1,
          f"exit={rc} err={env.get('error')}")
    manifest_dir = TMP_ROOT / "manifest"
    manifest_dir.mkdir()
    manifest_path = build_manifest_file(lib, manifest_dir)
    check("夹具：传输清单生成（6 个文件）",
          manifest_path.is_file()
          and len(json.loads(manifest_path.read_text(encoding="utf-8"))
                  .get("files") or []) == 6)

    t_verify_ok(lib, manifest_path)
    t_verify_mismatch(lib, manifest_path)
    t_verify_errors(lib, manifest_path, manifest_dir)
    t_export(lib)
    t_export_errors(lib)
    t_sentinel(lib, ffmpeg)
    t_capabilities()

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