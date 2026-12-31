from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
import importlib
import math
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


class BracketDiscontinuityError(ValueError):
    """Raised when a sampled sign change resolves to a pole or jump discontinuity."""


_POLE_MSG = (
    "二分残差未收敛，可能存在极点或间断。",
    "Bisection residual did not converge. Possible pole or discontinuity.",
)


def _float64_usable(values: Sequence[mp.mpf], tol: float) -> bool:
    if not (math.isfinite(tol) and tol > 1e-305):
        return False
    for value in values:
        if not mp.isfinite(value):
            return False
        if value != 0:
            as_float = abs(float(value))
            if not (0.0 < as_float < math.inf):
                return False
    return True


def _discontinuity_error(exc: Exception | None = None) -> BracketDiscontinuityError:
    if exc is not None:
        text = str(exc)
        if " / " in text:
            return BracketDiscontinuityError(text)
    return BracketDiscontinuityError(_dual_msg(*_POLE_MSG))


def _is_pole_or_discontinuity(
    function: Callable[[mp.mpf], mp.mpf],
    root: mp.mpf,
    left: mp.mpf,
    right: mp.mpf,
    root_value: mp.mpf,
    final_width: mp.mpf = mp.zero,
) -> bool:
    if not mp.isfinite(root_value):
        return True
    res = abs(root_value)
    if res == 0:
        return False
    margin = min(root - left, right - root)
    base_step = max(16 * mp.eps * max(abs(root), mp.zero), 4 * final_width)
    if base_step <= 0:
        base_step = 16 * mp.eps * (right - left)
    if margin <= 8 * base_step:
        # Too close to bracket edge (including 1-ULP brackets): cannot classify as pole.
        return False
    d1 = base_step
    d2 = min(64 * d1, margin / 2)
    if d2 <= 4 * d1:
        return False
    try:
        v1_lo, v1_hi = function(root - d1), function(root + d1)
        v2_lo, v2_hi = function(root - d2), function(root + d2)
    except Exception:
        return True
    if not all(mp.isfinite(v) for v in (v1_lo, v1_hi, v2_lo, v2_hi)):
        return True
    a1_lo, a1_hi = abs(v1_lo), abs(v1_hi)
    a2_lo, a2_hi = abs(v2_lo), abs(v2_hi)
    if min(a1_lo, a1_hi) > 2 * max(a2_lo, a2_hi) and res > max(a2_lo, a2_hi):
        return True
    if (v1_lo < 0) != (v1_hi < 0) and (v2_lo < 0) != (v2_hi < 0):
        outer_max = max(a2_lo, a2_hi)
        if outer_max > 0 and min(a1_lo, a1_hi) >= mp.mpf("0.8") * outer_max and res >= mp.mpf("0.8") * outer_max:
            return True
    return False


def brentq_scan_bracket(
    function: Callable[[mp.mpf], mp.mpf], lower: mp.mpf, upper: mp.mpf,
) -> mp.mpf:
    lo_f, hi_f = float(lower), float(upper)
    xtol = min(2e-12, 1e-12 * float(upper - lower))
    if not (math.isfinite(lo_f) and math.isfinite(hi_f) and lo_f < hi_f):
        return mp.nan
    try:
        end_vals = (function(lower), function(upper))
    except Exception:
        return mp.nan
    if not _float64_usable(end_vals, xtol):
        return mp.nan
    optimize = importlib.import_module("scipy.optimize")
    result = optimize.root_scalar(lambda x: float(function(mp.mpf(str(x)))),
                                  bracket=(lo_f, hi_f), method="brentq", xtol=xtol)
    return mp.mpf(str(result.root)) if result.converged else mp.nan


def bounded_scan_minimum(
    function: Callable[[mp.mpf], mp.mpf], lower: mp.mpf, upper: mp.mpf, evidence: dict[str, object],
) -> mp.mpf | None:
    width = upper - lower
    lo_f, hi_f = float(lower), float(upper)
    xatol = min(1e-5, 1e-5 * float(width))
    if not (math.isfinite(lo_f) and math.isfinite(hi_f) and lo_f < hi_f):
        return None
    try:
        probe_vals = (function(lower), function((lower + upper) / 2), function(upper))
    except Exception:
        return None
    if not _float64_usable(probe_vals, xatol / 3.0):
        return None

    def objective(value: float) -> float:
        try:
            return float(abs(function(mp.mpf(str(value)))))
        except Exception:
            return math.inf

    optimize = importlib.import_module("scipy.optimize")
    result = optimize.minimize_scalar(objective, bounds=(lo_f, hi_f), method="bounded", options={"xatol": xatol})
    if not getattr(result, "success", False):
        raise ValueError("SciPy scan minimum refinement did not converge.")
    minimum = mp.mpf(str(result.x))
    if not mp.isfinite(minimum):
        raise ValueError("SciPy scan minimum must be finite.")
    evidence["final_width"] = min(width, 2 * (math.sqrt(math.ulp(1.0)) * abs(minimum) + xatol))
    return minimum


def _remaining_sign_change(
    function: Callable[[mp.mpf], mp.mpf], left: mp.mpf, midpoint: mp.mpf, right: mp.mpf, negative_left: bool,
) -> tuple[mp.mpf, mp.mpf] | None:
    """An exact midpoint can be a tangent zero inside a separate sign change."""
    delta = 8 * mp.eps * max(abs(midpoint), right - left)
    limit = min(midpoint - left, right - midpoint) / 2
    while delta < limit:
        lo, hi = midpoint - delta, midpoint + delta
        lo_val, hi_val = function(lo), function(hi)
        if lo_val == 0 or hi_val == 0:
            delta *= 16
            continue
        if mp.isfinite(lo_val) and (lo_val < 0) != negative_left:
            return left, lo
        if mp.isfinite(hi_val) and (hi_val < 0) == negative_left:
            return hi, right
        break
    return None


def _eval_or_discontinuity(function: Callable[[mp.mpf], mp.mpf], point: mp.mpf) -> mp.mpf:
    try:
        value = function(point)
    except Exception as exc:
        raise _discontinuity_error(exc) from exc
    if not mp.isfinite(value):
        raise _discontinuity_error()
    return value


def bisect_scan_bracket(
    function: Callable[[mp.mpf], mp.mpf], left: mp.mpf, right: mp.mpf, evidence: dict[str, object],
    extra_exact_zeros: list[mp.mpf] | None = None,
) -> mp.mpf:
    """Bisect a sampled sign change, leaving its original evidence endpoints intact."""
    if not (mp.isfinite(left) and mp.isfinite(right) and left < right):
        raise ValueError(_dual_msg(
            "二分区间端点必须有限且递增。", "Bisection bracket endpoints must be finite and increasing.",
        ))
    left_value, right_value = function(left), function(right)
    if not (mp.isfinite(left_value) and mp.isfinite(right_value)):
        raise ValueError(_dual_msg(
            "二分区间两端的函数值必须有限且异号。", "Bisection bracket values must be finite and of opposite signs.",
        ))
    if left_value == 0:
        return left
    if right_value == 0:
        return right
    negative_left = left_value < 0
    if negative_left == (right_value < 0):
        raise ValueError(_dual_msg(
            "二分区间两端的函数值必须有限且异号。", "Bisection bracket values must be finite and of opposite signs.",
        ))
    orig_left, orig_right = left, right
    if left < 0 < right:
        zero_val = _eval_or_discontinuity(function, mp.zero)
        if zero_val == 0:
            remaining = _remaining_sign_change(function, left, mp.zero, right, negative_left)
            if remaining is None:
                return mp.zero
            if extra_exact_zeros is not None:
                extra_exact_zeros.append(mp.zero)
            left, right = remaining
        elif (zero_val < 0) == negative_left:
            left = mp.zero
        else:
            right = mp.zero
    for _ in range(10_000):
        if right - left <= mp.eps * max(abs(left), abs(right), right - left):
            break
        midpoint = (left + right) / 2
        if midpoint == left or midpoint == right:
            break
        value = _eval_or_discontinuity(function, midpoint)
        if value == 0:
            remaining = _remaining_sign_change(function, left, midpoint, right, negative_left)
            if remaining is None:
                return midpoint
            if extra_exact_zeros is not None:
                extra_exact_zeros.append(midpoint)
            left, right = remaining
            continue
        if (value < 0) == negative_left:
            left = midpoint
        else:
            right = midpoint
    midpoint = (left + right) / 2
    mid_val = _eval_or_discontinuity(function, midpoint)
    final_width = right - left
    if _is_pole_or_discontinuity(function, midpoint, orig_left, orig_right, mid_val, final_width):
        raise _discontinuity_error()
    if final_width > mp.eps * max(abs(left), abs(right), final_width):
        evidence["refinement_incomplete"] = True
        evidence["final_width"] = final_width
    return midpoint


def refine_scalar_bracket(
    function: Callable[[mp.mpf], mp.mpf],
    lower: mp.mpf,
    upper: mp.mpf,
    precision: int,
    evidence: dict[str, object],
    extra_exact_zeros: list[mp.mpf] | None = None,
    scaled_tolerance: mp.mpf | None = None,
    used_backends: set[str] | None = None,
) -> mp.mpf:
    bisect_lo, bisect_hi = lower, upper
    try:
        if precision <= 16:
            root = brentq_scan_bracket(function, lower, upper)
            preferred = "scipy"
        else:
            root = mp.mpf(solve_normalized_anderson(function, (lower, upper)))
            preferred = "mpmath"
        if mp.isfinite(root) and lower <= root <= upper:
            root_val = _eval_or_discontinuity(function, root)
            if root_val == 0:
                left_val = function(lower)
                remaining = _remaining_sign_change(function, lower, root, upper, left_val < 0) if mp.isfinite(left_val) else None
                if remaining is None:
                    if used_backends is not None:
                        used_backends.add(preferred)
                    return root
                if extra_exact_zeros is not None:
                    extra_exact_zeros.append(root)
                bisect_lo, bisect_hi = remaining
            else:
                width = mp.mpf(min(2e-12, 1e-12 * float(upper - lower)) + 8.88e-16 * abs(float(root))) if preferred == "scipy" else mp.zero
                if _is_pole_or_discontinuity(function, root, lower, upper, root_val, width):
                    raise _discontinuity_error()
                if scaled_tolerance is None or scan_candidate_is_valid(abs(root_val), scaled_tolerance):
                    if used_backends is not None:
                        used_backends.add(preferred)
                    return root
    except BracketDiscontinuityError:
        raise
    except Exception:
        pass
    if used_backends is not None:
        used_backends.add("mpmath")
    return bisect_scan_bracket(function, bisect_lo, bisect_hi, evidence, extra_exact_zeros)


def scan_bracket_tolerance(
    tolerance: mp.mpf,
    left_x: mp.mpf,
    left_y: mp.mpf,
    right_x: mp.mpf,
    right_y: mp.mpf,
    nominal_inputs: Mapping[str, mp.mpf],
    *,
    configured_tolerance: bool,
) -> mp.mpf:
    scaled = scan_candidate_tolerance(
        tolerance, (left_y, right_y), nominal_inputs, configured_tolerance=configured_tolerance,
    )
    if configured_tolerance:
        return scaled
    width = abs(right_x - left_x)
    if width <= 0:
        return scaled
    slope = abs(right_y - left_y) / width
    x_scale = max(abs(left_x), abs(right_x), width)
    rounding_floor = 64 * mp.eps * x_scale * slope
    return min(tolerance, max(scaled, rounding_floor))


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
        f"第 {index} 个采样区间 {interval if len(interval) <= 195 else ''} 精化预算耗尽，{zh}。",
        f"In sample interval {index} {interval if len(interval) <= 95 else ''} {en}.",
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
            slack = 4 * mp.eps * max(abs(left), abs(right), width)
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
        width = cast(mp.mpf, self.evidence.get("final_width", mp.zero))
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
