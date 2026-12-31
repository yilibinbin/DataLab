"""L6b-1: advanced statistics workflows run on a background worker and can be stopped."""

from __future__ import annotations

import os
import threading
import time
from types import SimpleNamespace
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from mpmath import mp
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

# Safety net only: every test releases the handler explicitly. A short value raced with
# a GUI thread slowed by earlier tests in long serial runs (the handler gave up first).
_HANDLER_DEADLINE_SECONDS = 60.0
_PRECISION = 37

_EXPECTED_RESULT_KIND = {
    "bootstrap_confidence_intervals": "statistics_bootstrap",
    "covariance_correlation": "statistics_matrix",
    "grouped_statistics": "statistics_grouped",
    "hypothesis_tests": "statistics_hypothesis_test",
    "time_series_rolling": "statistics_time_series",
}
WORKFLOWS = sorted(_EXPECTED_RESULT_KIND)


@pytest.fixture  # type: ignore[untyped-decorator]
def slow_statistics_handler(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Replace the core statistics handler with one that blocks until released or cancelled."""
    from datalab_core import service_factory
    from datalab_core.jobs import JobMode
    from datalab_core.session import CoreJobCancelled, check_cancelled

    real_handler = service_factory._CORE_HANDLER_REGISTRY[JobMode.STATISTICS]
    state = SimpleNamespace(
        started=threading.Event(),
        release=threading.Event(),
        cancelled=threading.Event(),
        thread_ids=set(),
        observed_dps=[],
    )

    def slow_handler(request: Any) -> Any:
        state.thread_ids.add(threading.get_ident())
        state.observed_dps.append(mp.dps)
        state.started.set()
        deadline = time.monotonic() + _HANDLER_DEADLINE_SECONDS
        while not state.release.is_set():
            try:
                check_cancelled()
            except CoreJobCancelled:
                state.cancelled.set()
                raise
            if time.monotonic() > deadline:
                raise RuntimeError("slow statistics handler was never released")
            time.sleep(0.01)
        return real_handler(request)

    monkeypatch.setitem(service_factory._CORE_HANDLER_REGISTRY, JobMode.STATISTICS, slow_handler)
    yield state
    state.release.set()


@pytest.fixture  # type: ignore[untyped-decorator]
def window(qtbot: Any, monkeypatch: pytest.MonkeyPatch, slow_statistics_handler: Any) -> Any:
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
    slow_statistics_handler.release.set()
    qtbot.waitUntil(lambda: not win._has_running_worker(), timeout=15000)


def _select(combo: Any, value: str) -> None:
    index = combo.findData(value)
    assert index >= 0, value
    combo.setCurrentIndex(index)


def _configure_workflow(window: Any, workflow: str) -> None:
    data = {
        "bootstrap_confidence_intervals": "A\n1\n2\n3\n4\n",
        "covariance_correlation": "A B\n1 2\n2 4\n3 6\n",
        "grouped_statistics": "Group\tA\tB\ncontrol\t1\t10\ntreated\t2\t20\ncontrol\t3\t30\n",
        "hypothesis_tests": "A\n2\n3\n4\n5\n6\n",
        "time_series_rolling": "t A sigma\np1 1.0 0.1\np2 3.0 0.2\np3 5.0 0.3\n",
    }[workflow]
    _select(window.mode_combo, "statistics")
    window._data_stack.setCurrentIndex(1)
    window.manual_data_edit.setPlainText(data)
    window.generate_plots_checkbox.setChecked(False)
    window.mpmath_precision_spin.setValue(_PRECISION)
    _select(window.stats_workflow_combo, workflow)
    window.stats_value_column_edit.setText("A, B" if workflow in {"covariance_correlation", "grouped_statistics"} else "A")
    if workflow == "bootstrap_confidence_intervals":
        _select(window.stats_bootstrap_target_combo, "mean")
        window.stats_bootstrap_resamples_spin.setValue(100)
        window.stats_bootstrap_seed_edit.setText("42")
    elif workflow == "grouped_statistics":
        window.stats_group_column_edit.setText("Group")
    elif workflow == "hypothesis_tests":
        _select(window.stats_hypothesis_test_combo, "one_sample_t")
        window.stats_hypothesis_null_edit.setText("3")
        window.stats_hypothesis_alpha_edit.setText("0.05")
    elif workflow == "time_series_rolling":
        _select(window.stats_time_series_method_combo, "rolling_mean")
        window.stats_sigma_column_edit.setText("sigma")
        window.stats_time_series_time_column_edit.setText("t")
        window.stats_time_series_window_size_spin.setValue(2)
        window.stats_time_series_min_periods_spin.setValue(2)
    QApplication.processEvents()


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_statistics_workflow_runs_off_gui_thread_and_renders_result(
    window: Any,
    qtbot: Any,
    slow_statistics_handler: Any,
    workflow: str,
) -> None:
    _configure_workflow(window, workflow)

    started_at = time.monotonic()
    window.run_calculation()
    blocked_for = time.monotonic() - started_at

    assert blocked_for < 1.0, f"run_calculation blocked the GUI thread for {blocked_for:.1f}s"
    qtbot.waitUntil(slow_statistics_handler.started.is_set, timeout=5000)
    assert window._has_running_worker()
    assert window._datalab_run_state == "stop"
    assert (window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()) == (False, True)
    ticks: list[str] = []
    QTimer.singleShot(0, lambda: ticks.append("tick"))
    qtbot.waitUntil(lambda: ticks == ["tick"], timeout=2000)
    assert threading.main_thread().ident not in slow_statistics_handler.thread_ids
    assert slow_statistics_handler.observed_dps[0] == _PRECISION

    slow_statistics_handler.release.set()
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=15000)

    assert window._last_result_kind == _EXPECTED_RESULT_KIND[workflow]
    assert window._csv_rows
    assert window.result_edit.toPlainText().strip()
    assert window._datalab_run_state == "run"
    assert (window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()) == (True, False)
    assert window.tabs.currentIndex() == window.result_tab_index


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_statistics_workflow_stop_cancels_running_service(
    window: Any,
    qtbot: Any,
    slow_statistics_handler: Any,
    workflow: str,
) -> None:
    _configure_workflow(window, workflow)

    window.run_calculation()
    qtbot.waitUntil(slow_statistics_handler.started.is_set, timeout=5000)
    assert window._datalab_run_state == "stop"
    assert (window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()) == (False, True)
    qtbot.mouseClick(window.workbench_stop_button, Qt.MouseButton.LeftButton)

    qtbot.waitUntil(slow_statistics_handler.cancelled.is_set, timeout=5000)
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)
    assert window._datalab_run_state == "run"
    assert (window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()) == (True, False)
    assert window._workbench_result_state != "running"
    assert window._last_result_kind is None
    assert not window._csv_rows
    assert "任务已取消" in window.log_edit.toPlainText()


def test_statistics_workflow_compute_error_reports_failure_and_returns_to_idle(
    window: Any,
    qtbot: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datalab_core import service_factory
    from datalab_core.jobs import JobMode

    messages: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "critical",
        lambda _parent, title, text, *args, **kwargs: messages.append((title, text)) or QMessageBox.StandardButton.Ok,
    )

    def failing_handler(_request: Any) -> Any:
        raise ValueError("统计核心失败 / Statistics core failed")

    monkeypatch.setitem(service_factory._CORE_HANDLER_REGISTRY, JobMode.STATISTICS, failing_handler)
    _configure_workflow(window, "hypothesis_tests")

    window.run_calculation()
    qtbot.waitUntil(lambda: window._calc_worker is None, timeout=10000)

    assert messages == [("计算失败", "统计核心失败")]
    assert window._workbench_result_state == "failed"
    assert window._datalab_run_state == "run"
    assert (window.workbench_run_button.isEnabled(), window.workbench_stop_button.isEnabled()) == (True, False)
