"""R5: distinguish nearby roots from uncertain minima using analytic references."""
import random
from itertools import product

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from shared.precision import precision_guard


def _scan(equation, lower, upper, precision, samples, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=str(lower), upper=str(upper)),),
        mode="scan_multiple", precision=precision, scan_config=RootScanConfig(sample_count=samples, **options),
    ))


@pytest.mark.parametrize(("equation", "lo", "hi", "n", "options", "expected"), [
    ("(x-1)*(x-2)", 0, 3, 20, {"cluster_tolerance": "1e-2200", "max_roots": 2}, [1, 2]),
    ("(x-1)/1e1000", "-1e1000", "1e1000", 4, {}, [1]),
])
def test_unfinished_minimum_does_not_duplicate_bracket(equation, lo, hi, n, options, expected):
    result = _scan(equation, lo, hi, 2500, n, **options)
    assert [root.value for root in result.roots] == expected
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    for item in result.details["scan_root_evidence"].values():
        assert item["kind"] == "bracketed_sign_change"
        assert item["merged_candidates"] == 2
        assert "refinement_incomplete" not in item


@pytest.mark.parametrize(("p", "base"), [(16, 10**15), (40, 10**39)])
def test_exact_samples_one_unit_apart_are_distinct(p, base):
    result = _scan(f"(x-{base})*(x-{base}-1)", base - 1, base + 2, p, 3, cluster_tolerance="1e-25")
    assert [root.value for root in result.roots] == [base, base + 1]
    assert not result.warnings


def test_distinct_brackets_at_large_offset_survive_default_tolerance():
    base = 10**21
    result = _scan("(x-1e21-0.5)*(x-1e21-1.5)", base, base + 2, 40, 2)
    with precision_guard(80):
        assert [root.value - base for root in result.roots] == [mp.mpf("0.5"), mp.mpf("1.5")]
    assert not result.warnings


@pytest.mark.parametrize(("first", "second"), product(("exact_sample", "bracketed_sign_change"), repeat=2))
def test_confirmed_pairs_only_merge_within_absolute_tolerance(first, second):
    with precision_guard(40):
        x = mp.mpf(1)
        gap = 2 * mp.eps
        pair = [solver._ScanRootCandidate(x, evidence={"kind": first}),
                solver._ScanRootCandidate(x + gap, evidence={"kind": second})]
        assert len(solver._deduplicate_scan_root_candidates(pair, tolerance=mp.eps)) == 2
        assert len(solver._deduplicate_scan_root_candidates(pair, tolerance=gap)) == 1


def test_rejected_double_root_not_masked_by_another_root_in_initial_interval():
    result = _scan("1e3000*(x-0.2)**2*(x-0.375)", 0, 1, 2500, 4)
    assert [root.value for root in result.roots] == [mp.mpf("0.375")]
    warning, = result.warnings
    assert result.details["solver_status"] == "refinement_incomplete"
    zh, en = warning.split(" / ")
    assert "第 2 个采样区间" in zh and "未能确认" in zh
    assert "sample interval 2" in en and "unconfirmed" in en
    assert "[0.0, 0.5]" in zh and "[0.0, 0.5]" in en and len(warning) <= 300


@pytest.mark.parametrize("limit", [1, 2])
def test_truncated_bracket_still_confirms_rejected_minimum(limit):
    result = _scan("(x-1)*(x-2)", 0, 3, 2500, 20, residual_tolerance="1e-2200", max_roots=limit)
    assert [root.value for root in result.roots] == [1, 2][:limit]
    assert not result.warnings
    assert result.details["solver_status"] == "converged"


def test_nonrepresentative_bracket_still_confirms_rejected_minimum(monkeypatch):
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    # 0.298 merges into 0, but only that bracket confirms the rejected minimum at 0.3.
    result = _scan("x*(x-0.298)", 0, 1, 40, 10, cluster_tolerance="0.299")
    assert [root.value for root in result.roots] == [0]
    assert result.details["scan_root_evidence"]["0"]["merged_candidates"] == 2
    assert not result.warnings


@pytest.mark.parametrize("sign", [-1, 1])
def test_farther_bracket_can_confirm_a_minimum_past_a_nearer_exact_sample(sign):
    with precision_guard(40):
        # The rejected minimum reaches 5 eps. Only the bracket contributes another 4 eps.
        minimum = solver._ScanRootCandidate(mp.mpf(1), evidence={
            "kind": "local_minimum", "sample_index": 2, "left": mp.zero, "right": mp.mpf(2),
            "refinement_incomplete": True, "final_width": +mp.eps,
        })
        near = solver._ScanRootCandidate(1 + sign * 6 * mp.eps, evidence={"kind": "exact_sample"})
        far = solver._ScanRootCandidate(1 + sign * 8 * mp.eps, evidence={"kind": "bracketed_sign_change"})
        rejected = [(minimum, False)]
        assert len(residuals.scan_refinement_warnings([], rejected, [near], mp.eps)) == 1
        assert not residuals.scan_refinement_warnings([], rejected, [far, near], mp.eps)


def test_narrow_sample_intervals_have_distinct_bounded_warnings():
    roots = ("1.000000000000002", "1.000000000000008")
    result = _scan(f"((x-{roots[0]})*(x-{roots[1]}))**2", 1, "1.00000000000001", 2500, 4)
    with precision_guard(2540):
        for actual, expected in zip(result.roots, roots, strict=True):
            assert abs(actual.value - mp.mpf(expected)) <= mp.mpf("1e-1247")
    assert len(set(result.warnings)) == 2
    assert result.details["solver_status"] == "refinement_incomplete"
    for i, interval, warning in zip((2, 4), ("[1.0, 1.000000000000005]", "[1.000000000000005, 1.00000000000001]"),
                                    result.warnings, strict=True):
        zh, en = warning.split(" / ")
        assert f"第 {i} 个采样区间" in zh and f"sample interval {i}" in en
        assert interval in zh and interval in en and len(warning) <= 300
    for item in result.details["scan_root_evidence"].values():
        assert set(item) == {"kind", "left", "right", "refinement_incomplete"}


@pytest.mark.parametrize("valid", [True, False])
def test_warning_keeps_40_digit_endpoints_in_both_locales(valid):
    with precision_guard(90):
        left = mp.mpf("-1.234567890123456789012345678901234567892e3500")
        right = left + mp.mpf("1e3461")
        warning = residuals.scan_refinement_warning(left, right, 100000, valid=valid)
    assert len(warning) <= 300
    for message in warning.split(" / "):
        assert "100000" in message
        assert "-1.234567890123456789012345678901234567892e+3500" in message
        assert "-1.234567890123456789012345678901234567891e+3500" in message


@pytest.mark.parametrize("suffix", ["", ".1"])
def test_warning_filter_does_not_rescan_roots_for_each_minimum(monkeypatch, suffix):
    # Force one incomplete minimum per root. Count visits, independent of machine speed.
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    original = solver.scan_refinement_warnings
    visits = 0

    class CountedRoots(tuple):
        def __iter__(self):
            nonlocal visits
            for root in super().__iter__():
                visits += 1
                yield root

    def counted(roots, incomplete, candidates, tolerance):
        return original(CountedRoots(roots), incomplete, CountedRoots(candidates), tolerance)

    monkeypatch.setattr(solver, "scan_refinement_warnings", counted)
    equation = "*".join(f"(x-{i}{suffix})" for i in range(1, 17))
    result = _scan(equation, 0, 17, 50, 68)
    with precision_guard(90):
        for i, root in enumerate(result.roots, 1):
            assert abs(root.value - mp.mpf(f"{i}{suffix}")) <= mp.mpf("1e-47")
    assert len(result.roots) == 16 and not result.warnings
    assert visits <= 2 * len(result.roots)


def _polynomials():
    rng = random.Random(20261218)
    for p in (16, 20, 40, 80, 2500):
        shifts = [0, 10**15, 10**21][:1 + (p >= 20) + (p >= 40)]
        for case in range(2 if p == 2500 else 10):
            base = shifts[(case // 3 + case % 3) % len(shifts)]
            factor = ("1", "1e-100", "1e30")[case % 3]
            count = 2 if p == 2500 else rng.randint(2, 4)
            cells = sorted(rng.sample(range(4, 60 - 3 * (count - 1)), count))
            with precision_guard(p + 40):
                # Dyadic offsets give exact terminating decimals, including after translation.
                # Use grid points when the residual scale would require sub-ulp accuracy.
                reference = []
                for k, cell in enumerate(cells):
                    power = 2 if p >= 20 and case % 2 and k % 2 == 0 else 1
                    on_grid = (p <= 40 and factor == "1e30") or (p == 20 and base and power == 2)
                    offset = 0 if on_grid else rng.choice((1, 2, 3))
                    root = mp.mpf(base) + mp.mpf(4 * (cell + 3 * k) + offset) / 16
                    reference.append((root, power))
                equation = factor + "".join(f"*(x-{mp.nstr(r, p + 40)})**{m}" for r, m in reference)
            yield pytest.param(p, base, equation, reference, id=f"p{p}-case{case}")


@pytest.mark.parametrize(("p", "base", "equation", "reference"), _polynomials())
def test_random_polynomials_match_distinct_analytic_roots(p, base, equation, reference):
    result = _scan(equation, base, base + 16, p, 64)
    assert len(result.roots) == len(reference)
    with precision_guard(p + 40):
        step = mp.mpf(16) / 64
        assert all(b[0] - a[0] >= 3 * step for a, b in zip(reference, reference[1:]))
        for actual, (root, power) in zip(result.roots, reference, strict=True):
            error = abs(actual.value - root)
            assert error < step / 2
            assert error <= mp.power(10, -(p // power - 3)) * max(1, abs(root))
    for warning in result.warnings:
        zh, en = warning.split(" / ")
        assert p == 2500 and "精化" in zh and "refinement" in en
