"""L2-1 (P0-3): weighted fits with known measurement sigma use absolute-sigma covariance.

Golden reference (analytic): the perfect line y = 2x + 1 sampled at x = 0..3 with
sigma = 0.1 on every point. With W = I/sigma^2 the parameter covariance is
(J^T W J)^-1 = sigma^2 (X^T X)^-1, whose diagonal is 0.01 * (0.7, 0.2), so the
intercept / slope standard errors are sqrt(0.007) and sqrt(0.002) -- even though
chi^2 = 0. The old code multiplied by chi^2/dof and reported zero errors.
"""

from __future__ import annotations

import mpmath as mp
import pytest

from fitting.auto_models import build_polynomial_definition, fit_linear_model
from fitting.constraints import build_parameter_state
from fitting.hp_fitter import fit_custom_model
from fitting.implicit_model import (
    ImplicitModelDefinition,
    fit_observed_implicit_variable_linear_model,
)
from fitting.model_parser import build_model_specification
from fitting.problem import ModelProblem
from fitting.runner import FitRunner
from shared.precision import precision_guard

PRECISION = 50
REL = mp.mpf("1e-30")

XS = ["0", "1", "2", "3"]
PERFECT_YS = ["1", "3", "5", "7"]
NOISY_YS = ["1.1", "2.9", "5.2", "6.8"]
SIGMA = "0.1"


def _mp(values: list[str]) -> list[mp.mpf]:
    return [mp.mpf(value) for value in values]


def _weights() -> list[mp.mpf]:
    sigma = mp.mpf(SIGMA)
    return [1 / (sigma * sigma) for _ in XS]


def _sigmas() -> list[mp.mpf | None]:
    return [mp.mpf(SIGMA) for _ in XS]


def _close(actual: object, expected: object) -> bool:
    return bool(mp.almosteq(mp.mpf(actual), mp.mpf(expected), rel_eps=REL, abs_eps=REL))


def _absolute_errors() -> tuple[mp.mpf, mp.mpf]:
    # sigma^2 * diag((X^T X)^-1) = 0.01 * (0.7, 0.2)
    return mp.sqrt(mp.mpf("0.007")), mp.sqrt(mp.mpf("0.002"))


def _linear(ys: list[str], **kwargs: object):
    return fit_linear_model(
        build_polynomial_definition(1),
        _mp(XS),
        _mp(ys),
        precision=PRECISION,
        **kwargs,
    )


def _custom(ys: list[str], **kwargs: object):
    spec = build_model_specification("a + b*x", ["x"], ["a", "b"], None)
    state = build_parameter_state({"a": {"initial": "0.5"}, "b": {"initial": "1.5"}}, ["a", "b"])
    return fit_custom_model(spec, state, {"x": _mp(XS)}, _mp(ys), precision=PRECISION, **kwargs)


def _implicit_definition() -> ImplicitModelDefinition:
    # u = a + b*x written as a self-consistent model whose observed target is u.
    return ImplicitModelDefinition(
        x_variables=("x",),
        implicit_variable="u",
        equation="a + b*x",
        output_expression="u",
        parameters=("a", "b"),
    )


def _implicit(ys: list[str], **kwargs: object):
    state = build_parameter_state({"a": {"initial": "0.5"}, "b": {"initial": "1.5"}}, ["a", "b"])
    return fit_observed_implicit_variable_linear_model(
        _implicit_definition(),
        state,
        {"x": _mp(XS)},
        _mp(ys),
        precision=PRECISION,
        **kwargs,
    )


def _implicit_runner(ys: list[str], **kwargs: object):
    problem = ModelProblem(
        model_type="self_consistent",
        expression="u",
        variables=("x",),
        parameter_config={"a": {"initial": "0.5"}, "b": {"initial": "1.5"}},
        implicit_definition=_implicit_definition(),
    )
    return FitRunner().fit(problem, {"x": _mp(XS)}, _mp(ys), precision=PRECISION, **kwargs)


# (callable, intercept-name, slope-name)
PATHS = {
    "auto_models": (_linear, "b0", "b1"),
    "hp_fitter": (_custom, "a", "b"),
    "implicit_model": (_implicit, "a", "b"),
    "implicit_runner": (_implicit_runner, "a", "b"),
}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_weighted_perfect_line_reports_absolute_sigma_errors(path: str) -> None:
    fit, intercept, slope = PATHS[path]
    with precision_guard(PRECISION):
        result = fit(PERFECT_YS, weights=_weights(), data_sigmas=_sigmas())
        expected_intercept, expected_slope = _absolute_errors()

        assert _close(result.params[intercept], "1")
        assert _close(result.params[slope], "2")
        assert _close(result.param_errors_stat[intercept], expected_intercept)
        assert _close(result.param_errors_stat[slope], expected_slope)
        assert mp.almosteq(result.param_errors_stat[intercept], mp.mpf("0.0836660027"), rel_eps=mp.mpf("1e-9"))
        assert mp.almosteq(result.param_errors_stat[slope], mp.mpf("0.0447213595"), rel_eps=mp.mpf("1e-9"))
        # Weighted fits add no separate systematic component (no double counting).
        assert mp.mpf(result.param_errors_sys.get(intercept, 0)) == 0
        assert _close(result.param_errors_total[intercept], expected_intercept)
        covariance = result.covariance
        assert _close(covariance[0][0], "0.007")
        assert _close(covariance[1][1], "0.002")
        assert _close(covariance[0][1], "-0.003")
        assert result.details["error_scaling"] == "absolute_sigma"


# Noisy data y = (1.1, 2.9, 5.2, 6.8): least-squares line 1.09 + 1.94 x, residuals
# (0.01, -0.13, 0.23, -0.11), RSS = 0.082, chi^2 = RSS / 0.1^2 = 8.2, dof = 2.
NOISY_CHI2 = "8.2"
NOISY_REDUCED_CHI2 = "4.1"


@pytest.mark.parametrize("path", sorted(PATHS))
def test_absolute_sigma_default_ignores_chi2_on_noisy_data(path: str) -> None:
    fit, intercept, slope = PATHS[path]
    with precision_guard(PRECISION):
        result = fit(NOISY_YS, weights=_weights(), data_sigmas=_sigmas())
        expected_intercept, expected_slope = _absolute_errors()

        assert _close(result.chi2, NOISY_CHI2)
        assert _close(result.params[intercept], "1.09")
        assert _close(result.params[slope], "1.94")
        assert _close(result.param_errors_stat[intercept], expected_intercept)
        assert _close(result.param_errors_stat[slope], expected_slope)
        assert result.details["error_scaling"] == "absolute_sigma"


@pytest.mark.parametrize("path", sorted(PATHS))
def test_scale_option_multiplies_errors_by_sqrt_reduced_chi2(path: str) -> None:
    fit, intercept, slope = PATHS[path]
    with precision_guard(PRECISION):
        absolute = fit(NOISY_YS, weights=_weights(), data_sigmas=_sigmas())
        scaled = fit(
            NOISY_YS,
            weights=_weights(),
            data_sigmas=_sigmas(),
            scale_errors_by_reduced_chi2=True,
        )
        factor = mp.sqrt(scaled.chi2 / 2)

        assert _close(scaled.reduced_chi2, NOISY_REDUCED_CHI2)
        for name in (intercept, slope):
            assert _close(scaled.param_errors_stat[name], absolute.param_errors_stat[name] * factor)
        assert _close(scaled.param_errors_stat[intercept], mp.sqrt(mp.mpf("0.0287")))
        assert _close(scaled.param_errors_stat[slope], mp.sqrt(mp.mpf("0.0082")))
        assert _close(scaled.covariance[0][0], mp.mpf("0.007") * mp.mpf(NOISY_REDUCED_CHI2))
        assert scaled.details["error_scaling"] == "reduced_chi2"
        assert mp.mpf(scaled.param_errors_sys.get(intercept, 0)) == 0


@pytest.mark.parametrize("path", sorted(PATHS))
@pytest.mark.parametrize("scale", [False, True])
def test_unweighted_fit_still_estimates_noise_from_residuals(path: str, scale: bool) -> None:
    fit, intercept, slope = PATHS[path]
    with precision_guard(PRECISION):
        result = fit(NOISY_YS, scale_errors_by_reduced_chi2=scale)

        # RSS/dof = 0.041 -> diag((X^T X)^-1) * 0.041 = (0.0287, 0.0082)
        assert _close(result.chi2, "0.082")
        assert _close(result.param_errors_stat[intercept], mp.sqrt(mp.mpf("0.0287")))
        assert _close(result.param_errors_stat[slope], mp.sqrt(mp.mpf("0.0082")))
        assert result.details["error_scaling"] == "unweighted"


@pytest.mark.parametrize("scale", [False, True])
def test_scipy_runner_path_uses_same_error_policy(scale: bool) -> None:
    problem = ModelProblem(
        model_type="custom",
        expression="a + b*x",
        variables=("x",),
        parameter_config={"a": {"initial": "0.5"}, "b": {"initial": "1.5"}},
    )
    with precision_guard(15):
        result = FitRunner().fit(
            problem,
            {"x": _mp(XS)},
            _mp(NOISY_YS),
            precision=15,
            weights=_weights(),
            data_sigmas=_sigmas(),
            scale_errors_by_reduced_chi2=scale,
        )
        assert result.details.get("optimizer_backend") == "scipy_least_squares"
        expected = (mp.mpf("0.0287"), mp.mpf("0.0082")) if scale else (mp.mpf("0.007"), mp.mpf("0.002"))
        assert mp.almosteq(result.param_errors_stat["a"], mp.sqrt(expected[0]), rel_eps=mp.mpf("1e-6"))
        assert mp.almosteq(result.param_errors_stat["b"], mp.sqrt(expected[1]), rel_eps=mp.mpf("1e-6"))
        assert result.details["error_scaling"] == ("reduced_chi2" if scale else "absolute_sigma")


def test_error_scaling_policy_is_single_source() -> None:
    from shared.fitting_uncertainty import (
        ERROR_SCALING_ABSOLUTE_SIGMA,
        ERROR_SCALING_REDUCED_CHI2,
        ERROR_SCALING_UNWEIGHTED,
        covariance_scale_factor,
        error_scaling_mode,
    )

    assert error_scaling_mode(weighted=False) == ERROR_SCALING_UNWEIGHTED
    assert error_scaling_mode(weighted=False, scale_errors_by_reduced_chi2=True) == ERROR_SCALING_UNWEIGHTED
    assert error_scaling_mode(weighted=True) == ERROR_SCALING_ABSOLUTE_SIGMA
    assert error_scaling_mode(weighted=True, scale_errors_by_reduced_chi2=True) == ERROR_SCALING_REDUCED_CHI2

    with precision_guard(PRECISION):
        assert covariance_scale_factor(ERROR_SCALING_ABSOLUTE_SIGMA, mp.mpf("8.2"), 2) == 1
        assert covariance_scale_factor(ERROR_SCALING_ABSOLUTE_SIGMA, mp.mpf("8.2"), 0) == 1
        assert _close(covariance_scale_factor(ERROR_SCALING_REDUCED_CHI2, mp.mpf("8.2"), 2), "4.1")
        assert _close(covariance_scale_factor(ERROR_SCALING_UNWEIGHTED, mp.mpf("0.082"), 2), "0.041")
        assert mp.isnan(covariance_scale_factor(ERROR_SCALING_REDUCED_CHI2, mp.mpf("8.2"), 0))
