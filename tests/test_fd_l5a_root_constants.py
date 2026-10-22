"""L5a-4 (P1-9): the web root-solving page accepts constants with uncertainty.

The uncertainty-method selector only acts on uncertain constants, but the web
form had no constants input, fixed the Monte Carlo sample count and seed, and
silently returned no uncertainty. These tests post the real form through the
Flask client and the real core (no mocks)."""

from __future__ import annotations

import math
from html.parser import HTMLParser
from typing import Any

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, parse_page, post_form, run_node

NO_UNCERTAIN_INPUTS_EN = "no root uncertainty was computed"
# x**2 - A with A = 2.0000(4): x = sqrt(2), sigma_x = sigma_A / (2 x).
EXPECTED_SIGMA = 0.0004 / (2 * math.sqrt(2))


class _RootsPage(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.warnings: list[str] = []
        self.flash_keys: list[str] = []
        self.fields: dict[str, dict[str, Any]] = {}
        self._in_tbody = False
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._textarea: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "tbody":
            self._in_tbody = True
        elif tag == "tr" and self._in_tbody:
            self._row = []
        elif tag == "td" and self._row is not None:
            self._cell = []
        elif tag == "li" and "data-dual-text" in attr:
            self.warnings.append(str(attr["data-dual-text"]))
        elif tag == "div" and "flash" in (attr.get("class") or "") and attr.get("data-i18n"):
            self.flash_keys.append(str(attr["data-i18n"]))
        if tag in {"input", "select", "textarea"} and attr.get("name"):
            self.fields[str(attr["name"])] = {"tag": tag, **attr}
            if tag == "textarea":
                self._textarea = str(attr["name"])
                self.fields[self._textarea]["text"] = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "tbody":
            self._in_tbody = False
        elif tag == "td" and self._row is not None and self._cell is not None:
            self._row.append("".join(self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        elif tag == "textarea":
            self._textarea = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        if self._textarea is not None:
            self.fields[self._textarea]["text"] += data


def _page(html: str) -> _RootsPage:
    parser = _RootsPage()
    parser.feed(html)
    return parser


@pytest.fixture()
def client():
    return make_client()


def _solve(client, **fields: str) -> _RootsPage:
    data = {
        "root_equations": "x**2 - A",
        "root_unknowns": "x = 1",
        "root_mode": "scalar",
        "root_uncertainty_method": "off",
    }
    data.update(fields)
    response = post_form(client, "/roots", data)
    assert response.status_code == 200
    page = _page(response.get_data(as_text=True))
    assert not page.flash_keys, f"root solve failed: {page.flash_keys}"
    assert page.rows, "no root rows rendered"
    return page


def _uncertainty(page: _RootsPage) -> str:
    name, value, uncertainty = page.rows[0]
    assert name == "x"
    assert math.isclose(float(value), math.sqrt(2), rel_tol=1e-9)
    return uncertainty


def _has_missing_uncertainty_warning(page: _RootsPage) -> bool:
    return any(NO_UNCERTAIN_INPUTS_EN in warning and " / " in warning for warning in page.warnings)


def test_roots_page_renders_constants_and_monte_carlo_inputs(client):
    page = _page(client.get("/roots").get_data(as_text=True))
    assert page.fields["root_constants_text"]["tag"] == "textarea"
    assert page.fields["root_mc_samples"]["tag"] == "input"
    assert page.fields["root_mc_seed"]["tag"] == "input"


def test_taylor_with_uncertain_constant_gives_root_uncertainty(client):
    page = _solve(client, root_constants_text="A 2.0000(4)", root_uncertainty_method="taylor")
    assert math.isclose(float(_uncertainty(page)), EXPECTED_SIGMA, rel_tol=1e-6)
    assert not _has_missing_uncertainty_warning(page)


def test_constants_text_accepts_the_shared_name_equals_value_format(client):
    page = _solve(client, root_constants_text="# comment\nA = 2.0000(4)", root_uncertainty_method="taylor")
    assert math.isclose(float(_uncertainty(page)), EXPECTED_SIGMA, rel_tol=1e-6)


def test_monte_carlo_with_fixed_seed_is_reproducible(client):
    fields = {
        "root_constants_text": "A 2.0000(4)",
        "root_uncertainty_method": "monte_carlo",
        "root_mc_samples": "300",
        "root_mc_seed": "7",
    }
    first = _uncertainty(_solve(client, **fields))
    second = _uncertainty(_solve(client, **fields))
    assert first and first == second
    assert math.isclose(float(first), EXPECTED_SIGMA, rel_tol=0.25)
    other_seed = _uncertainty(_solve(client, **{**fields, "root_mc_seed": "8"}))
    assert other_seed != first


def test_monte_carlo_sample_count_is_passed_to_the_core(client):
    fields = {
        "root_constants_text": "A 2.0000(4)",
        "root_uncertainty_method": "monte_carlo",
        "root_mc_seed": "7",
    }
    # Same seed, one extra sample: the spread must change if the count is honored.
    assert _uncertainty(_solve(client, **fields, root_mc_samples="300")) != _uncertainty(
        _solve(client, **fields, root_mc_samples="301")
    )


def test_invalid_monte_carlo_sample_count_is_rejected_not_replaced(client):
    # The core accepts 2..50000 samples; a 1-sample request must surface an
    # error instead of silently running with a fixed default.
    response = post_form(
        client,
        "/roots",
        {
            "root_equations": "x**2 - 2",
            "root_unknowns": "x = 1",
            "root_mode": "scalar",
            "root_uncertainty_method": "monte_carlo",
            "root_mc_samples": "1",
        },
    )
    page = _page(response.get_data(as_text=True))
    assert page.flash_keys, "a 1-sample Monte Carlo request must be rejected"
    assert not page.rows


@pytest.mark.parametrize(
    ("equations", "constants"),
    [
        ("x**2 - 2", ""),  # no constants at all
        ("x**2 - A", "A 2"),  # constant without uncertainty
        ("x**2 - A", "A 2\nB 1.0(1)"),  # uncertain constant not used by the equation
    ],
)
@pytest.mark.parametrize("method", ["taylor", "monte_carlo"])
def test_selected_method_without_uncertain_constants_warns(client, equations, constants, method):
    page = _solve(
        client,
        root_equations=equations,
        root_constants_text=constants,
        root_uncertainty_method=method,
        root_mc_samples="50",
        root_mc_seed="1",
    )
    assert _uncertainty(page) == ""
    assert _has_missing_uncertainty_warning(page), page.warnings


@pytest.mark.parametrize(
    ("equations", "constants"),
    [("x**2 - 2", ""), ("x**2 - A", "A 2.0000(4)")],
)
def test_method_off_is_unchanged(client, equations, constants):
    page = _solve(client, root_equations=equations, root_constants_text=constants, root_uncertainty_method="off")
    assert _uncertainty(page) == ""
    assert page.warnings == []


def test_form_values_survive_the_round_trip(client):
    response = post_form(
        client,
        "/roots",
        {
            "root_equations": "x**2 - A",
            "root_unknowns": "x = 1",
            "root_constants_text": "A 2.0000(4)",
            "root_uncertainty_method": "monte_carlo",
            "root_mc_samples": "300",
            "root_mc_seed": "7",
        },
    )
    page = _page(response.get_data(as_text=True))
    assert page.fields["root_constants_text"]["text"].strip() == "A 2.0000(4)"
    assert page.fields["root_mc_samples"]["value"] == "300"
    assert page.fields["root_mc_seed"]["value"] == "7"


def test_monte_carlo_fields_only_show_for_monte_carlo(client):
    page = parse_page(client.get("/roots").get_data(as_text=True))
    result = run_node(
        """
const h = H.createHarness({ body: PAYLOAD.body, staticRoot: STATIC_ROOT });
await h.runPageScripts(PAYLOAD.scripts, ['js/i18n.js']);
await h.domContentLoaded();
const block = () => h.$('#root_mc_samples').closest('[data-root-uncertainty]');
const state = () => ({ display: block().style.display, disabled: h.$('#root_mc_samples').disabled });
const initial = state();
await h.select('#root_uncertainty_method', 'monte_carlo');
const mc = state();
await h.select('#root_uncertainty_method', 'taylor');
H.emit({ initial, mc, taylor: state(), errors: h.pageErrors });
""",
        page,
    )
    assert result["errors"] == []
    assert result["initial"] == {"display": "none", "disabled": True}
    assert result["mc"] == {"display": "block", "disabled": False}
    assert result["taylor"] == {"display": "none", "disabled": True}
