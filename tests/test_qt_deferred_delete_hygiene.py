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


@pytest.fixture(scope="module")
def _destroyed_after_test():
    from shiboken6 import isValid

    widgets: list[object] = []
    yield widgets
    assert widgets, "test must register at least one widget with qtbot"
    for widget in widgets:
        assert not isValid(widget), "widget from previous test was not destroyed during teardown"


def test_qtbot_widget_is_destroyed_before_next_test(qtbot, _destroyed_after_test) -> None:
    from PySide6.QtCore import QObject
    from PySide6.QtWidgets import QWidget

    parent = QWidget()
    chained_child = QObject()
    parent.destroyed.connect(chained_child.deleteLater)
    qtbot.addWidget(parent)
    parent.show()
    _destroyed_after_test.extend([parent, chained_child])
