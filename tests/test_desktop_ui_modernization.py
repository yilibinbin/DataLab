"""Tests for Track 2 desktop UI modernization."""

from __future__ import annotations

import os
import sys
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(autouse=True)
def _restore_qapp_theme_state():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    orig_palette = app.palette()
    orig_style = app.styleSheet()
    try:
        yield
    finally:
        app.setPalette(orig_palette)
        app.setStyleSheet(orig_style)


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


def test_make_toolbar_button_accepts_vector_name_and_standard_pixmap(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication, QStyle, QWidget
    from app_desktop.workbench_toolbar import make_toolbar_button

    QApplication.instance() or QApplication([])
    owner = QWidget()
    qtbot.addWidget(owner)

    vec_btn = make_toolbar_button(
        owner, "运行", "Run", "test_vec_btn", "play",
        tooltip_zh="运行", tooltip_en="Run",
    )
    std_btn = make_toolbar_button(
        owner, "确定", "OK", "test_std_btn", QStyle.StandardPixmap.SP_DialogOkButton,
        tooltip_zh="确定", tooltip_en="OK",
    )
    qtbot.addWidget(vec_btn)
    qtbot.addWidget(std_btn)
    assert vec_btn.property("datalab_icon_name") == "play"
    assert not vec_btn.icon().isNull()
    assert std_btn.property("datalab_icon_name") is None
    assert not std_btn.icon().isNull()


def test_checkbox_checked_disabled_and_empty_state_typography() -> None:
    from pathlib import Path
    import re
    from PySide6.QtWidgets import QApplication
    from app_desktop.theme import result_detail_card_style
    from app_desktop.theme_controls import modern_controls_style

    QApplication.instance() or QApplication([])
    for dark in (False, True):
        qss = modern_controls_style(dark=dark)
        disabled_idx = qss.index("QCheckBox::indicator:disabled")
        checked_disabled_idx = qss.index("QCheckBox::indicator:checked:disabled")
        assert checked_disabled_idx > disabled_idx
        checked_block = qss[checked_disabled_idx : qss.index("}", checked_disabled_idx)]
        m = re.search(r'image:\s*url\("([^"]+)"\)', checked_block)
        assert m is not None and Path(m.group(1)).is_file()
        disabled_block = qss[disabled_idx : qss.index("}", disabled_idx)]
        assert disabled_block != checked_block

        disabled_bg = re.search(r"background:\s*([^;]+);", disabled_block)
        checked_bg = re.search(r"background:\s*([^;]+);", checked_block)
        assert disabled_bg and checked_bg and disabled_bg.group(1).strip() != checked_bg.group(1).strip()

        detail_qss = result_detail_card_style(dark=dark)
        empty_match = re.search(
            r"QLabel#workbench_result_details_empty_label\s*\{([^}]*)\}", detail_qss
        )
        assert empty_match is not None
        assert "font-size: 16px;" in empty_match.group(1)
        assert "font-weight: 600;" in empty_match.group(1)
        assert "QLabel#workbench_result_empty_hint" in detail_qss


def test_checkmark_icon_url_handles_temp_dir_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import tempfile
    from PySide6.QtWidgets import QApplication
    import app_desktop.icons as icons
    from app_desktop.theme_controls import modern_controls_style

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(icons, "_CHECKMARK_DIR", None)
    monkeypatch.setattr(icons, "_CHECKMARK_URLS", {})

    def _boom(**_kwargs: Any) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(tempfile, "mkdtemp", _boom)
    assert icons.checkmark_icon_url(color="#ffffff") == ""
    assert "QCheckBox::indicator:checked:disabled" in modern_controls_style(dark=True)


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
