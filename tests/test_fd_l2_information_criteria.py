"""L2-2: AIC/BIC follow the same sigma convention as the parameter errors.

Known sigma (weighted, not rescaled): the Gaussian log-likelihood is -chi^2/2 plus a
model-independent constant, so AIC = chi^2 + 2k and BIC = chi^2 + k ln n.
Unknown noise (unweighted, or weighted with the sqrt(chi^2_red) rescaling): keep
AIC = n ln(chi^2/n) + 2k and BIC = n ln(chi^2/n) + k ln n.
"""

from __future__ import annotations

import mpmath as mp
import pytest

from fitting.statistics import compute_fit_statistics
from shared.precision import precision_guard

PRECISION = 50
REL = mp.mpf("1e-30")

TARGETS = ["1", "3", "5"]
RESIDUALS = ["0.5", "-0.25", "0.75"]
WEIGHTS = ["2", "1", "3"]  # weighted chi^2 = 2*0.25 + 0.0625 + 3*0.5625 = 2.25


def _mp(values: list[str]) -> list[mp.mpf]:
    return [mp.mpf(value) for value in values]


def _close(actual: object, expected: object) -> bool:
    return bool(mp.almosteq(mp.mpf(actual), mp.mpf(expected), rel_eps=REL, abs_eps=REL))


def test_known_sigma_information_criteria_use_chi2_likelihood() -> None:
    with precision_guard(PRECISION):
        stats = compute_fit_statistics(
            _mp(TARGETS), _mp(RESIDUALS), _mp(WEIGHTS), free_param_count=1, known_sigma=True
        )
        assert _close(stats.chi2, "2.25")
        assert _close(stats.aic, mp.mpf("2.25") + 2)
        assert _close(stats.bic, mp.mpf("2.25") + mp.log(3))


def test_unknown_noise_information_criteria_keep_log_rss_form() -> None:
    with precision_guard(PRECISION):
        stats = compute_fit_statistics(_mp(TARGETS), _mp(RESIDUALS), _mp(WEIGHTS), free_param_count=1)
        assert _close(stats.aic, 2 + 3 * mp.log(mp.mpf("0.75")))
        assert _close(stats.bic, mp.log(3) + 3 * mp.log(mp.mpf("0.75")))


def test_known_sigma_requires_weights() -> None:
    with precision_guard(PRECISION):
        unweighted = compute_fit_statistics(_mp(TARGETS), _mp(RESIDUALS), None, free_param_count=1)
        flagged = compute_fit_statistics(
            _mp(TARGETS), _mp(RESIDUALS), None, free_param_count=1, known_sigma=True
        )
        assert flagged.aic == unweighted.aic
        assert flagged.bic == unweighted.bic


# Fit-level checks on the noisy line used by test_fd_l2_absolute_sigma.
XS = ["0", "1", "2", "3"]
NOISY_YS = ["1.1", "2.9", "5.2", "6.8"]  # weighted chi^2 = 8.2 with sigma = 0.1
_INITIAL = {"a": {"initial": "0.5"}, "b": {"initial": "1.5"}}


def _weights() -> list[mp.mpf]:
    return [mp.mpf(100) for _ in XS]


def _linear(ys: list[str], **kwargs: object):
    from fitting.auto_models import build_polynomial_definition, fit_linear_model

    return fit_linear_model(build_polynomial_definition(1), _mp(XS), _mp(ys), precision=PRECISION, **kwargs)


def _custom(ys: list[str], **kwargs: object):
    from fitting.constraints import build_parameter_state
    from fitting.hp_fitter import fit_custom_model
    from fitting.model_parser import build_model_specification

    spec = build_model_specification("a + b*x", ["x"], ["a", "b"], None)
    state = build_parameter_state(_INITIAL, ["a", "b"])
    return fit_custom_model(spec, state, {"x": _mp(XS)}, _mp(ys), precision=PRECISION, **kwargs)


def _implicit_definition():
    from fitting.implicit_model import ImplicitModelDefinition

    return ImplicitModelDefinition(
        x_variables=("x",),
        implicit_variable="u",
        equation="a + b*x",
        output_expression="u",
        parameters=("a", "b"),
    )


def _implicit(ys: list[str], **kwargs: object):
    from fitting.constraints import build_parameter_state
    from fitting.implicit_model import fit_observed_implicit_variable_linear_model

    state = build_parameter_state(_INITIAL, ["a", "b"])
    return fit_observed_implicit_variable_linear_model(
        _implicit_definition(), state, {"x": _mp(XS)}, _mp(ys), precision=PRECISION, **kwargs
    )


def _implicit_runner(ys: list[str], **kwargs: object):
    from fitting.problem import ModelProblem
    from fitting.runner import FitRunner

    problem = ModelProblem(
        model_type="self_consistent",
        expression="u",
        variables=("x",),
        parameter_config=_INITIAL,
        implicit_definition=_implicit_definition(),
    )
    return FitRunner().fit(problem, {"x": _mp(XS)}, _mp(ys), precision=PRECISION, **kwargs)


FIT_PATHS = {
    "auto_models": _linear,
    "hp_fitter": _custom,
    "implicit_model": _implicit,
    "implicit_runner": _implicit_runner,
}


@pytest.mark.parametrize("path", sorted(FIT_PATHS))
def test_weighted_fit_information_criteria_follow_error_convention(path: str) -> None:
    fit = FIT_PATHS[path]
    n, k = mp.mpf(4), mp.mpf(2)
    with precision_guard(PRECISION):
        absolute = fit(NOISY_YS, weights=_weights())
        assert _close(absolute.aic, mp.mpf("8.2") + 2 * k)
        assert _close(absolute.bic, mp.mpf("8.2") + k * mp.log(n))

        scaled = fit(NOISY_YS, weights=_weights(), scale_errors_by_reduced_chi2=True)
        assert _close(scaled.aic, 2 * k + n * mp.log(mp.mpf("8.2") / n))
        assert _close(scaled.bic, k * mp.log(n) + n * mp.log(mp.mpf("8.2") / n))

        unweighted = fit(NOISY_YS)
        assert _close(unweighted.aic, 2 * k + n * mp.log(mp.mpf("0.082") / n))


def test_scipy_runner_information_criteria_follow_error_convention() -> None:
    from fitting.problem import ModelProblem
    from fitting.runner import FitRunner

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
        )
        assert result.details.get("optimizer_backend") == "scipy_least_squares"
        assert mp.almosteq(result.aic, result.chi2 + 4, rel_eps=mp.mpf("1e-12"))
        assert mp.almosteq(result.bic, result.chi2 + 2 * mp.log(4), rel_eps=mp.mpf("1e-12"))


# Auto-fit selection: deterministic noise around y = 2x + 1 with sigma = 0.1.
AUTO_XS = [str(value) for value in range(1, 9)]
AUTO_NOISE = ["0.05", "-0.08", "0.03", "0.09", "-0.04", "-0.06", "0.07", "-0.02"]


def _auto_fit(**kwargs: object):
    from fitting.model_selector import auto_fit_dataset

    xs = _mp(AUTO_XS)
    ys = [2 * x + 1 + mp.mpf(noise) for x, noise in zip(xs, AUTO_NOISE)]
    sigma = mp.mpf("0.1")
    return auto_fit_dataset(
        xs,
        ys,
        precision=PRECISION,
        weights=[1 / (sigma * sigma) for _ in xs],
        data_sigmas=[sigma for _ in xs],
        **kwargs,
    )


def test_auto_fit_compares_all_candidates_with_known_sigma_criteria() -> None:
    with precision_guard(PRECISION):
        summary = _auto_fit()
        successes = [result for result in summary.results if result.success and result.fit_result]
        assert summary.best_model == "M1"
        assert {result.fit_result.details.get("error_scaling") for result in successes} == {"absolute_sigma"}
        for result in successes:
            fit = result.fit_result
            k = len(fit.covariance) if result.identifier != "SEQ" else 1
            assert _close(fit.aic, fit.chi2 + 2 * k), result.identifier


def test_auto_fit_scaled_option_uses_unknown_noise_criteria_for_every_candidate() -> None:
    with precision_guard(PRECISION):
        summary = _auto_fit(scale_errors_by_reduced_chi2=True)
        successes = [result for result in summary.results if result.success and result.fit_result]
        assert summary.best_model == "M1"
        assert {result.fit_result.details.get("error_scaling") for result in successes} == {"reduced_chi2"}
        n = len(AUTO_XS)
        linear = next(result.fit_result for result in successes if result.identifier == "M1")
        assert _close(linear.aic, 4 + n * mp.log(linear.chi2 / n))
