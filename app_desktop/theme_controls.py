"""Modernized QSS rules for form controls, dialogs, empty states, and status strips.

Kept separate from ``app_desktop/theme.py`` so ``theme.py`` stays under the
800-line ratchet while sharing its single semantic color token table.
"""

from __future__ import annotations

from app_desktop.icons import checkmark_icon_url
from app_desktop.theme import (
    RADIUS_CARD,
    RADIUS_CONTROL,
    _tok,
    is_dark_theme,
    result_overview_card_style,
)


def _palette(dark: bool) -> dict[str, str]:
    accent = _tok("accent", dark)
    chip_bg = _tok("surface_raised", dark) if dark else _tok("surface_hover", dark)
    if dark:
        return {
            "input_bg": "#1a1e24",
            "input_border": "#323947",
            "input_hover": "#465063",
            "focus": "#3b82f6",
            "accent": accent,
            "accent_hover": "#1d4ed8",
            "accent_pressed": "#1e40af",
            "disabled_bg": "#1d2128",
            "disabled_fg": "#64748b",
            "check_border": "#525d70",
            "checked_disabled_bg": "#334e7c",
            "checked_disabled_border": "#46679e",
            "check_fg": "#ffffff",
            "check_disabled_fg": "#cbd5e1",
            "chip_bg": chip_bg,
            "handle_hover": "rgba(59, 130, 246, 0.35)",
        }
    return {
        "input_bg": "#ffffff",
        "input_border": "#cbd5e1",
        "input_hover": "#94a3b8",
        "focus": accent,
        "accent": accent,
        "accent_hover": "#1d4ed8",
        "accent_pressed": "#1e40af",
        "disabled_bg": "#f1f5f9",
        "disabled_fg": "#94a3b8",
        "check_border": "#94a3b8",
        "checked_disabled_bg": "#93c5fd",
        "checked_disabled_border": "#60a5fa",
        "check_fg": "#ffffff",
        "check_disabled_fg": "#eff6ff",
        "chip_bg": chip_bg,
        "handle_hover": "rgba(37, 99, 235, 0.25)",
    }


def modern_controls_style(*, dark: bool | None = None) -> str:
    """Consistent modern styling for inputs, checkboxes, buttons, splitters, and empty states."""
    dark = is_dark_theme() if dark is None else bool(dark)
    p = _palette(dark)
    fg = _tok("text_primary", dark)
    muted = _tok("text_muted", dark)
    border = _tok("border", dark)
    raised = _tok("surface_raised", dark)
    hover = _tok("surface_hover", dark)
    card_bg = _tok("card_bg", dark)
    checked_url = checkmark_icon_url(color=p["check_fg"])
    checked_disabled_url = checkmark_icon_url(color=p["check_disabled_fg"])
    checked_img = f'image: url("{checked_url}");' if checked_url else ""
    checked_disabled_img = (
        f'image: url("{checked_disabled_url}");' if checked_disabled_url else ""
    )

    return f"""
QWidget#workbench_root QLineEdit,
QWidget#workbench_root QPlainTextEdit,
QWidget#workbench_root QSpinBox,
QWidget#workbench_root QDoubleSpinBox,
QWidget#workbench_root QComboBox,
QDialog QLineEdit,
QDialog QPlainTextEdit,
QDialog QSpinBox,
QDialog QDoubleSpinBox,
QDialog QComboBox {{
    background: {p['input_bg']};
    color: {fg};
    border: 1px solid {p['input_border']};
    border-radius: {RADIUS_CONTROL}px;
    padding: 3px 7px;
    selection-background-color: {p['accent']};
    selection-color: #ffffff;
}}
QWidget#workbench_root QLineEdit:hover,
QWidget#workbench_root QPlainTextEdit:hover,
QWidget#workbench_root QSpinBox:hover,
QWidget#workbench_root QDoubleSpinBox:hover,
QWidget#workbench_root QComboBox:hover,
QDialog QLineEdit:hover,
QDialog QSpinBox:hover,
QDialog QDoubleSpinBox:hover,
QDialog QComboBox:hover {{
    border-color: {p['input_hover']};
}}
QWidget#workbench_root QLineEdit:focus,
QWidget#workbench_root QPlainTextEdit:focus,
QWidget#workbench_root QSpinBox:focus,
QWidget#workbench_root QDoubleSpinBox:focus,
QWidget#workbench_root QComboBox:focus,
QDialog QLineEdit:focus,
QDialog QSpinBox:focus,
QDialog QDoubleSpinBox:focus,
QDialog QComboBox:focus {{
    border: 1px solid {p['focus']};
}}
QWidget#workbench_root QLineEdit:disabled,
QWidget#workbench_root QPlainTextEdit:disabled,
QWidget#workbench_root QSpinBox:disabled,
QWidget#workbench_root QDoubleSpinBox:disabled,
QWidget#workbench_root QComboBox:disabled,
QDialog QLineEdit:disabled,
QDialog QSpinBox:disabled,
QDialog QDoubleSpinBox:disabled,
QDialog QComboBox:disabled {{
    background: {p['disabled_bg']};
    color: {p['disabled_fg']};
    border-color: {border};
}}
QWidget#workbench_root QComboBox QAbstractItemView,
QDialog QComboBox QAbstractItemView {{
    background: {card_bg};
    color: {fg};
    border: 1px solid {p['input_border']};
    selection-background-color: {p['accent']};
    selection-color: #ffffff;
}}
QWidget#workbench_root QCheckBox,
QDialog QCheckBox {{
    color: {fg};
    spacing: 7px;
}}
QWidget#workbench_root QCheckBox::indicator,
QDialog QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {p['check_border']};
    background: {p['input_bg']};
}}
QWidget#workbench_root QCheckBox::indicator:hover,
QDialog QCheckBox::indicator:hover {{
    border-color: {p['focus']};
}}
QWidget#workbench_root QCheckBox::indicator:checked,
QDialog QCheckBox::indicator:checked {{
    background: {p['accent']};
    border-color: {p['accent']};
    {checked_img}
}}
QWidget#workbench_root QCheckBox::indicator:disabled,
QDialog QCheckBox::indicator:disabled {{
    background: {p['disabled_bg']};
    border-color: {border};
}}
QWidget#workbench_root QCheckBox::indicator:checked:disabled,
QDialog QCheckBox::indicator:checked:disabled {{
    background: {p['checked_disabled_bg']};
    border-color: {p['checked_disabled_border']};
    {checked_disabled_img}
}}
QWidget#workbench_root QPushButton,
QDialog QPushButton {{
    color: {fg};
    background: {raised};
    border: 1px solid {p['input_border']};
    border-radius: {RADIUS_CONTROL}px;
    padding: 4px 10px;
}}
QWidget#workbench_root QPushButton:hover,
QDialog QPushButton:hover {{
    background: {hover};
    border-color: {p['input_hover']};
}}
QWidget#workbench_root QPushButton:disabled,
QDialog QPushButton:disabled {{
    color: {p['disabled_fg']};
    background: {p['disabled_bg']};
    border-color: {border};
}}
QWidget#workbench_root QPushButton:flat {{
    background: transparent;
    border: 1px solid transparent;
    color: {p['focus']};
    padding: 2px 6px;
}}
QWidget#workbench_root QPushButton:flat:hover {{
    background: {hover};
    border-color: transparent;
}}
QSplitter#workbench_main_splitter::handle {{
    background: transparent;
    width: 6px;
}}
QSplitter#workbench_main_splitter::handle:hover {{
    background: {p['handle_hover']};
    border-radius: 3px;
}}
QFrame[datalab_toolbar_divider="true"] {{
    background: {border};
    border: none;
    max-width: 1px;
    min-width: 1px;
}}
QFrame[datalab_dialog_divider="true"] {{
    background: {border};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QLabel#workbench_identity_label {{
    color: {fg};
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.3px;
}}
QWidget#workbench_empty_card {{
    background: transparent;
    border: none;
}}
QLabel#workbench_result_details_empty_label {{
    color: {fg};
    font-size: 16px;
    font-weight: 600;
}}
QLabel#workbench_result_empty_hint {{
    color: {muted};
    font-size: 13px;
}}
QWidget#workbench_root QPushButton#workbench_empty_run_btn {{
    color: #ffffff;
    background: {p['accent']};
    border: 1px solid {p['accent']};
    border-radius: {RADIUS_CONTROL}px;
    font-weight: 600;
    padding: 6px 16px;
}}
QWidget#workbench_root QPushButton#workbench_empty_run_btn:hover {{
    background: {p['accent_hover']};
    border-color: {p['accent_hover']};
}}
QWidget#workbench_root QPushButton#workbench_empty_run_btn:pressed {{
    background: {p['accent_pressed']};
}}
QWidget#workbench_root QPushButton#workbench_empty_examples_btn {{
    padding: 6px 14px;
}}
QLabel[datalab_shortcut_chip="true"] {{
    color: {muted};
    background: {p['chip_bg']};
    border: 1px solid {border};
    border-radius: 4px;
    padding: 2px 6px;
    font-family: Menlo, Consolas, monospace;
    font-size: 11px;
}}
"""


def options_dialog_style(*, dark: bool | None = None) -> str:
    """Clean themed styling for ``OptionsDialog`` windows."""
    dark = is_dark_theme() if dark is None else bool(dark)
    bg = _tok("card_bg", dark)
    fg = _tok("text_primary", dark)
    muted = _tok("text_muted", dark)
    return (
        f"QDialog {{ background: {bg}; color: {fg}; border-radius: {RADIUS_CARD}px; }}\n"
        f"QDialog QLabel {{ color: {fg}; }}\n"
        f"QDialog QLabel[datalab_muted='true'] {{ color: {muted}; }}\n"
        + modern_controls_style(dark=dark)
    )


def status_strip_style(*, dark: bool | None = None) -> str:
    """Integrated result-card footer strip with status badge pill and hairline divider."""
    dark = is_dark_theme() if dark is None else bool(dark)
    border = _tok("border", dark)
    muted = _tok("text_muted", dark)
    return (
        result_overview_card_style(dark=dark)
        + f"""
QFrame#result_status_strip {{
    border-top: 1px solid {border};
    background: transparent;
    padding-top: 4px;
}}
QLabel#result_status_strip_method,
QLabel#result_status_strip_elapsed {{
    color: {muted};
    font-size: 12px;
}}
"""
    )
