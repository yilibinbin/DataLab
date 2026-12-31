"""Regression tests for PR #84 Greptile & CodeRabbit review fixes."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from fitting.model_parser import infer_parameter_names


def test_infer_parameter_names_ignores_scientific_literals() -> None:
    assert infer_parameter_names("a*x + 1e3", ["x"], []) == ["a"]
    assert infer_parameter_names("a*x + 2.5E-4", ["x"], []) == ["a"]


def test_stream_run_page_is_rate_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("flask")
    from app_web.server import create_app
    from app_web.blueprints import sse

    monkeypatch.delenv("DATALAB_SSE_DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(sse, "RATE_MAX_REQUESTS", 2)
    with sse._RATE_LOCK:
        sse._RATE_HISTORY.clear()
    app = create_app()
    app.config["TESTING"] = False
    app.config["WTF_CSRF_ENABLED"] = False
    client = app.test_client()
    try:
        r1 = client.post("/api/run/extrapolation", data={})
        r2 = client.post("/api/run/extrapolation", data={})
        r3 = client.post("/api/run/extrapolation", data={})
        assert r1.status_code != 429
        assert r2.status_code != 429
        assert r3.status_code == 429
    finally:
        with sse._RATE_LOCK:
            sse._RATE_HISTORY.clear()


def test_fit_job_serialization_preserves_latex_group_size_and_uncertainty_digits() -> None:
    from app_desktop.workers_core import FitJob, _deserialize_fit_job, _serialize_fit_job

    job = FitJob(
        model_type="polynomial",
        headers=["x", "y"],
        data_rows=[],
        sigma_rows=[],
        x_series=[],
        y_series=[],
        sigma_series=[],
        weights=None,
        variable_map={"x": "x"},
        variable_data={"x": []},
        target_series=[],
        target_column="y",
        model_expr="a*x",
        parameter_config={},
        parameter_names=["a"],
        latex_group_size=0,
        uncertainty_digits=4,
    )
    round_tripped = _deserialize_fit_job(_serialize_fit_job(job))
    assert round_tripped.latex_group_size == 0
    assert round_tripped.uncertainty_digits == 4


def test_constants_file_overrides_manual_editor(qtbot: Any, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.mode_combo.setCurrentIndex(win.mode_combo.findData("root_solving"))
    win.input_constants_editor.set_raw_text("C 2\n")
    consts_file = tmp_path / "consts.txt"
    consts_file.write_text("C 3\n", encoding="utf-8")
    win.constants_file_edit.setText(str(consts_file))
    QApplication.processEvents()

    src = win._active_constants_source()
    assert "C 3" in src.raw_text()
    assert "C 2" not in src.raw_text()


def test_constants_editor_summary_localizes_rows(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.mode_combo.setCurrentIndex(win.mode_combo.findData("error"))
    win.input_constants_editor.set_rows([{"name": "A", "value": "1"}, {"name": "B", "value": "2"}])
    win._apply_language("zh")
    assert "2 行" in win.input_constants_editor.summary_label.text()
    win._apply_language("en")
    assert "2 rows" in win.input_constants_editor.summary_label.text()


def test_workspace_manual_mode_does_not_restore_stale_file_path(qtbot: Any, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop import workspace_controller as wc
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    stale_file = tmp_path / "stale.csv"
    stale_file.write_text("A\n99\n", encoding="utf-8")
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.mode_combo.setCurrentIndex(win.mode_combo.findData("extrapolation"))
    bundle = wc.capture_workspace(win, title="manual")
    input_sec = bundle.manifest["workspace"]["data"]
    input_sec["source_kind"] = "manual_table"
    input_sec["source_path_label"] = str(stale_file)

    dst = ExtrapolationWindow()
    qtbot.addWidget(dst)
    wc.restore_workspace(dst, bundle.manifest, bundle.attachments)
    assert dst.data_file_edit.text() == ""


def test_workspace_resave_preserves_attachment_when_source_deleted(qtbot: Any, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop import workspace_controller as wc
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    src_file = tmp_path / "data.csv"
    src_file.write_text("A B\n1 2\n", encoding="utf-8")
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.data_file_edit.setText(str(src_file))
    bundle1 = wc.capture_workspace(win, title="first")
    win._workspace_attachments = dict(bundle1.attachments)
    src_file.unlink()
    bundle2 = wc.capture_workspace(win, title="second")
    assert b"1 2" in bundle2.attachments["attachments/sources/input.bin"]


def test_open_latex_preview_allows_restored_tex_without_rebuild_inputs(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop import latex_preview_dialog
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    monkeypatch.setattr(win, "generate_latex_for_current_result", lambda: None)
    opened: list[str] = []
    monkeypatch.setattr(latex_preview_dialog, "open_latex_preview_dialog", lambda _w, initial_tab="tex": opened.append(initial_tab))
    win.latex_edit.setPlainText("\\documentclass{article}\\begin{document}ok\\end{document}")
    win.open_latex_preview(initial_tab="tex")
    assert opened == ["tex"]


def test_latex_preview_callbacks_on_concurrent_and_failed_compile(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app_desktop.latex_preview_dialog import LatexPreviewDialog
    from app_desktop.window import ExtrapolationWindow
    from app_desktop.workers_qt import _LatexCompileOutcome

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **kw: QMessageBox.StandardButton.Ok)
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    dlg = LatexPreviewDialog(win)
    qtbot.addWidget(dlg)

    class _RunningWorker:
        def isRunning(self) -> bool:
            return True

    original_cb = lambda _p: None  # noqa: E731
    win._latex_compile_worker = _RunningWorker()
    win._pdf_ready_callback = original_cb
    try:
        dlg.render_pdf()
        assert win._pdf_ready_callback is original_cb
    finally:
        win._latex_compile_worker = None

    win._pdf_ready_callback = dlg._on_pdf_ready
    win._pdf_failed_callback = dlg._on_pdf_failed
    win._on_latex_compile_completed(
        _LatexCompileOutcome(pdf_path=None, cancelled=False, timed_out=True, error="", runs=(), used_fallback=None)
    )
    assert win._pdf_ready_callback is None
    assert win._pdf_failed_callback is None
    assert "编译 PDF 中" not in dlg._pdf_status.text()
    assert "Compiling PDF" not in dlg._pdf_status.text()


def test_prompt_engine_selection_updates_combo(qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QFileDialog
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    fake_bin = tmp_path / "custom_xelatex"
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(fake_bin), ""))
    win._prompt_engine_selection()
    assert win.latex_engine_combo.currentData() == str(fake_bin)
    win._apply_language("en")
    assert win.latex_engine_combo.currentData() == str(fake_bin)


def test_standard_statistics_worker_stashes_latex_inputs(qtbot: Any, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app_desktop.window import ExtrapolationWindow
    from app_desktop.workers_core import CalcJob, _execute_calc_job
    from data_extrapolation_latex_latest import ExtrapolationOptions
    import mpmath as mp

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.output_file_edit.setText(str(tmp_path / "stats.tex"))
    win._apply_language("zh")
    job = CalcJob(
        mode="statistics",
        data_path=None,
        manual_content="",
        manual_constants="",
        constants_file_path=None,
        options=ExtrapolationOptions(mp_precision=40),
        generate_latex=False,
        output_path=str(tmp_path / "stats.tex"),
        use_dcolumn=False,
        caption=None,
        verbose=False,
        render_plots=False,
        dataset=(["x"], [(mp.mpf("1"),), (mp.mpf("2"),), (mp.mpf("3"),)], [(None,), (None,), (None,)]),
        stats_value_col="x",
    )
    res = _execute_calc_job(job)
    import unittest.mock as mock
    with mock.patch.object(QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok):
        win._on_calc_finished(res)
    tex_path = win.generate_statistics_latex_on_demand()
    assert tex_path is not None and Path(tex_path).is_file()


def test_workspace_resave_does_not_keep_old_attachment_for_new_missing_path(qtbot: Any, tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop import workspace_controller as wc
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    src_file = tmp_path / "data.csv"
    src_file.write_text("A B\n1 2\n", encoding="utf-8")
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.data_file_edit.setText(str(src_file))
    bundle1 = wc.capture_workspace(win, title="first")
    win._workspace_attachments = dict(bundle1.attachments)
    win.data_file_edit.setText(str(tmp_path / "other_missing.csv"))
    bundle2 = wc.capture_workspace(win, title="second")
    assert bundle2.attachments["attachments/sources/input.bin"] == b""


def test_generate_latex_routes_statistics_workflow(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win._last_result_kind = "statistics_grouped"
    win._last_latex_inputs = {"statistics_workflow": {"workflow_mode": "grouped_statistics"}}
    monkeypatch.setattr(win, "generate_statistics_latex_on_demand", lambda: "/tmp/grouped.tex")
    assert win.generate_latex_for_current_result() == "/tmp/grouped.tex"


def test_generate_latex_prefers_snapshot_kind_over_stale_statistics_workflow(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win._last_result_kind = None
    win._last_result_semantic_snapshot_kind = "fit_single"
    win._last_latex_inputs = {
        "statistics_workflow": {"workflow_mode": "grouped_statistics"},
        "fit_single": {"label": "poly"},
    }
    monkeypatch.setattr(win, "generate_statistics_latex_on_demand", lambda: "/tmp/stale_stats.tex")
    monkeypatch.setattr(win, "generate_fitting_latex_on_demand", lambda: "/tmp/fit.tex")
    assert win.generate_latex_for_current_result() == "/tmp/fit.tex"
