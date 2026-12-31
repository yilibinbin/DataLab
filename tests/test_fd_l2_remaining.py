"""Regression tests for the remaining L2 fitting issues."""

from __future__ import annotations

import pytest


def test_parameter_state_rejects_reversed_bounds() -> None:
    from fitting.constraints import build_parameter_state

    with pytest.raises(ValueError, match="min.*max|minimum.*maximum"):
        build_parameter_state({"a": {"initial": "5", "min": "10", "max": "0"}}, ["a"])


def test_parameter_state_initial_guess_is_inside_bounds() -> None:
    from fitting.constraints import build_parameter_state

    with pytest.raises(ValueError, match="initial|初值"):
        build_parameter_state({"a": {"initial": "5", "min": "10", "max": "20"}}, ["a"])


def test_compose_never_returns_value_outside_bounds() -> None:
    from fitting.constraints import build_parameter_state

    state = build_parameter_state({"a": {"initial": "5", "min": "0", "max": "10"}}, ["a"])
    assert state.compose((state.bounds["a"][0] - 2,))["a"] == 0
    assert state.compose((state.bounds["a"][1] + 2,))["a"] == 10


@pytest.mark.parametrize(
    "config",
    [
        {"a": {"fixed": "5", "min": "0", "max": "3"}, "b": {"initial": "1"}},
        {"a": {"fixed": "5", "min": "3", "max": "1"}, "b": {"initial": "1"}},
    ],
)
def test_parameter_state_validates_fixed_value_and_bounds(config) -> None:
    from fitting.constraints import build_parameter_state

    with pytest.raises(ValueError, match="min.*max|minimum.*maximum|fixed|固定"):
        build_parameter_state(config, ["a", "b"])


def test_parameter_state_rejects_nonfinite_initial_guess() -> None:
    from fitting.constraints import build_parameter_state

    with pytest.raises(ValueError, match="finite|有限|initial|初值"):
        build_parameter_state(
            {"a": {"initial": "nan", "min": "0", "max": "1"}, "b": {"initial": "1"}},
            ["a", "b"],
        )


def test_mcmc_seed_is_rendered_in_text_summary() -> None:
    from fitting.auto_models import build_polynomial_definition, fit_linear_model
    from fitting.report import summarize_fit_result

    result = fit_linear_model(build_polynomial_definition(1), [0, 1, 2], [1, 3, 5])
    result.details["mcmc_refinement"] = {"seed": 1729}
    summary = summarize_fit_result(result)
    assert "MCMC seed = 1729" in summary
    assert "MCMC 随机种子 = 1729 / MCMC seed = 1729" in summary


def test_run_mcmc_seed_reproduces_chain_and_reports_used_seed() -> None:
    pytest.importorskip("emcee")
    pytest.importorskip("numpy")
    import numpy as np

    from fitting.mcmc_fitter import run_mcmc

    kwargs = {
        "log_probability": lambda p: -0.5 * float(p[0] ** 2),
        "initial_guess": [0.0],
        "param_names": ["x"],
        "n_walkers": 8,
        "n_steps": 30,
        "n_burn_in": 5,
        "seed": 1729,
    }
    first = run_mcmc(**kwargs)
    second = run_mcmc(**kwargs)
    assert first.seed == second.seed == 1729
    assert np.array_equal(first.chain, second.chain)


def test_run_mcmc_generated_seed_can_replay_run() -> None:
    pytest.importorskip("emcee")
    pytest.importorskip("numpy")
    import numpy as np

    from fitting.mcmc_fitter import run_mcmc

    kwargs = {
        "log_probability": lambda p: -0.5 * float(p[0] ** 2),
        "initial_guess": [0.0],
        "param_names": ["x"],
        "n_walkers": 8,
        "n_steps": 30,
        "n_burn_in": 5,
    }
    first = run_mcmc(**kwargs)
    replay = run_mcmc(**kwargs, seed=first.seed)
    assert isinstance(first.seed, int) and first.seed >= 0
    assert np.array_equal(first.chain, replay.chain)


def test_web_fit_caption_is_used_for_each_regular_fit_table() -> None:
    from app_web.logic.fitting import _generate_fitting_latex

    latex = _generate_fitting_latex(
        best_label="Linear",
        params=[{"name": "a", "value": "1", "uncertainty": "0.1"}],
        metrics={"chi2": "1"},
        use_dcolumn=False,
        caption="My analysis",
        latex_precision=8,
    )
    assert r"\caption{My analysis — Fitted Parameters}" in latex
    assert r"\caption{My analysis — Goodness of Fit Metrics}" in latex


def test_web_fit_default_table_captions_remain_when_caption_missing() -> None:
    from app_web.logic.fitting import _generate_fitting_latex

    latex = _generate_fitting_latex(
        best_label="Linear",
        params=[{"name": "a", "value": "1", "uncertainty": "0.1"}],
        metrics={"chi2": "1"},
        use_dcolumn=False,
        caption=None,
        latex_precision=8,
    )
    assert r"\caption{Fitted Parameters}" in latex
    assert r"\caption{Goodness of Fit Metrics}" in latex


def test_desktop_mcmc_records_actual_generated_seed(monkeypatch) -> None:
    pytest.importorskip("emcee")
    from types import SimpleNamespace

    from app_desktop.workers_core import _attach_mcmc_refinement_to_fit
    from fitting.auto_models import build_polynomial_definition, fit_linear_model
    from fitting import mcmc_fitter
    from fitting.report import summarize_fit_result

    x = [0, 1, 2, 3]
    y = [1, 3.1, 4.9, 7]
    result = fit_linear_model(build_polynomial_definition(1), x, y)
    # Legacy jobs have no mcmc_seed; the sampler must generate and retain one.
    job = SimpleNamespace(x_series=x, y_series=y)
    run_mcmc = mcmc_fitter.run_mcmc
    sampled = []

    def short_run(*args, **kwargs):
        kwargs.update(n_steps=30, n_burn_in=5, n_walkers=8)
        sampled.append(run_mcmc(*args, **kwargs))
        return sampled[-1]

    monkeypatch.setattr(mcmc_fitter, "run_mcmc", short_run)
    monkeypatch.setattr(mcmc_fitter, "render_corner_plot", lambda _: b"")
    _attach_mcmc_refinement_to_fit(result, job)

    assert len(sampled) == 1
    seed = sampled[0].seed
    assert isinstance(seed, int)
    assert result.details["mcmc_refinement"]["seed"] == seed
    assert f"MCMC seed = {seed}" in summarize_fit_result(result)


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_compose_rejects_non_finite_free_parameter(bad: str) -> None:
    from mpmath import mp

    from fitting.constraints import build_parameter_state

    state = build_parameter_state(
        {"a": {"initial": 1, "min": 0, "max": 10}}, ["a"]
    )
    with pytest.raises(ValueError, match=" / "):
        state.compose((mp.mpf(bad),))
