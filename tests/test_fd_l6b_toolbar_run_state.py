"""L6b-3: the toolbar Run/Stop buttons follow the shared run state; toolbar Run never stops a task."""

from __future__ import annotations

import os
import threading
from types import SimpleNamespace
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app_desktop.workers_core import CalcResult
from app_desktop.workers_qt import CalcWorker


class _BlockingCalcWorker(CalcWorker):
    """A CalcWorker whose job blocks until released or stopped."""

    def __init__(self) -> None:
        super().__init__(SimpleNamespace(verbose=False, lang="zh"))
        self.release = threading.Event()

    def _run_job(self) -> CalcResult:
        while not self.release.wait(0.01):
            self._check_cancelled()
        return CalcResult(mode="none", logs=[], warnings=[], payload={})


@pytest.fixture  # type: ignore[untyped-decorator]
def window(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    win = ExtrapolationWindow()
    win._apply_language("zh")
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    yield win
    worker = win._calc_worker
    if worker is not None:
        worker.release.set()
        qtbot.waitUntil(lambda: win._calc_worker is None, timeout=10000)


def _start_blocking_worker(window: Any) -> _BlockingCalcWorker:
    worker = _BlockingCalcWorker()
    worker.finished_ok.connect(window._on_calc_finished)
    worker.failed.connect(window._on_calc_failed)
    worker.finished.connect(window._on_calc_thread_done)
    worker.cancelled.connect(window._on_worker_cancelled)
    window._calc_worker = worker
    window._start_worker_with_workbench_result_state(worker)
    return worker


def _toolbar_state(window: Any) -> tuple[bool, bool]:
    return window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()


def test_toolbar_run_and_stop_follow_the_run_state(window: Any, qtbot: Any) -> None:
    assert _toolbar_state(window) == (True, False)

    worker = _start_blocking_worker(window)
    assert _toolbar_state(window) == (False, True)
    window._apply_language("en")
    assert _toolbar_state(window) == (False, True)

    worker.release.set()
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)
    assert _toolbar_state(window) == (True, False)
    window._apply_language("zh")
    assert _toolbar_state(window) == (True, False)


def test_toolbar_run_never_stops_a_running_task(window: Any, qtbot: Any) -> None:
    worker = _start_blocking_worker(window)

    # Trigger the toolbar Run action itself, bypassing its disabled state.
    window.workbench_run_button.clicked.emit()
    QApplication.processEvents()

    assert not worker._stop_requested
    assert worker.isRunning()
    assert window._calc_worker is worker
    assert window._datalab_run_state == "stop"
    assert _toolbar_state(window) == (False, True)


def test_toolbar_stop_stops_the_running_task(window: Any, qtbot: Any) -> None:
    worker = _start_blocking_worker(window)

    qtbot.mouseClick(window.workbench_stop_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)

    assert worker._stop_requested
    assert _toolbar_state(window) == (True, False)
    assert "任务已取消" in window.log_edit.toPlainText()


def test_toolbar_run_starts_a_calculation_when_idle(window: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(window, "run_calculation", lambda: calls.append("run"))

    window.workbench_run_button.click()

    assert calls == ["run"]


def test_toolbar_does_not_reference_missing_window_methods(window: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    hijacked: list[str] = []
    monkeypatch.setattr(window, "run_calculation", lambda: hijacked.append("run_calculation"))
    monkeypatch.setattr(window, "_stop_current_worker", lambda: hijacked.append("_stop_current_worker"))
    monkeypatch.setattr(window, "_show_docs", lambda *_: hijacked.append("_show_docs"))
    monkeypatch.setattr(window, "_check_for_updates", lambda *_: hijacked.append("_check_for_updates"))
    # Names the toolbar must not resolve: the window has no such methods.
    for missing in ("run_extrapolation", "stop_calculation", "_open_docs", "check_for_updates"):
        assert not hasattr(type(window), missing), missing
        monkeypatch.setattr(window, missing, lambda *_, name=missing: hijacked.append(name), raising=False)
    window.workbench_stop_button.setEnabled(True)

    window.workbench_run_button.click()
    window.workbench_stop_button.click()
    window.docs_button.click()
    window.check_updates_button.click()

    assert hijacked == ["run_calculation", "_stop_current_worker", "_show_docs", "_check_for_updates"]
