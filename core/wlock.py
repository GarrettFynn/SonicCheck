#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""曲库写锁（DEP-03 / BL-003）—— Phase 3 Step 1。

同一曲库同一时刻只允许一个写者（CLI ``apply`` / ``undo``，以及首批接入的 GUI 写入口）。
实现：``<root>/.soniccheck/write.lock`` 的 ``msvcrt.locking(LK_NBLCK)`` **非阻塞**锁。
Windows 在进程退出 / 崩溃时自动释放锁，因此没有陈旧锁、不需要清理逻辑。

**锁区在 EOF 之外**（``LOCK_OFFSET = 65536``，文件本身只有几百字节的持有者诊断 JSON）。
原因（2026-12-27 探针实测）：Windows 字节范围锁是**强制锁**——锁住第 0 字节后，
别的句柄连**读**整个文件都会 ``PermissionError``，于是 ``doctor`` / ``LockBusy``
都拿不到持有者信息。锁在 EOF 之外即可：互斥照旧，诊断信息人人可读。
不变量：holder 写入上限 ``MAX_HOLDER_BYTES = 4096`` < ``LOCK_OFFSET``，
保证锁区永远落在 EOF 之外。

实测语义（2026-12-27 探针）：

- 同一进程内另一个句柄（含只读句柄）再锁同一字节 → ``OSError(EACCES)``；
- 跨进程：持有者存活时他人 ``EACCES``；持有者被 kill 后锁自动释放；
- 解锁后其他句柄可立即加锁；
- 持锁期间其他句柄可正常读 / 写文件前部（诊断 JSON 区域），互斥只作用于锁区。

用法::

    from core.wlock import library_write_lock, LockBusy

    try:
        with library_write_lock(root, command="apply"):
            ...  # 写文件 + 写 journal
    except LockBusy as exc:
        ...  # exc.code == "E_LIB_LOCKED"（退出码 14，retryable）

边界：

- 只读命令不加锁；``probe_write_lock`` 供 ``doctor`` 用，**不取锁、不创建目录 / 文件、
  不写任何内容**（取锁探测会让并发的 ``apply`` 误报 14，所以改为「锁文件 + 持有者
  存活判定」的非破坏性探测）；
- 锁文件保留在盘上（不删），避免「删除后他人新建同名文件」造成的互斥失效；放锁后
  把文件清空（不留持有者记录），避免 ``probe`` 把「已放锁但进程还活着」误判成占用；
- 非 Windows（无 ``msvcrt``）抛 ``LockUnavailable``：本项目只支持 Windows 10/11 x64。
"""

import json
import os
import socket
import time
from contextlib import contextmanager
from pathlib import Path

try:  # pragma: no cover —— 仅 Windows 有 msvcrt
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None

LOCK_DIR_NAME = ".soniccheck"
LOCK_FILE_NAME = "write.lock"
LOCK_BYTES = 1
#: 锁区起点：故意落在 EOF 之外（强制锁会挡住别人读被锁的字节，见模块说明）
LOCK_OFFSET = 65536
#: holder 诊断 JSON 写入上限，必须 < LOCK_OFFSET
MAX_HOLDER_BYTES = 4096

#: 进程存活判定用（Windows 常量）
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ACCESS_DENIED = 5
_STILL_ACTIVE = 259


class LockUnavailable(OSError):
    """锁机制本身不可用（非 Windows / 目录建不了）。``code`` 由调用方映射。"""

    code = "E_PATH_NOT_WRITABLE"

    def __init__(self, message: str, lock_path="", details=None):
        super().__init__(message)
        self.message = str(message)
        self.lock_path = str(lock_path)
        self.details = dict(details or {})
        self.retryable = False


class LockBusy(OSError):
    """锁被别的写者占用。CLI 映射为 ``E_LIB_LOCKED``（退出码 14，retryable=true）。"""

    code = "E_LIB_LOCKED"

    def __init__(self, lock_path, holder=None):
        self.lock_path = str(lock_path)
        self.holder = dict(holder or {})
        message = "曲库正在被另一个写操作占用"
        if self.holder.get("command"):
            message += f"（{self.holder.get('command')}，pid={self.holder.get('pid')}）"
        super().__init__(message)
        self.message = message
        self.details = {"lock_path": self.lock_path, "holder": self.holder}
        self.retryable = True


def lock_path(root) -> Path:
    """``<root>/.soniccheck/write.lock``"""
    return Path(root) / LOCK_DIR_NAME / LOCK_FILE_NAME


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z") or time.strftime("%Y-%m-%dT%H:%M:%S")


def read_holder(path) -> dict:
    """读锁文件里的持有者诊断信息（只读；读不到 / 不是 JSON 返回空 dict）。"""
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _pid_alive(pid) -> bool:
    """进程是否存活（Windows：OpenProcess + GetExitCodeProcess；绝不 signal）。"""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            # 权限更高、拒绝访问的进程：查不到但确实存在，按存活处理
            return ctypes.get_last_error() == _ERROR_ACCESS_DENIED
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return int(code.value) == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001 —— 判定失败按「不存活」，只影响 doctor 展示
        return False


def _lock(fd) -> None:
    os.lseek(fd, LOCK_OFFSET, os.SEEK_SET)
    msvcrt.locking(fd, msvcrt.LK_NBLCK, LOCK_BYTES)


def _unlock(fd) -> None:
    os.lseek(fd, LOCK_OFFSET, os.SEEK_SET)
    msvcrt.locking(fd, msvcrt.LK_UNLCK, LOCK_BYTES)


def _holder_payload(command: str) -> bytes:
    """持有者诊断 JSON；超长时逐级退化，保证永远 < ``MAX_HOLDER_BYTES``（不进锁区）。"""
    base = {
        "pid": os.getpid(),
        "command": str(command or ""),
        "started_at": _now_iso(),
        "host": socket.gethostname(),
    }
    candidates = (
        base,
        {**base, "command": base["command"][:120], "host": ""},
        {"pid": base["pid"], "started_at": base["started_at"]},
        {"pid": base["pid"]},
    )
    for candidate in candidates:
        payload = json.dumps(candidate, ensure_ascii=False).encode("utf-8")
        if len(payload) <= MAX_HOLDER_BYTES:
            return payload
    return json.dumps({"pid": os.getpid()}).encode("utf-8")


def _write_holder(fd, command: str) -> None:
    os.lseek(fd, 0, os.SEEK_SET)
    os.ftruncate(fd, 0)
    os.write(fd, _holder_payload(command))


def _clear_holder(fd) -> None:
    """放锁后清空诊断信息（只清自己的记录，避免抹掉刚接手者的）。"""
    os.lseek(fd, 0, os.SEEK_SET)
    os.ftruncate(fd, 0)


@contextmanager
def library_write_lock(root, *, command: str = ""):
    """持锁执行一段写操作；拿不到锁抛 ``LockBusy``，锁机制不可用抛 ``LockUnavailable``。

    退出时（含异常）必定解锁并关闭句柄；锁文件本身保留（放锁后清空持有者信息），
    这样 ``probe_write_lock`` 不会把「已放锁但进程还活着」误判成占用。
    """
    if msvcrt is None:  # pragma: no cover —— 非 Windows
        raise LockUnavailable("曲库写锁不可用：msvcrt 只在 Windows 上存在",
                              lock_path(root))
    path = lock_path(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LockUnavailable(f"无法创建锁目录：{exc}", path) from exc
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(str(path), flags, 0o600)
    except OSError as exc:
        raise LockUnavailable(f"无法打开锁文件：{exc}", path) from exc
    try:
        try:
            _lock(fd)
        except OSError as exc:
            raise LockBusy(path, read_holder(path)) from exc
        try:
            _write_holder(fd, command)
        except OSError:
            # 诊断信息写不了不影响互斥；锁已经拿到
            pass
        try:
            yield path
        finally:
            try:
                _unlock(fd)
            except OSError:
                pass
            try:
                holder = read_holder(path)
                if holder.get("pid") in (None, os.getpid()):
                    _clear_holder(fd)
            except OSError:
                pass
    finally:
        try:
            os.close(fd)
        except OSError:  # pragma: no cover
            pass


def probe_write_lock(root) -> dict:
    """非破坏性探测：锁文件在不在、持有者是谁、持有者是否还活着。

    **不取锁**（取锁会让并发的 ``apply`` 误报 ``E_LIB_LOCKED``），不创建目录 / 文件，
    不写任何内容。``locked`` 是 best-effort：``锁文件里有持有者 + 其 pid 存活`` 才算占用；
    放锁后锁文件会被清空，因此「文件在但没有持有者」= 空闲（不是异常）。
    """
    path = lock_path(root)
    info = {
        "lock_path": str(path),
        "lock_file": path.is_file(),
        "locked": False,
        "holder": {},
        "holder_pid_alive": False,
        "checked": True,
        "error": "",
    }
    if msvcrt is None:  # pragma: no cover
        info["checked"] = False
        info["error"] = "msvcrt 不可用（仅 Windows）"
        return info
    if not info["lock_file"]:
        return info
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        info["error"] = f"锁文件读取失败，无法判定是否被占用：{exc}"
        return info
    if raw.strip():
        try:
            data = json.loads(raw)
        except ValueError:
            info["error"] = "锁文件不是合法 JSON，无法判定是否被占用"
            return info
        if not isinstance(data, dict):
            info["error"] = "锁文件内容不是 JSON 对象，无法判定是否被占用"
            return info
        info["holder"] = data
        if data.get("pid") is not None:
            info["holder_pid_alive"] = _pid_alive(data.get("pid"))
        else:
            info["error"] = "锁文件缺少持有者 pid，无法判定是否被占用"
        info["locked"] = bool(info["holder_pid_alive"])
    return info


__all__ = [
    "LOCK_DIR_NAME", "LOCK_FILE_NAME", "LockBusy", "LockUnavailable",
    "library_write_lock", "lock_path", "probe_write_lock", "read_holder",
]
