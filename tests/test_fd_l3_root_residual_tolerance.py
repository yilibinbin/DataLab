"""L3-3 (NUM-ROOT-002): the non-scan residual tolerance must scale with precision."""

from __future__ import annotations

import math

import mpmath as mp
import pytest

import root_solving.solver as solver_module
from root_solving.expression import build_root_expression_system
from root_solving.models import RootProblem, RootUnknown
from root_solving.solver import _residual_tolerance, _validate_candidate, solve_root_problem


def _system(equation: str, constants: dict[str, str] | None = None, precision: int = 80):
    problem = RootProblem(
        equations=(equation,),
        unknowns=(RootUnknown("x", initial="1"),),
        constants=constants or {},
        mode="scalar",
        precision=precision,
    )
    return build_root_expression_system(problem)


@pytest.mark.parametrize(("constant", "target"), [("2", "2"), ("1e6", "1e6")])
def test_high_precision_candidate_with_relative_residual_1e_minus_15_is_rejected(constant: str, target: str) -> None:
    system = _system("x - C", {"C": constant})
    with mp.workdps(80):
        candidate = mp.mpf(target) * (1 + mp.mpf("1e-15"))

    with pytest.raises(ValueError, match="residual exceeded tolerance"):
        _validate_candidate(system, (candidate,), "scalar", 80)


def test_high_precision_accurate_candidate_is_still_accepted() -> None:
    system = _system("x^2 - 2")
    with mp.workdps(80):
        candidate = mp.sqrt(mp.mpf("2"))

    _validate_candidate(system, (candidate,), "scalar", 80)


def test_residual_rejection_message_is_bilingual() -> None:
    system = _system("x - 1")
    with pytest.raises(ValueError) as exc_info:
        _validate_candidate(system, (mp.mpf("1.1"),), "scalar", 80)
    message = str(exc_info.value)
    assert " / " in message
    assert "残差" in message
    assert "residual" in message


def test_high_precision_tolerance_scales_with_requested_digits() -> None:
    system = _system("x - 2")

    tolerance_80 = _residual_tolerance(system, 80)
    tolerance_200 = _residual_tolerance(system, 200)

    assert tolerance_80 < mp.mpf("1e-35")
    assert tolerance_200 < mp.mpf("1e-95")


def test_precision_16_tolerance_is_unchanged() -> None:
    system = _system("x - C", {"C": "1e12"}, precision=16)

    with mp.workdps(16):
        legacy = mp.mpf(str(max(1e-10, 100 * math.sqrt(float(mp.eps))))) * mp.mpf("1e12")
    tolerance = _residual_tolerance(system, 16)

    with mp.workdps(30):
        assert abs(tolerance - legacy) <= legacy * mp.mpf("1e-12")


def test_high_precision_solver_rejects_imprecise_mpmath_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    real_findroot = solver_module.mp.findroot

    def imprecise_findroot(*args: object, **kwargs: object) -> object:
        root = real_findroot(*args, **kwargs)
        return root * (1 + mp.mpf("1e-15"))

    monkeypatch.setattr(solver_module.mp, "findroot", imprecise_findroot)

    with pytest.raises(ValueError, match="residual exceeded tolerance"):
        solve_root_problem(
            RootProblem(
                equations=("x^2 - 2",),
                unknowns=(RootUnknown("x", initial="1.5"),),
                mode="scalar",
                precision=80,
            )
        )
