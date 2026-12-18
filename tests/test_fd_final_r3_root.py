"""R3: scan accuracy, candidate provenance and residual diagnostics."""
from __future__ import annotations

from itertools import permutations
from types import SimpleNamespace

import pytest
from mpmath import mp

from root_solving.expression import build_root_expression_system
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from root_solving.solver import (
    _ScanRootCandidate,
    _deduplicate_scan_root_candidates,
    _golden_section_abs_minimum,
    _validate_candidate,
    solve_root_problem,
)
from shared.precision import precision_guard


@pytest.mark.parametrize("precision", [16, 17, 20, 23, 25, 30, 35, 40, 50, 60])
@pytest.mark.parametrize(
    ("equation", "lower", "upper", "expected"),
    [
        ("x**2-2", "0", "3", None),
        ("x**3-x", "-2", "2", (-1, 0, 1)),
        ("(x-1)*(x-2)*(x-3)", "0", "4", (1, 2, 3)),
    ],
)
def test_scan_simple_roots_retain_requested_precision(precision, equation, lower, upper, expected):
    result = solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=lower, upper=upper),),
        mode="scan_multiple", precision=precision,
    ))
    with precision_guard(precision + 40):
        reference = [mp.sqrt(2)] if expected is None else list(map(mp.mpf, expected))
        actual = sorted(root.value for root in result.roots)
        assert len(actual) == len(reference)
        for value, exact in zip(actual, reference, strict=True):
            assert abs(value - exact) <= mp.power(10, -(precision - 3)) * max(1, abs(exact))


@pytest.mark.parametrize("strong_kind", ["exact_sample", "bracketed_sign_change"])
@pytest.mark.parametrize("offset", ["-1e-12", "1e-12"])
@pytest.mark.parametrize("own_tolerance", [None, "1e-25", "0"])
def test_dedup_keeps_stronger_candidates_value_evidence_and_own_tolerance(strong_kind, offset, own_tolerance):
    with precision_guard(40):
        strong = _ScanRootCandidate(
            mp.mpf("1"), frozenset({"bracketed_sign_change"}), {"kind": strong_kind},
            residual_tolerance=None if own_tolerance is None else mp.mpf(own_tolerance),
        )
        weak = _ScanRootCandidate(
            1 + mp.mpf(offset), frozenset({"suspected_tangent_or_repeated"}),
            {"kind": "local_minimum"}, residual_tolerance=mp.mpf("1e-30"),
        )
        for candidates in permutations((strong, weak)):
            merged, = _deduplicate_scan_root_candidates(candidates, tolerance=mp.mpf("1e-8"))
            assert merged.value == strong.value
            assert merged.evidence == strong.evidence
            assert merged.residual_tolerance == strong.residual_tolerance
            assert merged.merged_candidates == 2
            assert merged.tags == strong.tags | weak.tags


def test_dedup_exact_sample_beats_bracket_and_minimum():
    with precision_guard(40):
        candidates = tuple(
            _ScanRootCandidate(mp.mpf(value), evidence={"kind": kind})
            for value, kind in [("0.999999999999", "local_minimum"),
                                ("1.000000000001", "bracketed_sign_change"), ("1", "exact_sample")]
        )
        for order in permutations(candidates):
            merged, = _deduplicate_scan_root_candidates(order, tolerance=mp.mpf("1e-8"))
            assert merged.value == 1
            assert merged.evidence["kind"] == "exact_sample"
            assert merged.merged_candidates == 3


@pytest.mark.parametrize("precision", [20, 35, 60])
@pytest.mark.parametrize("scale", ["1", "1e-20"])
def test_golden_refinement_reaches_requested_precision(precision, scale):
    with precision_guard(precision):
        target = mp.sqrt(2) * mp.mpf(scale)
        system = SimpleNamespace(precision=precision, evaluate=lambda values: (values["x"] - target) ** 2)
        value = _golden_section_abs_minimum(system, "x", mp.mpf(scale), 2 * mp.mpf(scale), precision)
    with precision_guard(precision + 40):
        assert abs(value - mp.sqrt(2) * mp.mpf(scale)) <= mp.power(10, -(precision - 3)) * mp.mpf(scale)


def test_golden_refinement_warns_about_unconfirmed_minimum_at_iteration_cap():
    result = solve_root_problem(RootProblem(
        equations=("((x-0.3)**2+1e-40)*(x-1)",), unknowns=(RootUnknown("x", lower="0", upper="1"),),
        mode="scan_multiple", precision=2500, scan_config=RootScanConfig(sample_count=4),
    ))
    assert [root.value for root in result.roots] == [1]
    warning, = result.warnings
    chinese, english = warning.split(" / ")
    assert "预算" in chinese and "未能确认" in chinese
    assert "budget" in english and "minimum" in english
    assert "0.5" in chinese and "0.5" in english


def test_golden_refinement_warns_about_exhausted_budget(monkeypatch):
    import root_solving.solver as solver

    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    result = solve_root_problem(RootProblem(
        equations=("(x-0.3)**2*(x-1)",), unknowns=(RootUnknown("x", lower="0", upper="1"),),
        mode="scan_multiple", precision=30, scan_config=RootScanConfig(sample_count=4),
    ))
    assert [root.value for root in result.roots] == [1]
    warning, = result.warnings
    chinese, english = warning.split(" / ")
    assert "预算" in chinese and "未能确认" in chinese
    assert "budget" in english and "minimum" in english


def test_validation_reports_failed_candidate_residual_and_tolerance_bilingually():
    system = build_root_expression_system(RootProblem(
        equations=("x",), unknowns=(RootUnknown("x"),), precision=30,
    ))
    with precision_guard(30), pytest.raises(ValueError) as error:
        _validate_candidate(system, (mp.mpf("0.5"), mp.mpf("0.125")), "scan_multiple", 30,
                            residual_tolerances=(mp.mpf("1"), mp.mpf("0.0625")))
    chinese, english = str(error.value).split(" / ", 1)
    for message in (chinese, english):
        assert "0.125" in message
        assert "0.0625" in message
    assert "残差" in chinese and "容差" in chinese
    assert "residual" in english and "tolerance" in english
