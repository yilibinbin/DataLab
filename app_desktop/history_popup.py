"""Toolbar-launched history popup.

The history panel is a full interactive widget (entry list + restore/compare/budget/rename/pin/
delete/export buttons) — too large for the thin toolbar. Instead a toolbar 历史 button opens it
in a top-level ``Qt.Popup`` window, mirroring how the status chip opens the result-overview
popover. Unlike that popover (which builds its own read-only labels), the history panel is
interactive, so the REAL ``workbench_history_panel`` widget is reparented into the popup when
shown and back out when hidden — its buttons keep working and no state is duplicated.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from app_desktop.theme import RADIUS_CARD, _tok, is_dark_theme


def _popup_style() -> str:
    dark = is_dark_theme()
    return (
        f"QWidget#history_popup {{ background: {_tok('card_bg', dark)}; "
        f"border: 1px solid {_tok('border', dark)}; border-radius: {RADIUS_CARD}px; }}"
    )


def _clamp_popup_pos(anchor: QWidget, popup: QWidget) -> QPoint:
    anchor_pos = anchor.mapToGlobal(anchor.rect().bottomRight())
    x = anchor_pos.x() - popup.width()
    y = anchor_pos.y()
    screen = QGuiApplication.screenAt(anchor_pos) or QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        margin = 8
        min_x = avail.left() + margin
        max_x = max(min_x, avail.right() - popup.width() - margin)
        min_y = avail.top() + margin
        max_y = max(min_y, avail.bottom() - popup.height() - margin)
        x = max(min_x, min(x, max_x))
        y = max(min_y, min(y, max_y))
    return QPoint(x, y)


class _HistoryPopupHideFilter(QObject):
    """Restore the real history panel to its home parent whenever the popup hides."""

    def __init__(self, owner: Any) -> None:
        super().__init__(owner)
        self._owner = owner

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Hide:
            panel = getattr(self._owner, "workbench_history_panel", None)
            home = getattr(self._owner, "_history_panel_home_parent", None)
            if panel is not None and panel.parent() is watched:
                panel.hide()
                panel.setParent(home if home is not None else self._owner)
        return False


def _build_popup(owner: Any) -> QWidget | None:
    popup = getattr(owner, "_history_popup", None)
    if popup is None:
        popup = QWidget(owner, Qt.WindowType.Popup)
        popup.setObjectName("history_popup")
        popup.setMinimumWidth(340)
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(0)
        hide_filter = _HistoryPopupHideFilter(owner)
        popup.installEventFilter(hide_filter)
        owner._history_popup_hide_filter = hide_filter
        owner._history_popup = popup
    popup.setStyleSheet(_popup_style())
    return popup


def toggle_history_popup(owner: Any) -> None:
    """Open (or close) the history popup, hosting the real history panel, anchored to the
    toolbar 历史 button."""
    panel = getattr(owner, "workbench_history_panel", None)
    if panel is None:
        return
    popup = _build_popup(owner)
    if popup is None:
        return
    if popup.isVisible():
        popup.hide()
        return

    # Record home parent once so hiding restores the real widget cleanly.
    if panel.parent() is not popup:
        owner._history_panel_home_parent = panel.parent()

    # Host the real panel inside the popup for this showing (reparents it in).
    layout = popup.layout()
    if panel.parent() is not popup:
        layout.addWidget(panel)
    # Expand when opened as a dedicated popup (panel stays collapsed-by-default standalone).
    set_collapsed = getattr(panel, "set_history_collapsed", None)
    if callable(set_collapsed):
        set_collapsed(False)
    panel.show()

    # Refresh so the list reflects the latest history before showing.
    refresh = getattr(panel, "refresh", None)
    if callable(refresh):
        refresh()

    popup.adjustSize()
    anchor = getattr(owner, "history_button", None)
    if anchor is not None:
        try:
            popup.move(_clamp_popup_pos(anchor, popup))
        except (RuntimeError, AttributeError):
            pass
    popup.show()
    popup.raise_()
