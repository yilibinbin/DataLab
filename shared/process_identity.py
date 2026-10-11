"""Dependency-free process liveness and start-time probes.

Used by the update cache lock to tell a live holder from a crashed one. The
start time disambiguates PID reuse: a recorded ``(pid, start_time)`` pair only
matches the process that wrote it. Values returned by
:func:`process_start_time` are only comparable on the same host and platform.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import struct
import sys
from typing import Any

__all__ = ["pid_is_alive", "process_start_time"]

_WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_WINDOWS_STILL_ACTIVE = 259
_WINDOWS_ERROR_ACCESS_DENIED = 5
_WINDOWS_EPOCH_AS_FILETIME = 116_444_736_000_000_000
_MAC_CTL_KERN = 1
_MAC_KERN_PROC = 14
_MAC_KERN_PROC_PID = 1


def pid_is_alive(pid: int) -> bool:
    """Return whether ``pid`` names a running process on this host.

    Ambiguous probe failures report ``True`` so callers never break a lock
    that might still be held.
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        return _windows_pid_is_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def process_start_time(pid: int) -> float | None:
    """Return a stable start timestamp for ``pid``, or ``None`` if unknown."""
    if pid <= 0:
        return None
    try:
        if sys.platform == "darwin":
            return _mac_process_start_time(pid)
        if sys.platform.startswith("linux"):
            return _linux_process_start_time(pid)
        if sys.platform == "win32":
            return _windows_process_start_time(pid)
    except (OSError, ValueError, AttributeError, struct.error):
        return None
    return None


def _mac_process_start_time(pid: int) -> float | None:
    library = ctypes.util.find_library("c")
    if library is None:
        return None
    libc = ctypes.CDLL(library, use_errno=True)
    mib = (ctypes.c_int * 4)(_MAC_CTL_KERN, _MAC_KERN_PROC, _MAC_KERN_PROC_PID, pid)
    buffer = ctypes.create_string_buffer(1024)
    size = ctypes.c_size_t(ctypes.sizeof(buffer))
    if libc.sysctl(mib, 4, buffer, ctypes.byref(size), None, ctypes.c_size_t(0)) != 0:
        return None
    if size.value == 0:
        return None
    # kinfo_proc.kp_proc.p_starttime (struct timeval) is the first member.
    seconds, microseconds = struct.unpack_from("@qi", buffer.raw, 0)
    if seconds <= 0:
        return None
    return float(seconds) + float(microseconds) / 1_000_000


def _linux_process_start_time(pid: int) -> float | None:
    try:
        with open(f"/proc/{pid}/stat", "rb") as file:
            raw = file.read()
    except FileNotFoundError:
        return None
    # Field 2 (comm) may contain spaces/parentheses; fields resume after the last ')'.
    fields = raw[raw.rindex(b")") + 2 :].split()
    ticks = int(fields[19])
    return ticks / os.sysconf("SC_CLK_TCK")


def _windows_kernel32() -> Any:
    from ctypes import wintypes

    kernel32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    )
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _windows_pid_is_alive(pid: int, kernel32: Any = None) -> bool:
    from ctypes import wintypes

    kernel32 = kernel32 if kernel32 is not None else _windows_kernel32()
    handle = kernel32.OpenProcess(_WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        # Access denied means the process exists but belongs to someone else.
        return bool(getattr(ctypes, "get_last_error")() == _WINDOWS_ERROR_ACCESS_DENIED)
    try:
        exit_code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return True
        return bool(exit_code.value == _WINDOWS_STILL_ACTIVE)
    finally:
        kernel32.CloseHandle(handle)


def _windows_process_start_time(pid: int, kernel32: Any = None) -> float | None:
    from ctypes import wintypes

    kernel32 = kernel32 if kernel32 is not None else _windows_kernel32()
    handle = kernel32.OpenProcess(_WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        creation = wintypes.FILETIME()
        exited = wintypes.FILETIME()
        kernel = wintypes.FILETIME()
        user = wintypes.FILETIME()
        if not kernel32.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exited),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            return None
        filetime = (int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)
        return (filetime - _WINDOWS_EPOCH_AS_FILETIME) / 10_000_000
    finally:
        kernel32.CloseHandle(handle)
