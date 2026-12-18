"""R7: open scan evidence, small intervals and sign-preserving fallback."""
from types import SimpleNamespace

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from root_solving.residuals import ScanRootCandidate
from shared.precision import precision_guard


def _scan(equation, hi, p, n, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower="0", upper=str(hi)),),
        mode="scan_multiple", precision=p, scan_config=RootScanConfig(sample_count=n, **options),
    ))


def _check_roots(result, p, reference):
    assert len(result.roots) == len(reference)
    with precision_guard(p + 40):
        for actual, (text, power) in zip(result.roots, reference, strict=True):
            root = mp.mpf(text)
            assert abs(actual.value - root) <= mp.power(10, -(p // power - 3)) * max(1, abs(root))
    for item in result.details["scan_root_evidence"].values():
        assert not {"radius", "final_width", "sample_index"}.intersection(item)


def test_z1_wide_minimum_cannot_absorb_next_double_root():
    result = _scan("(x-(0.5+1e-1500))*((x-0.8)**2+1e-1000)*(x-1.45)**2", 2, 2500, 4)
    _check_roots(result, 2500, [("0.5" + "0" * 1498 + "1", 1), ("1.45", 2)])
    assert [e["kind"] for e in result.details["scan_root_evidence"].values()] == [
        "bracketed_sign_change", "local_minimum",
    ]
    warning, = result.warnings
    assert "sample interval 4" in warning and "残差满足容差" in warning


def test_z2_adjacent_bracket_cannot_replace_double_root():
    result = _scan("(x-0.5-1e-1500)**2*((x-0.8)**2+1e-1000)*(x-1.25)", "1.5", 2500, 3)
    _check_roots(result, 2500, [("0.5" + "0" * 1498 + "1", 2), ("1.25", 1)])
    warning, = result.warnings
    assert "sample interval 2" in warning and "残差满足容差" in warning
    assert result.details["scan_root_evidence"]["0"]["refinement_incomplete"] is True


def test_z2_adjacent_bracket_cannot_confirm_rejected_minimum():
    result = _scan("(x-0.5-1e-500)**2*((x-0.8)**2+1e-800)*(x-1.25)", "1.5", 2500, 3)
    _check_roots(result, 2500, [("1.25", 1)])
    warning, = result.warnings
    zh, en = warning.split(" / ")
    assert "未能确认" in zh and "unconfirmed" in en and "sample interval 2" in en
    assert result.details["solver_status"] == "refinement_incomplete"


def test_touching_non_anchor_member_blocks_cluster_extension():
    anchor = ScanRootCandidate(mp.zero, evidence={"kind": "local_minimum", "left": -1, "right": 4, "final_width": 4})
    middle = ScanRootCandidate(mp.one, evidence={"kind": "bracketed_sign_change", "left": 0, "right": 2})
    last = ScanRootCandidate(mp.mpf(3), evidence={"kind": "local_minimum", "left": 2, "right": 4, "final_width": 3})
    first, second = residuals.deduplicate_scan_root_candidates([anchor, middle, last], tolerance=mp.zero)
    assert first.value == 1 and first.merged_candidates == 2 and second == last


@pytest.mark.parametrize("n", [2, 200])
def test_z3_tiny_interval_keeps_both_roots(n):
    result = _scan("(x-7.63932e-6)**2*(x-1.5e-5)", "2e-5", 16, n)
    _check_roots(result, 16, [("7.63932e-6", 2), ("1.5e-5", 1)])
    assert abs(result.roots[0].value - mp.mpf("7.63932e-6")) < mp.mpf("2e-10")
    assert not result.warnings


def test_z3_minimum_width_is_capped_at_the_search_span():
    with precision_guard(16):
        lo, hi = mp.mpf("1e6"), mp.mpf("1000000.001")
        evidence = {}
        solver._refine_abs_minimum(SimpleNamespace(evaluate=lambda v: v["x"] - lo), "x", lo, hi, 16, evidence)
        assert evidence["final_width"] == hi - lo


@pytest.mark.parametrize("side", [-1, 1])
def test_z4_rounded_grid_search_reaches_witness_but_requires_interior_overlap(side, monkeypatch):
    with precision_guard(40):
        base = mp.mpf("2.6e39")
        grid = [base + mp.mpf("0.5") * i / 12 for i in range(13)]
        left, right = grid[2], grid[4]
        value = grid[0] if side < 0 else grid[6]
        assert value < left - (right - left) if side < 0 else value > right + (right - left)
        minimum = ScanRootCandidate(grid[3], evidence={
            "kind": "local_minimum", "sample_index": 4, "left": left, "right": right, "refinement_incomplete": True,
        })
        checked = []
        original = ScanRootCandidate.same_root

        def record(self, other, tolerance):
            checked.append(other)
            return original(self, other, tolerance)

        monkeypatch.setattr(ScanRootCandidate, "same_root", record)
        for end, expected in [(left if side < 0 else right, 1), (grid[3], 0)]:
            witness = ScanRootCandidate(value, evidence={
                "kind": "local_minimum", "left": min(value, end), "right": max(value, end),
            })
            warnings = residuals.scan_refinement_warnings([], [(minimum, False)], [witness], mp.zero)
            assert checked == [witness]
            checked.clear()
            assert len(warnings) == expected


# Reconstruct the original decimal literals without changing expression order or rounding the offsets.
_R794 = "0." + "9" * 1057
_R825 = "1.5" + "0" * 1285 + "1"
_R834 = "0.5" + "0" * 1363 + "1"


@pytest.mark.parametrize(("equation", "hi", "p", "n", "options", "reference"), [
    pytest.param(f"1e-100*(x-({_R794}))**2*((x-(0.76171875))**2+1e-1153)*(x-(2.51171875))**1",
                 "4", 2500, 4, {}, [(_R794, 2), ("2.51171875", 1)], id="794"),
    pytest.param(f"1e30*(x-(0.177978515625))**1*(x-({_R825}))**2*((x-(1.8369140625))**2+1e-1084)",
                 "2.25", 2500, 3, {}, [("0.177978515625", 1), (_R825, 2)], id="825"),
    pytest.param(f"1e30*(x-(1.08203125))**1*(x-({_R834}))**2*((x-(0.83203125))**2+1e-1001)",
                 "2", 2500, 4, {}, [(_R834, 2), ("1.08203125", 1)], id="834"),
    pytest.param("(x-(0.000000328125))**2*(x-(0.000000875))**1", "0.000002", 16, 5,
                 {"residual_tolerance": "1e-20"}, [("0.000000328125", 2), ("0.000000875", 1)], id="901"),
])
def test_prior_gate_regressions(equation, hi, p, n, options, reference):
    result = _scan(equation, hi, p, n, **options)
    if p == 16:
        # The converged brentq result in 901 already differs by 2.79e-13.
        double, simple = result.roots
        with precision_guard(56):
            assert abs(double.value - mp.mpf(reference[0][0])) < mp.mpf("1e-11")
            assert abs(simple.value - mp.mpf(reference[1][0])) < mp.mpf("1e-12")
    elif reference[0][0] == _R794:
        # The original midpoint wins over the decoy. Its 1e-1057 error
        # is larger than the fuzz accuracy threshold and must be flagged.
        double, simple = result.roots
        assert double.value == 1 and simple.value == mp.mpf("2.51171875")
        assert result.details["scan_root_evidence"]["0"]["refinement_incomplete"] is True
        assert len(result.warnings) == 1
    else:
        _check_roots(result, p, reference)


@pytest.mark.parametrize(("equation", "hi", "p", "n", "reference"), [
    ("(x-1)**3", "2.3", 40, 200, [(1, 3)]),
    ("(x-1)**3*(x-2)", "2.7", 40, 200, [(1, 3), (2, 1)]),
    ("(x-1)**3", "2.3", 16, 2, [(1, 3)]),
    ("(x-1)**3", "2.3", 80, 20, [(1, 3)]),
])
def test_z9_odd_multiple_root_does_not_abort_scan(equation, hi, p, n, reference):
    result = _scan(equation, hi, p, n)
    _check_roots(result, p, reference)
    assert result.details["scan_root_evidence"]["0"]["kind"] == "bracketed_sign_change"
    assert result.details["solver_status"] == "converged" and not result.warnings


@pytest.mark.parametrize("p", [16, 40])
def test_z9_out_of_bracket_solution_is_retried_locally(monkeypatch, p):
    if p == 16:
        import scipy.optimize
        monkeypatch.setattr(scipy.optimize, "root_scalar", lambda *a, **kw: SimpleNamespace(converged=True, root=1.7))
    else:
        monkeypatch.setattr(mp, "findroot", lambda *a, **kw: mp.mpf("1.7"))
    result = _scan("(x-0.2)*(x-1.7)", 2, p, 2)
    _check_roots(result, p, [("0.2", 1), ("1.7", 1)])


def test_z9_failed_fallback_residual_keeps_s3_diagnostic(monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("Anderson stalled")

    monkeypatch.setattr(mp, "findroot", fail)
    with pytest.raises(ValueError) as error:
        _scan("x**2-2", 4, 40, 2, residual_tolerance="1e-100")
    zh, en = str(error.value).split(" / ")
    assert "扫描候选 0" in zh and "Scan candidate 0 residual exceeded tolerance" in en
    assert "1.0e-100" in zh and "1.0e-100" in en


def test_z9_exhausted_bracket_only_warns_when_reported():
    for limit in (2, 1):
        result = _scan("x*(x-1.2)**3", 2, 3100, 2, max_roots=limit)
        _check_roots(result, 3100, [(0, 1), ("1.2", 3)][:limit])
        if limit == 1:
            assert not result.warnings and result.details["solver_status"] == "converged"
            continue
        assert result.details["scan_root_evidence"]["1"]["refinement_incomplete"] is True
        assert result.details["solver_status"] == "refinement_incomplete"
        warning, = result.warnings
        zh, en = warning.split(" / ")
        assert "二分" in zh and "预算" in zh and "bisection" in en and "budget" in en
        assert "sample interval 2" in en and len(warning) <= 300
