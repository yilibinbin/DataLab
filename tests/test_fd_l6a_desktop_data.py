from __future__ import annotations

from typing import Any

import pytest


def test_constants_editor_keeps_real_viewport_minimum(qtbot: Any) -> None:
    from app_desktop.constants_editor import ConstantsEditor

    editor = ConstantsEditor()
    qtbot.addWidget(editor)
    editor.show()
    assert editor.minimumSizeHint().height() >= editor.table_view.minimumHeight()



@pytest.mark.parametrize("language", ["zh", "en"])
@pytest.mark.parametrize("mode,submode", [("fitting", "custom"), ("root_solving", "system")])
@pytest.mark.parametrize("text_view", [False, True])
def test_workbench_constants_viewport_and_card_geometry(qtbot, language, mode, submode, text_view):
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow
    from app_desktop.workbench_visual_contract import visual_contract_issues
    from tools.scan_desktop_gui_schema import ScreenScenario, _apply_screen_scenario

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.show()
    _apply_screen_scenario(window, ScreenScenario(
        key="geometry", language=language, mode=mode, root_mode=submode,
        width=1440, height=900,
    ))
    editor = window.input_constants_editor
    constants_tab = getattr(window, "_constants_tab", None)
    if constants_tab is not None and hasattr(window, "input_data_tabs"):
        window.input_data_tabs.setCurrentWidget(constants_tab)
    editor.use_text_view(text_view)
    QApplication.processEvents()
    active = editor.text_view if text_view else editor.table_view
    assert active.isVisible()
    assert active.viewport().height() >= 120
    assert active.mapTo(window, active.rect().bottomLeft()).y() <= editor.mapTo(
        window, editor.rect().bottomLeft()
    ).y()
    if window.options_box.isVisibleTo(window):
        assert editor.mapTo(window, editor.rect().bottomLeft()).y() < window.options_box.mapTo(
            window, window.options_box.rect().topLeft()
        ).y()
    assert not [issue for issue in visual_contract_issues(window)
                if str(issue["kind"]).startswith("constants_editor")]


def test_constants_contract_ignores_hidden_inputs_but_detects_real_clipping(qtbot):
    from PySide6.QtWidgets import QApplication, QWidget
    from app_desktop.constants_editor import ConstantsEditor
    from app_desktop.workbench_visual_contract import visual_contract_issues

    root = QWidget()
    qtbot.addWidget(root)
    editor = ConstantsEditor(root)
    root.show()
    editor.show()
    editor.set_inputs_visible(False)
    QApplication.processEvents()
    assert not [issue for issue in visual_contract_issues(root)
                if str(issue["kind"]).startswith("constants_editor")]

    editor.set_inputs_visible(True)
    QApplication.processEvents()
    editor.layout().setEnabled(False)
    editor.setMinimumHeight(0)
    editor.resize(300, 76)
    editor.table_view.setMinimumHeight(0)
    editor.table_view.setGeometry(0, 60, 300, 53)
    kinds = {issue["kind"] for issue in visual_contract_issues(root)}
    assert "constants_editor_overflow" in kinds
    assert "constants_editor_viewport_height" in kinds


def test_formula_surfaces_use_background_appropriate_ink(qtbot, monkeypatch):
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication
    from app_desktop import formula_preview

    app = QApplication.instance()
    original = app.palette()
    dark = QPalette(original)
    dark.setColor(QPalette.ColorRole.Window, QColor("#111111"))
    requests = []
    render = formula_preview.render_desktop_preview

    def capture(request):
        requests.append(request)
        return render(request)

    monkeypatch.setattr(formula_preview, "render_desktop_preview", capture)
    try:
        app.setPalette(dark)
        requests.clear()
        label = formula_preview.FormulaPreviewLabel()
        qtbot.addWidget(label)
        formula_preview.update_formula_preview_with_empty_text(label, "x+1", lhs="y", constrain_size=True)
        dialog = formula_preview.FormulaPreviewDialog(expression="x+1", lhs="y")
        qtbot.addWidget(dialog)
        assert requests[0].color == "#f8fafc"
        assert requests[1].color == "#111827"
        assert "#ffffff" in dialog.formula_surface.styleSheet()
    finally:
        app.setPalette(original)


def test_theme_switch_rerenders_inline_preview_without_marking_dirty(qtbot, monkeypatch):
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication
    from app_desktop import formula_preview
    from app_desktop.window import ExtrapolationWindow

    app = QApplication.instance()
    original = app.palette()
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.mode_combo.setCurrentIndex(window.mode_combo.findData("fitting"))
    window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData("custom"))
    window.fit_expr_edit.setPlainText("a*x+b")
    window.refresh_workbench_formula_panel()
    requests = []
    render = formula_preview.render_desktop_preview

    def capture(request):
        requests.append(request)
        return render(request)

    monkeypatch.setattr(formula_preview, "render_desktop_preview", capture)
    window._workspace_dirty = False
    try:
        for background, ink in [("#111111", "#f8fafc"), ("#ffffff", "#111827")]:
            palette = QPalette(original)
            palette.setColor(QPalette.ColorRole.Window, QColor(background))
            app.setPalette(palette)
            requests.clear()
            window._apply_desktop_theme()
            assert requests and requests[-1].color == ink
            assert not window._workspace_dirty
    finally:
        app.setPalette(original)


@pytest.mark.parametrize("state", ["pending", "populating", "failed"])
def test_theme_refresh_waits_for_formula_population(qtbot, state):
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    assert window._workbench_formula_populated
    error = RuntimeError("Formula workbench population failed") if state == "failed" else None
    window._workbench_formula_populated = False
    window._workbench_formula_populating = state == "populating"
    window._workbench_formula_population_error = error
    window._workspace_dirty = False
    try:
        window._apply_desktop_theme()
        assert not window._workbench_formula_populated
        assert window._workbench_formula_populating is (state == "populating")
        assert window._workbench_formula_population_error is error
        assert not window._workspace_dirty
    finally:
        window._workbench_formula_populated = True
        window._workbench_formula_populating = False
        window._workbench_formula_population_error = None


@pytest.mark.parametrize("invalid", [False, True])
def test_root_system_uses_one_dialog_and_combines_rendered_rows(qtbot, monkeypatch, invalid):
    from PySide6.QtWidgets import QPlainTextEdit, QWidget
    from app_desktop import formula_preview
    from app_desktop.views.root_solving import open_root_formula_preview

    owner = QWidget()
    qtbot.addWidget(owner)
    owner.root_equations_edit = QPlainTextEdit(owner)
    second = "x + (" if invalid else "x-y-1"
    owner.root_equations_edit.setPlainText(f"x+y-3\n{second}")
    dialogs = []
    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", lambda self: dialogs.append(self) or 0)
    requests, results = [], []
    render = formula_preview.render_desktop_preview

    def capture(request):
        requests.append(request)
        result = render(request)
        results.append(result)
        return result

    monkeypatch.setattr(formula_preview, "render_desktop_preview", capture)
    open_root_formula_preview(owner)
    assert len(dialogs) == 1
    dialog = dialogs[0]
    assert [request.lhs for request in requests] == ["F_1", "F_2"]
    assert all("$" not in result.latex for result in results)
    assert all("\n" not in result.mathtext for result in results)
    assert dialog.render_result.ok is (not invalid)
    if invalid:
        assert not dialog.error_label.isHidden()
        assert dialog.error_label.text()
        assert dialog.formula_surface.pixmap().isNull()
        assert dialog.formula_surface.text() == f"x+y-3\n{second}"
    else:
        single = formula_preview.FormulaPreviewDialog(expression="x+y-3", lhs="F_1")
        qtbot.addWidget(single)
        assert dialog.formula_surface.pixmap().height() > single.formula_surface.pixmap().height()
        assert dialog.error_label.isHidden()


def test_root_inline_preview_uses_same_combined_rows_and_error_path(qtbot, monkeypatch):
    from app_desktop import formula_preview
    from app_desktop.window import ExtrapolationWindow
    from PySide6.QtCore import Qt

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.mode_combo.setCurrentIndex(window.mode_combo.findData("root_solving"))
    requests = []
    render = formula_preview.render_desktop_preview

    def capture(request):
        requests.append(request)
        return render(request)

    monkeypatch.setattr(formula_preview, "render_desktop_preview", capture)
    window.root_equations_edit.setPlainText("x+y-3\nx-y-1")
    window.refresh_workbench_formula_panel()
    assert [r.lhs for r in requests[-2:]] == ["F_1", "F_2"]
    assert all("\n" not in r.source for r in requests)
    dialogs = []
    monkeypatch.setattr(formula_preview.FormulaPreviewDialog, "exec", lambda self: dialogs.append(self) or 0)
    label = window.workbench_formula_preview_label
    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)
    assert len(dialogs) == 1
    assert dialogs[0].render_result.ok
    window.root_equations_edit.setPlainText("x+y-3\nx + (")
    window.refresh_workbench_formula_panel()
    assert not window.workbench_formula_error_label.isHidden()
    assert label.pixmap().isNull()
