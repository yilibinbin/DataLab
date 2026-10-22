"""L3-5 (NUM-STATS-002): structural-zero categories must not count toward chi-square df."""

from __future__ import annotations

from typing import Any

import mpmath as mp
import pytest


def _submit(inputs: dict[str, Any], *, precision_digits: int):
    from datalab_core.jobs import ComputeJobRequest, JobMode, JobOptions
    from datalab_core.session import SessionService
    from datalab_core.statistics import run_statistics

    return SessionService(handlers={JobMode.STATISTICS: run_statistics}).submit(
        ComputeJobRequest(
            mode=JobMode.STATISTICS,
            inputs={
                "workflow_mode": "hypothesis_tests",
                "value_column": "A",
                "test_kind": "chi_square_gof",
                **inputs,
            },
            options=JobOptions(precision_digits=precision_digits),
            request_id="fd-l3-chi-square",
        )
    )


@pytest.mark.parametrize("precision", [16, 50])
def test_structural_zero_category_is_excluded_from_degrees_of_freedom(precision: int) -> None:
    from datalab_core.results import ResultStatus

    envelope = _submit(
        {"values": ["8", "2", "0"], "expected_probabilities": ["0.5", "0.5", "0"], "alpha": "0.1"},
        precision_digits=precision,
    )

    assert envelope.status is ResultStatus.SUCCEEDED
    result = envelope.payload["result"]
    assert mp.mpf(result["degrees_of_freedom"]) == 1
    with mp.workdps(30):
        assert mp.almosteq(mp.mpf(result["statistic"]), mp.mpf("3.6"))
        assert abs(mp.mpf(result["p_value"]) - mp.mpf("0.0577795")) < mp.mpf("1e-7")
    assert result["reject_null"] is True
    assert result["structural_zero_count"] == 1


def test_structural_zero_exclusion_is_explained_bilingually() -> None:
    envelope = _submit(
        {"values": ["8", "2", "0"], "expected_probabilities": ["0.5", "0.5", "0"], "alpha": "0.1"},
        precision_digits=50,
    )

    diagnostics = {row["code"]: row for row in envelope.payload["diagnostics"]}
    note = diagnostics["chi_square_structural_zero_excluded"]
    assert note["severity"] == "info"
    assert " / " in note["message"]
    zh, en = note["message"].split(" / ", 1)
    assert "2" in zh and "2" in en
    # The structural zero is not an active category, so it must not trigger the
    # small-expected-count warning (the active expected counts are [5, 5]).
    assert "chi_square_expected_count_lt_5" not in diagnostics


def test_structural_zero_with_expected_counts_input() -> None:
    envelope = _submit(
        {"values": ["8", "2", "0"], "expected_counts": ["5", "5", "0"], "alpha": "0.1"},
        precision_digits=50,
    )

    result = envelope.payload["result"]
    assert mp.mpf(result["degrees_of_freedom"]) == 1
    assert result["reject_null"] is True


def test_zero_expected_with_positive_observed_is_rejected_bilingually() -> None:
    from datalab_core.results import ResultStatus

    envelope = _submit(
        {"values": ["8", "2", "1"], "expected_probabilities": ["0.5", "0.5", "0"], "alpha": "0.1"},
        precision_digits=50,
    )

    assert envelope.status is ResultStatus.FAILED
    message = str(envelope.payload["message"])
    assert " / " in message
    assert "2" in message


def test_only_structural_zeros_left_with_one_active_category_is_rejected() -> None:
    from datalab_core.results import ResultStatus

    envelope = _submit(
        {"values": ["10", "0", "0"], "expected_probabilities": ["1", "0", "0"]},
        precision_digits=50,
    )

    assert envelope.status is ResultStatus.FAILED
    assert " / " in str(envelope.payload["message"])


def test_payload_without_structural_zeros_is_unchanged() -> None:
    envelope = _submit(
        {"values": ["12", "18", "20"], "expected_counts": ["10", "20", "20"], "alpha": "0.05"},
        precision_digits=50,
    )

    result = envelope.payload["result"]
    assert mp.mpf(result["degrees_of_freedom"]) == 2
    assert "structural_zero_count" not in result
    assert all(row["code"] != "chi_square_structural_zero_excluded" for row in envelope.payload["diagnostics"])


def test_validator_rejects_degrees_of_freedom_inconsistent_with_structural_zeros() -> None:
    from copy import deepcopy

    from datalab_core.statistics_hypothesis import validate_statistics_hypothesis_payload

    envelope = _submit(
        {"values": ["8", "2", "0"], "expected_probabilities": ["0.5", "0.5", "0"], "alpha": "0.1"},
        precision_digits=50,
    )
    payload = {key: value for key, value in envelope.payload.items() if key != "analysis_rows"}
    validate_statistics_hypothesis_payload(payload)

    tampered = deepcopy(payload)
    tampered["result"]["degrees_of_freedom"] = "2.0"
    with pytest.raises(ValueError):
        validate_statistics_hypothesis_payload(tampered)
