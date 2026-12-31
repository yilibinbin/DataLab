from __future__ import annotations


import mpmath as mp
import pytest

from app_web.security import generate_csrf_token
from app_web.server import create_app
from datalab_core.statistics_workflow_requests import (
    GroupedStatisticsOptions,
    MatrixStatisticsOptions,
    build_grouped_statistics_request,
    build_matrix_statistics_request,
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def post(client, data):
    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    return client.post("/stats", data={"csrf_token": token, **data})


BASE = {"stats_mp_precision": "60", "stats_digits": "8", "stats_use_dcolumn": "1"}


def test_advanced_precision_preserves_long_tail_in_raw_csv(monkeypatch):
    from app_web.logic.statistics_advanced import _run_advanced_statistics

    monkeypatch.setattr(mp.mp, "dps", 15)
    value = "1.123456789012345678901234567890123456789"
    result = _run_advanced_statistics(
        f"A\n{value}\n2\n",
        {**BASE, "stats_workflow": "bootstrap_confidence_intervals", "stats_value_columns": "A", "stats_bootstrap_resamples": "100", "stats_bootstrap_seed": "7"},
    )
    assert value in (result.raw_csv_data or "")


def test_bootstrap_zero_and_upper_bound_are_rejected_before_budget(client, monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "2")
    response = post(client, {**BASE, "stats_workflow": "bootstrap_confidence_intervals", "stats_value_columns": "A", "stats_bootstrap_resamples": "0", "stats_data_text": "A\n1\n2\n"})
    html = response.get_data(as_text=True)
    assert "至少为 100" in html and "at least 100" in html

    response = post(client, {**BASE, "stats_workflow": "bootstrap_confidence_intervals", "stats_value_columns": "A", "stats_bootstrap_resamples": "100001", "stats_data_text": "A\n1\n2\n"})
    html = response.get_data(as_text=True)
    assert "至多为 100000" in html and "at most 100000" in html


def test_time_series_multicolumn_results_keep_each_column():
    from app_web.logic.statistics_advanced import _run_advanced_statistics

    result = _run_advanced_statistics(
        "t A B\n0 1 10\n1 2 20\n2 3 30\n",
        {**BASE, "stats_workflow": "time_series_rolling", "stats_value_columns": "A,B", "stats_time_series_time_column": "t", "stats_time_series_window_size": "2", "stats_time_series_min_periods": "2"},
    )
    labels = [str(row.get("label_key") or row.get("key")) for row in result.result["metrics"]]
    assert any("A" in label for label in labels)
    assert any("B" in label for label in labels)
    assert any(str(row.get("value")) == "2.5" for row in result.result["metrics"])
    assert any(str(row.get("value")) == "25.0" for row in result.result["metrics"])


def test_time_series_result_rows_survive_diagnostics():
    from app_web.logic.statistics_advanced import _run_advanced_statistics

    result = _run_advanced_statistics(
        "t A\n0 1\n1 2\n2 3\n",
        {**BASE, "stats_workflow": "time_series_rolling", "stats_value_columns": "A", "stats_time_series_time_column": "t", "stats_time_series_window_size": "3", "stats_time_series_min_periods": "3"},
    )
    metrics = result.result["metrics"]
    assert any(str(row.get("value")) == "2.0" for row in metrics)
    assert sum("insufficient_window" in str(row) for row in metrics) == 2


def test_grouped_result_rows_keep_group_and_metric_identity():
    from app_web.logic.statistics_advanced import _run_advanced_statistics

    result = _run_advanced_statistics(
        "Group A\nX 1\nX 3\nY 7\nY 9\n",
        {**BASE, "stats_workflow": "grouped_statistics", "stats_value_columns": "A", "stats_group_column": "Group"},
    )
    labels = [str(row.get("label_key") or row.get("key")) for row in result.result["metrics"]]
    assert any("X" in label and "mean" in label for label in labels)
    assert any("Y" in label and "mean" in label for label in labels)


def test_advanced_runtime_error_is_hidden(client, monkeypatch):
    import app_web.blueprints.pages as pages

    def boom(*args, **kwargs):
        raise RuntimeError("INTERNAL_SENTINEL /private/service/details")

    monkeypatch.setattr(pages, "_run_statistics", boom)
    response = post(client, {**BASE, "stats_workflow": "grouped_statistics", "stats_data_text": "A\n1\n"})
    html = response.get_data(as_text=True)
    assert "INTERNAL_SENTINEL" not in html
    assert "/private/service/details" not in html
    assert 'data-i18n="errors.compute_failed"' in html


def test_advanced_template_restores_selects_and_mode_visibility(client):
    response = post(client, {**BASE, "stats_workflow": "time_series_rolling", "stats_value_columns": "A", "stats_time_series_method": "ewma", "stats_time_series_alignment": "center", "stats_time_series_denominator": "population", "stats_time_series_ewma_parameter": "span", "stats_time_series_ewma_value": "4", "stats_time_series_adjust": "1", "stats_matrix_missing_policy": "pairwise", "stats_data_text": "t A\n0 1\n1 2\n"})
    html = response.get_data(as_text=True)
    assert 'value="center" selected' in html
    assert 'value="population" selected' in html
    assert 'value="span" selected' in html
    assert 'name="stats_time_series_adjust" type="checkbox" value="1" checked' in html
    assert 'value="pairwise" selected' in html

    response = post(client, {**BASE, "stats_workflow": "grouped_statistics", "stats_mode": "weighted_sigma", "stats_group_column": "Group", "stats_data_text": "Group A\nX 1\nX 2\n"})
    html = response.get_data(as_text=True)
    assert 'id="stats_weighted_options" style="display:block"' in html


def test_advanced_result_partial_contains_format_controls(client):
    response = post(client, {**BASE, "stats_workflow": "bootstrap_confidence_intervals", "stats_value_columns": "A", "stats_bootstrap_resamples": "100", "stats_bootstrap_seed": "1", "stats_data_text": "A\n1\n2\n"})
    html = response.get_data(as_text=True)
    assert "stats-fmt-digits" in html


def test_builder_user_errors_are_bilingual():
    with pytest.raises(ValueError, match=" / "):
        build_grouped_statistics_request(headers=("A",), rows=(("1",),), value_columns=("A",), options=GroupedStatisticsOptions())
    with pytest.raises(ValueError, match=" / "):
        build_matrix_statistics_request(headers=("A",), rows=(("1",),), value_columns=("A",), options=MatrixStatisticsOptions())
