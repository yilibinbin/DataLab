"""L6a-1 (P0-1): multi-line paste must not round high-precision decimals to binary64."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

import mpmath as mp  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtGui import QKeyEvent, QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from shared.parsing import LocaleHint, parse_clipboard_tabular  # noqa: E402
from shared.precision import precision_guard  # noqa: E402

HIGH_PRECISION = "0.123456789012345678901234567890123456789"
BEYOND_2_53 = "9007199254740993"
NEAR_ONE = "1.000000000000000000000000000000000000001"
PASTE_TEXT = f"A\tB\n{HIGH_PRECISION}\t{BEYOND_2_53}\n{NEAR_ONE}\t7\n"
EXPECTED_CELLS = [[HIGH_PRECISION, BEYOND_2_53], [NEAR_ONE, "7"]]
EXPONENT_CASES = [
    ("1.25e400", "3.5", "1.25e400", None),
    ("-3e-500", "3.5", "-3e-500", -0.0),
    ("1,25e400", "3,5", "1.25e400", None),
]


def _window(qtbot: Any) -> Any:
    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    return window


def _paste_into_manual_table(window: Any, text: str) -> None:
    QApplication.clipboard().setText(text)
    paste = QKeySequence(QKeySequence.StandardKey.Paste)[0]
    event = QKeyEvent(QEvent.Type.KeyPress, paste.key(), paste.keyboardModifiers())
    QApplication.sendEvent(window.manual_table, event)


def _populated_cells(window: Any) -> list[list[str]]:
    table = window.manual_table
    rows: list[list[str]] = []
    for row in range(table.rowCount()):
        values = []
        for column in range(table.columnCount()):
            item = table.item(row, column)
            values.append(item.text() if item is not None else "")
        if any(values):
            rows.append(values)
    return rows


# -- shared parser ----------------------------------------------------------


def test_parser_exposes_exact_decimal_text_for_numeric_cells() -> None:
    result = parse_clipboard_tabular(PASTE_TEXT)

    assert result.decimal_rows == EXPECTED_CELLS


def test_parser_decimal_text_is_none_for_non_numeric_cells() -> None:
    result = parse_clipboard_tabular("A B\n4 -0.01161947382(2)\n5 1.23±0.04")

    assert result.decimal_rows == [["4", None], ["5", None]]
    assert result.raw_rows == [["4", "-0.01161947382(2)"], ["5", "1.23±0.04"]]


@pytest.mark.parametrize(
    ("text", "locale", "expected"),
    [
        ("x;y\n1,5;2,75\n", LocaleHint.AUTO, [["1.5", "2.75"]]),
        (
            "v\n1.234,567890123456789012345\n",
            LocaleHint.EU,
            [["1234.567890123456789012345"]],
        ),
        (
            "v\n1,234.567890123456789012345\n",
            LocaleHint.US,
            [["1234.567890123456789012345"]],
        ),
        ("v;w\n1,5e-3;1.5e-3\n", LocaleHint.EU, [["1.5e-3", "1.5e-3"]]),
        ("v\n\uff11\uff12\uff13.\uff14\uff15\n", LocaleHint.AUTO, [["123.45"]]),
    ],
)
def test_parser_decimal_text_only_applies_locale_normalisation(
    text: str, locale: LocaleHint, expected: list[list[str]]
) -> None:
    assert parse_clipboard_tabular(text, locale=locale).decimal_rows == expected


@pytest.mark.parametrize("with_headers", [True, False])
@pytest.mark.parametrize(("raw", "second", "decimal", "float_value"), EXPONENT_CASES)
def test_parser_decimal_text_and_headers_do_not_depend_on_float_range(
    with_headers: bool, raw: str, second: str, decimal: str, float_value: float | None
) -> None:
    text = ("x;y\n" if with_headers else "") + f"{raw};2\n{second};4"

    result = parse_clipboard_tabular(text)

    assert result.headers == (["x", "y"] if with_headers else ["A", "B"])
    assert result.decimal_rows == [[decimal, "2"], ["3.5", "4"]]
    assert result.rows == [[float_value, 2.0], [3.5, 4.0]]


# -- desktop manual table ---------------------------------------------------


def test_multiline_paste_keeps_every_significant_digit(qtbot: Any) -> None:
    window = _window(qtbot)

    _paste_into_manual_table(window, PASTE_TEXT)

    assert _populated_cells(window) == EXPECTED_CELLS


def test_text_to_table_toggle_keeps_every_significant_digit(qtbot: Any) -> None:
    window = _window(qtbot)
    window._data_view_toggle.click()
    window.manual_data_edit.setPlainText(PASTE_TEXT)

    window._data_view_toggle.click()

    assert _populated_cells(window) == EXPECTED_CELLS


def test_pasted_values_round_trip_through_text_view(qtbot: Any) -> None:
    window = _window(qtbot)
    _paste_into_manual_table(window, PASTE_TEXT)

    window._data_view_toggle.click()

    lines = window.manual_data_edit.toPlainText().splitlines()
    assert lines[1].split("\t") == EXPECTED_CELLS[0]
    assert lines[2].split("\t") == EXPECTED_CELLS[1]


def test_pasted_values_round_trip_through_workspace_file(qtbot: Any, tmp_path: Path) -> None:
    window = _window(qtbot)
    _paste_into_manual_table(window, PASTE_TEXT)
    path = tmp_path / "paste-fidelity.datalab"

    assert window._save_workspace_to_path(path) is True
    reopened = _window(qtbot)
    assert reopened._open_workspace_from_path(path) is True

    assert _populated_cells(reopened) == EXPECTED_CELLS


def test_computation_inputs_keep_full_value_strings(qtbot: Any) -> None:
    window = _window(qtbot)
    _paste_into_manual_table(window, PASTE_TEXT)

    data_text = window._active_input_bundle().data_text
    assert data_text.splitlines()[1:] == ["\t".join(row) for row in EXPECTED_CELLS]

    headers, rows, _sigmas, _segments, _source = window._collect_batched_fitting_dataset(precision_hint=60)
    assert headers == ["A", "B"]
    with precision_guard(60):
        assert rows[0][0] == mp.mpf(HIGH_PRECISION)
        assert rows[0][1] == mp.mpf(BEYOND_2_53)
        assert rows[1][0] == mp.mpf(NEAR_ONE)


def test_decimal_comma_paste_is_normalised_without_rounding(qtbot: Any) -> None:
    window = _window(qtbot)

    _paste_into_manual_table(window, "x;y\n1,5;2,75\n3,25;1.234,567890123456789012345\n")

    assert _populated_cells(window) == [["1.5", "2.75"], ["3.25", "1234.567890123456789012345"]]


@pytest.mark.parametrize("with_headers", [True, False])
@pytest.mark.parametrize(("raw", "second", "decimal", "_float_value"), EXPONENT_CASES)
def test_exponent_paste_keeps_normalised_text_and_mpf_values(
    qtbot: Any, with_headers: bool, raw: str, second: str, decimal: str,
    _float_value: float | None,
) -> None:
    window = _window(qtbot)
    text = ("x;y\n" if with_headers else "") + f"{raw};2\n{second};4"

    _paste_into_manual_table(window, text)

    assert _populated_cells(window) == [[decimal, "2"], ["3.5", "4"]]
    with precision_guard(60):
        headers, rows, _sigmas = window._parse_generic_table(window._active_input_bundle().data_text)
        assert headers == (["x", "y"] if with_headers else ["A", "B"])
        assert rows == [(mp.mpf(decimal), mp.mpf("2")), (mp.mpf("3.5"), mp.mpf("4"))]
        assert mp.isfinite(rows[0][0]) and rows[0][0] != 0


def test_uncertainty_notation_cells_are_kept_verbatim(qtbot: Any) -> None:
    window = _window(qtbot)

    _paste_into_manual_table(window, "A B\n4 -0.01161947382(2)\n5 1.23±0.04\n")

    assert _populated_cells(window) == [["4", "-0.01161947382(2)"], ["5", "1.23±0.04"]]
