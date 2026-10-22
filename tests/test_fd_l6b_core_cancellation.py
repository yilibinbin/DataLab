"""Cancellation must interrupt real statistics work, not just discard its result."""
from __future__ import annotations

from typing import Any

import pytest

from datalab_core.jobs import ComputeJobRequest, JobMode, JobOptions
from datalab_core.results import ResultStatus
from datalab_core.service_factory import create_core_session_service


def _submit(inputs: dict[str, Any], checker: Any) -> Any:
    return create_core_session_service(cancellation_checker=checker).submit(
        ComputeJobRequest(
            mode=JobMode.STATISTICS,
            inputs=inputs,
            options=JobOptions(precision_digits=40),
            request_id="real-statistics-cancellation",
        )
    )


@pytest.mark.parametrize("method", ["rolling_mean", "ewma"])
def test_real_time_series_stops_after_a_few_points(monkeypatch: pytest.MonkeyPatch, method: str) -> None:
    from datalab_core import statistics_time_series as series

    processed = []
    original = series._point_payload

    def count_point(**kwargs: Any) -> Any:
        point = original(**kwargs)
        processed.append(point)
        return point

    monkeypatch.setattr(series, "_point_payload", count_point)
    result = _submit({
        "workflow_mode": "time_series_rolling", "series_method": method,
        "values": [str(i) for i in range(100)], "value_column": "A",
        "window_size": 3, "min_periods": 1, "alpha": "0.3",
    }, lambda: len(processed) >= 3)
    assert result.status is ResultStatus.CANCELLED
    assert 3 <= len(processed) < 10


@pytest.mark.parametrize("missing_policy", ["listwise", "pairwise"])
def test_real_matrix_stops_after_a_few_column_pairs(monkeypatch: pytest.MonkeyPatch, missing_policy: str) -> None:
    from datalab_core import statistics_matrix as matrix

    processed = []
    original = matrix._denominator_value

    def count_pair(*args: Any, **kwargs: Any) -> Any:
        value = original(*args, **kwargs)
        processed.append(value)
        return value

    monkeypatch.setattr(matrix, "_denominator_value", count_pair)
    columns = [f"C{i}" for i in range(10)]
    result = _submit({
        "workflow_mode": "covariance_correlation", "headers": columns,
        "value_columns": columns, "missing_policy": missing_policy,
        "rows": [[str(row + col) for col in range(10)] for row in range(20)],
    }, lambda: len(processed) >= 3)
    assert result.status is ResultStatus.CANCELLED
    assert 3 <= len(processed) < 10


@pytest.mark.parametrize("kind", ["sign_test", "chi_square_gof"])
def test_real_hypothesis_stops_data_dependent_work(monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    from datalab_core import statistics_hypothesis as hypothesis

    processed = []
    function_name = "comb" if kind == "sign_test" else "_validate_observed_count"
    original = getattr(hypothesis, function_name)

    def count_item(*args: Any, **kwargs: Any) -> Any:
        value = original(*args, **kwargs)
        processed.append(value)
        return value

    monkeypatch.setattr(hypothesis, function_name, count_item)
    result = _submit({
        "workflow_mode": "hypothesis_tests", "test_kind": kind,
        "values": ["10"] * 100, "value_column": "A", "m0": "0",
        **({"expected_counts": ["10"] * 100} if kind == "chi_square_gof" else {}),
    }, lambda: len(processed) >= 3)
    assert result.status is ResultStatus.CANCELLED
    assert 3 <= len(processed) < 10
