"""L5a-2 (P1-3): power-law x1/x2/x3 defaults have ONE source, ``POWER_LAW_PARAMS``.

The desktop view, the web form prefill and the web backend fallback must all
derive from ``shared.ui_specs.POWER_LAW_PARAMS``; before the fix the web used
1/2/3 while the desktop used 10/20/40, giving different limits for the same data.
"""

from __future__ import annotations

import dataclasses
from html.parser import HTMLParser
from typing import Any

import mpmath as mp
import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client
from shared import ui_specs

X_KEYS = ("x1", "x2", "x3")
PATCHED = {"x1": 7.0, "x2": 8.5, "x3": 9.0}
PATCHED_TEXT = ["7", "8.5", "9"]


def _spec_defaults() -> list[mp.mpf]:
    by_key = {field.key: field.default_value for field in ui_specs.POWER_LAW_PARAMS.fields}
    return [mp.mpf(str(by_key[key])) for key in X_KEYS]


@pytest.fixture()
def patched_spec(monkeypatch):
    fields = [
        dataclasses.replace(field, default_value=PATCHED[field.key]) if field.key in PATCHED else field
        for field in ui_specs.POWER_LAW_PARAMS.fields
    ]
    monkeypatch.setattr(
        ui_specs,
        "POWER_LAW_PARAMS",
        dataclasses.replace(ui_specs.POWER_LAW_PARAMS, fields=fields),
    )


class _InputValues(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.values: dict[str, str | None] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "input" and attr.get("id") in X_KEYS:
            self.values[str(attr["id"])] = attr.get("value")


def _web_form_x_values() -> list[str | None]:
    parser = _InputValues()
    parser.feed(make_client().get("/").get_data(as_text=True))
    return [parser.values.get(key) for key in X_KEYS]


def test_shared_spec_defaults_are_the_agreed_values():
    assert _spec_defaults() == [10, 20, 40]


def test_web_form_prefills_the_spec_defaults():
    assert [mp.mpf(value) for value in _web_form_x_values()] == _spec_defaults()


def test_web_form_prefill_follows_the_spec(patched_spec):
    assert _web_form_x_values() == PATCHED_TEXT


def test_web_backend_fallback_uses_the_spec_defaults():
    from app_web.logic.extrapolation import _build_power_config

    config = _build_power_config({"method": "power_law"}, None)
    assert [mp.mpf(str(value)) for value in config.x_values] == _spec_defaults()


def test_web_backend_fallback_follows_the_spec(patched_spec):
    from app_web.logic.extrapolation import _build_power_config

    config = _build_power_config({"method": "power_law"}, None)
    assert [str(value) for value in config.x_values] == PATCHED_TEXT


def test_web_backend_without_x_fields_matches_the_desktop_result():
    # E(x) = 1 + 100 x^-2 sampled at x = 10, 20, 40: the desktop defaults give
    # limit 1 and p = 2 exactly; the old web fallback (1, 2, 3) gave ~0.837.
    from app_web.logic.extrapolation import _run_extrapolation

    bundle = _run_extrapolation("A B C\n2 1.25 1.0625", {"method": "power_law"}, lang="en")
    result: Any = bundle.results[0]
    assert abs(mp.mpf(result.value) - 1) < mp.mpf("1e-30")
    assert abs(mp.mpf(result.details["exponent"]) - 2) < mp.mpf("1e-30")


def _desktop_power_texts(qtbot) -> list[str]:
    pytest.importorskip("pytestqt")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    window = ExtrapolationWindow()
    qtbot.addWidget(window)
    return [edit.text() for edit in window.power_x_edits]


def test_desktop_power_edits_use_the_spec_defaults(qtbot):
    assert [mp.mpf(text) for text in _desktop_power_texts(qtbot)] == _spec_defaults()


def test_desktop_power_edits_follow_the_spec(qtbot, patched_spec):
    assert _desktop_power_texts(qtbot) == PATCHED_TEXT
