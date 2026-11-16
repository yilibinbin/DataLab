"""L3-6 (NUM-EXTRAP-001): power-law inputs must stay in the real-valued model domain.

E(x) = E_inf + A * x^(-p): x^(-p) is real and finite only for finite x, and
* x < 0 needs an integer exponent p;
* x == 0 needs p < 0 (otherwise 0^(-p) divides by zero);
* when p is solved, the root search sweeps real p, so every x must be > 0.
"""

from __future__ import annotations

from typing import Any

import pytest
from mpmath import mp

from extrapolation_methods.power_law import PowerLawConfig, extrapolate_power_law
from shared.extrapolation_engine import ExtrapolationOptions, process_extrapolation_rows

_ENERGIES = ["1", "0.5", "0.25"]


def _assert_bilingual_value_error(exc: BaseException, *fragments: str) -> None:
    assert isinstance(exc, ValueError)
    assert not isinstance(exc, (ZeroDivisionError, TypeError))
    message = str(exc)
    assert " / " in message
    zh, en = message.split(" / ", 1)
    for fragment in fragments:
        assert fragment in zh
        assert fragment in en


@pytest.mark.parametrize(
    ("x_values", "exponent", "offending"),
    [
        ([0, 1, 2], 2, "x1"),
        (["-1", "2", "3"], "0.5", "x1"),
        ([0, 1, 2], None, "x1"),
        (["2", "-3", "4"], None, "x2"),
        (["2", "3", "inf"], 1, "x3"),
        (["nan", "3", "4"], 1, "x1"),
    ],
)
def test_out_of_domain_inputs_raise_bilingual_value_error(
    x_values: list[Any], exponent: Any, offending: str
) -> None:
    config = PowerLawConfig(x_values=x_values, precision=30, exponent_override=exponent)

    with pytest.raises(ValueError) as exc_info:
        extrapolate_power_law(config, _ENERGIES)

    _assert_bilingual_value_error(exc_info.value, offending)


def test_non_finite_exponent_override_is_a_domain_error() -> None:
    config = PowerLawConfig(x_values=[2, 3, 4], precision=30, exponent_override="nan")

    with pytest.raises(ValueError) as exc_info:
        extrapolate_power_law(config, _ENERGIES)

    _assert_bilingual_value_error(exc_info.value, "p")


@pytest.mark.parametrize(("x_values", "exponent"), [([0, 1, 2], 2), (["-1", "2", "3"], "0.5")])
def test_engine_reports_domain_error_instead_of_leaking(x_values: list[Any], exponent: Any) -> None:
    options = ExtrapolationOptions(
        method="power_law",
        power_law_config=PowerLawConfig(x_values=x_values, precision=30, exponent_override=exponent),
        mp_precision=30,
    )

    rows, results = process_extrapolation_rows(["A", "B", "C"], [_ENERGIES], options=options)

    assert rows == []
    assert results == []
    assert len(options.warnings) == 1
    _assert_bilingual_value_error(ValueError(options.warnings[0]), "x1")


@pytest.mark.parametrize(("x_values", "exponent"), [(["0", "1", "2"], "2"), (["-1", "2", "3"], "0.5")])
def test_core_request_fails_with_bilingual_domain_message(x_values: list[str], exponent: str) -> None:
    from datalab_core.extrapolation import build_extrapolation_request
    from datalab_core.results import ResultStatus
    from datalab_core.service_factory import create_core_session_service

    request = build_extrapolation_request(
        headers=("A", "B", "C"),
        rows=(tuple(_ENERGIES),),
        method="power_law",
        method_options={"power_law_config": {"x_values": x_values, "exponent_override": exponent}},
        precision_digits=30,
    )

    envelope = create_core_session_service().submit(request)

    assert envelope.status is ResultStatus.SUCCEEDED
    assert envelope.payload["results"] == []
    assert len(envelope.warnings) == 1
    _assert_bilingual_value_error(ValueError(envelope.warnings[0]), "x1")
    assert "mpc" not in envelope.warnings[0]


def test_valid_solved_exponent_result_is_unchanged() -> None:
    with mp.workdps(80):
        e_inf, amplitude, p = mp.mpf("10"), mp.mpf("5"), mp.mpf("2")
        xs = [mp.mpf("3"), mp.mpf("4"), mp.mpf("5")]
        energies = [e_inf + amplitude * mp.power(x, -p) for x in xs]
        result = extrapolate_power_law(PowerLawConfig(x_values=xs, precision=80, initial_guess=p), energies)

        assert mp.almosteq(result.value, e_inf, rel_eps=mp.mpf("1e-40"), abs_eps=mp.mpf("1e-40"))
        assert mp.almosteq(result.exponent, p, rel_eps=mp.mpf("1e-40"), abs_eps=mp.mpf("1e-40"))


def test_integer_exponent_with_negative_x_is_still_allowed() -> None:
    result = extrapolate_power_law(
        PowerLawConfig(x_values=["-2", "-3", "-4"], precision=30, exponent_override=2),
        _ENERGIES,
    )

    with mp.workdps(30):
        assert mp.almosteq(result.value, mp.mpf("0.1"))
        assert result.exponent == 2


def test_zero_x_with_negative_exponent_is_still_allowed() -> None:
    result = extrapolate_power_law(
        PowerLawConfig(x_values=[0, 1, 2], precision=30, exponent_override=-1),
        _ENERGIES,
    )

    with mp.workdps(30):
        assert mp.almosteq(result.value, mp.mpf("1"))
