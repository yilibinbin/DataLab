"""L6b-2: a busy indicator and elapsed-time label are shown while a calculation worker runs."""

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
    """A CalcWorker whose job blocks until released or stopped, optionally failing."""

    def __init__(self, *, fail: bool = False) -> None:
        super().__init__(SimpleNamespace(verbose=False, lang="zh"))
        self.release = threading.Event()
        self.fail = fail

    def _run_job(self) -> CalcResult:
        while not self.release.wait(0.01):
            self._check_cancelled()
        if self.fail:
            raise ValueError("模拟失败 / Simulated failure")
        return CalcResult(mode="none", logs=[], warnings=[], payload={})


class _FakeClock:
    def __init__(self) -> None:
        self.ms = 0
        self.starts = 0

    def start(self) -> None:
        self.starts += 1
        self.ms = 0

    def elapsed(self) -> int:
        return self.ms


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


def _start_blocking_worker(window: Any, **kwargs: Any) -> _BlockingCalcWorker:
    worker = _BlockingCalcWorker(**kwargs)
    worker.finished_ok.connect(window._on_calc_finished)
    worker.failed.connect(window._on_calc_failed)
    worker.finished.connect(window._on_calc_thread_done)
    worker.cancelled.connect(window._on_worker_cancelled)
    window._calc_worker = worker
    window._start_worker_with_workbench_result_state(worker)
    return worker


def _indicator_shown(window: Any) -> bool:
    return not window.workbench_run_progress_row.isHidden()


def test_progress_indicator_and_elapsed_label_track_a_running_worker(
    window: Any,
    qtbot: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(window, "_run_elapsed_clock", clock, raising=False)
    assert not _indicator_shown(window)
    assert not window._run_progress_timer.isActive()

    worker = _start_blocking_worker(window)

    assert _indicator_shown(window)
    assert window.workbench_run_progress_row.isVisibleTo(window)
    bar = window.workbench_run_progress_bar
    assert (bar.minimum(), bar.maximum()) == (0, 0)
    assert window.workbench_run_elapsed_label.text() == "00:00"
    assert window._run_progress_timer.isActive()
    assert window._run_progress_timer.interval() == 1000

    clock.ms = 42_000
    qtbot.waitUntil(lambda: window.workbench_run_elapsed_label.text() == "00:42", timeout=3000)

    window._apply_language("en")
    assert clock.starts == 1
    assert _indicator_shown(window)
    assert window.workbench_run_elapsed_label.text() == "00:42"

    worker.release.set()
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)
    assert not _indicator_shown(window)
    assert not window._run_progress_timer.isActive()


@pytest.mark.parametrize("outcome", ["cancelled", "failed"])
def test_progress_indicator_stops_when_the_worker_is_cancelled_or_fails(
    window: Any,
    qtbot: Any,
    outcome: str,
) -> None:
    worker = _start_blocking_worker(window, fail=outcome == "failed")
    assert _indicator_shown(window)

    if outcome == "cancelled":
        qtbot.mouseClick(window.workbench_stop_button, Qt.MouseButton.LeftButton)
    else:
        worker.release.set()
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)

    assert not _indicator_shown(window)
    assert not window._run_progress_timer.isActive()


def test_progress_indicator_stops_when_the_worker_fails_to_start(window: Any) -> None:
    class _UnstartableWorker:
        def start(self) -> None:
            raise RuntimeError("cannot start")

    with pytest.raises(RuntimeError, match="cannot start"):
        window._start_worker_with_workbench_result_state(_UnstartableWorker())

    assert not _indicator_shown(window)
    assert not window._run_progress_timer.isActive()


def test_progress_indicator_has_bilingual_accessible_names(window: Any) -> None:
    window._apply_language("en")
    assert window.workbench_run_progress_bar.accessibleName() == "Calculation in progress"
    assert window.workbench_run_elapsed_label.accessibleDescription() == "Elapsed time"
    window._apply_language("zh")
    assert window.workbench_run_progress_bar.accessibleName() == "计算进行中"
    assert window.workbench_run_elapsed_label.accessibleDescription() == "已用时间"


@pytest.mark.parametrize(
    ("elapsed_ms", "text"),
    [(0, "00:00"), (999, "00:00"), (42_000, "00:42"), (599_000, "09:59"), (3_725_000, "1:02:05"), (-5, "00:00")],
)
def test_elapsed_time_format(elapsed_ms: int, text: str) -> None:
    from app_desktop.workbench_results import format_run_elapsed

    assert format_run_elapsed(elapsed_ms) == text
