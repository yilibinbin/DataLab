"""L3-2 (P1-1): declared lower/upper bounds must be enforced on every root path."""

from __future__ import annotations

import mpmath as mp
import pytest

from root_solving.models import RootProblem, RootScanConfig, RootUnknown
from root_solving.solver import solve_root_problem


def _assert_bilingual(message: str, *fragments: str) -> None:
    assert " / " in message
    zh, en = message.split(" / ", 1)
    for fragment in fragments:
        assert fragment in zh
        assert fragment in en


@pytest.mark.parametrize("precision", [16, 80])
def test_scalar_bounds_without_root_inside_do_not_return_outside_root(precision: int) -> None:
    problem = RootProblem(
        equations=("(x-2)*(x-3)",),
        unknowns=(RootUnknown("x", initial="0.5", lower="0", upper="1"),),
        precision=precision,
    )

    with pytest.raises(ValueError) as exc_info:
        solve_root_problem(problem)

    _assert_bilingual(str(exc_info.value), "x")


@pytest.mark.parametrize("precision", [16, 80])
def test_scalar_bounds_with_sign_change_return_inside_root(precision: int) -> None:
    result = solve_root_problem(
        RootProblem(
            equations=("(x-2)*(x-3)",),
            unknowns=(RootUnknown("x", initial="0.5", lower="1.5", upper="2.5"),),
            precision=precision,
        )
    )

    assert result.details["solver_status"] == "converged"
    with mp.workdps(precision):
        assert mp.almosteq(result.roots[0].value, mp.mpf("2"), abs_eps=mp.mpf(10) ** (-(precision - 4)))


def test_high_precision_bracketed_scalar_uses_interval_preserving_solver() -> None:
    # A secant step from the bracket end points overshoots on this steep, saturating
    # function; a bracketing solver must stay inside [-1, 1].
    result = solve_root_problem(
        RootProblem(
            equations=("Tanh[50*(x-0.1234)]",),
            unknowns=(RootUnknown("x", lower="-1", upper="1"),),
            mode="scalar",
            precision=80,
        )
    )

    with mp.workdps(80):
        assert abs(result.roots[0].value - mp.mpf("0.1234")) < mp.mpf("1e-70")


@pytest.mark.parametrize("precision", [16, 80])
def test_one_sided_lower_bound_rejects_outside_root(precision: int) -> None:
    problem = RootProblem(
        equations=("x^2 - 4",),
        unknowns=(RootUnknown("x", initial="-1", lower="0"),),
        mode="scalar",
        precision=precision,
    )

    with pytest.raises(ValueError) as exc_info:
        solve_root_problem(problem)

    _assert_bilingual(str(exc_info.value), "x")


@pytest.mark.parametrize("precision", [16, 80])
def test_system_mode_rejects_out_of_bounds_candidate(precision: int) -> None:
    problem = RootProblem(
        equations=("x - 2", "y - 1"),
        unknowns=(
            RootUnknown("x", initial="0.5", lower="0", upper="1"),
            RootUnknown("y", initial="1"),
        ),
        mode="system",
        precision=precision,
    )

    with pytest.raises(ValueError) as exc_info:
        solve_root_problem(problem)

    _assert_bilingual(str(exc_info.value), "x")


@pytest.mark.parametrize("precision", [16, 80])
def test_system_mode_accepts_in_bounds_candidate(precision: int) -> None:
    result = solve_root_problem(
        RootProblem(
            equations=("x - 2", "y - 1"),
            unknowns=(
                RootUnknown("x", initial="1.5", lower="1", upper="3"),
                RootUnknown("y", initial="1"),
            ),
            mode="system",
            precision=precision,
        )
    )

    values = {root.name: root.value for root in result.roots}
    assert mp.almosteq(values["x"], mp.mpf("2"))
    assert mp.almosteq(values["y"], mp.mpf("1"))


def test_high_precision_scan_bracket_refinement_stays_inside_bracket() -> None:
    result = solve_root_problem(
        RootProblem(
            equations=("Tanh[50*(x-0.1234)]",),
            unknowns=(RootUnknown("x", lower="-1", upper="1"),),
            mode="scan_multiple",
            precision=80,
            scan_config=RootScanConfig(sample_count=2),
        )
    )

    assert len(result.roots) == 1
    with mp.workdps(80):
        assert abs(result.roots[0].value - mp.mpf("0.1234")) < mp.mpf("1e-70")


def test_core_batch_row_reports_not_converged_for_bounds_without_root() -> None:
    from datalab_core.results import ResultStatus
    from datalab_core.root_solving import build_root_solving_request, root_batch_payload_to_result, run_root_solving

    request = build_root_solving_request(
        equations=("(x-2)*(x-3)",),
        unknown_rows=({"name": "x", "initial": "0.5", "lower": "0", "upper": "1"},),
        mode="scalar",
        precision_digits=80,
        request_id="fd-l3-root-bounds",
    )

    envelope = run_root_solving(request)

    assert envelope.status is ResultStatus.SUCCEEDED
    batch = root_batch_payload_to_result(envelope.payload["batch"])
    assert batch.rows[0].result is None
    assert batch.rows[0].failure is not None
    _assert_bilingual(batch.rows[0].failure, "x")


@pytest.mark.parametrize("precision", [16, 80])
def test_scan_multiple_without_candidates_reports_bilingual_domain_error(precision: int) -> None:
    with pytest.raises(ValueError) as exc_info:
        solve_root_problem(
            RootProblem(
                equations=("(x-2)*(x-3)",),
                unknowns=(RootUnknown("x", lower="0", upper="1"),),
                mode="scan_multiple",
                precision=precision,
                scan_config=RootScanConfig(sample_count=25),
            )
        )
    message = str(exc_info.value)
    assert " / " in message
    zh, en = message.split(" / ", 1)
    assert "未找到" in zh
    assert "no roots" in en
