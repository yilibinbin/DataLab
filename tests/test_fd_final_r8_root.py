"""R8 regressions for scan refinement, validation and diagnostic bounds."""

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from root_solving.residuals import ScanRootCandidate, bisect_scan_bracket
from shared.precision import precision_guard


def _scan(equation, lo, hi, p, n=2, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=str(lo), upper=str(hi)),),
        mode="scan_multiple", precision=p, scan_config=RootScanConfig(sample_count=n, **options),
    ))


def _check_converged(result, expected, digits):
    assert len(result.roots) == len(expected)
    with precision_guard(digits + 40):
        for actual, text in zip(result.roots, expected, strict=True):
            reference = mp.mpf(text)
            assert abs(actual.value - reference) <= abs(reference) * mp.power(10, -digits)
    assert result.details["solver_status"] == "converged" and not result.warnings


def test_w1_split_cubic_cannot_displace_the_second_root():
    result = _scan("(x-4.1e-9)**3*(x-8.6e-9)", 0, "1e-8", 16, 5, cluster_tolerance="1e-16", max_roots=2)
    _check_converged(result, ["4.1e-9", "8.6e-9"], 12)


def test_w1_degree_eleven_root_is_reported_once():
    result = _scan("(x-3.219548e-8)**11", 0, "4.99e-8", 16)
    _check_converged(result, ["3.219548e-8"], 12)


def test_w1_underflowed_bracket_tolerance_keeps_an_off_grid_root():
    result = _scan("x/1e-321-0.125", 0, "1e-321", 16)
    _check_converged(result, ["1.25e-322"], 13)


@pytest.mark.parametrize(("odd", "expected", "even_index"), [
    ("0.2", ["0.2", "0.5"], 1),
    ("0.8", ["0.5", "0.8"], 0),
])
def test_w2_exact_even_midpoint_keeps_the_sign_change(odd, expected, even_index):
    result = _scan(f"(x-0.5)**2*(x-{odd})**3", 0, 2, 40)
    _check_converged(result, expected, 37)
    evidence = result.details["scan_root_evidence"]
    assert evidence[str(even_index)]["kind"] == "exact_sample"
    assert mp.mpf(evidence[str(even_index)]["sample"]) == mp.mpf("0.5")
    bracket = evidence[str(1 - even_index)]
    assert bracket["kind"] == "bracketed_sign_change"
    assert (mp.mpf(bracket["left"]), mp.mpf(bracket["right"])) == (0, 1)


def test_w2_probes_expand_past_rounded_zeros():
    with precision_guard(40):
        odd, even = mp.mpf("0.2"), mp.mpf("0.5")

        def function(x):
            # Cancellation rounds the first several pairs of probes to zero.
            return ((1 + (x - even)**2) - 1) * (x - odd)**3

        extra = []
        root = bisect_scan_bracket(function, mp.zero, mp.one, {}, extra)
        assert abs(root - odd) <= mp.eps and extra == [even]


@pytest.mark.parametrize("p", [16, 40])
def test_w3_scaled_pole_cannot_pass_as_a_root(p):
    with pytest.raises(ValueError) as error:
        _scan("1e-100/(x**2-2)", 0, 2, p)
    zh, en = str(error.value).split(" / ")
    assert "残差" in zh and "residual" in en.lower()
    if p == 40:
        assert "极点" in zh and "pole" in en


def test_w3_finite_jump_below_endpoint_scale_still_needs_a_small_residual():
    # The jump has magnitude 1e-100, below both endpoint magnitudes and the global tolerance.
    with pytest.raises(ValueError) as error:
        _scan("1e-100*(x**2-2)/Abs(x**2-2)*(1+(x**2-2)**2)", 0, 2, 40)
    zh, en = str(error.value).split(" / ")
    assert ("间断" in zh and "discontinuity" in en.lower()) or ("5.0e-120" in zh and "5.0e-120" in en)


def test_w3_scaled_continuous_brackets_survive_local_tolerance_gate_68():
    equation = ("1e-100*((x-(0.50000001)))**1*((x-(0.75000001)))**1*((x-(0.9677734375)))**2"
                "*(((x-(0.16015625)))**2+1e-4)")
    result = _scan(equation, "-0", 1, 16, 4)
    assert len(result.roots) == 3 and not result.warnings
    with precision_guard(56):
        for root, text, limit in zip(result.roots, ["0.50000001", "0.75000001", "0.9677734375"],
                                     ["1e-13", "1e-13", "1e-5"], strict=True):
            assert abs(root.value - mp.mpf(text)) <= mp.mpf(limit)


def test_w3_brent_rounding_does_not_lose_a_representable_root():
    result = _scan("x-1000000-1/2**22", "1000000", "1000000.000001", 16)
    assert len(result.roots) == 1 and not result.warnings
    with precision_guard(56):
        # Slope-floored rounding tolerance accepts brentq's 1.46e-17 relative-error root (~0.125 ULP in binary64).
        assert abs((result.roots[0].value - 1000000) - mp.one / 2**22) <= mp.mpf("1e-10")


@pytest.mark.parametrize(("equation", "lo", "p", "n", "expected"), [
    ("1e110*(x-0.011)**3", 0, 40, 2, ["0.011"]),
    ("(x-1e-20)**3", -1, 16, 2, ["1e-20"]),
    ("(x-1e-25)**3", -1, 40, 2, ["1e-25"]),
    ("1e20*(x-1e-10)**5*(x-1.59)", -1, 80, 3, ["1e-10", "1.59"]),
])
def test_w4_bisection_follows_the_shrinking_scale(equation, lo, p, n, expected):
    result = _scan(equation, lo, 2, p, n)
    _check_converged(result, expected, p - 3)


@pytest.mark.parametrize(("p", "scale", "size"), [(40, "1e-50", 128), (2500, "1e-2510", 64)])
def test_w5_tiny_warning_windows_keep_comparisons_linear(monkeypatch, p, scale, size):
    original = ScanRootCandidate.same_root
    calls = 0

    def counted(self, other, tolerance):
        nonlocal calls
        calls += 1
        return original(self, other, tolerance)

    monkeypatch.setattr(ScanRootCandidate, "same_root", counted)
    with precision_guard(p):
        step = mp.mpf(scale)
        roots = [ScanRootCandidate(x, evidence={"kind": "exact_sample", "sample": x})
                 for x in (step * (10 * i) for i in range(size))]
        rejected = [(ScanRootCandidate(step * (10 * i + 5), evidence={
            "kind": "local_minimum", "sample_index": i + 1, "refinement_incomplete": True,
            "left": step * (10 * i + 4), "right": step * (10 * i + 6),
        }), False) for i in range(size)]
        warnings = residuals.scan_refinement_warnings([], rejected, roots, step / 100000)
        assert len(warnings) == size
        assert 0 < calls <= 4 * (len(roots) + len(rejected))


@pytest.mark.parametrize(("center", "expected", "kind"), [
    ("0.5", "5e-322", "exact_sample"),
    ("0.375", "3.75e-322", "local_minimum"),
])
def test_w6_subnormal_minimum_preserves_on_and_off_grid_roots(center, expected, kind):
    result = _scan(f"(x/1e-321-{center})**2", 0, "1e-321", 16)
    _check_converged(result, [expected], 13)
    assert result.details["scan_root_evidence"]["0"]["kind"] == kind


@pytest.mark.parametrize("root", [0, 1])
def test_w7_exact_endpoint_is_returned_immediately(root):
    points = []

    def function(x):
        points.append(x)
        return x - root

    assert bisect_scan_bracket(function, mp.zero, mp.one, {}) == root
    assert points == [mp.zero, mp.one]


@pytest.mark.parametrize(("lo", "hi", "function"), [
    (1, 0, lambda x: x),
    (1, 1, lambda x: x),
    (0, 1, lambda x: x + 1),
    (0, 1, lambda x: mp.nan if x == 0 else x),
    (0, 1, lambda x: mp.inf if x == 1 else -1),
])
def test_w7_reject_invalid_brackets_in_both_languages(lo, hi, function):
    with pytest.raises(ValueError) as error:
        bisect_scan_bracket(function, mp.mpf(lo), mp.mpf(hi), {})
    zh, en = str(error.value).split(" / ")
    assert not zh.isascii() and "bracket" in en.lower()


@pytest.mark.parametrize("exponent", [3500, 35 * 10**52])
def test_w9_long_negative_scientific_endpoints_fit_the_warning_limit(exponent):
    with precision_guard(40):
        left = mp.mpf("-1." + "2" * 38 + f"3e{exponent}")
        right = left + mp.mpf(f"1e{exponent - 38}")
        warning = residuals.scan_refinement_warning(left, right, 100000, valid=False, bracket=True)
        zh, en = warning.split(" / ")
        assert "100000" in zh and "未能确认" in zh
        assert "100000" in en and "bisection" in en and "unconfirmed" in en
        assert len(warning) <= 300


def test_w3_brentq_pole_with_explicit_tolerance_is_rejected():
    with pytest.raises(ValueError) as error:
        _scan("1e-100/(x**2-2)", 0, 2, 16, 2, residual_tolerance="1e-10")
    zh, en = str(error.value).split(" / ")
    assert "极点" in zh and "pole" in en.lower()


def test_w3_bisect_rejects_non_finite_midpoint_immediately():
    with precision_guard(40):
        calls = []

        def f(x):
            calls.append(x)
            if x == 0:
                return mp.mpf("-1")
            if x == 1:
                return mp.mpf("1")
            return mp.nan

        with pytest.raises(ValueError) as error:
            bisect_scan_bracket(f, mp.zero, mp.one, {})
        zh, en = str(error.value).split(" / ")
        assert "极点" in zh and "pole" in en.lower()
        assert len(calls) == 3
