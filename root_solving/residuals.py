from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from operator import attrgetter
from typing import cast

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


def bisect_scan_bracket(
    function: Callable[[mp.mpf], mp.mpf], left: mp.mpf, right: mp.mpf, evidence: dict[str, object],
) -> mp.mpf:
    """Bisect a sampled sign change, leaving its original evidence endpoints intact."""
    width = right - left
    scale = max(abs(left), abs(right), width)
    budget = min(10_000, int(mp.ceil(mp.log(width / (mp.eps * scale), 2))) + 2)
    negative_left = function(left) < 0
    for _ in range(budget):
        if right - left <= mp.eps * max(abs(left), abs(right), right - left):
            break
        midpoint = (left + right) / 2
        value = function(midpoint)
        if value == 0:
            return midpoint
        if (value < 0) == negative_left:
            left = midpoint
        else:
            right = midpoint
    if right - left > mp.eps * max(abs(left), abs(right), right - left):
        evidence["refinement_incomplete"] = True
        evidence["final_width"] = right - left
    return (left + right) / 2


def scan_refinement_warning(
    left: mp.mpf, right: mp.mpf, index: int, *, valid: bool, bracket: bool = False,
) -> str:
    scale, width = max(abs(left), abs(right)), right - left
    digits = min(40, max(12, int(mp.ceil(mp.log10(scale / width))) + 3)) if scale and width else 12
    interval = f"[{mp.nstr(left, digits)}, {mp.nstr(right, digits)}]"
    zh = "残差满足容差" if valid else "残差超限，未能确认有根"
    en = "The residual meets tolerance." if valid else "The residual exceeds tolerance. The root is unconfirmed."
    method_zh, method_en = ("二分", "bisection") if bracket else ("极小值", "minimum")
    warning = _dual_msg(
        f"第 {index} 个采样区间 {interval} 的{method_zh}精化预算已用尽，{zh}。",
        f"The {method_en} refinement budget was exhausted in sample interval {index} {interval}. {en}",
    )
    if len(warning) <= 300:
        return warning
    # Keep both locales within 300 characters, even at the largest sample index.
    zh = "残差合格" if valid else "未能确认有根"
    en = "refinement budget exhausted. Residual OK" if valid else f"{method_en} unconfirmed (budget exhausted)"
    return _dual_msg(
        f"第 {index} 个采样区间 {interval if len(interval) <= 200 else ''} 精化预算耗尽，{zh}。",
        f"In sample interval {index} {interval if len(interval) <= 100 else ''} {en}.",
    )


def _within_absolute_tolerance(a: mp.mpf, b: mp.mpf, tolerance: mp.mpf) -> bool:
    return bool(abs(a - b) <= tolerance)


def scan_refinement_warnings(
    roots: Sequence[ScanRootCandidate],
    incomplete: Sequence[tuple[ScanRootCandidate, bool]],
    valid_candidates: Iterable[ScanRootCandidate],
    tolerance: mp.mpf,
) -> list[str]:
    """Warn for reported representatives and for uncorroborated rejected minima."""
    if not incomplete:
        return []
    reported = {(root.evidence.get("kind"), root.evidence.get("sample_index")) for root in roots}
    if any(not valid for _, valid in incomplete):
        by_value = attrgetter("value")
        ordered = sorted(valid_candidates, key=by_value)

    warnings: list[str] = []
    for candidate, valid in incomplete:
        evidence = candidate.evidence
        index = cast(int, evidence["sample_index"])
        bracket = evidence.get("kind") == "bracketed_sign_change"
        if valid or bracket:
            if (evidence["kind"], index) not in reported:
                continue
        else:
            minimum = candidate
            i = bisect_left(ordered, minimum.value, key=by_value)
            if any(_within_absolute_tolerance(c.value, minimum.value, tolerance)
                   for c in ordered[max(0, i - 1):i + 1]):
                continue
            # Rounded grid spacings can differ by an ulp at large offsets.
            left, right = minimum.interval
            width = right - left
            slack = 4 * mp.eps * max(abs(left), abs(right), 1)
            start = bisect_left(ordered, left - 2 * width - slack, key=by_value)
            stop = bisect_right(ordered, right + 2 * width + slack, key=by_value)
            if any(minimum.same_root(ordered[j], tolerance) for j in range(start, stop)):
                continue
        warnings.append(scan_refinement_warning(evidence["left"], evidence["right"], index, valid=valid, bracket=bracket))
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

    @property
    def radius(self) -> mp.mpf:
        """Coordinate uncertainty at scan precision, including the refinement width."""
        if self.evidence.get("kind") == "exact_sample":
            return mp.zero
        resolution = 4 * mp.eps * abs(self.value)
        width = self.evidence.get("final_width", mp.zero)
        if self.evidence.get("refinement_incomplete"):
            return width + resolution
        return max(width, resolution)

    @property
    def interval(self) -> tuple[mp.mpf, mp.mpf]:
        """Open evidence span, or a singleton for an exact sample. Missing evidence is unrestricted."""
        if self.evidence.get("kind") == "exact_sample":
            if "sample" in self.evidence:
                sample = self.evidence["sample"]
                return sample, sample
        elif "left" in self.evidence and "right" in self.evidence:
            return self.evidence["left"], self.evidence["right"]
        return -mp.inf, mp.inf

    def same_root(self, other: ScanRootCandidate, tolerance: mp.mpf) -> bool:
        distance = abs(self.value - other.value)
        if distance <= tolerance:
            return True
        if "local_minimum" not in (self.evidence.get("kind"), other.evidence.get("kind")):
            return False
        left, right = self.interval
        other_left, other_right = other.interval
        return bool(left < other_right and other_left < right and distance <= self.radius + other.radius)


def deduplicate_scan_root_candidates(
    values: Sequence[ScanRootCandidate],
    *,
    tolerance: mp.mpf,
    is_valid: Callable[[ScanRootCandidate], bool] | None = None,
) -> tuple[ScanRootCandidate, ...]:
    roots: list[ScanRootCandidate] = []
    # Equal coordinates need a deterministic anchor even when their radii differ.
    def sort_key(index: int) -> tuple[mp.mpf, int, mp.mpf, tuple[mp.mpf, mp.mpf]]:
        c = values[index]
        return c.value, -scan_evidence_priority(c.evidence), c.radius, c.interval

    order = sorted(range(len(values)), key=sort_key)
    anchor = first_confirmed = None
    pending, min_right = 0, mp.inf
    for i, index in enumerate(order):
        candidate = values[index]
        # Only earlier members beyond absolute tolerance must overlap this interval.
        # Their values lie to its left, so just the smallest right endpoint matters.
        while pending < i and candidate.value - values[order[pending]].value > tolerance:
            min_right = min(min_right, values[order[pending]].interval[1])
            pending += 1
        confirmed = candidate.evidence.get("kind") in ("exact_sample", "bracketed_sign_change")
        # Each candidate belongs to exactly one cluster. Its first confirmed member
        # bounds all pairwise distances between confirmed members by tolerance.
        start_cluster = (
            anchor is None or not anchor.same_root(candidate, tolerance)
            or candidate.interval[0] >= min_right
            or (confirmed and first_confirmed is not None and candidate.value - first_confirmed.value > tolerance)
        )
        # If the whole cluster fails, keep its strongest evidence for final diagnostics.
        # Preserve the original stable value order for representative ties.
        rank = (is_valid is None or is_valid(candidate), scan_evidence_priority(candidate.evidence),
                -candidate.value, -index)
        if start_cluster:
            anchor = candidate
            first_confirmed = candidate if confirmed else None
            pending, min_right = i, mp.inf
            roots.append(candidate)
            best_rank = rank
            continue
        if confirmed and first_confirmed is None:
            first_confirmed = candidate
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
