from __future__ import annotations

import mpmath as mp
import pytest


def _two_point_inputs():
    from fitting.constraints import build_parameter_state
    from fitting.model_parser import build_model_specification

    xs = [mp.mpf("1"), mp.mpf("2")]
    ys = [mp.mpf("3"), mp.mpf("5")]
    spec = build_model_specification("a + b*x", ["x"], ["a", "b"], None)
    state = build_parameter_state(
        {"a": {"initial": "1"}, "b": {"initial": "1"}}, ["a", "b"]
    )
    return xs, ys, spec, state


@pytest.mark.parametrize("mode", ["unweighted", "reduced_chi2", "absolute_sigma"])
def test_zero_dof_custom_fit_matches_linear_uncertainty(mode: str) -> None:
    from fitting.auto_models import build_polynomial_definition, fit_linear_model
    from fitting.hp_fitter import fit_custom_model

    xs, ys, spec, state = _two_point_inputs()
    weights = None if mode == "unweighted" else [mp.mpf("1"), mp.mpf("1")]
    scaled = mode == "reduced_chi2"
    linear = fit_linear_model(build_polynomial_definition(1), xs, ys, weights=weights, scale_errors_by_reduced_chi2=scaled)
    custom = fit_custom_model(
        spec,
        state,
        {"x": xs},
        ys,
        weights=weights,
        scale_errors_by_reduced_chi2=scaled,
    )

    assert linear.details["dof"] == custom.details["dof"] == 0
    for name in ("a", "b"):
        linear_name = f"b{('0' if name == 'a' else '1')}"
        if mode == "absolute_sigma":
            assert mp.isfinite(custom.param_errors_stat[name]) and custom.param_errors_stat[name] > 0
            assert mp.almosteq(custom.param_errors_stat[name], linear.param_errors_stat[linear_name])
        else:
            assert mp.isnan(custom.param_errors_stat[name])
            assert mp.isnan(linear.param_errors_stat[linear_name])
    if mode != "absolute_sigma":
        assert custom.details.get("covariance_warning")


@pytest.mark.parametrize("scaled", [False, True])
def test_zero_dof_runner_reports_nan_only_for_scaled_covariance(scaled: bool) -> None:
    from fitting.problem import ModelProblem
    from fitting.runner import FitRunner

    xs = [mp.mpf("1"), mp.mpf("2")]
    ys = [mp.mpf("3"), mp.mpf("5")]
    result = FitRunner().fit(
        ModelProblem(
            model_type="custom",
            expression="a + b*x",
            variables=("x",),
            parameter_config={"a": {"initial": "1"}, "b": {"initial": "1"}},
        ),
        {"x": xs},
        ys,
        precision=80,
        weights=[mp.mpf("1"), mp.mpf("1")],
        scale_errors_by_reduced_chi2=scaled,
    )

    assert result.details["dof"] == 0
    if scaled:
        assert all(mp.isnan(value) for value in result.param_errors_stat.values())
        assert result.details.get("covariance_warning")
    else:
        assert all(mp.isfinite(value) and value > 0 for value in result.param_errors_stat.values())


def test_observed_implicit_sigma_matches_explicit_output_space_reference() -> None:
    from fitting.constraints import build_parameter_state
    from fitting.implicit_model import (
        ImplicitModelDefinition,
        fit_observed_implicit_variable_linear_model,
    )
    from fitting.model_parser import build_model_specification
    from fitting.hp_fitter import fit_custom_model

    xs = [mp.mpf("1"), mp.mpf("2"), mp.mpf("3")]
    ys = [mp.mpf("2.1"), mp.mpf("4.1"), mp.mpf("6.3")]
    weights = [mp.mpf("1")] * 3
    explicit = build_model_specification("2*a*x", ["x"], ["a"], None)
    explicit_state = build_parameter_state({"a": {"initial": "1"}}, ["a"])
    reference = fit_custom_model(
        explicit, explicit_state, {"x": xs}, ys, weights=weights, precision=50
    )

    definition = ImplicitModelDefinition(
        x_variables=("x",),
        implicit_variable="u",
        equation="a*x + u/2",
        output_expression="u",
        parameters=("a",),
    )
    implicit_state = build_parameter_state({"a": {"initial": "1"}}, ["a"])
    observed = fit_observed_implicit_variable_linear_model(
        definition,
        implicit_state,
        {"x": xs},
        ys,
        precision=50,
        weights=weights,
    )

    # Explicit model has J=2*x, so (J^T J)^-1 = 1/(4*sum(x^2)) = 1/56.
    assert mp.almosteq(reference.covariance[0][0], mp.mpf(1) / 56)
    assert mp.almosteq(observed.covariance[0][0], reference.covariance[0][0])
    assert mp.almosteq(observed.chi2, reference.chi2)


@pytest.mark.parametrize("seed", [-1, 2**32, True])
def test_fitting_request_rejects_out_of_range_mcmc_seed(seed: object) -> None:
    from datalab_core.fitting import build_fitting_request

    with pytest.raises((TypeError, ValueError), match=" / "):
        build_fitting_request(
            model_type="custom",
            headers=["x", "y"],
            data_rows=[[1, 2], [2, 4]],
            variable_map={"x": "x"},
            target_column="y",
            mcmc_seed=seed,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("seed", [0, 2**32 - 1])
def test_fitting_request_accepts_mcmc_seed_boundaries(seed: int) -> None:
    from datalab_core.fitting import build_fitting_request

    request = build_fitting_request(
        model_type="custom",
        headers=["x", "y"],
        data_rows=[[1, 2], [2, 4]],
        variable_map={"x": "x"},
        target_column="y",
        mcmc_seed=seed,
    )
    assert request.inputs["mcmc_seed"] == seed


def test_systematic_refit_propagates_cancellation() -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting.hp_fitter import _estimate_systematic_uncertainty

    def cancelled_solver(_targets, _seed):
        raise CoreJobCancelled("cancel during systematic refit")

    with pytest.raises(CoreJobCancelled):
        _estimate_systematic_uncertainty(
            cancelled_solver,
            {"a": mp.mpf("1")},
            [mp.mpf("1")],
            [mp.mpf("0.1")],
            (mp.mpf("1"),),
        )


def test_serial_seed_retry_propagates_cancellation(monkeypatch) -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting import hp_fitter
    from fitting.constraints import build_parameter_state
    from fitting.model_parser import build_model_specification

    monkeypatch.setattr(hp_fitter, "_dependent_defs_are_picklable", lambda _state: False)
    monkeypatch.setattr(
        hp_fitter,
        "_solve_seed_from_gradients",
        lambda *_args: (_ for _ in ()).throw(CoreJobCancelled("cancel during seed solve")),
    )
    spec = build_model_specification("a*x", ["x"], ["a"], None)
    state = build_parameter_state({"a": {"initial": "1"}}, ["a"])

    with pytest.raises(CoreJobCancelled):
        hp_fitter.fit_custom_model(
            spec,
            state,
            {"x": [mp.mpf("1"), mp.mpf("2")]},
            [mp.mpf("2"), mp.mpf("4")],
        )


def test_runner_scipy_fallback_propagates_cancellation(monkeypatch) -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting import runner
    from fitting.problem import ModelProblem

    monkeypatch.setattr(runner, "_can_try_scipy", lambda *_args: True)
    monkeypatch.setattr(
        runner,
        "_fit_with_scipy_least_squares",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(CoreJobCancelled("cancel SciPy")),
    )
    with pytest.raises(CoreJobCancelled):
        runner.FitRunner().fit(
            ModelProblem(
                model_type="custom",
                expression="a*x",
                variables=("x",),
                parameter_config={"a": {"initial": "1"}},
            ),
            {"x": [mp.mpf("1"), mp.mpf("2"), mp.mpf("3")]},
            [mp.mpf("2"), mp.mpf("4"), mp.mpf("6")],
        )


def test_parallel_seed_worker_preserves_cancellation(monkeypatch) -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting import hp_fitter
    from fitting.constraints import build_parameter_state

    monkeypatch.setattr(
        hp_fitter,
        "_solve_seed_from_gradients",
        lambda *_args: (_ for _ in ()).throw(CoreJobCancelled("cancel in worker")),
    )
    state = build_parameter_state({"a": {"initial": "1"}}, ["a"])
    task = hp_fitter._SeedSolveTask(
        variant_index=0,
        seed_variant=(mp.mpf("1"),),
        expression="a*x",
        variables=("x",),
        parameters=("a",),
        constants={},
        parameter_state=state,
        observations=({"x": mp.mpf("1")},),
        targets=(mp.mpf("2"),),
        weights=None,
        precision=30,
    )

    result = hp_fitter._solve_seed_variant_task(task)
    assert result.cancelled


@pytest.mark.parametrize("entry", ["linear", "custom"])
def test_auto_model_selection_propagates_cancellation(monkeypatch, entry: str) -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting import model_selector
    from fitting.constraints import build_parameter_state
    from fitting.model_parser import build_model_specification

    monkeypatch.setattr(
        model_selector,
        "fit_linear_model" if entry == "linear" else "fit_custom_model",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(CoreJobCancelled("cancel model")),
    )
    kwargs = {}
    if entry == "custom":
        kwargs["custom_entry"] = (
            build_model_specification("a*x", ["x"], ["a"], None),
            build_parameter_state({"a": {"initial": "1"}}, ["a"]),
        )
    with pytest.raises(CoreJobCancelled):
        model_selector.auto_fit_dataset([1, 2, 3], [2, 4, 6], **kwargs)


def test_model_comparison_does_not_convert_cancellation_to_entry_failure(monkeypatch) -> None:
    from datalab_core.session import CoreJobCancelled
    from fitting import model_comparison
    from fitting.auto_models import build_polynomial_definition

    monkeypatch.setattr(
        model_comparison,
        "fit_linear_model",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(CoreJobCancelled("cancel comparison")),
    )
    candidate = model_comparison.FitComparisonCandidate.linear(
        candidate_id="linear",
        label="Linear",
        definition=build_polynomial_definition(1),
    )
    with pytest.raises(CoreJobCancelled):
        model_comparison.compare_selected_fits(
            [candidate], x_data=[1, 2, 3], y_data=[2, 4, 6]
        )
