from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Any

import pytest


class _Window:
    def __init__(self) -> None:
        self.warnings: list[tuple[str, str]] = []

    def is_english(self) -> bool:
        return False

    def warning(self, title: str, message: str) -> None:
        self.warnings.append((title, message))

    def information(self, *_args: object) -> None:
        return None

    def ask_update(self, *_args: object, **_kwargs: object) -> str:
        return "later"

    def exit_for_update(self) -> None:
        return None


def _disable_window_update_timers(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_desktop.update_controller import UpdateController

    monkeypatch.setattr(UpdateController, "maybe_show_startup_update_notice", lambda _self: None)
    monkeypatch.setattr(UpdateController, "maybe_auto_check", lambda _self: None)


def test_update_threads_do_not_count_as_running_calculation() -> None:
    from app_desktop.window_extrapolation_mixin import WindowExtrapolationMixin

    class RunningThread:
        def isRunning(self) -> bool:
            return True

    class Window(WindowExtrapolationMixin):
        _calc_worker = None
        _fit_worker = None
        _root_worker = None
        _latex_compile_worker = None
        _update_controller = type("Controller", (), {"_check_thread": RunningThread()})()

    assert Window()._has_running_worker() is False


def test_update_activity_check_includes_older_timed_out_check_threads() -> None:
    from app_desktop.window_extrapolation_mixin import WindowExtrapolationMixin

    class RunningThread:
        def isRunning(self) -> bool:
            return True

    class Window(WindowExtrapolationMixin):
        _calc_worker = None
        _fit_worker = None
        _root_worker = None
        _latex_compile_worker = None
        _update_controller = type(
            "Controller",
            (),
            {"_check_thread": None, "_check_tasks": {1: (RunningThread(), object(), object())}},
        )()

    assert Window()._has_running_update_worker() is True


def test_update_thread_does_not_block_toolbar_run_or_workspace_guard(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from app_desktop.window import ExtrapolationWindow

    _disable_window_update_timers(monkeypatch)
    class RunningThread:
        def isRunning(self) -> bool:
            return True

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window._update_controller = SimpleNamespace(
        _check_thread=RunningThread(), _download_thread=None, _verify_thread=None
    )
    invoked: list[bool] = []
    window.run_calculation = lambda: invoked.append(True)  # type: ignore[method-assign]

    window._start_calculation_if_idle()

    assert invoked == [True]
    assert window._workspace_guard_running() is True
    window._update_controller = None


def test_close_confirms_and_cancels_update_threads_without_terminating_them(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QMessageBox

    from app_desktop.window import ExtrapolationWindow

    _disable_window_update_timers(monkeypatch)
    class RunningThread:
        def isRunning(self) -> bool:
            return True

    class Controller:
        _check_thread = RunningThread()
        _download_thread = None
        _verify_thread = None

        def __init__(self) -> None:
            self.cancel_waits: list[int] = []

        def cancel_and_wait(self, timeout_ms: int) -> None:
            self.cancel_waits.append(timeout_ms)

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    controller = Controller()
    window._update_controller = controller
    monkeypatch.setattr(
        QMessageBox, "question", lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes
    )
    event = QCloseEvent()

    window.closeEvent(event)

    assert event.isAccepted()
    assert controller.cancel_waits == [2000]
    controller._check_thread = None


def test_download_worker_reports_requested_cancellation_separately() -> None:
    from app_desktop.update_download_worker import UpdateDownloadWorker
    from shared.update_payload import InstallerAsset, UpdatePayloadError

    def cancelled(_asset: InstallerAsset, **_kwargs: object) -> Path:
        raise UpdatePayloadError("下载已取消 / Download cancelled")

    worker = UpdateDownloadWorker(
        InstallerAsset("macos", "DataLab.pkg", "https://github.com/a", "0" * 64, 1),
        cancelled,
    )
    cancelled_events: list[bool] = []
    failed_events: list[str] = []
    worker.cancelled.connect(lambda: cancelled_events.append(True))
    worker.failed.connect(failed_events.append)
    worker.cancel()
    worker.run()

    assert cancelled_events == [True]
    assert failed_events == []


def test_download_worker_rechecks_cancel_after_successful_return(tmp_path: Path) -> None:
    from app_desktop.update_download_worker import UpdateDownloadWorker
    from shared.update_payload import InstallerAsset

    installer = tmp_path / "DataLab.pkg"
    installer.write_bytes(b"installer")

    def complete(_asset: InstallerAsset, **_kwargs: object) -> Path:
        return installer

    worker = UpdateDownloadWorker(
        InstallerAsset("macos", installer.name, "https://github.com/a", "0" * 64, 9),
        complete,
    )
    cancelled_events: list[bool] = []
    finished_events: list[Path] = []
    worker.cancelled.connect(lambda: cancelled_events.append(True))
    worker.finished.connect(finished_events.append)
    worker.cancel()
    worker.run()

    assert cancelled_events == [True]
    assert finished_events == []


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
def test_qt_check_progress_and_timeout_are_manual_only(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
    manual: bool, timeout: bool,
) -> None:
    from PySide6.QtWidgets import QProgressDialog

    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    created: list[QProgressDialog] = []
    original = QProgressDialog

    def recording_dialog(*args: Any, **kwargs: Any) -> QProgressDialog:
        dialog = original(*args, **kwargs)
        created.append(dialog)
        return dialog

    monkeypatch.setattr("PySide6.QtWidgets.QProgressDialog", recording_dialog)
    release = threading.Event()
    def check() -> UpdateCheckResult:
        if timeout:
            release.wait()
        return UpdateCheckResult("up-to-date", "2.3.0")

    window = _Window()
    original_warning = window.warning

    def warning(title: str, message: str) -> None:
        release.set()
        original_warning(title, message)

    window.warning = warning
    controller = UpdateController(window, check_for_updates=check, check_timeout=0.5)
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    marked: list[object] = []

    def mark_checked(value: object) -> None:
        marked.append(value)
        if timeout:
            release.set()

    controller._preferences.mark_checked = mark_checked  # type: ignore[method-assign]
    controller._run_check(manual=manual)
    try:
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=2000)
        assert bool(created) is manual
        assert bool(window.warnings) is (manual and timeout)
        if not manual:
            assert len(marked) == 1
        else:
            assert marked == []
    finally:
        release.set()
        controller.cancel_and_wait(1000)


def test_cancelled_download_releases_resources_without_warning(tmp_path: Path) -> None:
    from app_desktop.update_controller import UpdateController, UpdateState

    window = _Window()
    controller = UpdateController(window)
    controller.state = UpdateState.DOWNLOADING
    partial = tmp_path / "datalab-cancelled.part"
    partial.write_bytes(b"partial")
    controller._download_partial = partial

    class Lock:
        released = False

        def __exit__(self, *_args: object) -> None:
            self.released = True

    class Dialog:
        closed = False

        def finish_and_close(self) -> None:
            self.closed = True

    lock, dialog = Lock(), Dialog()
    controller._download_lock = lock  # type: ignore[assignment]
    controller._download_dialog = dialog
    controller._download_cancelled()

    assert controller.state is UpdateState.IDLE
    assert controller._download_partial is None
    assert lock.released is True
    assert dialog.closed is True
    assert not partial.exists()
    assert window.warnings == []


def test_failed_installer_launch_removes_staging_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    source = tmp_path / "DataLab.exe"
    payload = b"verified installer"
    source.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(update_installer.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(update_installer.platform, "system", lambda: "Windows")
    monkeypatch.setattr(update_installer.subprocess, "Popen", lambda _argv: (_ for _ in ()).throw(OSError("no launch")))

    with pytest.raises(update_installer.InstallerLaunchError):
        update_installer.launch_installer(
            source, platform_key="windows-x64", expected_sha256=digest, expected_size=len(payload)
        )

    assert list(tmp_path.glob("datalab-update-*")) == []


def test_stale_owned_update_staging_directory_is_reclaimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    monkeypatch.setattr(update_installer.tempfile, "tempdir", str(tmp_path))
    source = tmp_path / "DataLab.exe"
    source.write_bytes(b"old")
    staged = update_installer._stage_verified(source, hashlib.sha256(b"old").hexdigest(), 3)
    stale = staged.parent
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stale, (old, old))

    update_installer.cleanup_stale_staging_dirs(stale.parent, max_age_seconds=24 * 60 * 60)

    assert not stale.exists()


def test_cleanup_preserves_unrelated_private_directory_with_reserved_prefix(
    tmp_path: Path,
) -> None:
    from app_desktop import update_installer

    unrelated = tmp_path / "datalab-update-personal"
    unrelated.mkdir(mode=0o700)
    (unrelated / "notes.txt").write_text("keep", encoding="utf-8")
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(unrelated, (old, old))

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert unrelated.is_dir()
    assert (unrelated / "notes.txt").read_text(encoding="utf-8") == "keep"


def test_cleanup_preserves_unmarked_legacy_app_staging_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    monkeypatch.setattr(update_installer.tempfile, "tempdir", str(tmp_path))
    stale = tmp_path / "datalab-update-legacy"
    stale.mkdir(mode=0o700)
    (stale / "DataLab.pkg").write_bytes(b"old installer")
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stale, (old, old))

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert stale.is_dir()
    assert (stale / "DataLab.pkg").read_bytes() == b"old installer"


def test_controller_startup_runs_staging_recovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from app_desktop import update_controller

    calls: list[bool] = []
    monkeypatch.setattr(update_controller, "cleanup_stale_staging_dirs", lambda: calls.append(True))

    update_controller.UpdateController(_Window())

    assert calls == [True]


def test_download_connect_uses_configured_timeout_and_read_polling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from shared import update_payload

    payload = b"slow connect payload"
    asset = update_payload.InstallerAsset(
        "macos", "DataLab.pkg", "https://github.com/DataLab.pkg",
        hashlib.sha256(payload).hexdigest(), len(payload),
    )
    observed: list[float] = []

    class PollingResponse:
        pass

    class Response(PollingResponse):
        def __init__(self) -> None:
            self.socket_timeout: float | None = None
            self.stream = io.BytesIO(payload)

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def set_poll_callback(self, _callback: Any, value: float) -> None:
            self.socket_timeout = value

        def read1(self, size: int) -> bytes:
            return self.stream.read(size)

        def read(self, size: int) -> bytes:
            return self.stream.read(size)

    response = Response()

    def delayed_open(_request: Any, timeout: float) -> Response:
        observed.append(timeout)
        time.sleep(1.05)
        return response

    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(update_payload, "_urlopen", delayed_open)
    monkeypatch.setattr(update_payload, "_PollingHTTPResponse", PollingResponse)

    result = update_payload.download_and_verify_installer(
        asset, timeout=3.0, stall_timeout=5.0, total_timeout=5.0
    )

    assert result.read_bytes() == payload
    assert observed == [3.0]
    assert response.socket_timeout is not None and response.socket_timeout <= 1.0


def test_formula_preview_caps_rows_length_and_keeps_full_subscripts(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_desktop import formula_preview

    rows = formula_preview.equation_preview_rows("\n".join(f"x = {i}" for i in range(25)))

    assert len(rows) == 20
    assert rows[-1][1] == "F_{20}"
    assert "仅预览前 20 个方程 / Previewing the first 20 equations" in formula_preview._preview_limit_message(25)
    assert all(len(expression) <= 2000 for expression, _lhs in rows)


def test_inline_formula_preview_keeps_truncation_notice_for_expanded_preview(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from app_desktop import formula_preview

    label = formula_preview.FormulaPreviewLabel()
    qtbot.addWidget(label)
    monkeypatch.setattr(
        formula_preview, "render_formula_rows",
        lambda *_args, **_kwargs: SimpleNamespace(ok=False, png_bytes=b""),
    )
    source = "\n".join(f"x={index}" for index in range(25))
    rows = formula_preview.equation_preview_rows(source)

    formula_preview.update_formula_preview_with_empty_text(label, source, formulas=rows)

    assert label._preview_formulas is not None
    assert getattr(label._preview_formulas, "truncated", False) is True


def test_inline_formula_preview_bounds_fallback_and_mentions_truncation(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from app_desktop import formula_preview

    label = formula_preview.FormulaPreviewLabel()
    qtbot.addWidget(label)
    monkeypatch.setattr(
        formula_preview, "render_formula_rows",
        lambda *_args, **_kwargs: SimpleNamespace(ok=False, png_bytes=b""),
    )
    source = "\n".join(f"x={index}" for index in range(25)) + "\n" + "z" * 5000
    rows = formula_preview.equation_preview_rows(source)

    formula_preview.update_formula_preview_with_empty_text(label, source, formulas=rows)

    assert len(label.text()) < len(source)
    assert "仅预览前 20 个方程" in label.text()


def test_single_overlong_root_equation_keeps_preview_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from app_desktop.views import root_solving

    captured: dict[str, Any] = {}
    monkeypatch.setattr(
        root_solving, "open_formula_preview_dialog",
        lambda *args, **kwargs: captured.update(args=args, kwargs=kwargs),
    )
    owner = SimpleNamespace(
        root_equations_edit=SimpleNamespace(toPlainText=lambda: "x=" + "1" * 1500)
    )

    root_solving.open_root_formula_preview(owner)

    assert "formulas" in captured["kwargs"]
    assert getattr(captured["kwargs"]["formulas"], "truncated", False) is True


def test_identical_table_paste_does_not_mark_workspace_dirty(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent, QKeySequence
    from PySide6.QtWidgets import QApplication, QTableWidgetItem

    from app_desktop.window import ExtrapolationWindow

    _disable_window_update_timers(monkeypatch)
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    table = window.manual_table
    table.setRowCount(2)
    table.setColumnCount(2)
    table.setHorizontalHeaderLabels(["x", "y"])
    for row, values in enumerate((("1", "2"), ("", ""))):
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(value))
    window._workspace_dirty = False
    QApplication.clipboard().setText("x\ty\n1\t2\n")
    paste = QKeySequence(QKeySequence.StandardKey.Paste)[0]
    QApplication.sendEvent(
        table, QKeyEvent(QEvent.Type.KeyPress, paste.key(), paste.keyboardModifiers())
    )

    assert window._workspace_dirty is False
