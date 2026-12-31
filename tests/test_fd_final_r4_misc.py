"""R4: implicit zero-dof covariance, blank statistics headers, advanced-stats digits, bounded echoes."""
from __future__ import annotations

import time

import pytest
from mpmath import mp


def _implicit_single_point_fit(*, weights, scaled):
    import fitting.implicit_model as implicit_model
    from fitting.constraints import build_parameter_state

    return implicit_model.fit_observed_implicit_variable_linear_model(
        implicit_model.ImplicitModelDefinition(
            x_variables=("x",), implicit_variable="u", equation="a*x + u/2",
            output_expression="u", parameters=("a",),
        ),
        build_parameter_state({"a": {"initial": "1"}}, ["a"]),
        {"x": [mp.mpf(1)]},
        [mp.mpf(2)],
        weights=weights,
        precision=40,
        scale_errors_by_reduced_chi2=scaled,
    )


@pytest.mark.parametrize(("weights", "scaled"), [(None, False), ([mp.mpf(1)], True)])
def test_implicit_observed_zero_dof_reports_undefined_error_like_explicit_fits(weights, scaled):
    result = _implicit_single_point_fit(weights=weights, scaled=scaled)

    assert result.details["dof"] == 0
    assert mp.isnan(result.param_errors_stat["a"])
    assert result.details.get("covariance_warning")


def test_implicit_observed_zero_dof_keeps_absolute_sigma_error():
    result = _implicit_single_point_fit(weights=[mp.mpf(1)], scaled=False)

    assert result.details["dof"] == 0
    assert mp.isfinite(result.param_errors_stat["a"]) and result.param_errors_stat["a"] > 0


def test_unselected_blank_headers_do_not_count_as_duplicate_selection():
    from datalab_core.statistics import build_statistics_requests

    batches = build_statistics_requests(
        headers=["v", "", ""], rows=[["1", "a", "b"], ["2", "c", "d"], ["3", "e", "f"]], value_col="v",
    )
    assert len(batches) == 1


def test_time_series_without_time_column_ignores_blank_headers():
    from datalab_core.statistics_workflow_requests import (
        TimeSeriesStatisticsOptions,
        build_time_series_statistics_requests,
    )

    plan = build_time_series_statistics_requests(
        headers=["v", "", ""],
        rows=[["1", "a", "b"], ["2", "c", "d"], ["3", "e", "f"]],
        value_columns=["v"],
        options=TimeSeriesStatisticsOptions(window_size=2),
    )
    assert plan.requests


def test_selected_duplicate_column_is_still_rejected():
    from datalab_core.statistics import build_statistics_requests

    with pytest.raises(ValueError, match="more than once"):
        build_statistics_requests(headers=["v", "v"], rows=[["1", "2"]], value_col="v")


def test_advanced_statistics_latex_keeps_zero_group_size_and_uncertainty_digits(monkeypatch, tmp_path):
    import app_web.logic.statistics_advanced as advanced

    captured = {}

    def fake_generate(snapshot, path, use_dcolumn, digits, *, caption, uncertainty_digits, latex_group_size):
        captured.update(uncertainty_digits=uncertainty_digits, latex_group_size=latex_group_size)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("ok")

    monkeypatch.setattr(advanced, "generate_statistics_bootstrap_latex", fake_generate)
    form = {"stats_latex_group_size": "0", "stats_uncertainty_digits": "0"}
    assert advanced._latex_for("bootstrap_confidence_intervals", {}, {}, form, tmp_path) == "ok"
    assert captured == {"uncertainty_digits": 0, "latex_group_size": 0}

    captured.clear()
    advanced._latex_for("bootstrap_confidence_intervals", {}, {}, {}, tmp_path)
    assert captured == {"uncertainty_digits": 1, "latex_group_size": 3}


def test_advanced_statistics_options_keep_zero_uncertainty_digits(monkeypatch):
    import app_web.logic.statistics_advanced as advanced

    class Captured(Exception):
        pass

    def fake_options(form, workflow, precision, uncertainty_digits, **kwargs):
        raise Captured(uncertainty_digits)

    monkeypatch.setattr(advanced, "_advanced_options", fake_options)
    form = {"stats_workflow": "bootstrap_confidence_intervals", "stats_uncertainty_digits": "0"}
    with pytest.raises(Captured) as captured:
        advanced._run_advanced_statistics_impl("v\n1\n2\n3", form, precision_override=16)
    assert captured.value.args == (0,)


_HUGE = "9" * 600


def _assert_bounded_bilingual(message: str) -> None:
    assert len(message) <= 300
    # page_execution.py shows user-facing errors truncated to 500 characters.
    zh, separator, en = message[:500].partition(" / ")
    assert separator and zh and en
    assert _HUGE[:40] not in message


@pytest.mark.parametrize(
    "call",
    [
        lambda common: common.parse_web_precision(_HUGE),
        lambda common: common.parse_web_precision("1" + "0" * 600 + ".0"),
        lambda common: common.validate_web_form_limits(
            {"p": "20", "mc": _HUGE}, precision_field="p", mc_field="mc", mc_default_samples=100,
        ),
        lambda common: common.validate_web_form_limits({"p": "20", "stats_digits": _HUGE}, precision_field="p"),
        lambda common: common._parse_int(_HUGE),
        lambda common: common._parse_int("x" * 600),
    ],
    ids=["precision-int", "precision-decimal", "mc-samples", "display-digits", "parse-int-digits", "parse-int-text"],
)
def test_oversized_inputs_are_echoed_in_bounded_bilingual_messages(call):
    import app_web.logic.common as common

    with pytest.raises(ValueError) as error:
        call(common)
    _assert_bounded_bilingual(str(error.value))


def test_repeated_diagnostic_attachment_is_not_quadratic():
    from fitting.diagnostics import attach_fit_diagnostics
    from fitting.hp_fitter import FitResult

    # Each row without sigma yields its own diagnostic warning, so the second
    # attachment filters a large set of this function's previous warnings.
    count = 30_000
    zeros = [mp.mpf(0)] * count
    result = FitResult(
        params={"a": mp.mpf(1)}, param_errors={"a": mp.mpf(1)}, chi2=mp.mpf(1), reduced_chi2=mp.mpf(1),
        aic=mp.mpf(0), bic=mp.mpf(0), r2=mp.mpf(1), rmse=mp.mpf(1),
        residuals=[mp.mpf(1)] * count, fitted_curve=zeros, covariance=[[mp.mpf(1)]],
        param_errors_stat={"a": mp.mpf(1)}, param_errors_sys={}, param_errors_total={"a": mp.mpf(1)},
        details={"dof": count - 1, "covariance_parameters": ["a"],
                 "diagnostic_warnings": [f"upstream {index}" for index in range(count)]},
    )
    sigma = [mp.mpf(1)] + [None] * (count - 1)
    first = attach_fit_diagnostics(result, sigma_series=sigma, precision=20)
    assert len(first) >= 2 * count - 1
    started = time.perf_counter()
    second = attach_fit_diagnostics(result, sigma_series=sigma, precision=20)
    elapsed = time.perf_counter() - started
    assert second == first
    assert elapsed < 1.0, elapsed
