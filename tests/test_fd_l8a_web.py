from __future__ import annotations

import os

import pytest

pytest.importorskip("flask")

from app_web.security import generate_csrf_token
from app_web.server import create_app


@pytest.fixture
def client():
    os.environ.setdefault("DATALAB_DEBUG", "1")
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def post(client, data):
    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    return client.post("/stats", data={"csrf_token": token, **data})


BASE = {"stats_mp_precision": "32", "stats_digits": "8", "stats_use_dcolumn": "1"}


def test_stats_get_keeps_advanced_logic_lazy(client):
    import sys
    sys.modules.pop("app_web.logic.statistics", None)
    sys.modules.pop("app_web.logic.statistics_advanced", None)
    response = client.get("/stats")
    assert response.status_code == 200
    assert "app_web.logic.statistics" not in sys.modules
    assert "stats_workflow" in response.get_data(as_text=True)


@pytest.mark.parametrize(
    ("workflow", "data", "marker"),
    [
        ("covariance_correlation", "A B\n1 2\n2 4\n3 6\n", "Covariance"),
        ("grouped_statistics", "Group A Sigma\nX 1 0.1\nX 2 0.1\nY 4 0.2\n", "Grouped"),
        ("bootstrap_confidence_intervals", "A\n1\n2\n3\n", "bootstrap"),
        ("hypothesis_tests", "A B\n1 2\n2 4\n3 6\n", "Welch"),
        ("time_series_rolling", "t A\n0 1\n1 2\n2 3\n", "time-series"),
    ],
)
def test_advanced_stats_workflows_render_result_and_latex(client, workflow, data, marker):
    form = {**BASE, "stats_workflow": workflow, "stats_value_columns": "A"}
    if workflow == "covariance_correlation":
        form["stats_value_columns"] = "A, B"
    elif workflow == "grouped_statistics":
        form.update(stats_value_columns="A", stats_group_column="Group", stats_sigma_column="Sigma")
    elif workflow == "bootstrap_confidence_intervals":
        form.update(stats_bootstrap_resamples="100", stats_bootstrap_seed="123")
    elif workflow == "hypothesis_tests":
        form.update(stats_hypothesis_test="welch_t", stats_hypothesis_b_column="B")
    elif workflow == "time_series_rolling":
        form.update(stats_time_series_method="rolling_mean", stats_time_series_time_column="t", stats_time_series_window_size="2", stats_time_series_min_periods="2")
    response = post(client, {**form, "stats_data_text": data})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "LaTeX 表格" in html
    assert "stats-result-csv-btn" in html
    assert marker.lower() in html.lower() or workflow in html


def test_stats_advanced_hypothesis_chi_square_and_ewma(client):
    chi = post(client, {**BASE, "stats_workflow": "hypothesis_tests", "stats_value_columns": "A", "stats_hypothesis_test": "chi_square_gof", "stats_hypothesis_b_column": "B", "stats_data_text": "A B\n10 12\n20 18\n"})
    assert "chi_square" in chi.get_data(as_text=True).lower()
    ewma = post(client, {**BASE, "stats_workflow": "time_series_rolling", "stats_value_columns": "A", "stats_time_series_method": "ewma", "stats_time_series_ewma_parameter": "alpha", "stats_time_series_ewma_value": "0.5", "stats_data_text": "t A\n0 1\n1 2\n"})
    assert "ewma" in ewma.get_data(as_text=True).lower()


def test_stats_bootstrap_rejects_work_budget_with_bilingual_error(client, monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "2")
    response = post(client, {**BASE, "stats_workflow": "bootstrap_confidence_intervals", "stats_value_columns": "A", "stats_bootstrap_resamples": "100", "stats_data_text": "A\n1\n2\n"})
    html = response.get_data(as_text=True)
    assert "Bootstrap 工作量超过上限" in html
    assert "Bootstrap work exceeds the limit" in html
