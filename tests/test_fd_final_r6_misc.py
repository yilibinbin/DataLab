"""R6: update-check timeout tests accept both legitimate timeout paths."""
from __future__ import annotations

import threading
from typing import Any

import pytest


class _Window:
    def __init__(self) -> None:
        self.warnings: list[tuple[str, str]] = []
        self.informations: list[tuple[str, str]] = []

    def is_english(self) -> bool:
        return False

    def warning(self, title: str, message: str) -> None:
        self.warnings.append((title, message))

    def information(self, title: str, message: str) -> None:
        self.informations.append((title, message))


@pytest.mark.parametrize("manual", [False, True])
def test_worker_detected_timeout_is_reported_like_a_timer_timeout(qtbot: Any, manual: bool) -> None:
    """The worker may notice the expired deadline before the Qt timer fires; users must see a timeout either way."""
    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    window = _Window()
    controller = UpdateController(window, check_for_updates=lambda: None, check_timeout=0.05)
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    expired = threading.Event()

    def check() -> UpdateCheckResult:
        # Block the GUI-side timer out of the race: return only after the deadline has passed,
        # so the worker's own remaining() check raises before the timer slot runs.
        expired.wait(2)
        return UpdateCheckResult("up-to-date", "2.3.0")

    controller.check_for_updates = check
    marked: list[object] = []
    controller._preferences.mark_checked = marked.append  # type: ignore[method-assign]
    handled: list[tuple[str, str]] = []
    original_handle = controller._handle_result

    def handle(result, **kwargs):  # type: ignore[no-untyped-def]
        handled.append((result.status, result.error))
        return original_handle(result, **kwargs)

    controller._handle_result = handle  # type: ignore[method-assign]
    controller._run_check(manual=manual)
    try:
        # Keep the Qt event loop from running the timer slot until the worker has finished.
        import time

        time.sleep(0.2)
        expired.set()
        assert controller._check_thread.wait(2000)  # type: ignore[union-attr]
        # Stop the GUI-side timer so only the worker's own timeout report can be delivered.
        controller._check_timer.stop()  # type: ignore[union-attr]
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=5000)
        assert len(handled) == 1
        status, error = handled[0]
        assert status == "unavailable"
        assert "Update check timed out" in error
        _assert_timeout_outcome(window, marked, manual=manual)
    finally:
        expired.set()
        controller.cancel_and_wait(1000)


def _assert_timeout_outcome(window: _Window, marked: list[object], *, manual: bool) -> None:
    """User-visible timeout: a manual check warns with the timeout text; an automatic one records the attempt."""
    if manual:
        assert len(window.warnings) == 1
        message = window.warnings[0][1]
        assert "Update check timed out" in message or "检查更新超时" in message
        assert window.informations == []
        assert marked == []
    else:
        assert window.warnings == []
        assert len(marked) == 1
