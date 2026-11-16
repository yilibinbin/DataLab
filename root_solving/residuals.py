from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from mpmath import mp


def solve_normalized_anderson(
    function: Callable[[mp.mpf], mp.mpf], guesses: Sequence[mp.mpf]
) -> mp.mpf:
    """Keep Anderson's stopping criteria independent of a constant function factor."""
    scale = max((abs(function(guess)) for guess in guesses), default=mp.mpf("0"))
    scale = scale if scale > 0 else mp.mpf("1")
    return mp.findroot(lambda value: function(value) / scale, guesses, solver="anderson", tol=100 * mp.eps)


def scan_candidate_tolerance(
    tolerance: mp.mpf,
    neighboring_residuals: Sequence[mp.mpf],
    nominal_inputs: Mapping[str, mp.mpf],
    *,
    configured_tolerance: bool,
) -> mp.mpf:
    if not configured_tolerance:
        function_scale = max((abs(value) for value in neighboring_residuals), default=mp.mpf("0"))
        input_scale = max((abs(value) for value in nominal_inputs.values()), default=mp.mpf("1"))
        if 0 < function_scale < max(mp.mpf("1"), input_scale):
            tolerance *= function_scale / max(mp.mpf("1"), input_scale)
    return tolerance


def scan_candidate_is_valid(
    residual: mp.mpf,
    tolerance: mp.mpf,
) -> bool:
    return bool(mp.isfinite(residual) and residual <= tolerance)


def scan_candidates_are_valid(residuals: Sequence[mp.mpf], tolerances: Sequence[mp.mpf]) -> bool:
    return len(residuals) == len(tolerances) and all(
        scan_candidate_is_valid(residual, tolerance)
        for residual, tolerance in zip(residuals, tolerances, strict=True)
    )
