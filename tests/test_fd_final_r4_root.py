"""R4: scan cluster membership, representative validity and incomplete refinement."""
from itertools import permutations

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from shared.precision import precision_guard


def _scan(equation, lower, upper, precision, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=lower, upper=upper),),
        mode="scan_multiple", precision=precision, scan_config=RootScanConfig(**options),
    ))


def test_stronger_representative_does_not_move_cluster_anchor():
    with precision_guard(40):
        candidates = [
            solver._ScanRootCandidate(mp.mpf(value), frozenset({kind}), {"kind": kind})
            for value, kind in (("0.10", "local_minimum"), ("0.85", "bracketed_sign_change"),
                                ("1.60", "exact_sample"))
        ]
        for order in permutations(candidates):
            first, second = solver._deduplicate_scan_root_candidates(order, tolerance=mp.mpf(1))
            assert first.value == mp.mpf("0.85")
            assert first.tags == {"local_minimum", "bracketed_sign_change"}
            assert first.merged_candidates == 2
            assert second == candidates[2]


@pytest.mark.parametrize("tolerance", ["1", "0.8"])
def test_scan_keeps_last_root_outside_first_anchor(tolerance):
    result = _scan("(x-0.1)**2*(x-0.85)*(x-1.6)", "0", "2", 40,
                   sample_count=10, cluster_tolerance=tolerance)
    first, second = result.roots
    with precision_guard(80):
        assert abs(first.value - mp.mpf("0.85")) < mp.mpf("1e-37")
        assert abs(second.value - mp.mpf("1.6")) < mp.mpf("1e-37")
    evidence = result.details["scan_root_evidence"]
    assert evidence["0"]["kind"] == "bracketed_sign_change"
    assert evidence["1"]["kind"] == "exact_sample"


@pytest.mark.parametrize("options", [{}, {"cluster_tolerance": "1e-25"}])
def test_large_root_is_merged_at_working_resolution(options):
    result = _scan("(x/1e21)**2-2", "0", "3e21", 40, **options)
    root, = result.roots
    with precision_guard(80):
        assert abs(root.value - mp.sqrt(2) * mp.mpf("1e21")) < mp.mpf("1e-16")
    assert result.details["scan_root_evidence"]["0"]["merged_candidates"] == 2


def test_large_root_duplicate_does_not_use_up_max_roots():
    result = _scan("((x/1e21)**2-2)*(x/1e21-2.5)", "0", "3e21", 40, max_roots=2)
    first, second = result.roots
    with precision_guard(80):
        assert abs(first.value - mp.sqrt(2) * mp.mpf("1e21")) < mp.mpf("1e-16")
        assert abs(second.value - mp.mpf("2.5e21")) < mp.mpf("1e-16")


@pytest.mark.parametrize(("precision", "base", "gap"), [(16, 10**15, 10), (40, 10**21, 1)])
def test_default_and_explicit_tolerance_keep_distinct_exact_roots_off_boundary(precision, base, gap):
    args = (f"(x-{base})*(x-{base + gap})", str(base - 1), str(base + gap + 1), precision)
    default = _scan(*args, sample_count=gap + 2)
    explicit = _scan(*args, sample_count=gap + 2, cluster_tolerance="1e-25")
    for result in (default, explicit):
        assert [root.value for root in result.roots] == [base, base + gap]
        for index in ("0", "1"):
            assert "boundary" not in result.details["root_classification_tags"][index]


def _inject_stale_bracket_root(monkeypatch):
    def fake_refine(system, unknown_name, lower, upper, precision, evidence, *args, **kwargs):
        with precision_guard(max(16, precision)):
            return mp.mpf(residuals.solve_normalized_anderson(
                lambda v: system.evaluate({unknown_name: v}), (lower, upper),
            ))

    monkeypatch.setattr(solver, "_refine_scalar_bracket", fake_refine)


def test_valid_minimum_beats_bracket_that_fails_its_residual_check(monkeypatch):
    _inject_stale_bracket_root(monkeypatch)
    result = _scan("1e6*(x**2-33)", "5", "6", 17, sample_count=2)
    root, = result.roots
    with precision_guard(57):
        assert abs(root.value - mp.sqrt(33)) < mp.mpf("1e-16")
    assert result.residual_norm == 0
    evidence = result.details["scan_root_evidence"]["0"]
    assert evidence["kind"] == "local_minimum"
    assert evidence["merged_candidates"] == 2


def test_failed_bracket_without_valid_minimum_keeps_bilingual_residual_error(monkeypatch):
    _inject_stale_bracket_root(monkeypatch)
    with pytest.raises(ValueError) as error:
        _scan("1e6*(x**2-33)", "5", "5.8", 17, sample_count=2)
    chinese, english = str(error.value).split(" / ")
    for message in (chinese, english):
        assert "e-10" in message and "1.0e-12" in message
    assert "残差" in chinese and "容差" in chinese
    assert "residual" in english and "tolerance" in english


@pytest.mark.parametrize("with_endpoint", [True, False])
def test_high_precision_double_root_survives_exhausted_budget(with_endpoint):
    equation = "(x-0.3)**2" + ("*(x-1)" if with_endpoint else "")
    result = _scan(equation, "0", "1", 2500, sample_count=4)
    assert result.details["solver_status"] == "refinement_incomplete"
    assert len(result.roots) == 1 + with_endpoint
    # A double root can lose half the digits. Check the coordinate at p/2 digits.
    with precision_guard(2540):
        assert abs(result.roots[0].value - mp.mpf("0.3")) <= mp.mpf("1e-1250")
    evidence = result.details["scan_root_evidence"]
    assert evidence["0"]["kind"] == "local_minimum"
    assert evidence["0"]["refinement_incomplete"] is True
    if with_endpoint:
        assert result.roots[1].value == 1
        assert evidence["1"]["kind"] == "exact_sample"
        assert "refinement_incomplete" not in evidence["1"]
    warning, = result.warnings
    chinese, english = warning.split(" / ")
    assert "精化" in chinese and "预算" in chinese
    assert "refinement" in english and "budget" in english


def test_incomplete_minimum_uses_best_point_and_yields_to_valid_bracket(monkeypatch):
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    # One contraction on [0, 0.5] samples 0.309..., closer to 0.3 than the final midpoint.
    double = _scan("(x-0.3)**2", "0", "1", 40, sample_count=4, residual_tolerance="1e-4")
    simple = _scan("x-0.3", "0", "1", 40, sample_count=4,
                   residual_tolerance="0.01", cluster_tolerance="0.02")
    with precision_guard(80):
        assert abs(double.roots[0].value - mp.mpf("0.3")) < mp.mpf("0.01")
        assert abs(simple.roots[0].value - mp.mpf("0.3")) < mp.mpf("1e-37")
    evidence = simple.details["scan_root_evidence"]["0"]
    assert evidence["kind"] == "bracketed_sign_change"
    assert evidence["merged_candidates"] == 2
    assert "refinement_incomplete" not in evidence


def test_exhausted_minima_without_any_root_explain_both_intervals(monkeypatch):
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    with pytest.raises(ValueError) as error:
        _scan("((x-0.2)*(x-0.8))**2", "0", "1", 40, sample_count=4)
    chinese, english = str(error.value).split(" / ")
    assert "预算" in chinese and "未能确认" in chinese
    assert "budget" in english and "minimum" in english
    for message in (chinese, english):
        assert "[0.0, 0.5]" in message and "[0.5, 1.0]" in message


def test_exhaustion_and_failed_bracket_report_both_diagnostics(monkeypatch):
    _inject_stale_bracket_root(monkeypatch)
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    with pytest.raises(ValueError) as error:
        _scan("1e6*(x**2-33)", "5", "6", 17, sample_count=2)
    chinese, english = str(error.value).split(" / ")
    for message in (chinese, english):
        assert "5.551115" in message and "1.0e-12" in message
    assert "预算" in chinese and "未能确认" in chinese
    assert "budget" in english and "minimum" in english


@pytest.mark.parametrize(("equation", "roots"), [("x**2-2", 1), ("(x-1)*(x-2)", 2)])
def test_exhausted_minimum_beside_precise_bracket_root_adds_no_warning(equation, roots):
    # Above about 2090 digits the minimum next to every simple root exhausts its budget.
    # The reported bracketed root is precise, so the scan is not incomplete.
    result = _scan(equation, "0", "3", 2500, sample_count=20)
    assert len(result.roots) == roots
    assert not result.warnings
    assert result.details["solver_status"] != "refinement_incomplete"
    assert all("refinement_incomplete" not in item for item in result.details["scan_root_evidence"].values())


def test_rejected_minimum_beside_valid_bracket_root_adds_no_warning(monkeypatch):
    monkeypatch.setattr(solver, "golden_section_iteration_count", lambda width, scale: 1)
    result = _scan("x**2-2", "0", "3", 40, sample_count=20)
    assert len(result.roots) == 1
    assert not result.warnings
