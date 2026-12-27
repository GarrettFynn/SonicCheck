#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""core/wlock.py 回归（Phase 3 Step 1 / DEP-03 / BL-003）。

A. 路径与常量；B. 同进程互斥（含只读句柄）；C. 跨进程互斥（子进程持锁 / 退出释放）；
D. probe 非破坏性（不取锁、不建目录、不改锁文件）；E. 异常路径与 pid 存活判定。
运行: python tests/test_wlock.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import wlock  # noqa: E402

PASS = FAIL = 0
_TMP = ""

CHILD_CODE = """
import sys, time
sys.path.insert(0, sys.argv[1])
from core.wlock import library_write_lock
with library_write_lock(sys.argv[2], command="child"):
    print("locked", flush=True)
    time.sleep(float(sys.argv[3]))
"""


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


def _spawn_child(lib: Path, hold: float = 2.0) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", CHILD_CODE, str(ROOT), str(lib), str(hold)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def section_a() -> None:
    print("\n[A] 路径与常量")
    lib = _lib("lib_a")
    check("A1 lock_path = <root>/.soniccheck/write.lock",
          wlock.lock_path(lib) == lib / ".soniccheck" / "write.lock",
          str(wlock.lock_path(lib)))
    check("A2 常量：非阻塞锁 1 字节、锁区在 EOF 之外",
          (wlock.LOCK_BYTES, wlock.LOCK_OFFSET, wlock.LOCK_DIR_NAME,
           wlock.LOCK_FILE_NAME) == (1, 65536, ".soniccheck", "write.lock"))
    check("A2b 不变量：holder 上限 < 锁区起点（否则会挡住别人读诊断信息）",
          0 < wlock.MAX_HOLDER_BYTES < wlock.LOCK_OFFSET,
          f"{wlock.MAX_HOLDER_BYTES} < {wlock.LOCK_OFFSET}")
    check("A3 异常带 code：LockBusy=E_LIB_LOCKED",
          wlock.LockBusy.code == "E_LIB_LOCKED"
          and wlock.LockUnavailable.code == "E_PATH_NOT_WRITABLE")
    check("A4 msvcrt 可用（本项目仅 Windows）", wlock.msvcrt is not None)


def section_b() -> None:
    print("\n[B] 同进程互斥")
    lib = _lib("lib_b")
    with wlock.library_write_lock(lib, command="apply") as path:
        check("B1 持锁时锁文件在 <root>/.soniccheck/write.lock",
              Path(path).is_file() and path == wlock.lock_path(lib))
        holder = wlock.read_holder(path)
        check("B2 写入持有者诊断信息",
              holder.get("pid") == os.getpid()
              and holder.get("command") == "apply"
              and bool(holder.get("started_at")) and bool(holder.get("host")),
              str(holder))
        check("B2b 持锁期间别的句柄仍能读到诊断信息（锁区在 EOF 之外）",
              Path(path).read_text(encoding="utf-8").startswith("{")
              and Path(path).stat().st_size < wlock.LOCK_OFFSET)
        try:
            with wlock.library_write_lock(lib, command="second"):
                check("B3 同进程第二次加锁被拒", False, "竟然拿到锁")
        except wlock.LockBusy as exc:
            check("B3 同进程第二次加锁被拒（LockBusy）",
                  exc.code == "E_LIB_LOCKED" and exc.retryable is True
                  and exc.details["lock_path"] == str(wlock.lock_path(lib))
                  and exc.details["holder"].get("command") == "apply",
                  str(exc.details.get("holder")))
        probe = wlock.probe_write_lock(lib)
        check("B4 持锁时 probe 判定为占用且 pid 存活",
              probe["locked"] is True and probe["holder_pid_alive"] is True
              and probe["lock_file"] is True, str(probe["locked"]))

    probe = wlock.probe_write_lock(lib)
    check("B5 释放后 probe 不再判定占用（锁文件保留）",
          probe["locked"] is False and probe["lock_file"] is True
          and probe["holder"] == {} and probe["error"] == "")
    check("B6 锁文件保留在盘上（不删，避免互斥失效）",
          wlock.lock_path(lib).is_file())

    with wlock.library_write_lock(lib, command="again"):
        pass
    check("B7 释放后可立即再次加锁", True)

    # 异常路径：with 内抛异常也必须解锁
    try:
        with wlock.library_write_lock(lib, command="boom"):
            raise RuntimeError("写操作炸了")
    except RuntimeError:
        pass
    check("B8 with 内异常后锁已释放",
          wlock.probe_write_lock(lib)["locked"] is False)
    with wlock.library_write_lock(lib, command="after-boom"):
        check("B9 异常后仍可加锁", True)


def section_c() -> None:
    print("\n[C] 跨进程互斥")
    lib = _lib("lib_c")
    child = _spawn_child(lib, hold=2.5)
    try:
        line = child.stdout.readline().strip()
        check("C1 子进程拿到锁", line == "locked", line)
        try:
            with wlock.library_write_lock(lib, command="parent"):
                check("C2 父进程在子进程持锁时加锁被拒", False, "竟然拿到锁")
        except wlock.LockBusy as exc:
            check("C2 父进程在子进程持锁时加锁被拒（LockBusy）",
                  exc.code == "E_LIB_LOCKED"
                  and exc.details["holder"].get("command") == "child"
                  and exc.details["holder"].get("pid") == child.pid,
                  str(exc.details.get("holder")))
        probe = wlock.probe_write_lock(lib)
        check("C3 probe 看到跨进程持有者存活",
              probe["locked"] is True
              and probe["holder"].get("pid") == child.pid, str(probe["holder"]))
    finally:
        child.stdout.close()
        child.stderr.close()
        child.kill()
        child.wait(timeout=10)
    deadline = time.time() + 5
    ok = False
    while time.time() < deadline:
        try:
            with wlock.library_write_lock(lib, command="parent-after"):
                ok = True
                break
        except wlock.LockBusy:
            time.sleep(0.05)
    check("C4 子进程被杀后锁自动释放（无陈旧锁）", ok)
    check("C5 释放后 probe 判定持有者不存活",
          wlock.probe_write_lock(lib)["locked"] is False)


def section_d() -> None:
    print("\n[D] probe 非破坏性")
    lib = _lib("lib_d")
    probe = wlock.probe_write_lock(lib)
    check("D1 无 .soniccheck 时不创建任何东西",
          probe["lock_file"] is False and probe["locked"] is False
          and probe["checked"] is True and probe["error"] == ""
          and not (lib / ".soniccheck").exists())

    with wlock.library_write_lock(lib, command="snapshot"):
        pass
    path = wlock.lock_path(lib)
    before = path.read_bytes()
    mtime_before = path.stat().st_mtime_ns
    probe = wlock.probe_write_lock(lib)
    after = path.read_bytes()
    check("D2 probe 不改锁文件内容 / mtime",
          before == after and path.stat().st_mtime_ns == mtime_before)
    check("D3 probe 不阻塞并发 apply（自身不取锁）",
          probe["locked"] is False and probe["holder_pid_alive"] is False
          and probe["error"] == "")
    check("D3b 放锁后锁文件被清空（不留「看起来还占着」的旧记录）",
          path.is_file() and path.stat().st_size == 0)
    with wlock.library_write_lock(lib, command="concurrent"):
        check("D4 probe 之后仍可正常加锁", True)

    # 伪造「持有者已死」的锁文件：probe 必须判为未占用
    path.write_text(json.dumps({"pid": 999999, "command": "ghost",
                                "started_at": "2026-01-01T00:00:00+0800",
                                "host": "nowhere"}), encoding="utf-8")
    probe = wlock.probe_write_lock(lib)
    check("D5 陈旧持有者（pid 不存在）判为未占用",
          probe["locked"] is False and probe["holder_pid_alive"] is False
          and probe["holder"].get("command") == "ghost")
    with wlock.library_write_lock(lib, command="stale"):
        check("D6 陈旧锁文件不阻塞新写者", True)

    path.write_text("not json", encoding="utf-8")
    probe = wlock.probe_write_lock(lib)
    check("D7 锁文件不是 JSON → 如实报 error 且判为未占用",
          probe["locked"] is False and probe["holder"] == {}
          and bool(probe["error"]), probe["error"][:40])


def section_e() -> None:
    print("\n[E] pid 存活判定")
    check("E1 当前进程判活", wlock._pid_alive(os.getpid()) is True)
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=10)
    check("E2 已退出子进程判死", wlock._pid_alive(child.pid) is False)
    check("E3 非法 pid 判死（不抛异常）",
          wlock._pid_alive(None) is False and wlock._pid_alive(0) is False
          and wlock._pid_alive("abc") is False)

    blocked = Path(_TMP) / "blocked_root"
    blocked.write_text("我是文件不是目录", encoding="utf-8")
    try:
        with wlock.library_write_lock(blocked, command="x"):
            check("E4 锁目录建不了 → LockUnavailable", False, "竟然拿到锁")
    except wlock.LockUnavailable as exc:
        check("E4 锁目录建不了 → LockUnavailable",
              exc.code == "E_PATH_NOT_WRITABLE" and exc.retryable is False,
              str(exc.lock_path))
    except wlock.LockBusy:
        check("E4 锁目录建不了 → LockUnavailable", False, "误报 LockBusy")


def main() -> int:
    global _TMP
    _TMP = tempfile.mkdtemp(prefix="sc_wlock_")
    os.environ["SONICCHECK_CONFIG_DIR"] = _TMP
    try:
        section_a()
        section_b()
        section_c()
        section_d()
        section_e()
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n结果: {PASS}/{PASS + FAIL} 通过")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
