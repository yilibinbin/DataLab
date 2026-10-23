"""L6a-2 (P1-6): the workspace dirty flag must follow real manual-table edits."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtGui import QCloseEvent, QKeyEvent, QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem  # noqa: E402

from app_desktop import panels  # noqa: E402


class _NullSettingsStore:
    """Keeps closeEvent's splitter-state save away from the real QSettings."""

    def save_bytes(self, *_args: object) -> None:
        return None


class _SpontaneousCloseEvent(QCloseEvent):
    """A window-manager close (the only kind that asks to save)."""

    def spontaneous(self) -> bool:  # noqa: D102 - Qt API mirror
        return True


def _window(qtbot: Any) -> Any:
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window._settings_store = _NullSettingsStore()
    return window


def _seed_table(window: Any) -> None:
    table = window.manual_table
    table.setRowCount(3)
    table.setColumnCount(3)
    for row in range(2):
        for column in range(3):
            table.setItem(row, column, QTableWidgetItem(str(row * 3 + column)))
    window._workspace_dirty = False


def _paste(window: Any) -> None:
    QApplication.clipboard().setText("x\ty\n1\t2\n3\t4\n")
    paste = QKeySequence(QKeySequence.StandardKey.Paste)[0]
    QApplication.sendEvent(
        window.manual_table,
        QKeyEvent(QEvent.Type.KeyPress, paste.key(), paste.keyboardModifiers()),
    )


def _text_to_table(window: Any) -> None:
    window._data_view_toggle.click()
    window.manual_data_edit.setPlainText("x\ty\n1\t2\n")
    window._workspace_dirty = False
    window._data_view_toggle.click()


def _record_question_prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    prompts: list[str] = []

    def fake_question(_parent: Any, title: str, *_args: Any, **_kwargs: Any) -> QMessageBox.StandardButton:
        prompts.append(title)
        return QMessageBox.StandardButton.Cancel

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    return prompts


_USER_ACTIONS: dict[str, Callable[[Any], None]] = {
    "add_row": panels._add_table_row,
    "remove_row": panels._remove_table_row,
    "add_column": panels._add_table_column,
    "remove_column": panels._remove_table_column,
    "clear": panels._clear_table,
    "paste": _paste,
    "text_to_table": _text_to_table,
}


@pytest.mark.parametrize("action", sorted(_USER_ACTIONS))
def test_manual_table_user_change_marks_workspace_dirty(qtbot: Any, action: str) -> None:
    window = _window(qtbot)
    _seed_table(window)

    _USER_ACTIONS[action](window)

    assert window._workspace_dirty is True
    assert window.windowTitle().endswith(" *")


def test_removing_at_the_minimum_size_keeps_workspace_clean(qtbot: Any) -> None:
    window = _window(qtbot)
    window.manual_table.setRowCount(1)
    window.manual_table.setColumnCount(1)
    window._workspace_dirty = False

    panels._remove_table_row(window)
    panels._remove_table_column(window)

    assert window._workspace_dirty is False


def test_clearing_an_already_empty_table_keeps_workspace_clean(qtbot: Any) -> None:
    window = _window(qtbot)
    window._workspace_dirty = False

    panels._clear_table(window)

    assert window._workspace_dirty is False


def test_workspace_restore_leaves_workspace_clean(qtbot: Any, tmp_path: Path) -> None:
    window = _window(qtbot)
    _seed_table(window)
    panels._add_table_row(window)
    path = tmp_path / "dirty-tracking.datalab"
    assert window._save_workspace_to_path(path) is True

    reopened = _window(qtbot)
    assert reopened._open_workspace_from_path(path) is True
    qtbot.wait(300)

    assert reopened._workspace_dirty is False
    assert not reopened.windowTitle().endswith(" *")


def test_closing_after_structure_change_asks_to_save(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    window = _window(qtbot)
    _seed_table(window)
    prompts = _record_question_prompts(monkeypatch)
    panels._add_table_column(window)
    event = _SpontaneousCloseEvent()

    window.closeEvent(event)

    assert len(prompts) == 1
    assert event.isAccepted() is False


# -- false positives: a theme refresh is not an edit ----------------------


def test_fresh_window_is_clean_and_closes_without_prompt(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    window = _window(qtbot)
    prompts = _record_question_prompts(monkeypatch)
    event = _SpontaneousCloseEvent()

    assert window._workspace_dirty is False
    assert not window.windowTitle().endswith(" *")
    window.closeEvent(event)

    assert prompts == []
    assert event.isAccepted() is True


def test_theme_refresh_does_not_mark_workspace_dirty(qtbot: Any) -> None:
    window = _window(qtbot)
    window.latex_edit.setPlainText(r"\begin{tabular}{c} $x$ \end{tabular}")
    window._workspace_dirty = False

    window._apply_desktop_theme()

    assert window._workspace_dirty is False
