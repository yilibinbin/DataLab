"""L3-4 (P1-2): only an exact sigma == 0 is a zero-uncertainty anchor."""

from __future__ import annotations

import pytest
from mpmath import mp

from datalab_core.statistics_compute import compute_statistics
from shared.precision import precision_guard


def _mp_list(*items: str) -> list[mp.mpf]:
    return [mp.mpf(item) for item in items]


@pytest.mark.parametrize("precision", [16, 50])
def test_small_positive_sigmas_give_regular_weighted_mean(precision: int) -> None:
    with precision_guard(precision):
        result = compute_statistics(_mp_list("1", "2"), _mp_list("1e-9", "2e-9"), "weighted_sigma")

        assert not result.get("zero_sigma_anchor", False)
        assert mp.almosteq(result["mean"], mp.mpf("1.2"))
        assert mp.almosteq(result["std_mean"], mp.mpf("2e-9") / mp.sqrt(5))


def test_tiny_sigma_is_weighted_not_anchored() -> None:
    with precision_guard(16):
        result = compute_statistics(_mp_list("1", "2"), _mp_list("1e-9", "1"), "weighted_sigma")

        assert not result.get("zero_sigma_anchor", False)
        expected = (1 / mp.mpf("1e-18") + 2) / (1 / mp.mpf("1e-18") + 1)
        assert mp.almosteq(result["mean"], expected)


def test_exact_zero_sigma_is_still_an_anchor() -> None:
    with precision_guard(16):
        result = compute_statistics(_mp_list("1", "2"), _mp_list("0", "1"), "weighted_sigma")

        assert result["zero_sigma_anchor"] is True
        assert result["mean"] == mp.mpf("1")


@pytest.mark.parametrize("precision", [16, 50])
def test_weighted_mean_is_invariant_when_all_sigmas_are_scaled(precision: int) -> None:
    with precision_guard(precision):
        base = compute_statistics(_mp_list("1", "2", "4"), _mp_list("0.1", "0.2", "0.3"), "weighted_sigma")
        scaled = compute_statistics(
            _mp_list("1", "2", "4"),
            _mp_list("0.1e-12", "0.2e-12", "0.3e-12"),
            "weighted_sigma",
        )

        assert base.get("zero_sigma_anchor", False) is scaled.get("zero_sigma_anchor", False) is False
        assert mp.almosteq(base["mean"], scaled["mean"])
        assert mp.almosteq(base["std_mean"] * mp.mpf("1e-12"), scaled["std_mean"])


@pytest.mark.parametrize("precision", [16, 50])
def test_weighted_mean_conclusion_is_invariant_under_unit_change(precision: int) -> None:
    # Expressing the same measurements in a unit 1e12 times larger scales values and
    # sigmas together; the weighted mean scales and the consistency verdict is unchanged.
    with precision_guard(precision):
        base = compute_statistics(_mp_list("1", "2", "4"), _mp_list("0.1", "0.2", "0.3"), "weighted_sigma")
        scaled = compute_statistics(
            _mp_list("1e-12", "2e-12", "4e-12"),
            _mp_list("0.1e-12", "0.2e-12", "0.3e-12"),
            "weighted_sigma",
        )

        assert scaled.get("zero_sigma_anchor", False) is False
        assert mp.almosteq(base["mean"] * mp.mpf("1e-12"), scaled["mean"])
        assert mp.almosteq(base["std_mean"] * mp.mpf("1e-12"), scaled["std_mean"])
        assert mp.almosteq(base["birge_ratio"], scaled["birge_ratio"])
