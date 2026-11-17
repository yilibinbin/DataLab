from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from mpmath import mp

from shared.bilingual import _dual_msg


def golden_section_iteration_count(
    width: mp.mpf,
    scale: mp.mpf,
    *,
    maximum: int = 10_000,
) -> int | None:
    """Budget geometric contraction, with a bounded cost for extreme precision."""
    target_width = mp.eps * scale
    if width <= target_width:
        return 0
    required = int(mp.ceil(mp.log(width / target_width) / mp.log(1 / ((mp.sqrt(5) - 1) / 2)))) + 2
    return required if required <= maximum else None


def scan_evidence_priority(evidence: Mapping[str, object]) -> int:
    return {"exact_sample": 3, "bracketed_sign_change": 2, "local_minimum": 1}.get(str(evidence.get("kind")), 0)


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


def validate_scan_residuals(residuals: Sequence[mp.mpf], tolerances: Sequence[mp.mpf]) -> None:
    if len(residuals) != len(tolerances):
        raise ValueError(_dual_msg("扫描候选残差与容差数量不一致。", "Scan residual and tolerance counts differ."))
    for index, (residual, tolerance) in enumerate(zip(residuals, tolerances, strict=True)):
        if not scan_candidate_is_valid(residual, tolerance):
            raise ValueError(_dual_msg(
                f"扫描候选 {index} 的残差超过容差：残差={residual}；容差={tolerance}。",
                f"Scan candidate {index} residual exceeded tolerance. residual={residual}; tolerance={tolerance}",
            ))
