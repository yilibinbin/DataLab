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


class _Float64UnderflowError(RuntimeError):
    """Raised when a non-zero mpmath value underflows or overflows float64."""


_POLE_MSG = (
    "二分残差未收敛，可能存在极点或间断。",
    "Bisection residual did not converge. Possible pole or discontinuity.",
)


def _float64_usable(values: Sequence[mp.mpf], tol: float, *, min_normal: float = 1e-290) -> bool:
    if not (math.isfinite(tol) and tol > 1e-305):
        return False
    return all(mp.isfinite(v) and (v == 0 or min_normal < abs(float(v)) < 1e290) for v in values)


def _checked_float(value: mp.mpf, *, abs_val: bool = False) -> float:
    if not mp.isfinite(value):
        raise _Float64UnderflowError()
    if value == 0:
        return 0.0
    out = float(abs(value) if abs_val else value)
    if not (abs(out) > 1e-307 and math.isfinite(out)):
        raise _Float64UnderflowError()
    return out


def _discontinuity_error(exc: Exception | None = None) -> BracketDiscontinuityError:
    if exc is not None:
        text = str(exc)
        if " / " in text:
            zh, en = _split_dual(text)
            if zh.startswith("Failed to evaluate equation ") and ": " in zh:
                zh = zh.split(": ", 1)[1]
            return BracketDiscontinuityError(_dual_msg(zh, en))
    return BracketDiscontinuityError(_dual_msg(*_POLE_MSG))


def _push_extra_zero(extra_exact_zeros: list[mp.mpf] | None, evidence: dict[str, object], value: mp.mpf, backend: str) -> None:
    if extra_exact_zeros is None:
        return
    extra_exact_zeros.append(value)
    backends = evidence.setdefault("extra_zero_backends", [])
    if isinstance(backends, list):
        backends.append(backend)


def _pop_extra_zero(extra_exact_zeros: list[mp.mpf] | None, evidence: dict[str, object]) -> None:
    if extra_exact_zeros is None:
        return
    if extra_exact_zeros:
        extra_exact_zeros.pop()
    backends = evidence.get("extra_zero_backends")
    if isinstance(backends, list) and backends:
        backends.pop()


def _classify_discontinuity(
    function: Callable[[mp.mpf], mp.mpf],
    root: mp.mpf,
    left: mp.mpf,
    right: mp.mpf,
    root_value: mp.mpf,
    final_width: mp.mpf = mp.zero,
) -> tuple[str, bool]:
    if not mp.isfinite(root_value):
        return "discontinuity", False
    res = abs(root_value)
    if res == 0:
        return "smooth", True
    base_step = max(16 * mp.eps * abs(root), 4 * final_width)
    if base_step <= 0:
        base_step = 16 * mp.eps * (right - left)
    lo_margin, hi_margin = root - left, right - root
    short_margin = min(lo_margin, hi_margin)
    d1 = base_step
    if short_margin > 8 * base_step:
        d2 = min(64 * d1, short_margin / 2)
        if d2 > 4 * d1:
            try:
                v1_lo, v1_hi = function(root - d1), function(root + d1)
                v2_lo, v2_hi = function(root - d2), function(root + d2)
            except Exception:
                return "discontinuity", False
            if not all(mp.isfinite(v) for v in (v1_lo, v1_hi, v2_lo, v2_hi)):
                return "discontinuity", False
            a1_lo, a1_hi, a2_lo, a2_hi = abs(v1_lo), abs(v1_hi), abs(v2_lo), abs(v2_hi)
            straddles = bool(
                (v1_lo != 0 and v1_hi != 0 and (v1_lo < 0) != (v1_hi < 0))
                or (v2_lo != 0 and v2_hi != 0 and (v2_lo < 0) != (v2_hi < 0))
            )
            if min(a1_lo, a1_hi) > 2 * max(a2_lo, a2_hi) and res > max(a2_lo, a2_hi):
                return "discontinuity", straddles
            if (
                v1_lo != 0 and v1_hi != 0 and v2_lo != 0 and v2_hi != 0
                and (v1_lo < 0) != (v1_hi < 0)
                and (v1_lo < 0) == (v2_lo < 0)
                and (v1_hi < 0) == (v2_hi < 0)
                and a1_lo >= mp.mpf("0.8") * a2_lo
                and a1_hi >= mp.mpf("0.8") * a2_hi
            ):
                same_side_ref = a1_lo if (root_value < 0) == (v1_lo < 0) else a1_hi
                if res >= mp.mpf("0.5") * same_side_ref:
                    return "discontinuity", straddles
            return "smooth", straddles
    if final_width > 4 * mp.eps * max(abs(root), right - left):
        return "inconclusive", False
    long_margin = max(lo_margin, hi_margin)
    if long_margin > 16 * base_step:
        d2 = min(64 * d1, long_margin / 2)
        if d2 > 4 * d1:
            d_mid = min(8 * d1, d2 / 2)
            if d_mid <= d1:
                d_mid = (d1 + d2) / 2
            sign = mp.one if hi_margin >= lo_margin else -mp.one
            short_end = left if hi_margin >= lo_margin else right
            try:
                short_val = function(short_end)
                v1 = function(root + sign * d1)
                vm = function(root + sign * d_mid)
                v2 = function(root + sign * d2)
            except Exception:
                return "discontinuity", False
            if not all(mp.isfinite(v) for v in (short_val, v1, vm, v2)):
                return "discontinuity", False
            a1, am, a2 = abs(v1), abs(vm), abs(v2)
            if a1 > mp.mpf("1.5") * am and am > mp.mpf("1.5") * a2 and res > a2:
                return "discontinuity", False
            if (
                short_val != 0 and v1 != 0 and vm != 0 and v2 != 0
                and (short_val < 0) != (v1 < 0)
                and (v1 < 0) == (vm < 0) == (v2 < 0)
                and a1 >= mp.mpf("0.8") * am
                and am >= mp.mpf("0.8") * a2
                and a1 >= mp.mpf("0.8") * a2
            ):
                same_side_ref = abs(short_val) if (root_value < 0) == (short_val < 0) else a1
                if res >= mp.mpf("0.5") * same_side_ref:
                    return "discontinuity", False
            straddles = bool(short_val != 0 and v1 != 0 and (short_val < 0) != (v1 < 0))
            return "smooth", straddles
    return "inconclusive", False


def _micro_bisect_classify(
    function: Callable[[mp.mpf], mp.mpf],
    orig_left: mp.mpf,
    orig_right: mp.mpf,
    probe_factory: Callable[[int], Callable[[mp.mpf], mp.mpf]] | None = None,
) -> str:
    from shared.precision import MAX_MPMATH_DPS, precision_guard

    extra_dps = min(MAX_MPMATH_DPS, mp.dps + 24)
    if extra_dps <= mp.dps:
        return "inconclusive"
    with precision_guard(extra_dps, clamp_max=MAX_MPMATH_DPS):
        hi_fn = probe_factory(extra_dps) if probe_factory is not None else function
        try:
            hi_l, hi_r = hi_fn(orig_left), hi_fn(orig_right)
        except Exception:
            return "discontinuity"
        if not (mp.isfinite(hi_l) and mp.isfinite(hi_r)):
            return "discontinuity"
        if hi_l == 0 or hi_r == 0:
            return "smooth"
        if (hi_l < 0) == (hi_r < 0):
            return "discontinuity"
        neg_left = hi_l < 0
        a, b = orig_left, orig_right
        for _ in range(120):
            if b - a <= mp.eps * max(abs(a), abs(b), b - a):
                break
            m = (a + b) / 2
            if m == a or m == b:
                break
            try:
                mv = hi_fn(m)
            except Exception:
                return "discontinuity"
            if not mp.isfinite(mv):
                return "discontinuity"
            if mv == 0:
                return "smooth"
            if (mv < 0) == neg_left:
                a = m
            else:
                b = m
        m = (a + b) / 2
        try:
            mv = hi_fn(m)
        except Exception:
            return "discontinuity"
        if not mp.isfinite(mv):
            return "discontinuity"
        return _classify_discontinuity(hi_fn, m, orig_left, orig_right, mv, b - a)[0]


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
    if not _float64_usable(end_vals, xtol, min_normal=1e-295):
        return mp.nan
    optimize = importlib.import_module("scipy.optimize")
    try:
        result = optimize.root_scalar(
            lambda x: _checked_float(function(mp.mpf(str(x)))),
            bracket=(lo_f, hi_f), method="brentq", xtol=xtol,
        )
    except _Float64UnderflowError:
        return mp.nan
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
    if not _float64_usable(probe_vals, xatol / 3.0, min_normal=1e-290):
        return None

    def objective(value: float) -> float:
        try:
            return _checked_float(function(mp.mpf(str(value))), abs_val=True)
        except _Float64UnderflowError:
            raise
        except Exception:
            return math.inf

    optimize = importlib.import_module("scipy.optimize")
    try:
        result = optimize.minimize_scalar(objective, bounds=(lo_f, hi_f), method="bounded", options={"xatol": xatol})
    except _Float64UnderflowError:
        return None
    if not getattr(result, "success", False):
        raise ValueError(_dual_msg("SciPy 扫描极小值精化未收敛。", "SciPy scan minimum refinement did not converge."))
    minimum = mp.mpf(str(result.x))
    if not mp.isfinite(minimum):
        raise ValueError(_dual_msg("SciPy 扫描极小值必须为有限值。", "SciPy scan minimum must be finite."))
    evidence["final_width"] = min(width, 2 * (math.sqrt(math.ulp(1.0)) * abs(minimum) + xatol))
    return minimum


def _remaining_sign_change(
    function: Callable[[mp.mpf], mp.mpf],
    left: mp.mpf,
    midpoint: mp.mpf,
    right: mp.mpf,
    negative_left: bool,
    *,
    evidence: dict[str, object] | None = None,
    max_steps: int = 64,
) -> tuple[mp.mpf, mp.mpf] | None:
    """An exact root can be a tangent zero inside a separate sign change."""
    lo_limit = (midpoint - left) / 2
    hi_limit = (right - midpoint) / 2

    def _side_params(limit: mp.mpf, sign: mp.mpf) -> tuple[mp.mpf, mp.mpf] | None:
        if limit <= 0:
            return None
        delta = 8 * mp.eps * abs(midpoint) if midpoint != 0 else 8 * mp.eps * min(mp.one, limit)
        if delta <= 0:
            return None
        if delta > limit:
            delta = limit
        if midpoint + sign * delta == midpoint:
            return None
        base_factor = mp.mpf("16")
        steps_span = max(1, max_steps - 1)
        if max_steps > 1 and limit > delta and limit / delta > base_factor ** steps_span:
            factor = max(base_factor, mp.power(limit / delta, mp.one / steps_span))
        else:
            factor = base_factor
        return delta, factor

    lo_params = _side_params(lo_limit, -mp.one)
    hi_params = _side_params(hi_limit, mp.one)
    lo_active = lo_params is not None
    hi_active = hi_params is not None
    lo_delta, lo_factor = lo_params if lo_params is not None else (mp.zero, mp.one)
    hi_delta, hi_factor = hi_params if hi_params is not None else (mp.zero, mp.one)
    exhausted = False

    for _ in range(max_steps):
        if not (lo_active or hi_active):
            break
        if lo_active:
            lo = midpoint - lo_delta
            lo_val = _eval_or_discontinuity(function, lo)
            if lo_val != 0:
                if (lo_val < 0) != negative_left:
                    return left, lo
                lo_active = False
            elif lo_delta >= lo_limit:
                exhausted = True
                lo_active = False
            else:
                lo_delta = min(lo_limit, lo_delta * lo_factor)
        if hi_active:
            hi = midpoint + hi_delta
            hi_val = _eval_or_discontinuity(function, hi)
            if hi_val != 0:
                if (hi_val < 0) == negative_left:
                    return hi, right
                hi_active = False
            elif hi_delta >= hi_limit:
                exhausted = True
                hi_active = False
            else:
                hi_delta = min(hi_limit, hi_delta * hi_factor)
    if evidence is not None and (exhausted or lo_active or hi_active):
        evidence["refinement_incomplete"] = True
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
    *,
    probe_factory: Callable[[int], Callable[[mp.mpf], mp.mpf]] | None = None,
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
        try:
            zero_val = function(mp.zero)
        except Exception:
            zero_val = mp.nan
        if zero_val == 0:
            _push_extra_zero(extra_exact_zeros, evidence, mp.zero, "mpmath")
            remaining = _remaining_sign_change(function, left, mp.zero, right, negative_left, evidence=evidence)
            if remaining is None:
                _pop_extra_zero(extra_exact_zeros, evidence)
                return mp.zero
            left, right = remaining
            orig_left, orig_right = remaining
    for _ in range(10_000):
        if right - left <= mp.eps * max(abs(left), abs(right), right - left):
            break
        midpoint = (left + right) / 2
        if midpoint == left or midpoint == right:
            break
        value = _eval_or_discontinuity(function, midpoint)
        if value == 0:
            _push_extra_zero(extra_exact_zeros, evidence, midpoint, "mpmath")
            remaining = _remaining_sign_change(function, left, midpoint, right, negative_left, evidence=evidence)
            if remaining is None:
                _pop_extra_zero(extra_exact_zeros, evidence)
                return midpoint
            left, right = remaining
            orig_left, orig_right = remaining
            continue
        if (value < 0) == negative_left:
            left = midpoint
        else:
            right = midpoint
    midpoint = (left + right) / 2
    mid_val = _eval_or_discontinuity(function, midpoint)
    final_width = right - left
    kind, _ = _classify_discontinuity(function, midpoint, orig_left, orig_right, mid_val, final_width)
    if kind == "inconclusive":
        kind = _micro_bisect_classify(function, orig_left, orig_right, probe_factory)
    if kind == "discontinuity":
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
    *,
    probe_factory: Callable[[int], Callable[[mp.mpf], mp.mpf]] | None = None,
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
            root_val = function(root)
            if mp.isfinite(root_val):
                if root_val == 0:
                    _push_extra_zero(extra_exact_zeros, evidence, root, preferred)
                    left_val = _eval_or_discontinuity(function, lower)
                    remaining = (
                        _remaining_sign_change(function, lower, root, upper, left_val < 0, evidence=evidence)
                        if (lower < root < upper and left_val != 0)
                        else None
                    )
                    if remaining is None:
                        _pop_extra_zero(extra_exact_zeros, evidence)
                        evidence["backend"] = preferred
                        if used_backends is not None:
                            used_backends.add(preferred)
                        return root
                    bisect_lo, bisect_hi = remaining
                elif lower < root < upper:
                    width = (
                        mp.mpf(min(2e-12, 1e-12 * float(upper - lower)) + 8.88e-16 * abs(float(root)))
                        if preferred == "scipy"
                        else mp.zero
                    )
                    kind, straddles = _classify_discontinuity(function, root, lower, upper, root_val, width)
                    if (
                        kind == "smooth"
                        and straddles
                        and (scaled_tolerance is None or scan_candidate_is_valid(abs(root_val), scaled_tolerance))
                    ):
                        evidence["backend"] = preferred
                        if used_backends is not None:
                            used_backends.add(preferred)
                        return root
    except BracketDiscontinuityError:
        raise
    except Exception:
        pass
    evidence["backend"] = "mpmath"
    if used_backends is not None:
        used_backends.add("mpmath")
    return bisect_scan_bracket(
        function, bisect_lo, bisect_hi, evidence, extra_exact_zeros, probe_factory=probe_factory,
    )


def extra_zero_candidates(
    extra_zeros: Sequence[mp.mpf], evidence: Mapping[str, object],
) -> list[ScanRootCandidate]:
    raw_backends = evidence.get("extra_zero_backends")
    backends = raw_backends if isinstance(raw_backends, list) else []
    candidates: list[ScanRootCandidate] = []
    for idx, zero in enumerate(extra_zeros):
        ev: dict[str, object] = {"kind": "exact_sample", "sample": zero}
        if idx < len(backends) and isinstance(backends[idx], str):
            ev["backend"] = backends[idx]
        candidates.append(ScanRootCandidate(zero, evidence=ev))
    return candidates


def summarize_bracket_discontinuities(discontinuities: Sequence[tuple[int, str]], *, max_examples: int = 5) -> list[str]:
    if not discontinuities:
        return []
    if len(discontinuities) == 1:
        return [discontinuities[0][1]]
    groups: dict[str, list[int]] = {}
    for index, msg in discontinuities:
        groups.setdefault(msg, []).append(index)
    summaries: list[str] = []
    items = list(groups.items())
    for msg, indices in items[:max_examples]:
        zh, en = _split_dual(msg)
        if len(indices) == 1:
            summaries.append(_dual_msg(f"第 {indices[0]} 个采样区间：{zh}", f"Sample interval {indices[0]}: {en}"))
        else:
            ex = ", ".join(str(i) for i in indices[:max_examples])
            summaries.append(_dual_msg(
                f"共 {len(indices)} 个采样区间疑似存在极点或间断（示例区间：{ex}）：{zh}",
                f"{len(indices)} sample intervals had possible poles or discontinuities (examples: {ex}): {en}",
            ))
    if (omitted := len(items) - max_examples) > 0:
        summaries.append(_dual_msg(f"另有 {omitted} 类间断诊断已省略。", f"{omitted} additional discontinuity diagnostic group(s) omitted."))
    return summaries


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
