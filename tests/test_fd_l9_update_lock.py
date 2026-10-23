"""L9-2 / UPDATE-LOCK-001: the update cache lock must recognise dead holders.

A crashed DataLab used to leave ``.update.lock`` behind and block every update
for up to six hours, because staleness was judged from the file mtime only even
though the holder's PID was recorded.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def lock_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from shared import update_payload

    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    return tmp_path


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def _age(path: Path, seconds: float) -> None:
    stamp = time.time() - seconds
    os.utime(path, (stamp, stamp))


def test_lock_left_by_crashed_process_is_taken_over(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock

    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "import shared.update_payload as up\n"
        "up.update_cache_dir = lambda: Path(sys.argv[1])\n"
        "up.UpdateCacheLock().__enter__()\n"
        "os._exit(0)\n"
    )
    subprocess.run([sys.executable, "-c", script, str(lock_dir)], cwd=ROOT, check=True)
    lock_path = lock_dir / ".update.lock"
    assert lock_path.exists(), "the crashed holder must leave its lock file behind"

    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")

    assert not lock_path.exists()


def test_legacy_lock_with_dead_pid_is_taken_over(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock

    lock_path = lock_dir / ".update.lock"
    lock_path.write_text(f"{_dead_pid()}:{time.time_ns()}", encoding="utf-8")

    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")


def test_lock_held_by_live_current_process_is_respected(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock, UpdatePayloadError

    with UpdateCacheLock():
        lock_path = lock_dir / ".update.lock"
        _age(lock_path, 15 * 60)
        with pytest.raises(UpdatePayloadError, match="already in progress"):
            with UpdateCacheLock():
                pass


def test_lock_past_shorter_expiry_is_taken_over_even_if_pid_alive(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock

    lock_path = lock_dir / ".update.lock"
    lock_path.write_text(f"{os.getpid()}:{time.time_ns()}", encoding="utf-8")
    _age(lock_path, 2 * 60 * 60)

    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")


def test_corrupt_lock_file_is_treated_as_stale(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock

    lock_path = lock_dir / ".update.lock"
    lock_path.write_bytes(b"\xff\xfe not a lock \x00")
    _age(lock_path, 60)

    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")


def test_brand_new_corrupt_lock_is_not_broken_mid_write(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock, UpdatePayloadError

    lock_path = lock_dir / ".update.lock"
    lock_path.write_bytes(b"")

    with pytest.raises(UpdatePayloadError, match="already in progress"):
        with UpdateCacheLock():
            pass
    assert lock_path.read_bytes() == b""


def test_lock_records_pid_host_and_start_time(lock_dir: Path) -> None:
    import socket

    from shared.process_identity import process_start_time
    from shared.update_payload import UpdateCacheLock

    with UpdateCacheLock():
        content = (lock_dir / ".update.lock").read_text(encoding="utf-8")

    first_line, _, metadata = content.partition("\n")
    pid_text, _, created_ns = first_line.partition(":")
    assert int(pid_text) == os.getpid()
    assert created_ns.isdigit()
    meta = json.loads(metadata)
    assert meta["host"] == socket.gethostname()
    assert meta["start_time"] == process_start_time(os.getpid())


def test_lock_whose_pid_was_recycled_is_taken_over(lock_dir: Path) -> None:
    import socket

    from shared.process_identity import process_start_time
    from shared.update_payload import UpdateCacheLock

    start = process_start_time(os.getpid())
    if start is None:
        pytest.skip("process start time is not available on this platform")
    lock_path = lock_dir / ".update.lock"
    metadata = {"host": socket.gethostname(), "start_time": start - 3600}
    lock_path.write_text(f"{os.getpid()}:{time.time_ns()}\n{json.dumps(metadata)}", encoding="utf-8")

    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")


def test_lock_from_another_host_is_judged_by_mtime_only(lock_dir: Path) -> None:
    from shared.update_payload import UpdateCacheLock, UpdatePayloadError

    lock_path = lock_dir / ".update.lock"
    metadata = {"host": "some-other-machine.invalid", "start_time": 1.0}
    lock_path.write_text(f"{_dead_pid()}:{time.time_ns()}\n{json.dumps(metadata)}", encoding="utf-8")

    with pytest.raises(UpdatePayloadError, match="already in progress"):
        with UpdateCacheLock():
            pass

    _age(lock_path, 2 * 60 * 60)
    with UpdateCacheLock():
        assert lock_path.read_text(encoding="utf-8").startswith(f"{os.getpid()}:")


class _FakeKernel32:
    """Stand-in for kernel32 so the Windows branch runs on any CI host."""

    def __init__(self, *, handle: int = 77, exit_code: int = 259, filetime: int = 0) -> None:
        self.handle = handle
        self.exit_code = exit_code
        self.filetime = filetime
        self.opened: list[tuple[int, bool, int]] = []
        self.closed: list[int] = []

    def OpenProcess(self, access: int, inherit: bool, pid: int) -> int:  # noqa: N802
        self.opened.append((access, inherit, pid))
        return self.handle

    def GetExitCodeProcess(self, handle: int, code_ref: Any) -> int:  # noqa: N802
        code_ref._obj.value = self.exit_code
        return 1

    def GetProcessTimes(self, handle: int, creation: Any, *_: Any) -> int:  # noqa: N802
        creation._obj.dwHighDateTime = self.filetime >> 32
        creation._obj.dwLowDateTime = self.filetime & 0xFFFFFFFF
        return 1

    def CloseHandle(self, handle: int) -> int:  # noqa: N802
        self.closed.append(handle)
        return 1


@pytest.mark.parametrize(("exit_code", "alive"), [(259, True), (0, False), (1, False)])
def test_windows_liveness_uses_exit_code_and_closes_handle(exit_code: int, alive: bool) -> None:
    from shared import process_identity

    kernel32 = _FakeKernel32(exit_code=exit_code)

    assert process_identity._windows_pid_is_alive(4321, kernel32=kernel32) is alive
    assert kernel32.opened == [(0x1000, False, 4321)]
    assert kernel32.closed == [77]


@pytest.mark.parametrize(("last_error", "alive"), [(5, True), (87, False)])
def test_windows_open_process_failure_distinguishes_access_denied(
    monkeypatch: pytest.MonkeyPatch,
    last_error: int,
    alive: bool,
) -> None:
    import ctypes

    from shared import process_identity

    monkeypatch.setattr(ctypes, "get_last_error", lambda: last_error, raising=False)
    kernel32 = _FakeKernel32(handle=0)

    assert process_identity._windows_pid_is_alive(4321, kernel32=kernel32) is alive
    assert kernel32.closed == []


def test_windows_start_time_converts_filetime_to_unix_seconds() -> None:
    from shared import process_identity

    unix_seconds = 1_700_000_000.5
    filetime = int(unix_seconds * 10_000_000) + 116_444_736_000_000_000
    kernel32 = _FakeKernel32(filetime=filetime)

    assert process_identity._windows_process_start_time(4321, kernel32=kernel32) == unix_seconds
    assert kernel32.closed == [77]


def test_process_identity_probes_distinguish_live_and_dead_pids() -> None:
    from shared.process_identity import pid_is_alive, process_start_time

    dead = _dead_pid()
    assert pid_is_alive(os.getpid()) is True
    assert pid_is_alive(dead) is False
    assert pid_is_alive(0) is False

    start = process_start_time(os.getpid())
    if start is None:
        pytest.skip("process start time is not available on this platform")
    assert start == process_start_time(os.getpid())
    assert 0 < start <= time.time() + 1
    assert process_start_time(dead) is None
