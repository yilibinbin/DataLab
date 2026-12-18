"""Widgets closed at the end of one test are destroyed before the next test starts.

pytest-qt closes registered widgets with deleteLater(), but only calls processEvents(),
which does not run deferred deletions. Without a flush, every desktop test's windows pile
up until some later test spins an event loop and pays for all of them at once (observed:
~300 hidden main windows, ~350k widgets, a first 10 ms wait taking 7-8 s).
"""
from __future__ import annotations

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

_widgets: list[object] = []


def test_registers_a_widget_with_qtbot(qtbot) -> None:
    from PySide6.QtWidgets import QWidget

    widget = QWidget()
    qtbot.addWidget(widget)
    widget.show()
    _widgets.append(widget)


def test_widget_from_previous_test_is_already_destroyed() -> None:
    from shiboken6 import isValid

    assert _widgets, "run together with the previous test in this module"
    assert not isValid(_widgets[0])
