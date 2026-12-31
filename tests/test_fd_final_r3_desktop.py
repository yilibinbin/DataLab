from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import pytest
from mpmath import mp


def test_fit_runner_reweight_warning_survives_attached_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fitting.implicit_model as implicit_model
    from fitting.diagnostics import attach_fit_diagnostics
    from fitting.implicit_model import ImplicitModelDefinition
    from fitting.problem import ModelProblem
    from fitting.runner import FitRunner

    monkeypatch.setattr(implicit_model, "_OBSERVED_REWEIGHT_ITERATIONS", 1)
    definition = ImplicitModelDefinition(
        x_variables=("x",), implicit_variable="u",
        equation="a*u**2/10 + b*x", output_expression="u", parameters=("a", "b"),
    )
    problem = ModelProblem(
        model_type="self_consistent", expression="u", variables=("x",),
        parameter_config={"a": {"initial": "0.5"}, "b": {"initial": "1"}},
        implicit_definition=definition,
    )
    result = FitRunner().fit(
        problem,
        {"x": [mp.mpf(v) for v in ("1", "2", "3", "4")]},
        [mp.mpf(v) for v in ("1.1", "2.3", "3.2", "4.6")],
        weights=[mp.mpf(1)] * 4,
        precision=40,
    )

    before = tuple(result.details.get("diagnostic_warnings", ()))
    result.details["diagnostic_warnings"] = list(before) * 2
    stat_errors = result.param_errors_stat.copy()
    result.param_errors_stat["a"] = mp.mpf("0")
    returned = attach_fit_diagnostics(result, precision=40)

    assert before and all("reweight" in str(item).lower() for item in before)
    assert set(before).issubset(set(returned))
    assert set(before).issubset(set(result.details["diagnostic_warnings"]))
    assert len(returned) > len(before)
    assert len(returned) == len(set(returned))
    result.param_errors_stat = stat_errors
    repeated = attach_fit_diagnostics(result, precision=40)
    assert repeated == before
    assert repeated == attach_fit_diagnostics(result, precision=40)


@pytest.mark.parametrize("separator", ["\u2028", "\u00a0"])
@pytest.mark.parametrize("widget_type", ["QPlainTextEdit", "QTextEdit"])
def test_editor_preview_matches_qtextedit_plain_text_normalization(
    qtbot: Any, separator: str, widget_type: str,
) -> None:
    from PySide6 import QtWidgets

    from app_desktop.formula_preview import equation_preview_rows, preview_editor_text

    editor = getattr(QtWidgets, widget_type)()
    qtbot.addWidget(editor)
    cursor = editor.textCursor()
    cursor.insertText(f"a=1{separator}b=2")
    editor.setTextCursor(cursor)

    assert preview_editor_text(editor) == editor.toPlainText()
    assert [row[0] for row in equation_preview_rows(preview_editor_text(editor))] == editor.toPlainText().splitlines()


def test_long_single_formula_preview_reports_character_truncation_and_copies_full_text(
    qtbot: Any,
) -> None:
    from PySide6.QtWidgets import QPlainTextEdit

    from app_desktop import formula_preview

    source = "x" * (formula_preview._PREVIEW_MAX_EXPRESSION_CHARS + 11)
    editor = QPlainTextEdit()
    qtbot.addWidget(editor)
    editor.setPlainText(source)
    rows = formula_preview.equation_preview_rows(formula_preview.preview_editor_text(editor))

    dialog = formula_preview.FormulaPreviewDialog(expression=formula_preview.preview_editor_text(editor))
    qtbot.addWidget(dialog)
    dialog._copy_expression()

    assert getattr(rows, "truncated_chars", False)
    assert "字符" in dialog.error_label.text() or "characters" in dialog.error_label.text()
    assert "方程" not in dialog.error_label.text()
    assert formula_preview.QApplication.clipboard().text() == source


def test_long_multiple_formula_preview_reports_row_and_character_truncation(
    qtbot: Any,
) -> None:
    from app_desktop.formula_preview import FormulaPreviewDialog, equation_preview_rows

    rows = equation_preview_rows("b" * 1200 + "\n" + "a=1\n" * 21)
    dialog = FormulaPreviewDialog(formulas=rows)
    qtbot.addWidget(dialog)

    message = dialog.error_label.text()
    assert "方程" in message or "equations" in message
    assert "字符" in message or "characters" in message


def test_missing_old_staging_marker_is_quiet(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    from app_desktop import update_installer

    stage = tmp_path / "datalab-update-no-marker"
    stage.mkdir(mode=0o700)
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stage, (old, old))
    caplog.set_level(logging.WARNING, logger="app_desktop.update_installer")

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert not caplog.records
    assert stage.is_dir()


def test_oversized_staging_marker_is_skipped_without_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    stage = tmp_path / "datalab-update-large-marker"
    stage.mkdir(mode=0o700)
    marker = stage / update_installer._STAGING_MARKER
    marker.write_bytes(b"x" * 100_000)
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stage, (old, old))
    monkeypatch.setattr(Path, "read_bytes", lambda _self: pytest.fail("marker read despite size"))
    original_open = Path.open

    def guarded_open(path: Path, *args: Any, **kwargs: Any) -> Any:
        assert path != marker, "oversized marker opened despite size"
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert stage.is_dir()


@pytest.mark.parametrize("root", [False, True])
@pytest.mark.parametrize("source", ["x" * 21_011, "x" * 1100 + "\n" + "a=1\n" * 21])
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_workbench_and_dialog_keep_limits_and_copy_editor_full_text(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, root: bool, source: str, lang: str,
) -> None:
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QApplication

    from app_desktop import formula_preview
    from app_desktop.update_controller import UpdateController
    from app_desktop.views.helpers import open_formula_preview
    from app_desktop.views.root_solving import open_root_formula_preview
    from app_desktop.window import ExtrapolationWindow
    from datalab_latex.formula_render_service import RenderResult

    monkeypatch.setattr(UpdateController, "maybe_auto_check", lambda _self: None)
    monkeypatch.setattr(UpdateController, "maybe_show_startup_update_notice", lambda _self: None)
    pixmap = QPixmap(2, 2)
    pixmap.fill(Qt.GlobalColor.black)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    png = bytes(buffer.data())
    monkeypatch.setattr(
        formula_preview, "render_desktop_preview",
        lambda request: RenderResult(
            ok=True, source=request.source, language=request.language,
            latex="x", mathtext="x", png_bytes=png, fallback_text=request.source,
        ),
    )
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window._apply_language(lang)
    mode = "root_solving" if root else "fitting"
    window.mode_combo.setCurrentIndex(window.mode_combo.findData(mode))
    if not root:
        window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData("custom"))
    editor = window.root_equations_edit if root else window.fit_expr_edit
    editor.setPlainText(source)
    window.refresh_workbench_formula_panel()
    label = window.workbench_formula_preview_label
    character_notice = "字符" if lang == "zh" else "character"
    assert character_notice in label.toolTip()
    assert not label.pixmap().isNull()
    if root and "\n" in source:
        assert ("方程" if lang == "zh" else "equations") in label.toolTip()
    seen: list[Any] = []

    def inspect_dialog(dialog: Any) -> int:
        qtbot.addWidget(dialog)
        seen.append(dialog)
        assert character_notice in dialog.error_label.text()
        assert len(dialog.expression_text.toPlainText()) < len(source)
        dialog.copy_button.click()
        assert QApplication.clipboard().text() == source
        return 0

    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", inspect_dialog)
    if root:
        open_root_formula_preview(window)
    else:
        open_formula_preview(window, editor, "y")
    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)
    assert len(seen) == 2


def test_preview_prefix_does_not_read_editor_full_text_until_copy(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QPlainTextEdit

    from app_desktop.formula_preview import FormulaPreviewDialog, preview_editor_text

    editor = QPlainTextEdit()
    qtbot.addWidget(editor)
    editor.setPlainText("x" * 30_000)
    original = editor.toPlainText
    reads: list[bool] = []

    def read_full_text() -> str:
        reads.append(True)
        return original()

    monkeypatch.setattr(editor, "toPlainText", read_full_text)
    prefix = preview_editor_text(editor).strip()
    assert len(prefix) <= 20_001
    dialog = FormulaPreviewDialog(expression=prefix)
    qtbot.addWidget(dialog)
    assert not reads
    dialog.copy_button.click()
    assert reads == [True]


def test_clearing_preview_removes_old_truncation_notice(qtbot: Any) -> None:
    from app_desktop.formula_preview import FormulaPreviewLabel, update_formula_preview_with_empty_text

    label = FormulaPreviewLabel()
    qtbot.addWidget(label)
    update_formula_preview_with_empty_text(label, "x" * 1100)
    assert label.property("datalab_preview_limit_message")

    update_formula_preview_with_empty_text(label, "", empty_text="empty")

    assert not label.property("datalab_preview_limit_message")
    assert "字符" not in label.toolTip() and "character" not in label.toolTip()


def test_valid_staging_marker_uses_only_a_bounded_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import contextmanager

    from app_desktop import update_installer

    stage = tmp_path / "datalab-update-valid-marker"
    stage.mkdir(mode=0o700)
    marker = stage / update_installer._STAGING_MARKER
    content = b"DataLab installer stage v1\n" + b"0" * 32 + b"\n"
    marker.write_bytes(content)
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stage, (old, old))
    original_open = Path.open
    reads: list[int] = []

    @contextmanager
    def recording_open(path: Path, *args: Any, **kwargs: Any):
        with original_open(path, *args, **kwargs) as stream:
            class BoundedReader:
                def read(self, size: int = -1) -> bytes:
                    assert path == marker
                    assert 0 < size <= len(content) + 1
                    reads.append(size)
                    return stream.read(size)

            yield BoundedReader()

    monkeypatch.setattr(Path, "open", recording_open)
    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert reads
    assert not stage.exists()


def test_unreadable_staging_marker_still_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    from app_desktop import update_installer

    stage = tmp_path / "datalab-update-unreadable-marker"
    stage.mkdir(mode=0o700)
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(stage, (old, old))
    original_lstat = Path.lstat

    def unreadable(path: Path) -> Any:
        if path == stage / update_installer._STAGING_MARKER:
            raise PermissionError("marker unreadable")
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", unreadable)
    with caplog.at_level(logging.WARNING, logger="app_desktop.update_installer"):
        update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert caplog.records[0].exc_info
    assert stage.is_dir()
