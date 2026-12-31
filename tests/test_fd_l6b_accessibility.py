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


# Explicit topics and descriptions catch swapped editors and tooltip overwrites.
_HELP = [
    ("method_help_btn", "帮助：外推方法", "Help: extrapolation method", "打开当前外推方法的帮助说明", "Open help for the current extrapolation method"),
    ("use_file_hint_btn", "帮助：数据文件", "Help: data file", "打开数据文件提示", "Open data file hint"),
    ("fit_scale_errors_help_btn", "帮助：按 √χ²_red 缩放参数误差", "Help: scale parameter errors by √χ²_red", "打开参数误差口径（绝对 σ 与按 √χ²_red 缩放）的帮助说明", "Open help on parameter-error conventions (absolute σ vs scaled by √χ²_red)"),
    ("root_equations_help_button", "帮助：方程", "Help: equations", "打开方程输入帮助", "Open help for equation input"),
    ("root_unknowns_help_button", "帮助：未知量", "Help: unknowns", "打开未知量输入帮助", "Open help for unknown inputs"),
    ("root_mode_help_button", "帮助：求解模式", "Help: solve mode", "打开求解模式帮助", "Open help for solve mode"),
    ("input_constants_editor", "帮助：常数", "Help: constants", "常数设置：填写方程中的固定量，支持 1.23(4) 和 1.23(4)[-5] 这类不确定度写法；非空常数会自动代入。", "Constants: fixed quantities used by equations; accepts uncertainty notation such as 1.23(4) and 1.23(4)[-5]; non-empty constants are substituted automatically."),
    ("stats_units_inputs_editor", "帮助：输入单位", "Help: input units", "统计输入列的单位。符号使用数值列名，例如 A 或 B。", "Units for statistics input columns. Symbols use value column names, such as A or B."),
    ("root_units_inputs_editor", "帮助：输入单位", "Help: input units", "输入数据列的单位。符号使用批处理数据列名，例如 A。", "Units for input data columns. Symbols use batch data column names, such as A."),
    ("root_units_constants_editor", "帮助：常数单位", "Help: constant units", "求根常数的单位。符号必须与输入常数名一致。", "Units for root-solving constants. Symbols must match input constant names."),
    ("fit_units_inputs_editor", "帮助：输入单位", "Help: input units", "拟合输入列的单位。符号使用变量映射中的数据列名，例如 A。", "Units for fitting input columns. Symbols use data column names from the variable mapping, such as A."),
    ("fit_units_constants_editor", "帮助：常数单位", "Help: constant units", "拟合常数的单位。符号必须与自定义或隐式常数名一致。", "Units for fitting constants. Symbols must match custom or implicit constant names."),
    ("fit_units_parameters_editor", "帮助：参数单位", "Help: parameter units", "拟合参数的单位。符号必须与参数列表中的参数名一致。", "Units for fitting parameters. Symbols must match parameter-table names."),
    ("error_units_inputs_editor", "帮助：输入单位", "Help: input units", "输入列的单位。符号使用公式中的列名或规范化后的变量名，例如 A 或 distance。", "Units for input columns. Symbols use formula column names or canonical variable names, such as A or distance."),
    ("error_units_constants_editor", "帮助：常数单位", "Help: constant units", "常数的单位。符号必须与左侧常数表中的常数名一致。", "Units for constants. Symbols must match names in the left constants table."),
]


@pytest.mark.parametrize("mode", ["extrapolation", "error", "statistics", "fitting", "root_solving"])
def test_question_mark_help_buttons_have_bilingual_accessible_metadata_and_tab_focus(
    window: Any, mode: str,
) -> None:
    index = window.mode_combo.findData(mode)
    assert index >= 0
    window.mode_combo.setCurrentIndex(index)
    if mode == "fitting":
        window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData("custom"))
    expected = {}
    for attr, *metadata in _HELP:
        widget = getattr(window, attr)
        button = getattr(widget, "help_button", widget)
        if attr == "input_constants_editor" and mode == "error":
            metadata[2:] = [
                "常数设置：在左侧输入区填写误差传递公式中的固定量；非空常数会自动代入。",
                "Constants: enter fixed quantities for the uncertainty formula in the left input area; non-empty constants are substituted automatically.",
            ]
        elif attr == "input_constants_editor" and mode == "fitting":
            metadata[2:] = [
                "常数设置：在左侧输入区填写自定义拟合表达式中的固定常数；非空常数会自动代入并从参数识别中排除。",
                "Constants: enter fixed constants for the custom fit expression in the left input area; non-empty constants are substituted and excluded from parameter detection.",
            ]
        expected[button] = metadata
    buttons = _question_buttons(window)
    assert buttons
    assert set(buttons) == set(expected), "every question-mark button needs an explicit topic expectation"

    for language, offset in (("zh", 0), ("en", 1), ("zh", 0)):
        window._apply_language(language)
        for button in buttons:
            name = button.accessibleName()
            description = button.accessibleDescription()
            metadata = expected[button]
            assert name and name != "?"
            assert description and description != "?"
            assert name == metadata[offset], (mode, language, metadata, name)
            assert description == metadata[2 + offset], (mode, language, metadata, description)
            assert button.focusPolicy() & Qt.FocusPolicy.TabFocus
