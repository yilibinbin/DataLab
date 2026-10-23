from __future__ import annotations


from datalab_core.statistics_workflow_requests import (
    BootstrapStatisticsOptions,
    GroupedStatisticsOptions,
    HypothesisStatisticsOptions,
    MatrixStatisticsOptions,
    TimeSeriesStatisticsOptions,
    build_bootstrap_statistics_requests,
    build_grouped_statistics_request,
    build_hypothesis_statistics_request,
    build_matrix_statistics_request,
    build_time_series_statistics_requests,
)


HEADERS = ("A", "B", "Group", "t", "Sigma")
ROWS = (
    ("1", "2", "Control", "0", "0.1"),
    ("2", "4", "Control", "1", "0.2"),
    ("3", "6", "Treatment", "2", "0.3"),
)


def _inputs(request):
    return dict(request.inputs)


def test_bootstrap_request_matches_desktop_inline_inputs() -> None:
    plan = build_bootstrap_statistics_requests(
        headers=HEADERS,
        rows=ROWS,
        value_columns=("A", "B"),
        options=BootstrapStatisticsOptions(
            target_statistic="mean",
            confidence_level="0.95",
            resample_count=100,
            seed=12345,
            sample_mode="sample",
            trim_fraction=None,
        ),
        precision_digits=32,
        uncertainty_digits=1,
        request_id_prefix="example-statistics-bootstrap",
    )
    assert len(plan.requests) == 2
    assert _inputs(plan.requests[0]) == {
        "workflow_mode": "bootstrap_confidence_intervals",
        "values": ("1", "2", "3"),
        "source_row_ids": ("1", "2", "3"),
        "value_column": "A",
        "column_index": 1,
        "target_statistic": "mean",
        "confidence_level": "0.95",
        "resample_count": 100,
        "sample_mode": "sample",
        "seed": 12345,
    }
    assert _inputs(plan.requests[1])["value_column"] == "B"


def test_matrix_request_matches_desktop_inline_inputs() -> None:
    plan = build_matrix_statistics_request(
        headers=HEADERS,
        rows=ROWS,
        value_columns=("A", "B"),
        options=MatrixStatisticsOptions(missing_policy="listwise", use_sample=False),
        precision_digits=32,
        uncertainty_digits=1,
    )
    assert len(plan.requests) == 1
    assert _inputs(plan.requests[0]) == {
        "workflow_mode": "covariance_correlation",
        "headers": HEADERS,
        "rows": ROWS,
        "value_columns": ("A", "B"),
        "missing_policy": "listwise",
        "use_sample": False,
        "source_row_ids": ("1", "2", "3"),
    }


def test_grouped_request_matches_desktop_inline_inputs() -> None:
    plan = build_grouped_statistics_request(
        headers=HEADERS,
        rows=ROWS,
        value_columns=("A", "B"),
        options=GroupedStatisticsOptions(
            group_column="Group",
            sigma_column="Sigma",
            stats_mode="weighted_sigma",
            use_sample=False,
            use_weighted_variance=False,
            trim_fraction=None,
        ),
        precision_digits=32,
        uncertainty_digits=1,
    )
    assert len(plan.requests) == 1
    assert _inputs(plan.requests[0]) == {
        "workflow_mode": "grouped_statistics",
        "headers": HEADERS,
        "rows": ROWS,
        "group_column": "Group",
        "value_columns": ("A", "B"),
        "sigma_column": "Sigma",
        "stats_mode": "weighted_sigma",
        "use_sample": False,
        "use_weighted_variance": False,
        "trim_fraction": None,
        "source_row_ids": ("1", "2", "3"),
    }


def test_hypothesis_request_matches_desktop_inline_inputs() -> None:
    plan = build_hypothesis_statistics_request(
        headers=HEADERS,
        rows=ROWS,
        options=HypothesisStatisticsOptions(
            value_column="A",
            test_kind="welch_t",
            second_column="B",
            null_parameter="0",
            alternative="two_sided",
            alpha="0.05",
            expected_source="counts",
            fitted_parameter_count=0,
        ),
        precision_digits=32,
        uncertainty_digits=1,
    )
    assert len(plan.requests) == 1
    assert _inputs(plan.requests[0]) == {
        "workflow_mode": "hypothesis_tests",
        "test_kind": "welch_t",
        "values": ("1", "2", "3"),
        "source_row_ids": ("1", "2", "3"),
        "value_column": "A",
        "alpha": "0.05",
        "alternative": "two_sided",
        "delta0": "0",
        "value_column_b": "B",
        "source_row_ids_b": ("1", "2", "3"),
        "values_b": ("2", "4", "6"),
    }


def test_time_series_requests_match_desktop_inline_inputs() -> None:
    plan = build_time_series_statistics_requests(
        headers=HEADERS,
        rows=ROWS,
        value_columns=("A", "B"),
        options=TimeSeriesStatisticsOptions(
            series_method="rolling_mean",
            time_column="t",
            sigma_columns=("Sigma", "Sigma"),
            window_size=3,
            min_periods=3,
            alignment="right",
            denominator="sample",
            ewma_parameter="alpha",
            ewma_value="0.5",
            adjust=False,
        ),
        precision_digits=32,
        uncertainty_digits=1,
    )
    assert len(plan.requests) == 2
    assert _inputs(plan.requests[0]) == {
        "workflow_mode": "time_series_rolling",
        "series_method": "rolling_mean",
        "values": ("1.0", "2.0", "3.0"),
        "source_row_ids": ("1", "2", "3"),
        "value_column": "A",
        "column_index": 1,
        "time_column": "t",
        "time_labels": ("0", "1", "2"),
        "sigmas": ("0.10000000000000000555111512312578", "0.20000000000000001110223024625157", "0.29999999999999998889776975374843"),
        "sigma_column": "Sigma",
        "window_size": 3,
        "min_periods": 3,
        "alignment": "right",
    }
    assert _inputs(plan.requests[1])["column_index"] == 2


def test_shared_statistics_specs_expose_desktop_defaults_and_bounds() -> None:
    from shared.statistics_workflow_specs import (
        BOOTSTRAP_RESAMPLE_DEFAULT,
        BOOTSTRAP_RESAMPLE_MAX,
        BOOTSTRAP_RESAMPLE_MIN,
        STATISTICS_WORKFLOW_CHOICES,
        TIME_SERIES_WINDOW_DEFAULT,
        TIME_SERIES_WINDOW_MAX,
        TIME_SERIES_WINDOW_MIN,
    )

    assert [item[2] for item in STATISTICS_WORKFLOW_CHOICES] == [
        "standard", "covariance_correlation", "grouped_statistics",
        "bootstrap_confidence_intervals", "hypothesis_tests", "time_series_rolling",
    ]
    assert (BOOTSTRAP_RESAMPLE_MIN, BOOTSTRAP_RESAMPLE_MAX, BOOTSTRAP_RESAMPLE_DEFAULT) == (100, 100000, 2000)
    assert (TIME_SERIES_WINDOW_MIN, TIME_SERIES_WINDOW_MAX, TIME_SERIES_WINDOW_DEFAULT) == (1, 100000, 3)
