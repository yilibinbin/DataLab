"""R10: per-side discontinuity detection, micro-bisection, bounded probes, and per-candidate backend."""
from __future__ import annotations

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from shared.precision import precision_guard


def _scan(equation: str, lo: str | int, hi: str | int, p: int, n: int = 200, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=str(lo), upper=str(hi)),),
        mode="scan_multiple", precision=p, scan_config=RootScanConfig(sample_count=n, **options),
    ))


# --- R9-1: Asymmetric step jumps must be rejected and preserve confirmed exact zeros ---

@pytest.mark.parametrize(("equation", "p"), [
    ("1e-100*(2+3*(x**2-2)/Abs(x**2-2))", 16),
    ("1e-100*(2*((x-0.5-1e-60)/Abs(x-0.5-1e-60))-1)", 40),
])
def test_r9_1_asymmetric_jump_is_rejected_with_explicit_tolerance(equation, p):
    with pytest.raises(ValueError) as error:
        _scan(equation, 0, 2, p, 2, residual_tolerance="1e-10")
    zh, en = str(error.value).split(" / ")
    assert ("极点" in zh or "间断" in zh or "除以零" in zh) and (
        "pole" in en.lower() or "discontinuity" in en.lower() or "division by zero" in en.lower()
    )


def test_r9_1_asymmetric_jump_preserves_confirmed_even_root():
    result = _scan("(x-0.5)**2*((x**2-0.7)/Abs(x**2-0.7)+0.5)", 0, 2, 40, 2)
    assert len(result.roots) == 1
    with precision_guard(50):
        assert result.roots[0].value == mp.mpf("0.5")
    assert result.details["solver_status"] == "refinement_incomplete"
    assert result.warnings
    zh, en = result.warnings[0].split(" / ")
    assert ("极点" in zh or "间断" in zh) and ("pole" in en.lower() or "discontinuity" in en.lower())


# --- R9-2: Edge poles/jumps rejected; coarse brentq must not reject steep smooth roots ---

@pytest.mark.parametrize(("equation", "lo", "hi", "p", "options"), [
    ("1e-100*(x-1e-13)/Abs(x-1e-13)", 0, 2, 16, {"residual_tolerance": "1e-10"}),
    ("1e-100/(x-2e-11)", 0, 2, 16, {"residual_tolerance": "1e-10"}),
    ("1e-30/(x-1-4e-17)", 1, "1.00000000000000016", 16, {}),
])
def test_r9_2_edge_pole_or_jump_is_rejected(equation, lo, hi, p, options):
    with pytest.raises(ValueError) as error:
        _scan(equation, lo, hi, p, 2, **options)
    zh, en = str(error.value).split(" / ")
    assert ("极点" in zh or "间断" in zh or "除以零" in zh) and (
        "pole" in en.lower() or "discontinuity" in en.lower() or "division by zero" in en.lower()
    )


@pytest.mark.parametrize(("equation", "expected"), [
    ("Atan(1e13*(x-1.23))", "1.23"),
    ("1e-20*Tanh(1e14*(x-0.5000000000001))", "0.5000000000001"),
])
def test_r9_2_steep_smooth_roots_converge(equation, expected):
    result = _scan(equation, 0, 2, 16, 2)
    assert len(result.roots) == 1
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(40):
        assert abs(result.roots[0].value - mp.mpf(expected)) <= mp.mpf("1e-13")


# --- R9-3: Exceptions during remaining-sign-change probes preserve confirmed exact zeros ---

def test_r9_3_probe_exception_preserves_exact_zero_at_origin():
    result = _scan("x/(x**2-2**(-262))", -1, 3, 40, 2)
    assert len(result.roots) == 1
    assert result.roots[0].value == 0
    assert result.details["solver_status"] == "refinement_incomplete"
    assert result.warnings
    zh, en = result.warnings[0].split(" / ")
    assert ("极点" in zh or "除以零" in zh) and ("pole" in en.lower() or "division by zero" in en.lower())


@pytest.mark.parametrize("factor", [4, 8])
def test_r9_3_refine_scalar_bracket_retains_exact_zero_on_probe_exception(factor):
    with precision_guard(16):
        c = mp.mpf("0.5") + factor * mp.eps
        extra: list[mp.mpf] = []

        def fn(x: mp.mpf) -> mp.mpf:
            if x == c:
                raise ZeroDivisionError("pole at c")
            return (x - mp.mpf("0.5")) ** 2 * (c + (1 - 2 * c) * x) / (x - c)

        with pytest.raises(residuals.BracketDiscontinuityError):
            residuals.refine_scalar_bracket(fn, mp.zero, mp.one, 16, {}, extra)
        assert extra == [mp.mpf("0.5")]


# --- R9-4: Optional zero probe must not alter bisection path or fail on pole at 0 ---

def test_r9_4_zero_probe_does_not_lose_even_root():
    result = _scan("1e-400*(x-0.5)**2*(x+0.5)", -1, 5, 16, 2)
    assert len(result.roots) == 2
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(40):
        assert abs(result.roots[0].value - mp.mpf("-0.5")) <= mp.mpf("1e-13")
        assert abs(result.roots[1].value - mp.mpf("0.5")) <= mp.mpf("1e-13")


def test_r9_4_zero_probe_ignores_pole_at_origin():
    result = _scan("1e-400*(x+0.5)/x**2", -1, "2.5", 16, 2)
    assert len(result.roots) == 1
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(40):
        assert abs(result.roots[0].value - mp.mpf("-0.5")) <= mp.mpf("1e-13")


# --- R9-5: Capped slope-floored tolerance must still fall back to bisection ---

def test_r9_5_capped_tolerance_falls_back_to_bisection():
    result = _scan("x-10000000-1/2**30", 10000000, "10000000.25", 16, 2)
    assert len(result.roots) == 1
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(56):
        assert abs((result.roots[0].value - 10000000) - mp.one / 2**30) <= mp.mpf("1e-15")


# --- R9-6: Main-path Anderson near even root + asymmetric/wide _remaining_sign_change ---

def test_r9_6_anderson_near_even_root_keeps_odd_root():
    result = _scan("(x-0.5000000001)**2*(x**2-0.5)", 0, 2, 20, 2)
    assert len(result.roots) == 2
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(50):
        assert abs(result.roots[0].value - mp.mpf("0.5000000001")) <= mp.mpf("1e-9")
        assert abs(result.roots[1].value - mp.sqrt(mp.mpf("0.5"))) <= mp.mpf("1e-16")


def test_r9_6_anderson_left_endpoint_keeps_both_roots():
    result = _scan("x**2*(x-0.2)", "-1e-40", 1, 40, 3)
    assert len(result.roots) == 2
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(70):
        assert result.roots[0].value == 0
        assert abs(result.roots[1].value - mp.mpf("0.2")) <= mp.mpf("1e-35")


def test_r9_6_wide_bracket_keeps_both_roots():
    result = _scan("x**2*(x-1)", "-1e20", "3e20", 16, 2)
    assert len(result.roots) == 2
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(50):
        assert result.roots[0].value == 0
        assert abs(result.roots[1].value - mp.one) <= mp.mpf("1e-12")


def test_r9_6_asymmetric_remaining_sign_change_finds_far_root():
    with precision_guard(40):
        extra: list[mp.mpf] = []
        root = residuals.bisect_scan_bracket(
            lambda x: x**2 * (x - mp.mpf("0.5")), mp.mpf("-1e-40"), mp.one, {}, extra,
        )
        assert abs(root - mp.mpf("0.5")) <= mp.mpf("1e-35")
        assert extra == [mp.zero]


# --- R9-7: Subnormal probes and callback underflow fall back to mpmath ---

@pytest.mark.parametrize(("equation", "hi", "options", "expected", "rel_tol"), [
    ("(x-3.75e-160)**2", "1e-159", {}, "3.75e-160", "1e-12"),
    ("(x-3.75e-160)**2", "1e-159", {"residual_tolerance": "1e-10"}, "3.75e-160", "1e-12"),
    ("1e-318*(x-0.375)**2", 1, {}, "0.375", "1e-12"),
    ("1e-322*(x-0.3)**2", 1, {}, "0.3", "1e-12"),
    ("1e-300*(x-0.3)**2", 1, {}, "0.3", "1e-12"),
])
def test_r9_7_subnormal_and_callback_underflow_use_mpmath(equation, hi, options, expected, rel_tol):
    result = _scan(equation, 0, hi, 16, 2, **options)
    assert result.backend == "mpmath"
    assert len(result.roots) == 1
    with precision_guard(40):
        ref = mp.mpf(expected)
        assert abs(result.roots[0].value - ref) <= mp.mpf(rel_tol) * ref


def test_r9_7_interior_callback_underflow_falls_back():
    with precision_guard(16):
        def fn(x: mp.mpf) -> mp.mpf:
            if abs(x - mp.mpf("0.3819660112501051")) < mp.mpf("1e-2"):
                return mp.mpf("1e-315")
            return mp.mpf("1e-200")

        assert residuals.bounded_scan_minimum(fn, mp.zero, mp.one, {}) is None


# --- R9-8: Repeated bracket discontinuities are aggregated concisely ---

def test_r9_8_discontinuity_warnings_are_aggregated():
    with pytest.raises(ValueError) as error:
        _scan("1e-400/(Abs(x%2-1)-0.5)", 0, 50, 16, 50)
    message = str(error.value)
    assert message.count(" / ") == 1
    assert len(message) <= 600
    assert "50" in message
    assert message.count("除以零") <= 2


# --- R9-9: Exact zero remaining-sign-change search has bounded high-precision budget ---

def test_r9_9_remaining_sign_change_budget_is_bounded_at_high_dps():
    with precision_guard(2000):
        evals = [0]
        even = mp.mpf("0.5")

        def fn(x: mp.mpf) -> mp.mpf:
            evals[0] += 1
            return ((1 + (x - even) ** 2) - 1) * (x - even)

        root = residuals.bisect_scan_bracket(fn, mp.zero, mp.mpf("2"), {})
        assert root == even
        assert evals[0] <= 160


# --- R9-10: Per-candidate backend attribution and clean bilingual discontinuity errors ---

def test_r9_10_mixed_backend_truncated_keeps_scipy():
    result = _scan("(x-0.5)**2*(x**2-0.5)", 0, 2, 16, 2, max_roots=1)
    assert len(result.roots) == 1
    assert result.roots[0].value == mp.mpf("0.5")
    assert result.backend == "scipy"


def test_r9_10_discarded_scipy_minimum_does_not_pollute_backend(monkeypatch):
    def fake_bounded(function, lower, upper, evidence):
        evidence["final_width"] = mp.mpf("1e-5")
        return (lower + upper) / 2

    monkeypatch.setattr(solver, "bounded_scan_minimum", fake_bounded)
    monkeypatch.setattr(
        residuals,
        "refine_scalar_bracket",
        lambda fn, lo, hi, p, ev, extra=None, tol=None, used=None, probe_factory=None: (
            ev.__setitem__("backend", "mpmath"),
            mp.mpf("0.53"),
        )[1],
    )
    monkeypatch.setattr(solver, "refine_scalar_bracket", residuals.refine_scalar_bracket)
    result = _scan("((x-1.2)**2+1)*(x-0.53)", 0, 2, 16, 20)
    assert result.backend == "mpmath"
    assert len(result.roots) == 1


def test_r9_10_discontinuity_error_strips_english_prefix_from_chinese_half():
    result = _scan("(x/1e400-0.5)**2/(x/1e400-0.25)", "-1e400", "1e400", 16, 2)
    assert len(result.roots) == 1
    assert result.warnings
    zh, en = result.warnings[0].split(" / ")
    assert "Failed to evaluate" not in zh
    assert "除以零" in zh
    assert "division by zero" in en.lower()


def test_r10_scaled_quadratic_falls_back_to_exact_bisection():
    result = _scan("1e6*(x**2-33)", "5", "5.8", 17, 2)
    assert len(result.roots) == 1
    assert result.residual_norm == 0
    assert not result.warnings
    with precision_guard(57):
        assert abs(result.roots[0].value - mp.sqrt(33)) < mp.mpf("1e-16")


def test_rr10_micro_bisect_rejects_rounding_only_sign_change():
    with pytest.raises(ValueError) as error:
        _scan("1e-30/(x-(1-1e-18)-5e-19)", 1, "1.00000000000000016", 16, 2)
    zh, en = str(error.value).split(" / ")
    assert ("极点" in zh or "间断" in zh) and ("pole" in en.lower() or "discontinuity" in en.lower())


def test_rr10_exact_sample_with_mpmath_pole_reports_mpmath_backend():
    result = _scan("1e-400*x/(x-1.5)", 0, 2, 16, 2)
    assert len(result.roots) == 1
    assert result.roots[0].value == 0
    assert result.backend == "mpmath"
    assert result.warnings


def test_rr10_remaining_sign_change_single_step_budget_no_divzero():
    with precision_guard(40):
        bracket = residuals._remaining_sign_change(
            lambda x: (x - mp.mpf("0.5")) ** 2 * (x - mp.mpf("0.2")),
            mp.zero, mp.mpf("0.5"), mp.one, True, max_steps=1,
        )
        assert bracket is not None
        assert bracket[0] == 0 and bracket[1] < mp.mpf("0.5")
