"""Tests for Track 2 desktop UI modernization."""

from __future__ import annotations

import os
import sys
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")


def test_pure_qt_icons_render_hidpi_without_qtsvg() -> None:
    from PySide6.QtWidgets import QApplication
    from app_desktop.icons import ICON_NAMES, make_icon, render_icon_pixmap

    QApplication.instance() or QApplication([])
    assert "PySide6.QtSvg" not in sys.modules
    for name in ICON_NAMES:
        pm = render_icon_pixmap(name, color="#e5e7eb", size=20)
        assert not pm.isNull()
        assert pm.devicePixelRatio() == 2.0
        assert pm.width() == 40
        icon = make_icon(name, color="#e5e7eb", disabled_color="#64748b", size=20)
        assert not icon.isNull()
    assert "PySide6.QtSvg" not in sys.modules


def test_toolbar_uses_vector_icons_and_refreshes_on_theme_toggle(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication, QToolButton
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.show()

    buttons = [b for b in win.workbench_bar.findChildren(QToolButton) if b.property("datalab_icon_name")]
    assert len(buttons) >= 9
    for btn in buttons:
        assert not btn.icon().isNull(), btn.objectName()

    win.set_theme_mode("dark")
    win.set_theme_mode("light")
    for btn in buttons:
        assert not btn.icon().isNull(), btn.objectName()


def test_empty_state_keeps_label_contract_and_quick_actions(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.show()

    assert win.workbench_result_details_empty_label.text() in {"暂无结果详情", "No result details"}
    assert not win.workbench_empty_examples_btn.isHidden()
    assert not win.workbench_empty_run_btn.isHidden()
    assert not win.workbench_empty_icon_label.pixmap().isNull()


def test_options_dialog_and_visual_contract_across_modes(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication
    from app_desktop.window import ExtrapolationWindow
    from app_desktop.workbench_visual_contract import visual_contract_issues

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    win.resize(1440, 900)
    win.show()

    win.compute_options_dialog.open_dialog()
    QApplication.processEvents()
    assert "QDialog" in win.compute_options_dialog.styleSheet()
    assert "datalab_dialog_divider" in win.compute_options_dialog.styleSheet()
    win.compute_options_dialog.close()

    for dark in (False, True):
        win.set_theme_mode("dark" if dark else "light")
        for lang in ("zh", "en"):
            win._apply_language(lang)
            for size in ((1440, 900), (1280, 800)):
                win.resize(*size)
                QApplication.processEvents()
                for idx in range(win.mode_combo.count()):
                    win.mode_combo.setCurrentIndex(idx)
                    QApplication.processEvents()
                    issues = visual_contract_issues(win)
                    assert not issues, (
                        f"visual issues dark={dark} lang={lang} size={size} "
                        f"mode={win.mode_combo.itemData(idx)}: {issues}"
                    )
