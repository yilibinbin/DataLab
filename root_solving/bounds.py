"""Declared lower/upper bound enforcement shared by every root-solving path."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from mpmath import mp

from root_solving.models import RootMode, RootUnknown
from shared.bilingual import _dual_msg
from shared.precision import MAX_MPMATH_DPS, MIN_MPMATH_DPS, precision_guard

__all__ = ["brackets_sign_change", "validate_candidate_bounds"]


def validate_candidate_bounds(
    unknowns: Sequence[RootUnknown],
    values: Sequence[mp.mpf | mp.mpc | complex],
    mode: RootMode,
    precision: int,
) -> None:
    """Reject any candidate component outside its declared lower/upper bounds."""

    # Polynomial mode intentionally returns every (possibly complex) root.
    if mode == "polynomial" or not unknowns:
        return
    pairs = [(unknowns[0], value) for value in values] if mode == "scan_multiple" else list(zip(unknowns, values))
    with precision_guard(precision, clamp_min=MIN_MPMATH_DPS, clamp_max=MAX_MPMATH_DPS):
        for unknown, value in pairs:
            if not unknown.lower and not unknown.upper:
                continue
            numeric = mp.mpc(value)
            inside = numeric.imag == 0
            lower = _finite_bound(unknown.lower, "lower bound") if unknown.lower else None
            upper = _finite_bound(unknown.upper, "upper bound") if unknown.upper else None
            interval_width = abs(upper - lower) if lower is not None and upper is not None else mp.mpf("0")
            if inside and unknown.lower:
                assert lower is not None
                inside = numeric.real >= lower - _bound_slack(lower, interval_width)
            if inside and unknown.upper:
                assert upper is not None
                inside = numeric.real <= upper + _bound_slack(upper, interval_width)
            if not inside:
                digits = max(1, min(int(precision), 20))
                value_text = mp.nstr(numeric if numeric.imag else numeric.real, digits)
                interval = f"[{unknown.lower or '-inf'}, {unknown.upper or '+inf'}]"
                raise ValueError(
                    _dual_msg(
                        f"求解未收敛：候选根 {unknown.name} = {value_text} 超出声明区间 {interval}，区间内未找到根。",
                        f"Solver did not converge: candidate root {unknown.name} = {value_text} lies outside "
                        f"the declared bounds {interval}; no root was found inside the bounds.",
                    )
                )


def brackets_sign_change(function: Callable[[mp.mpf], mp.mpf], lower: mp.mpf, upper: mp.mpf) -> bool:
    """Return True when ``function`` changes sign (or vanishes) on ``[lower, upper]``."""

    try:
        f_lower = function(lower)
        f_upper = function(upper)
    except Exception:  # noqa: BLE001
        return False
    if not (mp.isfinite(f_lower) and mp.isfinite(f_upper)):
        return False
    return bool(f_lower * f_upper <= 0)


def _bound_slack(bound: mp.mpf, interval_width: mp.mpf) -> mp.mpf:
    scale = max(abs(bound), abs(interval_width))
    if scale == 0:
        scale = mp.eps
    return mp.eps * 2**10 * scale


def _finite_bound(value: str, label: str) -> mp.mpf:
    numeric = mp.mpf(value)
    if not mp.isfinite(numeric):
        raise ValueError(_dual_msg(f"{label} 必须为有限值。", f"{label} must be finite."))
    return numeric
