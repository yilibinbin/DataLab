"""R6: scan evidence, independent analytic roots and cluster invariants."""
import random
from itertools import combinations, permutations

import pytest
from mpmath import mp

from root_solving import residuals, solver
from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from root_solving.residuals import ScanRootCandidate, deduplicate_scan_root_candidates
from shared.precision import precision_guard


def _scan(equation, lo, hi, p, **options):
    return solver.solve_root_problem(RootProblem(
        equations=(equation,), unknowns=(RootUnknown("x", lower=str(lo), upper=str(hi)),),
        mode="scan_multiple", precision=p, scan_config=RootScanConfig(**options),
    ))


def test_minimum_anchor_cannot_bridge_two_brackets():
    with precision_guard(30):
        candidates = [
            ScanRootCandidate(mp.mpf("0.9"), evidence={"kind": "local_minimum", "final_width": mp.mpf("0.3")}),
            ScanRootCandidate(mp.mpf(1), evidence={"kind": "bracketed_sign_change"}),
            ScanRootCandidate(mp.mpf("1.2"), evidence={"kind": "bracketed_sign_change"}),
        ]
        for order in permutations(candidates):
            first, second = deduplicate_scan_root_candidates(order, tolerance=mp.mpf("1e-12"))
            assert first.value == 1 and first.merged_candidates == 2
            assert second == candidates[2]


def test_wide_minimum_preserves_both_sign_changes():
    result = _scan("(Abs(x)-1)/1e20", "-5.1e21", "5.1e21", 20, sample_count=2, cluster_tolerance="0.05")
    negative, positive = result.roots
    with precision_guard(60):
        assert abs(negative.value + 1) <= mp.mpf("1e-17")
        assert abs(positive.value - 1) <= mp.mpf("1e-17")
    assert result.details["solver_status"] == "converged" and not result.warnings


def test_disjoint_evidence_keeps_nearby_roots_at_large_offset():
    # At p=40 these roots are only 2–3 resolution units apart. The evidence
    # intervals distinguish the minimum from the exact samples despite its radius.
    base = 26 * 10**38
    result = _scan("(x-(2.6e39+0.0625))**2*(x-(2.6e39+0.15625))*(x-(2.6e39+0.21875))",
                   base, f"{base}.5", 40, sample_count=12, residual_tolerance="1e-2")
    with precision_guard(80):
        assert [r.value - base for r in result.roots] == list(map(mp.mpf, ("0.0625", "0.15625", "0.21875")))
    assert [item["kind"] for item in result.details["scan_root_evidence"].values()] == [
        "local_minimum", "exact_sample", "exact_sample",
    ]
    assert result.details["solver_status"] == "converged" and not result.warnings


def test_original_midpoint_outside_final_interval_merges_with_actual_root():
    result = _scan("(x-(0.5+1e-1500))*((x-0.8)**2+1e-1000)", 0, 1, 2500,
                   sample_count=2, cluster_tolerance="1e-1600")
    root, = result.roots
    with precision_guard(2540):
        assert abs(root.value - (mp.mpf("0.5") + mp.mpf("1e-1500"))) <= mp.mpf("1e-2497")
    evidence = result.details["scan_root_evidence"]["0"]
    assert evidence["kind"] == "bracketed_sign_change" and evidence["merged_candidates"] == 2
    assert result.details["solver_status"] == "converged" and not result.warnings


@pytest.mark.parametrize(("equation", "lo", "hi", "options", "reference"), [
    ("x-100", -9999900, 10000100, {}, [("100", 1)]),
    ("(x-100)*((x-100)**2-9e10)/9e10", -199900, 400100, {"sample_count": 6, "max_roots": 2},
     [("100", 1), ("300100", 1)]),
    ("(x-0.3)**2*(x-0.8)", 0, 1, {"sample_count": 20}, [("0.3", 2), ("0.8", 1)]),
    ("(x-0.3)**3*(x-0.8)", 0, 1, {"sample_count": 20}, [("0.3", 3), ("0.8", 1)]),
    ("(x-0.31)*(x-0.8)", 0, 1, {"sample_count": 20, "residual_tolerance": "1e-4"},
     [("0.31", 1), ("0.8", 1)]),
])
def test_scipy_minimum_does_not_duplicate_or_displace_roots(equation, lo, hi, options, reference):
    result = _scan(equation, lo, hi, 16, **options)
    assert len(result.roots) == len(reference)
    with precision_guard(56):
        for actual, (value, power) in zip(result.roots, reference, strict=True):
            root = mp.mpf(value)
            assert abs(actual.value - root) <= mp.power(10, -(16 // power - 3)) * max(1, abs(root))
    assert result.details["solver_status"] == "converged" and not result.warnings
    assert all("final_width" not in item and "radius" not in item
               for item in result.details["scan_root_evidence"].values())


@pytest.mark.parametrize("kind", ["exact_sample", "bracketed_sign_change", "local_minimum"])
def test_radius_path_needs_closed_interval_overlap_but_absolute_tolerance_does_not(kind):
    minimum = ScanRootCandidate(mp.zero, evidence={"kind": "local_minimum", "left": -1, "right": 1, "final_width": 3})
    for left in (1, 2):
        evidence = {"sample": left} if kind == "exact_sample" else {"left": left, "right": left + 1}
        other = ScanRootCandidate(mp.mpf(left), evidence={"kind": kind, **evidence})
        for a, b in permutations((minimum, other)):
            assert a.same_root(b, mp.zero) == (left == 1)
            assert a.same_root(b, mp.mpf(2))


def test_disjoint_members_cannot_join_even_when_both_intersect_anchor():
    anchor = ScanRootCandidate(mp.zero, evidence={"kind": "local_minimum", "left": 0, "right": 3, "final_width": 3})
    middle = ScanRootCandidate(mp.one, evidence={"kind": "local_minimum", "left": 0, "right": 1})
    last = ScanRootCandidate(mp.mpf(2), evidence={"kind": "exact_sample", "sample": 2})
    first, second = deduplicate_scan_root_candidates([anchor, middle, last], tolerance=mp.zero)
    assert first.merged_candidates == 2 and second == last


def test_equal_coordinates_do_not_make_anchor_depend_on_input_order():
    narrow = ScanRootCandidate(mp.zero, evidence={"kind": "local_minimum", "left": -1, "right": 1})
    wide = ScanRootCandidate(mp.zero, evidence={"kind": "local_minimum", "left": -1, "right": 1, "final_width": 1})
    last = ScanRootCandidate(mp.one, evidence={"kind": "exact_sample", "sample": 1})
    results = {
        tuple(c.value for c in deduplicate_scan_root_candidates(order, tolerance=mp.zero))
        for order in permutations((narrow, wide, last))
    }
    assert len(results) == 1
    for order in ((wide, narrow), (narrow, wide)):
        root, = deduplicate_scan_root_candidates(order, tolerance=mp.zero)
        assert root.evidence == order[0].evidence


def test_rejected_minimum_needs_overlapping_corroboration_beyond_nearest():
    minimum = ScanRootCandidate(mp.zero, evidence={
        "kind": "local_minimum", "left": -1, "right": 1, "sample_index": 2,
        "refinement_incomplete": True, "final_width": mp.mpf("0.25"),
    })
    near = ScanRootCandidate(mp.mpf("0.5"), evidence={"kind": "exact_sample", "sample": mp.mpf("0.5")})
    match = ScanRootCandidate(mp.mpf("1.5"), evidence={
        "kind": "local_minimum", "left": 1, "right": 3, "final_width": mp.mpf("1.5"),
    })
    far = ScanRootCandidate(mp.mpf(2), evidence={
        "kind": "local_minimum", "left": 2, "right": 4, "final_width": mp.mpf(3),
    })
    rejected = [(minimum, False)]
    assert len(residuals.scan_refinement_warnings([], rejected, [near, far], mp.zero)) == 1
    assert not residuals.scan_refinement_warnings([], rejected, [near, match, far], mp.zero)
    for value in (-4, 4):
        outside = ScanRootCandidate(mp.mpf(value), evidence={"kind": "exact_sample", "sample": value})
        assert not residuals.scan_refinement_warnings([], rejected, [outside], mp.mpf(4))


def test_random_clusters_conserve_members_and_respect_pairwise_evidence():
    rng = random.Random(6061218)
    with precision_guard(40):
        for case in range(2000):
            tol = mp.mpf(rng.choice([0, 1, 2, 4]))
            kinds = ["exact_sample", "bracketed_sign_change", "local_minimum", "local_minimum"]
            candidates, intervals = [], []
            x = mp.mpf(-20)
            for i in range(rng.randint(5, 15)):
                kind = kinds[i] if i < 4 else rng.choice(kinds)
                x += rng.randrange(6)
                left, right = x - rng.randrange(10), x + rng.randrange(10)
                evidence = {"kind": kind}
                if kind == "exact_sample":
                    left = right = evidence["sample"] = x
                else:
                    evidence.update(left=left, right=right)
                if kind == "local_minimum":
                    evidence.update(final_width=mp.mpf(rng.choice([0, 1, 3, 8, 100])), refinement_incomplete=bool(i % 2))
                candidates.append(ScanRootCandidate(x, frozenset({str(i)}), evidence))
                intervals.append((left, right))

            expected = None
            for order in (candidates, candidates[::-1], rng.sample(candidates, len(candidates))):
                roots = deduplicate_scan_root_candidates(order, tolerance=tol)
                assert sum(r.merged_candidates for r in roots) == len(candidates)
                # Unique tags expose actual membership without a second clustering implementation.
                assert sorted(int(t) for r in roots for t in r.tags) == list(range(len(candidates)))
                for root in roots:
                    members = sorted(map(int, root.tags))
                    assert len(members) == root.merged_candidates
                    for i, j in combinations(members, 2):
                        a, b = candidates[i], candidates[j]
                        if b.value - a.value > tol:
                            assert "local_minimum" in (a.evidence["kind"], b.evidence["kind"]), case
                            assert intervals[i][1] >= intervals[j][0], case
                    anchors = [i for i in members if candidates[i].value == candidates[members[0]].value]
                    for i in members:
                        a = candidates[i]
                        if a.evidence["kind"] == "local_minimum" and a.value - candidates[anchors[0]].value > tol:
                            assert any(
                                abs(a.value - candidates[j].value) <= a.radius + candidates[j].radius
                                and intervals[j][1] >= intervals[i][0] for j in anchors
                            ), case
                values = [r.value for r in roots]
                if expected is None:
                    expected = values
                assert values == expected, case
