from __future__ import annotations

import hashlib
import socket
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, Mock

import pytest

from shared import update_payload
from shared.update_payload import InstallerAsset, UpdatePayload, UpdatePayloadError

_REAL_URLOPEN = update_payload._urlopen


@pytest.fixture(autouse=True)
def isolated_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    # Any unmocked network/installer boundary fails before it can have side effects.
    monkeypatch.setattr(update_payload, "_urlopen", lambda *_a, **_k: pytest.fail("real network forbidden"))
    monkeypatch.setattr("shared.update_checker._urlopen", lambda *_a, **_k: pytest.fail("real network forbidden"))
    monkeypatch.setattr("app_desktop.update_installer.subprocess.Popen", lambda *_a, **_k: pytest.fail("real installer forbidden"))


def asset() -> InstallerAsset:
    return InstallerAsset("macos", "DataLab.pkg", "https://github.com/pkg", hashlib.sha256(b"pkg").hexdigest(), 3)


class TimeoutResponse:
    def __init__(self, timeout: float, *, cancel: threading.Event | None = None, recover: bool = False) -> None:
        self.timeout = timeout
        self.cancel = cancel
        self.recover = recover
        self.reads = 0

    def __enter__(self) -> TimeoutResponse:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def read(self, _size: int) -> bytes:
        self.reads += 1
        if self.recover and self.reads > 2:
            return b"pkg" if self.reads == 3 else b""
        # An offline socket timeout; cancellation arrives while read() is blocked.
        if self.cancel is not None:
            self.cancel.set()
        time.sleep(min(self.timeout, 0.05))
        raise socket.timeout("slow socket")


def test_blocked_read_cancel_is_observed_within_one_poll_and_cleans_part(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cancel = threading.Event()
    timeouts: list[float] = []

    def open_response(_request: Any, timeout: float) -> TimeoutResponse:
        timeouts.append(timeout)
        return TimeoutResponse(timeout, cancel=cancel)

    monkeypatch.setattr(update_payload, "_urlopen", open_response)
    started = time.monotonic()
    with pytest.raises(UpdatePayloadError, match="cancelled"):
        update_payload.download_and_verify_installer(asset(), cancel_check=cancel.is_set)
    assert time.monotonic() - started < 1.5
    assert timeouts == [update_payload.DEFAULT_DOWNLOAD_TIMEOUT]
    assert not (tmp_path / "DataLab.pkg.part").exists()


@pytest.mark.parametrize(("stall", "total", "message"), [(0.12, 5.0, "stalled"), (5.0, 0.12, "timed out")])
def test_short_read_timeouts_preserve_configured_deadlines(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stall: float, total: float, message: str) -> None:
    responses: list[TimeoutResponse] = []

    def open_response(_request: Any, timeout: float) -> TimeoutResponse:
        response = TimeoutResponse(timeout)
        responses.append(response)
        return response

    monkeypatch.setattr(update_payload, "_urlopen", open_response)
    started = time.monotonic()
    with pytest.raises(UpdatePayloadError, match=message):
        update_payload.download_and_verify_installer(asset(), stall_timeout=stall, total_timeout=total)
    elapsed = time.monotonic() - started
    assert 0.12 <= elapsed < 1.5
    assert responses[0].reads >= 2
    assert not (tmp_path / "DataLab.pkg.part").exists()


def test_short_read_timeout_can_recover_without_losing_download(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(update_payload, "_urlopen", lambda _r, timeout: TimeoutResponse(timeout, recover=True))
    assert update_payload.download_and_verify_installer(asset()).read_bytes() == b"pkg"


def test_shutdown_never_terminates_any_update_thread() -> None:
    from app_desktop.update_controller import UpdateController

    controller = UpdateController(Mock(), preferences=Mock())
    threads = [Mock() for _ in range(3)]
    workers = [Mock() for _ in range(3)]
    for kind, thread, worker in zip(("download", "verify", "check"), threads, workers):
        thread.isRunning.return_value = True
        thread.wait.return_value = False
        setattr(controller, f"_{kind}_thread", thread)
        setattr(controller, f"_{kind}_worker", worker)
    controller.cancel_and_wait(5)
    for thread, worker in zip(threads, workers):
        worker.cancel.assert_called_once()
        thread.wait.assert_any_call(5)
        thread.terminate.assert_not_called()


def test_shutdown_deletes_known_part_even_if_downloader_is_still_blocked(qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any) -> None:
    from PySide6.QtWidgets import QWidget
    from app_desktop.update_controller import UpdateController

    caplog.set_level("WARNING", logger="app_desktop.update_controller")
    window = QWidget()
    window.is_english = lambda: False
    window.warning = Mock()
    qtbot.addWidget(window)
    entered, release = threading.Event(), threading.Event()
    partial = tmp_path / "DataLab.pkg.part"
    launch = Mock()
    daemon_flags: list[bool] = []

    def blocked_download(_asset: InstallerAsset, **_kwargs: Any) -> Path:
        daemon_flags.append(threading.current_thread().daemon)
        partial.write_bytes(b"p")
        entered.set()
        release.wait(30)  # released by the test; the cap only bounds a broken run
        return tmp_path / "DataLab.pkg"

    controller = UpdateController(window, download_installer=blocked_download, launch_installer=launch)
    payload = UpdatePayload("2.3.0", "", "", "https://github.com/releases", asset())
    controller._download_and_launch(payload)
    thread = controller._download_thread
    terminate = Mock()
    monkeypatch.setattr(thread, "terminate", terminate, raising=False)
    try:
        qtbot.waitUntil(entered.is_set, timeout=2000)
        started = time.monotonic()
        controller.cancel_and_wait(10)
        assert time.monotonic() - started < 0.5
        assert not partial.exists()
        assert daemon_flags == [True]
        terminate.assert_not_called()
        assert "warning" in caplog.text.lower()
    finally:
        release.set()
        qtbot.waitUntil(lambda: controller._download_thread is None, timeout=3000)
    launch.assert_not_called()
    window.warning.assert_not_called()


@pytest.fixture
def update_window(qtbot: Any) -> Any:
    from PySide6.QtWidgets import QWidget

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.warnings: list[tuple[str, str]] = []
            self.infos: list[tuple[str, str]] = []
            self.questions: list[str] = []

        def is_english(self) -> bool:
            return False

        def warning(self, title: str, message: str) -> None:
            self.warnings.append((title, message))

        def information(self, title: str, message: str) -> None:
            self.infos.append((title, message))

        def ask_update(self, _title: str, message: str, **_kwargs: Any) -> str:
            self.questions.append(message)
            return "later"

    window = Window()
    qtbot.addWidget(window)
    return window


def test_check_deadline_reports_while_blocked_and_ignores_old_generation(qtbot: Any, update_window: Any) -> None:
    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    release_old, release_new = threading.Event(), threading.Event()
    entered_old, entered_new = threading.Event(), threading.Event()
    calls: list[bool] = []

    def blocked_check() -> UpdateCheckResult:
        calls.append(True)
        if len(calls) == 1:
            entered_old.set()
            release_old.wait(30)  # released by the test; the cap only bounds a broken run
            return UpdateCheckResult("up-to-date", "old-version")
        entered_new.set()
        release_new.wait(30)  # released by the test; the cap only bounds a broken run
        return UpdateCheckResult("up-to-date", "new-version")

    controller = UpdateController(update_window, check_for_updates=blocked_check, check_timeout=0.05)
    controller.check_now()
    old_thread = controller._check_thread
    try:
        qtbot.waitUntil(entered_old.is_set, timeout=1000)
        qtbot.waitUntil(lambda: bool(update_window.warnings), timeout=600)
        assert not release_old.is_set()
        assert "超时" in update_window.warnings[0][1]
        assert "timed out" in update_window.warnings[0][1]
        assert controller.state is UpdateState.IDLE
        controller.check_timeout = 2.0
        controller.check_now()
        qtbot.waitUntil(entered_new.is_set, timeout=1000)
        new_thread = controller._check_thread
        with qtbot.waitSignal(old_thread.finished, timeout=1000):
            release_old.set()
        # Drain queued GUI callbacks, including completion and reference cleanup.
        qtbot.wait(30)
        assert controller._check_thread is new_thread
        assert controller.state is UpdateState.CHECKING
        assert update_window.infos == []
        assert len(update_window.warnings) == 1
        release_new.set()
        qtbot.waitUntil(lambda: len(update_window.infos) == 1, timeout=1000)
        assert "new-version" in update_window.infos[0][1]
        assert "old-version" not in update_window.infos[0][1]
    finally:
        release_old.set()
        release_new.set()
        controller.cancel_and_wait(1000)
        qtbot.waitUntil(lambda: controller._check_thread is None, timeout=2000)


def test_check_http_timeouts_use_remaining_budget(qtbot: Any, update_window: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import json
    from app_desktop.update_controller import UpdateController
    from shared import update_checker

    timeouts: list[tuple[str, float]] = []

    class ReleaseResponse:
        def __enter__(self) -> ReleaseResponse:
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def read(self, *_: object) -> bytes:
            time.sleep(0.06)
            return json.dumps({"tag_name": "v999.0.0", "assets": [{"name": "updates.json", "browser_download_url": "https://github.com/updates.json"}]}).encode()

    def latest(_request: Any, *, timeout: float) -> ReleaseResponse:
        timeouts.append(("release", timeout))
        return ReleaseResponse()

    def manifest(_request: Any, timeout: float) -> ReleaseResponse:
        timeouts.append(("manifest", timeout))
        return ReleaseResponse()

    monkeypatch.setattr(update_checker, "_urlopen", latest)
    monkeypatch.setattr(update_payload, "_urlopen", manifest)
    monkeypatch.setattr(update_payload, "current_platform_key", lambda: "macos-arm64")
    monkeypatch.setattr(update_payload, "loads_manifest", lambda _data: {})
    monkeypatch.setattr(update_payload, "select_update_payload", lambda **_kwargs: UpdatePayload("999.0.0", "", "", "https://github.com/releases", asset()))
    controller = UpdateController(update_window, check_timeout=0.4)
    controller.check_now()
    try:
        qtbot.waitUntil(lambda: bool(update_window.questions or update_window.warnings), timeout=1500)
        assert update_window.questions, update_window.warnings
        assert [kind for kind, _ in timeouts] == ["release", "manifest"]
        assert 0 < timeouts[0][1] <= 0.4
        assert 0 < timeouts[1][1] < timeouts[0][1] - 0.03
    finally:
        controller.cancel_and_wait(1000)
        qtbot.waitUntil(lambda: controller._check_thread is None, timeout=2000)


@pytest.mark.parametrize("chunked", [False, True])
def test_http_buffer_survives_poll_timeout_after_partial_body(monkeypatch: pytest.MonkeyPatch, chunked: bool) -> None:
    import http.client
    import io

    class OfflineSocket:
        def __init__(self) -> None:
            self.pending = b""
            if chunked:
                self.chunks = iter([b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n", b"3\r\np", socket.timeout("slow"), b"kg\r\n0\r\n\r\n"])
            else:
                self.chunks = iter([b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\n", b"p", socket.timeout("slow"), b"kg"])

        def makefile(self, *_args: Any, **_kwargs: Any) -> Any:
            return io.BufferedReader(socket.SocketIO(self, "rb"))

        def recv_into(self, buffer: Any) -> int:
            chunk = self.pending or next(self.chunks, b"")
            if isinstance(chunk, Exception):
                raise chunk
            data, self.pending = chunk[:len(buffer)], chunk[len(buffer):]
            buffer[:len(data)] = data
            return len(data)

        def _decref_socketios(self) -> None:
            pass

    # Exercise the real HTTP parser, with offline recv_into instead of a socket.
    response_class = getattr(update_payload, "_PollingHTTPSConnection", http.client.HTTPSConnection).response_class
    response = response_class(OfflineSocket())
    response.begin()
    polls: list[bool] = []
    if hasattr(response, "set_poll_callback"):
        response.set_poll_callback(lambda: polls.append(True))
    try:
        assert response.read(3) == b"pkg"
        assert polls
    finally:
        response.close()

    def offline_open(_handler: Any, connection: Any, _request: Any, **_kwargs: Any) -> Any:
        parsed = connection.response_class(OfflineSocket())
        parsed.begin()
        return parsed

    # Keep the production opener/redirect/HTTPS-handler wiring, replace its socket boundary.
    monkeypatch.setattr(update_payload.urllib.request.AbstractHTTPHandler, "do_open", offline_open)
    monkeypatch.setattr(update_payload, "_urlopen", _REAL_URLOPEN)
    assert update_payload.download_and_verify_installer(asset()).read_bytes() == b"pkg"



@pytest.mark.parametrize("available", [True, False])
def test_signature_errors_include_chinese(monkeypatch: pytest.MonkeyPatch, available: bool) -> None:
    import subprocess
    from app_desktop import update_installer
    from shared.bilingual import _split_dual

    monkeypatch.delenv("DATALAB_ALLOW_UNSIGNED_UPDATE_INSTALLER", raising=False)
    monkeypatch.setattr(update_installer.shutil, "which", lambda _tool: "/fake/pkgutil" if available else None)
    def reject_signature(*_args: Any, **_kwargs: Any) -> None:
        raise subprocess.CalledProcessError(1, ["/fake/pkgutil"])
    monkeypatch.setattr(update_installer.subprocess, "run", reject_signature)
    with pytest.raises(update_installer.InstallerLaunchError) as error:
        update_installer._verify_macos_signature(Path("DataLab.pkg"))
    zh, en = _split_dual(str(error.value))
    assert "签名" in zh
    assert "signature" in en
    assert " / " in str(error.value)


def test_staging_verification_error_includes_chinese(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import io
    from app_desktop import update_installer
    from shared.bilingual import _split_dual

    source = tmp_path / "DataLab.pkg"
    source.write_bytes(b"pkg")
    original_open = Path.open
    opens = 0
    def changed_source(path: Path, *args: Any, **kwargs: Any) -> Any:
        nonlocal opens
        if path == source:
            opens += 1
            if opens == 2:
                return io.BytesIO(b"bad")
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", changed_source)
    with pytest.raises(update_installer.InstallerLaunchError) as error:
        update_installer._stage_verified(source, hashlib.sha256(b"pkg").hexdigest(), 3)
    zh, en = _split_dual(str(error.value))
    assert "暂存" in zh and "校验" in zh
    assert "staged installer verification failed" in en


@pytest.mark.parametrize("error", ["raw download failure", "签名校验失败 / Signature verification failed"])
def test_download_failure_is_localized_for_chinese_ui(update_window: Any, error: str) -> None:
    from app_desktop.update_controller import UpdateController

    controller = UpdateController(update_window)
    controller._download_failed(error)
    assert any("\u4e00" <= char <= "\u9fff" for char in update_window.warnings[0][1])
    assert " / " not in update_window.warnings[0][1]


def test_verify_failure_is_localized_for_chinese_ui(qtbot: Any, update_window: Any, tmp_path: Path) -> None:
    from app_desktop.update_controller import UpdateController

    path = tmp_path / "DataLab.pkg"
    path.write_bytes(b"pkg")
    def failed_launch(*_args: Any) -> bool:
        raise RuntimeError("raw launch failure")
    controller = UpdateController(update_window, launch_installer=failed_launch)
    controller._download_finished(path, UpdatePayload("2.3.0", "", "", "https://github.com/releases", asset()))
    try:
        qtbot.waitUntil(lambda: bool(update_window.warnings), timeout=1500)
        assert "更新失败" in update_window.warnings[0][1]
        assert "raw launch failure" in update_window.warnings[0][1]
    finally:
        controller.cancel_and_wait(1000)
        qtbot.waitUntil(lambda: controller._verify_thread is None, timeout=2000)


def test_check_early_timer_wakeup_preserves_deadline(qtbot: Any, update_window: Any) -> None:
    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    entered, release = threading.Event(), threading.Event()
    def blocked_check() -> UpdateCheckResult:
        entered.set()
        release.wait(30)  # released by the test; the cap only bounds a broken run
        return UpdateCheckResult("up-to-date", "2.3.0")
    controller = UpdateController(update_window, check_for_updates=blocked_check, check_timeout=0.5)
    controller.check_now()
    try:
        qtbot.waitUntil(entered.is_set, timeout=1000)
        # Coarse timers may wake early; an early wakeup must re-arm, not expire the check.
        controller._check_timer.timeout.emit()
        assert update_window.warnings == []
        assert controller.state is UpdateState.CHECKING
        release.set()
        qtbot.waitUntil(lambda: bool(update_window.infos), timeout=1000)
    finally:
        release.set()
        controller.cancel_and_wait(1000)
        qtbot.waitUntil(lambda: controller._check_thread is None, timeout=2000)


def test_late_verify_failure_after_shutdown_does_not_touch_destroyed_dialog(qtbot: Any, update_window: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QProgressDialog
    from shiboken6 import delete
    from app_desktop.update_controller import UpdateController

    entered, release = threading.Event(), threading.Event()
    def blocked_verify(*_args: Any) -> None:
        entered.set()
        release.wait(30)  # released by the test; the cap only bounds a broken run
    monkeypatch.setattr(update_payload, "verify_installer_file", blocked_verify)
    controller = UpdateController(update_window, launch_installer=Mock())
    lock = MagicMock()
    controller._download_lock = lock
    controller._download_finished(tmp_path / "DataLab.pkg", UpdatePayload("2.3.0", "", "", "https://github.com/releases", asset()))
    try:
        qtbot.waitUntil(entered.is_set, timeout=1000)
        controller.cancel_and_wait(10)
        dialog = update_window.findChild(QProgressDialog)
        assert dialog is not None
        delete(dialog)
        # Deliver a queued failure after GUI children have been destroyed.
        controller._verify_bridge.completed(False, "late failure")
        lock.__exit__.assert_called_once()
        assert update_window.warnings == []
    finally:
        release.set()
        qtbot.waitUntil(lambda: controller._verify_thread is None, timeout=2000)


@pytest.mark.parametrize("closing", [True, False])
def test_late_check_cleanup_does_not_touch_destroyed_dialog(qtbot: Any, update_window: Any, closing: bool) -> None:
    from PySide6.QtWidgets import QProgressDialog
    from shiboken6 import delete
    from app_desktop.update_controller import UpdateController
    from shared.update_checker import UpdateCheckResult

    entered, release = threading.Event(), threading.Event()
    def blocked_check() -> UpdateCheckResult:
        entered.set()
        release.wait(30)  # released by the test; the cap only bounds a broken run
        return UpdateCheckResult("up-to-date", "2.3.0")
    controller = UpdateController(update_window, check_for_updates=blocked_check)
    controller.check_now()
    thread, bridge = controller._check_thread, controller._check_bridge
    try:
        qtbot.waitUntil(entered.is_set, timeout=1000)
        if closing:
            controller.cancel_and_wait(10)
        else:
            controller._check_worker.completed.disconnect(bridge.completed)
            bridge.completed(UpdateCheckResult("up-to-date", "2.3.0"), None, "")
        dialog = update_window.findChild(QProgressDialog)
        assert dialog is not None
        delete(dialog)
        thread.finished.disconnect(bridge.thread_finished)
        bridge.thread_finished()
        assert update_window.warnings == []
    finally:
        release.set()
        assert thread.wait(1000)


def test_update_task_thread_survives_qt_object_deletion_at_shutdown() -> None:
    import threading as _threading

    import shiboken6
    from PySide6.QtCore import QCoreApplication

    from app_desktop.update_task_thread import UpdateTaskThread

    QCoreApplication.instance() or QCoreApplication([])
    release = _threading.Event()
    errors: list[BaseException] = []
    previous_hook = _threading.excepthook
    _threading.excepthook = lambda args: errors.append(args.exc_value)
    try:
        task = UpdateTaskThread(lambda: release.wait(5))
        task.start()
        worker = task._thread
        shiboken6.delete(task)
        release.set()
        worker.join(5)
    finally:
        _threading.excepthook = previous_hook
    assert not worker.is_alive()
    assert errors == []
