from __future__ import annotations

import gc
import os
import threading
import weakref
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget


def _window(qtbot: Any) -> Any:
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    window = ExtrapolationWindow()
    window._apply_language("zh")
    qtbot.addWidget(window)
    window.show()
    QApplication.processEvents()
    return window


def _fake_png() -> bytes:
    pixmap = QPixmap(2, 2)
    pixmap.fill(Qt.GlobalColor.black)
    from PySide6.QtCore import QBuffer, QIODevice

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())


def test_workbench_preview_flushes_pending_refresh_before_open_and_copy_matches(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import formula_preview
    from app_desktop.update_controller import UpdateController
    from datalab_latex.formula_render_service import RenderResult

    monkeypatch.setattr(UpdateController, "maybe_auto_check", lambda _self: None)
    monkeypatch.setattr(UpdateController, "maybe_show_startup_update_notice", lambda _self: None)
    png = _fake_png()
    monkeypatch.setattr(
        formula_preview,
        "render_desktop_preview",
        lambda request: RenderResult(
            ok=True,
            source=request.source,
            language=request.language,
            latex="x",
            mathtext="x",
            png_bytes=png,
            fallback_text=request.source,
        ),
    )

    window = _window(qtbot)
    window.mode_combo.setCurrentIndex(window.mode_combo.findData("fitting"))
    window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData("custom"))
    editor = window.fit_expr_edit
    editor.setPlainText("x+1")
    window.refresh_workbench_formula_panel()
    editor.setPlainText("x+2")

    seen: list[Any] = []

    def inspect(dialog: Any) -> int:
        qtbot.addWidget(dialog)
        seen.append(dialog)
        assert dialog.expression == "x+2"
        dialog.copy_button.click()
        assert QApplication.clipboard().text() == "x+2"
        return 0

    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", inspect)
    qtbot.mouseClick(window.workbench_formula_preview_label, Qt.MouseButton.LeftButton)

    assert len(seen) == 1


def test_formula_preview_copy_rejects_editor_revision_changes(qtbot: Any) -> None:
    from app_desktop.formula_preview import FormulaPreviewDialog, preview_editor_text

    class EnglishHost(QWidget):
        def _tr(self, zh: str, en: str) -> str:
            return en

    host = EnglishHost()
    qtbot.addWidget(host)
    editor = QPlainTextEdit()
    qtbot.addWidget(editor)
    editor.setPlainText("x+1")
    dialog = FormulaPreviewDialog(host, expression=preview_editor_text(editor))
    QApplication.clipboard().clear()

    editor.setPlainText("x+2")
    dialog.copy_button.click()

    assert QApplication.clipboard().text() == ""
    # Shown in the interface language only, like the dialog's other notices.
    assert dialog.error_label.text() == "The formula has changed; reopen the preview."


def test_formula_renderer_cache_does_not_retain_editor_or_subclass_source(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import formula_renderer, formula_preview
    from datalab_latex.formula_render_service import InputLanguage, RenderRequest, RenderResult

    formula_renderer.clear_formula_renderer_cache()
    captured: list[RenderRequest] = []
    monkeypatch.setattr(
        formula_renderer,
        "_render_desktop_preview_uncached",
        lambda request, _backend: (
            captured.append(request),
            RenderResult(
                ok=True,
                source=request.source,
                language=request.language,
                latex="x",
                mathtext="x",
                png_bytes=b"",
                fallback_text=request.source,
            ),
        )[1],
    )

    editor = QPlainTextEdit()
    qtbot.addWidget(editor)
    editor.setPlainText("x+1")
    editor_ref = weakref.ref(editor)
    source = formula_preview.preview_editor_text(editor)
    formula_renderer.render_desktop_preview(
        RenderRequest(source=source, language=InputLanguage.DATALAB)
    )
    assert captured
    assert type(captured[0].source) is str

    del source
    del editor
    gc.collect()
    assert editor_ref() is None

    formula_renderer.clear_formula_renderer_cache()
    del captured[:]


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
def test_qt_check_uses_events_for_completion_and_timeout(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, manual: bool, timeout: bool,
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

    window.warning = warning  # type: ignore[method-assign]
    # Success never races a short deadline; the timeout branch blocks until the deadline fires.
    check_timeout = 0.3 if timeout else 30.0
    controller = UpdateController(window, check_for_updates=check, check_timeout=check_timeout)
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    handled: list[str] = []
    original_handle = controller._handle_result

    def handle(result, **kwargs):  # type: ignore[no-untyped-def]
        handled.append(result.status)
        return original_handle(result, **kwargs)

    controller._handle_result = handle  # type: ignore[method-assign]
    marked: list[object] = []

    def mark_checked(value: object) -> None:
        marked.append(value)
        release.set()

    controller._preferences.mark_checked = mark_checked  # type: ignore[method-assign]
    controller._run_check(manual=manual)
    try:
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=5000)
        assert bool(created) is manual
        assert bool(window.warnings) is (manual and timeout)
        if timeout:
            # Either the Qt timer fires first (no result handled) or the worker notices the
            # expired deadline itself and reports it as an unavailable result; both are timeouts.
            assert handled in ([], ["unavailable"])
            if manual:
                message = window.warnings[0][1]
                assert "Update check timed out" in message or "检查更新超时" in message
        else:
            assert handled == ["up-to-date"]
        if not manual:
            assert len(marked) == 1
        else:
            assert marked == []
    finally:
        release.set()
        controller.cancel_and_wait(1000)


def test_qt_check_deadline_starts_after_progress_dialog_creation(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QProgressDialog

    from app_desktop.update_controller import UpdateController, UpdateState
    from shared.update_checker import UpdateCheckResult

    phase = {"dialog_done": False}

    def fake_monotonic() -> float:
        return 2.0 if phase["dialog_done"] else 0.0

    monkeypatch.setattr("app_desktop.update_controller.time.monotonic", fake_monotonic)
    original_dialog = QProgressDialog

    def delayed_dialog(*args: Any, **kwargs: Any) -> QProgressDialog:
        dialog = original_dialog(*args, **kwargs)
        phase["dialog_done"] = True
        return dialog

    monkeypatch.setattr("PySide6.QtWidgets.QProgressDialog", delayed_dialog)
    window = _Window()
    controller = UpdateController(
        window, check_for_updates=lambda: UpdateCheckResult("up-to-date", "2.3.0"),
        check_timeout=0.2,
    )
    controller._qt_application_is_running = lambda: True  # type: ignore[method-assign]
    controller._run_check(manual=True)
    try:
        qtbot.waitUntil(lambda: controller.state is UpdateState.IDLE, timeout=1000)
        assert window.warnings == []
    finally:
        controller.cancel_and_wait(1000)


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
