"""R5: required statistics columns, first-click preview flush, deterministic update timing, scan evidence rows."""
from __future__ import annotations

import threading
from typing import Any

import pytest
from mpmath import mp
from PySide6.QtCore import Qt, QTimer


@pytest.mark.parametrize("test_kind", ["paired_t", "welch_t", "chi_square_gof"])
def test_hypothesis_rejects_blank_second_column(test_kind):
    from datalab_core.statistics_workflow_requests import (
        HypothesisStatisticsOptions,
        build_hypothesis_statistics_request,
    )

    with pytest.raises(ValueError) as error:
        build_hypothesis_statistics_request(
            headers=["v", "", ""],
            rows=[["1", "4", "9"], ["2", "5", "8"], ["3", "7", "6"]],
            options=HypothesisStatisticsOptions(test_kind=test_kind, value_column="v", second_column=""),
        )
    chinese, separator, english = str(error.value).partition(" / ")
    assert separator and "列" in chinese and "column" in english.lower()


def test_hypothesis_rejects_blank_value_column_even_without_duplicates():
    from datalab_core.statistics_workflow_requests import (
        HypothesisStatisticsOptions,
        build_hypothesis_statistics_request,
    )

    with pytest.raises(ValueError):
        build_hypothesis_statistics_request(
            headers=["", "w"], rows=[["1", "4"], ["2", "5"], ["3", "7"]],
            options=HypothesisStatisticsOptions(test_kind="one_sample_t", value_column=""),
        )


def test_hypothesis_still_accepts_named_columns_beside_blank_headers():
    from datalab_core.statistics_workflow_requests import (
        HypothesisStatisticsOptions,
        build_hypothesis_statistics_request,
    )

    plan = build_hypothesis_statistics_request(
        headers=["v", "", "w", ""],
        rows=[["1", "x", "4", "y"], ["2", "x", "5", "y"], ["3", "x", "7", "y"]],
        options=HypothesisStatisticsOptions(test_kind="paired_t", value_column="v", second_column="w"),
    )
    assert plan.requests


def test_preview_label_flushes_pending_refresh_even_when_cached_text_is_empty(qtbot: Any, monkeypatch) -> None:
    from app_desktop import formula_preview
    from app_desktop.formula_preview import FormulaPreviewLabel

    label = FormulaPreviewLabel()
    qtbot.addWidget(label)
    timer = QTimer(label)
    timer.setSingleShot(True)
    timer.setInterval(10_000)
    refreshed: list[bool] = []

    def refresh() -> None:
        refreshed.append(True)
        label.set_preview_source("x+3", None)

    label.set_pending_refresh(timer, refresh)
    opened: list[str] = []
    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", lambda dialog: opened.append(dialog.expression))
    timer.start()

    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)

    assert refreshed == [True]
    assert not timer.isActive()
    assert opened == ["x+3"]


def test_preview_label_ignores_click_when_nothing_is_pending_and_text_is_empty(qtbot: Any, monkeypatch) -> None:
    from app_desktop import formula_preview
    from app_desktop.formula_preview import FormulaPreviewLabel

    label = FormulaPreviewLabel()
    qtbot.addWidget(label)
    opened: list[object] = []
    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", lambda dialog: opened.append(dialog))
    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)
    assert opened == []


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
def test_successful_check_is_handled_even_when_worker_start_is_slow(qtbot: Any, manual: bool) -> None:
    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    started = threading.Event()
    release = threading.Event()

    def check() -> UpdateCheckResult:
        started.set()
        release.wait(5)
        return UpdateCheckResult("up-to-date", "2.3.0")

    window = _Window()
    # A generous deadline: success must not depend on how fast the worker thread starts.
    controller = UpdateController(window, check_for_updates=check, check_timeout=30.0)
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    handled: list[object] = []
    original_handle = controller._handle_result

    def handle(result, **kwargs):  # type: ignore[no-untyped-def]
        handled.append(result)
        return original_handle(result, **kwargs)

    controller._handle_result = handle  # type: ignore[method-assign]
    marked: list[object] = []
    controller._preferences.mark_checked = marked.append  # type: ignore[method-assign]
    controller._run_check(manual=manual)
    try:
        assert started.wait(5)
        # Simulate a slow worker: well past the old 0.2 s budget before it returns.
        qtbot.wait(300)
        release.set()
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=5000)
        assert [result.status for result in handled] == ["up-to-date"]
        assert window.warnings == []
        assert bool(window.informations) is manual
        assert len(marked) == (0 if manual else 1)
    finally:
        release.set()
        controller.cancel_and_wait(1000)


def test_deadline_fake_clock_is_monotonic_and_fixed(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QProgressDialog

    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    phase = {"dialog_done": False}
    readings: list[float] = []

    def fake_monotonic() -> float:
        value = 2.0 if phase["dialog_done"] else 0.0
        readings.append(value)
        return value

    monkeypatch.setattr("app_desktop.update_controller.time.monotonic", fake_monotonic)
    original_dialog = QProgressDialog

    def delayed_dialog(*args: Any, **kwargs: Any) -> QProgressDialog:
        dialog = original_dialog(*args, **kwargs)
        phase["dialog_done"] = True
        return dialog

    monkeypatch.setattr("PySide6.QtWidgets.QProgressDialog", delayed_dialog)
    window = _Window()
    controller = UpdateController(
        window, check_for_updates=lambda: UpdateCheckResult("up-to-date", "2.3.0"), check_timeout=0.2,
    )
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    controller._run_check(manual=True)
    try:
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=5000)
        assert window.warnings == []
        assert readings == sorted(readings)
    finally:
        controller.cancel_and_wait(1000)


def test_scan_evidence_rows_expose_refinement_incomplete_flag() -> None:
    from datalab_core.root_solving import root_analysis_rows_from_batch
    from root_solving.models import RootBatchResult, RootBatchRowResult, RootResult, RootValue

    def batch_with(flag: object) -> RootBatchResult:
        return RootBatchResult(rows=(RootBatchRowResult(
            row_index=0,
            result=RootResult(
                roots=(RootValue("x", mp.mpf("0.3")),), backend="mpmath", mode="scan_multiple",
                details={"scan_root_evidence": {"0": {"kind": "local_minimum", "left": "0.0", "right": "0.5",
                                                      "refinement_incomplete": flag}}},
            ),
        ),))

    rows = {row.key: row for row in root_analysis_rows_from_batch(batch_with(True), requested_mode="scan_multiple")}
    assert rows["scan_evidence.0.0.refinement_incomplete"].value == "true"
    assert rows["scan_evidence.0.0.refinement_incomplete"].render_group == "diagnostic"
    for bad in (False, 1, "yes", 1.0):
        rows = {row.key for row in root_analysis_rows_from_batch(batch_with(bad), requested_mode="scan_multiple")}
        assert "scan_evidence.0.0.refinement_incomplete" not in rows
