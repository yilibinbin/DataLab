"""R9: first-principles bracket discontinuity, rounding floor, main-path even zeros, and float64 guards."""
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


# --- F1: Narrow/dense smooth simple roots must not be rejected by unfloored local_tolerance ---

@pytest.mark.parametrize(("equation", "lo", "hi", "p", "n", "expected"), [
    ("x**2-2", "1.41421", "1.41422", 16, 200, "1.414213562373095"),
    ("x**2-2", "1.41421356", "1.41421357", 16, 200, "1.414213562373095"),
    ("Sin(x)", "3.1415926", "3.1415927", 16, 2, "3.141592653589793"),
    ("(x/1000)**2-2", "1414.21", "1414.22", 16, 200, "1414.213562373095"),
    (
        "x**2-2",
        "1.41421356237309504880168",
        "1.41421356237309504880169",
        40,
        2,
        "1.41421356237309504880168872420969807857",
    ),
])
def test_f1_narrow_smooth_bracket_converges(equation, lo, hi, p, n, expected):
    result = _scan(equation, lo, hi, p, n)
    assert len(result.roots) == 1
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(p + 30):
        ref = mp.mpf(expected)
        assert abs(result.roots[0].value - ref) <= mp.power(10, -(p - 3)) * max(1, abs(ref))


def test_f1_scaled_finite_jump_is_still_rejected():
    with pytest.raises(ValueError) as error:
        _scan("1e-100*(x**2-2)/Abs(x**2-2)*(1+(x**2-2)**2)", 0, 2, 40, 2)
    zh, en = str(error.value).split(" / ")
    assert "极点" in zh or "残差" in zh
    assert "pole" in en.lower() or "residual" in en.lower()


# --- F2: Continued bisection after skipping an even zero must reject poles ---

@pytest.mark.parametrize("limit", [2, 1])
def test_f2_pole_after_even_zero_is_rejected_and_exact_root_preserved(limit):
    result = _scan("(x-0.5)**2*((x**2-0.1)**2+1e-70)/(x**2-0.1)", 0, 2, 40, 2, max_roots=limit)
    assert len(result.roots) == 1
    with precision_guard(50):
        assert result.roots[0].value == mp.mpf("0.5")
    assert result.details["solver_status"] == "refinement_incomplete"
    assert result.warnings
    zh, en = result.warnings[0].split(" / ")
    assert "极点" in zh and "pole" in en.lower()


# --- F3: Exception from pole in remaining sign change must not discard confirmed exact root ---

@pytest.mark.parametrize(("equation", "lo", "hi", "p", "n", "options", "expected"), [
    ("(x-0.5)**2/(x**2-0.7)", 0, 2, 40, 2, {}, "0.5"),
    ("1e-100*x/(x**2-2)", 0, 2, 40, 2, {"max_roots": 1}, "0"),
    ("(x/1e400-0.5)**2/(x/1e400-0.25)", "-1e400", "1e400", 16, 2, {}, "5e399"),
])
def test_f3_confirmed_exact_root_survives_pole_in_remaining_bracket(equation, lo, hi, p, n, options, expected):
    result = _scan(equation, lo, hi, p, n, **options)
    assert len(result.roots) == 1
    with precision_guard(p + 30):
        ref = mp.mpf(expected)
        assert abs(result.roots[0].value - ref) <= mp.power(10, -(p - 2)) * max(1, abs(ref))
    assert result.details["solver_status"] == "refinement_incomplete"
    assert result.warnings
    zh, en = result.warnings[0].split(" / ")
    assert ("极点" in zh or "除以零" in zh) and ("pole" in en.lower() or "division by zero" in en.lower())


def test_f3_pure_pole_without_roots_still_raises():
    with pytest.raises(ValueError) as error:
        _scan("1e-100/(x**2-2)", 0, 2, 40, 2)
    zh, en = str(error.value).split(" / ")
    assert "极点" in zh and "pole" in en.lower()


# --- F4: Main path (brentq / anderson) hitting an even zero must continue to sign change ---

@pytest.mark.parametrize(("equation", "p", "power"), [
    ("(x-0.5)**2*(x**2-0.5)", 16, 1),
    ("(x-0.5)**2*(x**2-0.5)", 40, 1),
    ("(x-0.5)**2*(x**2-0.5)**3", 40, 3),
])
def test_f4_main_path_even_zero_keeps_both_roots(equation, p, power):
    result = _scan(equation, 0, 2, p, 2)
    assert len(result.roots) == 2
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(p + 30):
        expected = [mp.mpf("0.5"), mp.sqrt(mp.mpf("0.5"))]
        assert abs(result.roots[0].value - expected[0]) <= mp.power(10, -(p // 2 - 3))
        assert abs(result.roots[1].value - expected[1]) <= mp.power(10, -(p // power - 3))


# --- F5: Tiny endpoint residuals must not reject a valid continuous root ---

def test_f5_tiny_endpoint_residuals_accept_pi():
    result = _scan(
        "Sin(x)*((x-3)**2+1e-40)*((x-4)**2+1e-40)", 3, 5, 16, 2, residual_tolerance="1e-10",
    )
    assert len(result.roots) == 1
    assert result.details["solver_status"] == "converged"
    assert not result.warnings
    with precision_guard(40):
        assert abs(result.roots[0].value - mp.pi) < mp.mpf("1e-11")


# --- F6: Zero-crossing bracket must not burn 10,000 bisection iterations ---

@pytest.mark.parametrize("p", [16, 40])
def test_f6_zero_crossing_bracket_converges_fast(p):
    result = _scan("x**3", -1, 2, p, 2)
    assert len(result.roots) == 1
    assert result.roots[0].value == 0
    assert result.details["solver_status"] == "converged"
    assert not result.warnings


@pytest.mark.parametrize("p", [16, 40])
def test_f6_bisect_zero_crossing_eval_count_is_bounded(p):
    with precision_guard(p):
        evals = [0]

        def f(x):
            evals[0] += 1
            return x**3

        ev: dict[str, object] = {}
        root = residuals.bisect_scan_bracket(f, mp.mpf("-1"), mp.mpf("0.5"), ev)
        assert root == 0
        assert not ev.get("refinement_incomplete")
        assert evals[0] <= 20


# --- F7: 1-ULP bracket must not falsely trigger pole rejection ---

def test_f7_one_ulp_bracket_does_not_raise_pole():
    with precision_guard(16):
        s3 = mp.sqrt(3)
        a = s3 - mp.eps * s3
        b = a + 2 * mp.eps * s3
        while (a + b) / 2 != a and (a + b) / 2 != b:
            m = (a + b) / 2
            if m * m - 3 < 0:
                a = m
            else:
                b = m
        root = residuals.bisect_scan_bracket(lambda x: x * x - 3, a, b, {})
        assert mp.isfinite(root) and a <= root <= b


# --- F8: bisect_scan_bracket must reject non-finite endpoints ---

@pytest.mark.parametrize(("lo", "hi", "fn"), [
    (mp.one, mp.inf, lambda x: 1 / x),
    (-mp.inf, mp.one, lambda x: x - 1),
    (mp.nan, mp.one, lambda x: mp.mpf(2) if x == 1 else mp.mpf(-1)),
    (mp.zero, mp.nan, lambda x: x),
])
def test_f8_bisect_rejects_non_finite_endpoints(lo, hi, fn):
    with precision_guard(40):
        with pytest.raises(ValueError) as error:
            residuals.bisect_scan_bracket(fn, lo, hi, {})
        zh, en = str(error.value).split(" / ")
        assert not zh.isascii() and "finite" in en.lower()


# --- F9: Subnormal fallback must report backend="mpmath" ---

def test_f9_subnormal_fallback_reports_mpmath_backend():
    result = _scan("(x/1e-321-0.375)**2", 0, "1e-321", 16, 2)
    assert result.backend == "mpmath"
    assert len(result.roots) == 1
    with precision_guard(40):
        assert abs(result.roots[0].value - mp.mpf("3.75e-322")) <= mp.mpf("1e-328")


# --- F10: Near-subnormal xatol/3 and float64 objective underflow must fall back to mpmath ---

@pytest.mark.parametrize(("equation", "hi", "options", "expected"), [
    ("(x/6e-319-0.5)**2", "6e-319", {}, "3e-319"),
    ("(x-3.75e-319)**2", "1e-318", {}, "3.75e-319"),
    ("(x-3.75e-319)**2", "1e-318", {"residual_tolerance": "1e-10"}, "3.75e-319"),
    ("(x-3.75e-170)**2", "1e-169", {"residual_tolerance": "1e-10"}, "3.75e-170"),
])
def test_f10_float64_underflow_falls_back_and_finds_double_root(equation, hi, options, expected):
    result = _scan(equation, 0, hi, 16, 2, **options)
    assert result.backend == "mpmath"
    assert len(result.roots) == 1
    with precision_guard(40):
        ref = mp.mpf(expected)
        assert abs(result.roots[0].value - ref) <= mp.mpf("1e-5") * ref
