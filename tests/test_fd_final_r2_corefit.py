"""Final review round 2: the observed-implicit reweighting loop is cancellable and never silent."""
from __future__ import annotations

import pytest
from mpmath import mp



def test_reweighting_loop_checks_for_cancellation(monkeypatch: pytest.MonkeyPatch) -> None:
    import fitting.implicit_model as implicit_model
    from shared.cancellation import CoreJobCancelled

    calls = []

    def cancel_on_second_solve(*args, **kwargs):
        calls.append(1)
        if len(calls) >= 2:
            raise CoreJobCancelled("cancelled during reweighting")

    monkeypatch.setattr(implicit_model, "check_cancelled", cancel_on_second_solve)
    with pytest.raises(CoreJobCancelled):
        implicit_model.fit_observed_implicit_variable_linear_model(
            implicit_model.ImplicitModelDefinition(
                x_variables=("x",), implicit_variable="u", equation="a*u**2/10 + b*x",
                output_expression="u", parameters=("a", "b"),
            ),
            _parameter_state(),
            {"x": [mp.mpf(v) for v in ("1", "2", "3", "4")]},
            [mp.mpf(v) for v in ("1.1", "2.3", "3.2", "4.6")],
            weights=[mp.mpf(1)] * 4,
            precision=40,
        )


def test_reweighting_cap_reports_a_bilingual_diagnostic(monkeypatch: pytest.MonkeyPatch) -> None:
    import fitting.implicit_model as implicit_model

    monkeypatch.setattr(implicit_model, "_OBSERVED_REWEIGHT_ITERATIONS", 1)
    result = implicit_model.fit_observed_implicit_variable_linear_model(
        implicit_model.ImplicitModelDefinition(
            x_variables=("x",), implicit_variable="u", equation="a*u**2/10 + b*x",
            output_expression="u", parameters=("a", "b"),
        ),
        _parameter_state(),
        {"x": [mp.mpf(v) for v in ("1", "2", "3", "4")]},
        [mp.mpf(v) for v in ("1.1", "2.3", "3.2", "4.6")],
        weights=[mp.mpf(1)] * 4,
        precision=40,
    )
    warnings = [str(item) for item in result.details.get("diagnostic_warnings", ())]
    assert any(" / " in item and "reweight" in item.lower() for item in warnings), warnings


def test_converged_reweighting_adds_no_diagnostic() -> None:
    import fitting.implicit_model as implicit_model

    result = implicit_model.fit_observed_implicit_variable_linear_model(
        implicit_model.ImplicitModelDefinition(
            x_variables=("x",), implicit_variable="u", equation="a*x + u/2",
            output_expression="u", parameters=("a",),
        ),
        _parameter_state(("a",)),
        {"x": [mp.mpf(v) for v in ("1", "2", "3")]},
        [mp.mpf(v) for v in ("2", "4", "6.1")],
        weights=[mp.mpf(1)] * 3,
        precision=40,
    )
    assert not result.details.get("diagnostic_warnings")


def _parameter_state(names=("a", "b")):
    from fitting.constraints import build_parameter_state

    return build_parameter_state({name: {"initial": "0.5"} for name in names}, list(names))
