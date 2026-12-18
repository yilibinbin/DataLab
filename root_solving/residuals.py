from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from mpmath import mp

from shared.bilingual import _dual_msg, _split_dual


def golden_section_iteration_count(
    width: mp.mpf,
    scale: mp.mpf,
    *,
    maximum: int = 10_000,
) -> int:
    """Budget geometric contraction, with a bounded cost for extreme precision."""
    target_width = mp.eps * scale
    if width <= target_width:
        return 0
    required = int(mp.ceil(mp.log(width / target_width) / mp.log(1 / ((mp.sqrt(5) - 1) / 2)))) + 2
    return min(required, maximum)


def scan_refinement_warning(left: mp.mpf, right: mp.mpf, *, valid: bool) -> str:
    interval = f"[{mp.nstr(left, 12)}, {mp.nstr(right, 12)}]"
    if valid:
        return _dual_msg(
            f"区间 {interval} 的极小值精化预算已用尽。候选残差满足容差，但精化未完成。",
            f"Minimum refinement budget exhausted in {interval}. The residual meets tolerance, "
            "but refinement is incomplete.",
        )
    return _dual_msg(
        f"区间 {interval} 的极小值精化预算已用尽。候选残差未满足容差，未能确认该处有根。",
        f"The minimum in {interval} could not be confirmed as a root. The refinement budget was exhausted "
        "and the residual failed the tolerance check.",
    )


def scan_refinement_warnings(
    roots: Sequence[ScanRootCandidate],
    incomplete: Sequence[tuple[Mapping[str, object], bool]],
    is_valid: Callable[[ScanRootCandidate], bool],
) -> list[str]:
    """Warn only where an unfinished minimum is reported, or leaves its interval without a valid root."""
    warnings: list[str] = []
    for evidence, valid in incomplete:
        left, right = mp.mpf(evidence["left"]), mp.mpf(evidence["right"])
        if valid:
            relevant = any(root.evidence is evidence for root in roots)
        else:
            relevant = not any(left <= root.value <= right and is_valid(root) for root in roots)
        if relevant:
            warnings.append(scan_refinement_warning(left, right, valid=valid))
    return warnings


def join_scan_diagnostics(messages: Sequence[str]) -> str:
    """Keep one locale separator when a failed scan cannot return its warnings."""
    pairs = [_split_dual(message) for message in messages]
    return _dual_msg(" ".join(zh for zh, _ in pairs), " ".join(en for _, en in pairs))


def scan_evidence_priority(evidence: Mapping[str, object]) -> int:
    return {"exact_sample": 3, "bracketed_sign_change": 2, "local_minimum": 1}.get(str(evidence.get("kind")), 0)


@dataclass(frozen=True)
class ScanRootCandidate:
    value: mp.mpf
    tags: frozenset[str] = field(default_factory=frozenset)
    evidence: Mapping[str, object] = field(default_factory=dict)
    merged_candidates: int = 1
    residual_tolerance: mp.mpf | None = None

    def tolerance(self, default: mp.mpf) -> mp.mpf:
        return default if self.residual_tolerance is None else self.residual_tolerance


def deduplicate_scan_root_candidates(
    values: Sequence[ScanRootCandidate],
    *,
    tolerance: mp.mpf,
    relative_tolerance: mp.mpf | None = None,
    is_valid: Callable[[ScanRootCandidate], bool] | None = None,
) -> tuple[ScanRootCandidate, ...]:
    if relative_tolerance is None:
        relative_tolerance = 64 * mp.eps
    roots: list[ScanRootCandidate] = []
    anchor = None
    for candidate in sorted(values, key=lambda item: item.value):
        # If the whole cluster fails, keep its strongest evidence for final diagnostics.
        rank = (is_valid is None or is_valid(candidate), scan_evidence_priority(candidate.evidence))
        x = candidate.value
        if anchor is None or abs(x - anchor) > max(tolerance, relative_tolerance * max(abs(anchor), abs(x))):
            anchor = x
            roots.append(candidate)
            best_rank = rank
            continue
        current = roots[-1]
        roots[-1] = replace(
            candidate if rank > best_rank else current,
            tags=current.tags | candidate.tags,
            merged_candidates=current.merged_candidates + candidate.merged_candidates,
        )
        best_rank = max(best_rank, rank)
    return tuple(roots)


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
