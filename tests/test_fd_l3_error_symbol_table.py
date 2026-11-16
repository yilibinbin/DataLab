"""L3-1 (P0-4): error propagation must build one unambiguous symbol table.

A data column and a constant sharing a name used to evaluate the value from one
object (the constant, written last into the scope) while the uncertainty and the
sensitivity came from the other, double-counting the derivative.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from mpmath import mp

from shared.error_propagation_engine import (
    apply_formula_to_data,
    detect_used_error_propagation_inputs,
    error_propagation,
)
from shared.uncertainty import UncertainValue


def _uv(value: str, sigma: str) -> UncertainValue:
    return UncertainValue(value, sigma)


def _assert_bilingual_names(message: str, *names: str) -> None:
    assert " / " in message
    zh, en = message.split(" / ", 1)
    for name in names:
        assert name in zh
        assert name in en


def test_data_column_and_constant_with_same_name_are_rejected() -> None:
    with mp.workdps(30):
        with pytest.raises(ValueError) as exc_info:
            apply_formula_to_data(
                ["C"],
                [[_uv("1", "0.1")]],
                {"C": _uv("10", "0")},
                "C",
                return_components=True,
                return_sensitivities=True,
            )
    message = str(exc_info.value)
    _assert_bilingual_names(message, "C")
    assert "Row 1" not in message


def test_detect_used_inputs_rejects_data_constant_conflict() -> None:
    with pytest.raises(ValueError) as exc_info:
        detect_used_error_propagation_inputs(["C"], {"C": _uv("10", "0")}, "C")
    _assert_bilingual_names(str(exc_info.value), "C")


def test_conflict_is_rejected_even_when_formula_does_not_reference_it() -> None:
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(
            ["x", "C"],
            [[_uv("1", "0.1"), _uv("2", "0.2")]],
            {"C": _uv("10", "0")},
            "x",
        )
    _assert_bilingual_names(str(exc_info.value), "C")


def test_normalized_header_conflicting_with_constant_is_rejected() -> None:
    # Header "g-0" normalizes to the canonical symbol "g_0".
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(["g-0"], [[_uv("1", "0.1")]], {"g_0": _uv("9.8", "0")}, "g_0")
    _assert_bilingual_names(str(exc_info.value), "g_0")


@pytest.mark.parametrize(
    ("headers", "normalized"),
    [(("a-b", "a_b"), "a_b"), (("C", "C"), "C")],
)
def test_normalized_duplicate_headers_are_rejected_with_original_names(
    headers: tuple[str, str], normalized: str
) -> None:
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(
            list(headers),
            [[_uv("1", "0.1"), _uv("2", "0.2")]],
            {},
            normalized,
        )
    message = str(exc_info.value)
    _assert_bilingual_names(message, normalized, *headers)


@pytest.mark.parametrize("name", ["E", "Pi", "pi", "Sin", "gamma"])
def test_constant_with_reserved_name_is_rejected(name: str) -> None:
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(["x"], [[_uv("1", "0.1")]], {name: _uv("10", "0.5")}, "x")
    _assert_bilingual_names(str(exc_info.value), name)


@pytest.mark.parametrize("header", ["E", "Pi", "Log"])
def test_data_column_with_reserved_name_is_rejected(header: str) -> None:
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data([header], [[_uv("1", "0.1")]], {}, "x1")
    _assert_bilingual_names(str(exc_info.value), header)


def test_constant_named_like_column_alias_is_rejected() -> None:
    # Before the fix the formula "x1" was silently rewritten to column "y" and the
    # constant "x1" was ignored.
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(["y"], [[_uv("1", "0.1")]], {"x1": _uv("10", "0.5")}, "x1")
    _assert_bilingual_names(str(exc_info.value), "x1")


def test_column_alias_pointing_to_another_column_is_rejected() -> None:
    # Headers ["t", "x1"]: alias x1 means column 1 ("t") but a column is literally
    # named "x1". Before the fix the formula "x1" silently evaluated column "t".
    with pytest.raises(ValueError) as exc_info:
        apply_formula_to_data(
            ["t", "x1"],
            [[_uv("1", "0.1"), _uv("5", "0.2")]],
            {},
            "x1",
        )
    _assert_bilingual_names(str(exc_info.value), "x1")


def test_alias_matching_its_own_column_is_not_a_conflict() -> None:
    with mp.workdps(30):
        rows = apply_formula_to_data(
            ["x1", "x2"],
            [[_uv("1", "0.1"), _uv("2", "0.2")]],
            {},
            "x1 + x2",
        )
        # Compare at the working precision, not at whatever the process-wide precision is.
        assert mp.almosteq(rows[0].value, mp.mpf("3"))
        assert mp.almosteq(rows[0].uncertainty, mp.sqrt(mp.mpf("0.05")))


def test_error_propagation_rejects_duplicate_variable_identities() -> None:
    with pytest.raises(ValueError) as exc_info:
        error_propagation("C", ["C", "C"], [mp.mpf("1"), mp.mpf("10")], [mp.mpf("0.1"), mp.mpf("0")])
    _assert_bilingual_names(str(exc_info.value), "C")


def test_core_uncertainty_request_rejects_data_constant_conflict() -> None:
    from datalab_core.results import ResultStatus
    from datalab_core.service_factory import create_core_session_service
    from datalab_core.uncertainty import build_uncertainty_request

    request = build_uncertainty_request(
        headers=("C",),
        rows=(("1",),),
        uncertainty_rows=(("0.1",),),
        formula="C",
        constants={"C": {"value": "10", "uncertainty": "0"}},
        precision_digits=30,
    )
    envelope = create_core_session_service().submit(request)
    assert envelope.status is not ResultStatus.SUCCEEDED
    _assert_bilingual_names(str(envelope.payload.get("message")), "C")


def test_uncertainty_request_rejects_whitespace_normalized_duplicate_constants() -> None:
    from datalab_core.uncertainty import build_uncertainty_request

    with pytest.raises(ValueError) as exc_info:
        build_uncertainty_request(
            headers=("x",),
            rows=(("1",),),
            formula="x",
            constants={
                "C": {"value": "1", "uncertainty": "0"},
                " C ": {"value": "2", "uncertainty": "0"},
            },
        )
    message = str(exc_info.value)
    _assert_bilingual_names(message, "C", " C ")


def test_sensitivity_is_not_double_counted_for_distinct_symbols() -> None:
    with mp.workdps(30):
        rows = apply_formula_to_data(
            ["C"],
            [[_uv("1", "0.1")]],
            {"D": _uv("10", "0")},
            "C + D",
            return_components=True,
            return_sensitivities=True,
        )
        sensitivities = cast(dict[str, dict[str, Any]], rows[0].sensitivities)
        assert mp.almosteq(sensitivities["C"]["absolute"], mp.mpf("1"))
        assert mp.almosteq(sensitivities["D"]["absolute"], mp.mpf("1"))
        assert mp.almosteq(rows[0].value, mp.mpf("11"))
        assert mp.almosteq(rows[0].uncertainty, mp.mpf("0.1"))


# Captured from main@506b9c3 (before the fix) at 40 dps, 35 significant digits.
_PRE_FIX_TAYLOR_SNAPSHOT: dict[int, list[dict[str, Any]]] = {
    1: [
        {
            "value": "4.1231212399530408232062925283561155",
            "uncertainty": "0.24241498774709917395001347817589546",
            "contributions": {
                "A": "0.053040526659596220366900109000724897",
                "B-m": "0.005625",
                "k": "0.000099499624830022272863578639736563065",
            },
            "sensitivities": {
                "A": ("2.3030529012507771825661423885757015", "0.83785538935922989574900161544946665"),
                "B-m": ("1.5", "0.81855463460454503923384592259326002"),
                "k": ("0.99749498660405443094172337114148732", "0.18144536539545496076615407740673998"),
            },
        },
        {
            "value": "-11.894159993955099583424441397893917",
            "uncertainty": "1.3075366558512197248690950681095902",
            "contributions": {
                "A": "0.89965011490892352747631605908713561",
                "B-m": "0.81",
                "k": "0.0000019914856674816989727173851038537797",
            },
            "sensitivities": {
                "A": ("4.742494372450334092953679596048446", "1.1961738470460927097976446531791561"),
                "B-m": ("3.0", "1.0088984851472227440314319622754818"),
                "k": ("0.14112000805986722210074480280811028", "0.0088984851472227440314319622754817959"),
            },
        },
    ],
    2: [
        {
            "value": "4.1193806337532756190902610657143349",
            "uncertainty": "0.24252425766850908182428436604785119",
            "contributions": {
                "A": "0.053081013430955514019778672599952122",
                "B-m": "0.0056375",
                "k": "0.00009950212670587216149926074653788025",
            },
            "sensitivities": {
                "A": ("2.3030529012507771825661423885757015", "0.83861620447746971607474725402296802"),
                "B-m": ("1.5", "0.81929792366017633052641368410454869"),
                "k": ("0.99749498660405443094172337114148732", "0.18161012697469715524983549336226263"),
            },
        },
        {
            "value": "-11.896276794075997591755952569936039",
            "uncertainty": "1.3089174872468730133528122125577137",
            "contributions": {
                "A": "0.90146103676471384548771383297240088",
                "B-m": "0.8118",
                "k": "0.0000039516559541320649932630374017767041",
            },
            "sensitivities": {
                "A": ("4.742494372450334092953679596048446", "1.1959610022217941445502438090201659"),
                "B-m": ("3.0", "1.0087189637328927627503671288225861"),
                "k": ("0.14112000805986722210074480280811028", "0.0088969017682579211738440090026388477"),
            },
        },
    ],
}


@pytest.mark.parametrize("order", [1, 2])
def test_conflict_free_taylor_results_are_unchanged(order: int) -> None:
    with mp.workdps(40):
        rows = apply_formula_to_data(
            ["A", "B-m"],
            [
                [_uv("1.5", "0.1"), _uv("2.25", "0.05")],
                [_uv("3", "0.2"), _uv("-4", "0.3")],
            ],
            {"k": _uv("0.75", "0.01"), "unused": _uv("9", "1")},
            "x1*B_m + k*Sin[A]",
            return_components=True,
            return_sensitivities=True,
            propagation_method="taylor",
            propagation_order=order,
        )
        actual = [
            {
                "value": mp.nstr(row.value, 35),
                "uncertainty": mp.nstr(row.uncertainty, 35),
                "contributions": {name: mp.nstr(value, 35) for name, value in (row.contributions or {}).items()},
                "sensitivities": {
                    name: (mp.nstr(entry["absolute"], 35), mp.nstr(entry["relative"], 35))
                    for name, entry in cast(dict[str, dict[str, Any]], row.sensitivities).items()
                },
            }
            for row in rows
        ]
    assert actual == _PRE_FIX_TAYLOR_SNAPSHOT[order]
