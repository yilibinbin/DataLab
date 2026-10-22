"""L6b-4: question-mark help controls are keyboard and screen-reader accessible."""

from __future__ import annotations

import os
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton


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
    return win


def _question_buttons(window: Any) -> list[QPushButton]:
    return [button for button in window.findChildren(QPushButton) if button.text() == "?"]


def test_question_mark_help_buttons_have_bilingual_accessible_metadata_and_tab_focus(
    window: Any,
) -> None:
    buttons = _question_buttons(window)
    assert buttons, "expected at least one question-mark help button"

    window._apply_language("zh")
    zh_names = [button.accessibleName() for button in buttons]
    assert all(name and name != "?" for name in zh_names)
    assert all(button.accessibleDescription() for button in buttons)
    assert all(button.focusPolicy() != Qt.FocusPolicy.NoFocus for button in buttons)

    window._apply_language("en")
    en_names = [button.accessibleName() for button in buttons]
    assert all(name and name != "?" for name in en_names)
    assert zh_names != en_names
