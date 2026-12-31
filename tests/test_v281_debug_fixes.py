"""Regression tests for Track 1 (v2.8.1 full-package debug hardening)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_top_level_menus_have_no_icons_so_titles_stay_visible(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    actions = window.menuBar().actions()
    assert len(actions) >= 5
    for action in actions:
        assert action.text().strip()
        menu = action.menu()
        if menu is not None:
            assert menu.icon().isNull(), f"Top-level menu {action.text()!r} must not set an icon"


def test_dark_palette_placeholder_text_is_readable() -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QPalette
    from app_desktop.resources import _build_palette

    dark_palette = _build_palette(dark=True)
    placeholder = dark_palette.color(QPalette.ColorRole.PlaceholderText)
    assert placeholder.lightness() >= 110, f"Dark PlaceholderText too dim: {placeholder.name()}"


def test_history_popup_auto_expands_clamps_and_restores_parent(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.history_popup import toggle_history_popup
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.resize(1440, 900)
    window.show()
    QApplication.processEvents()

    panel = window.workbench_history_panel
    home_parent = panel.parent()
    assert panel.is_history_collapsed() is True

    toggle_history_popup(window)
    QApplication.processEvents()
    popup = window._history_popup
    assert popup.isVisible() is True
    assert panel.parent() is popup
    assert panel.is_history_collapsed() is False

    toggle_history_popup(window)
    QApplication.processEvents()
    assert popup.isVisible() is False
    assert panel.parent() is home_parent


def test_result_status_strip_tracks_active_mode_method_and_elapsed(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from app_desktop.result_status_strip import refresh_result_status_strip
    from app_desktop.workbench_results import start_run_progress, stop_run_progress
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.resize(1440, 900)
    window.show()
    QApplication.processEvents()

    assert "result_status_strip_status" in window._result_status_strip.styleSheet()

    extrap_idx = window.mode_combo.findData("extrapolation")
    window.mode_combo.setCurrentIndex(extrap_idx)
    refresh_result_status_strip(window)
    extrap_method = window._result_status_strip_method.text()

    for mode_data in ("error", "fitting", "root_solving", "statistics"):
        idx = window.mode_combo.findData(mode_data)
        assert idx >= 0
        window.mode_combo.setCurrentIndex(idx)
        QApplication.processEvents()
        current_method = window._result_status_strip_method.text()
        assert current_method != extrap_method, f"mode={mode_data} still showed extrapolation method"

    start_run_progress(window)
    assert window._last_result_elapsed is None
    stop_run_progress(window)
    first_elapsed = window._last_result_elapsed
    assert isinstance(first_elapsed, float)
    assert first_elapsed >= 0.0
    assert "—" not in window._result_status_strip_elapsed.text()

    # Calling stop_run_progress again while already stopped (e.g. language switch)
    # must preserve the captured run duration rather than adding idle time.
    import time

    time.sleep(0.05)
    stop_run_progress(window)
    assert window._last_result_elapsed == first_elapsed


def test_overview_popover_english_colon_and_uncertainty_semantics(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QLabel
    from app_desktop.result_overview_popover import open_result_overview_popover
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    window.resize(1440, 900)
    window.show()
    window._apply_language("en")
    window._set_csv_data([{"x": "1", "y": "2"}], headers=["x", "y"], suggestion="r.csv")
    QApplication.processEvents()

    popover = open_result_overview_popover(window)
    QApplication.processEvents()
    cjk_re = re.compile(r"[\u4e00-\u9fff：，；。？！（）]")
    for label in popover.findChildren(QLabel):
        assert not cjk_re.search(label.text()), f"Unexpected CJK in EN popover: {label.text()!r}"
    assert "column" not in popover._datalab_value_labels["uncertainty"].text().lower()
    popover.hide()


def test_duplicate_legacy_function_help_hosts_are_hidden(qtbot: Any) -> None:
    pytest.importorskip("PySide6")
    from app_desktop.window import ExtrapolationWindow

    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    assert window._error_legacy_func_help_host.isHidden() is True
    assert window._fit_legacy_func_help_host.isHidden() is True
    assert window.func_help_btn.isHidden() is False
    assert window.fit_func_help_btn.isHidden() is False


def test_web_security_headers_and_no_inline_onclick() -> None:
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert "camera=()" in (response.headers.get("Permissions-Policy") or "")

    for template in (ROOT / "app_web" / "templates").rglob("*.html"):
        text = template.read_text(encoding="utf-8")
        assert "onclick=" not in text.lower(), f"Inline onclick found in {template}"


def test_crash_reporter_rejects_non_https_non_loopback_urls() -> None:
    from shared.crash_reporter import send_crash_report

    with mock.patch("shared.crash_reporter._urlrequest.urlopen") as m_open:
        assert send_crash_report({"exc_class": "Test"}, url="file:///etc/passwd") is False
        assert send_crash_report({"exc_class": "Test"}, url="http://example.com/crash") is False
        assert send_crash_report({"exc_class": "Test"}, url="https://[unclosed") is False
        m_open.assert_not_called()


def test_cli_version_flag_and_packaging_guards(tmp_path: Path) -> None:
    from shared.update_checker import current_version

    proc = subprocess.run(
        [sys.executable, "-m", "cli", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert current_version() in (proc.stdout + proc.stderr)

    for rel in ("DataLab.spec", "build_mac_data_gui.sh", "build_windows_data_gui.ps1"):
        text = (ROOT / rel).read_text(encoding="utf-8-sig")
        assert "cryptography" in text, f"{rel} missing cryptography collection"

    wheel_dir = tmp_path / "wheel"
    wheel_dir.mkdir()
    built = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "-w", str(wheel_dir)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stdout + built.stderr
    wheel = next(wheel_dir.glob("*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert "data_extrapolation_gui.py" in names
    assert any(name.endswith("share/datalab/icons/DataLab.png") for name in names)
