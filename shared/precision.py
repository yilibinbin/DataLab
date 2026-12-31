from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

from mpmath import mp

MIN_MPMATH_DPS = 10
MAX_MPMATH_DPS = 1_000_000
MAX_MC_SAMPLES = 1_000_000
MAX_MC_WORK = 100_000_000

# Serializes every ``precision_guard`` region in the process. Reentrant so a
# thread may nest guards; held from entry to exit so a guarded body never runs
# while another thread has ``mp.dps`` set to a different value.
_PRECISION_LOCK = threading.RLock()
# Per-thread guard nesting depth (thread-local, not a ContextVar: thread-pool
# tasks run in copied contexts but do not own this thread's lock).
_GUARD_STATE = threading.local()


def _reset_precision_state_after_fork() -> None:
    """A child cannot inherit lock ownership or nesting from parent threads."""
    global _PRECISION_LOCK, _GUARD_STATE
    _PRECISION_LOCK = threading.RLock()
    _GUARD_STATE = threading.local()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_precision_state_after_fork)


def precision_guard_held() -> bool:
    """Return True if the calling thread is inside a ``precision_guard``.

    Code that would block on work done by other threads (e.g. a thread pool
    whose tasks enter ``precision_guard``) must not do so while this is True.
    """
    return int(getattr(_GUARD_STATE, "depth", 0)) > 0


def _coerce_int(value: object) -> int | None:
    """Best-effort int coercion.

    Accepts anything ``int(...)`` would accept (str, bytes, ints, or
    any object implementing ``__int__`` / ``__index__`` / ``__trunc__``).
    The ``object`` parameter type is intentionally permissive — the
    only current caller is ``precision_guard``, which already typed
    ``dps`` as ``int | None``, but the helper is intended for future
    boundary callers (parsing user text, worker payloads, etc.) that
    have not validated the input yet. Returns ``None`` on any
    failure rather than raising, so callers can use it as a
    permissive parser.

    Implementation note: ``cast(Any, value)`` is a mypy-only
    annotation escape — runtime is unchanged, only the type checker
    is told to accept the broad ``int(...)`` call. The ``except``
    clause includes ``OverflowError`` so that ``float('inf')`` /
    ``float('nan')`` fall back to ``None`` rather than propagating
    (``int(float('inf'))`` raises ``OverflowError`` in CPython).
    """
    try:
        return int(cast(Any, value))
    except (TypeError, ValueError, OverflowError):
        return None


@contextmanager
def precision_guard(
    dps: int | None,
    *,
    clamp_min: int = 1,
    clamp_max: int | None = None,
) -> Iterator[int]:
    """Temporarily set the process-global ``mp.dps`` and restore it on exit.

    mpmath's ``mp.dps`` is process-global state, so every numerical code path
    must set precision through this guard rather than assigning ``mp.dps``
    directly: the ``finally`` block always restores the previous value, so a
    guarded region cannot leak its precision to subsequent work even if the
    body raises.

    Concurrency: the whole region, from reading the previous precision to
    restoring it, runs under a process-wide reentrant lock, including the
    ``dps is None`` / unparseable branches (their bodies also rely on a stable
    precision). Guards in different threads therefore run one at a time and
    never observe each other's precision; nested guards in one thread are
    fine. Consequences for callers:

    * A guard blocks while another thread is inside one, for as long as that
      thread's body runs (GUI-thread callers wait for a running worker).
    * Never wait inside a guard for another thread that itself enters a
      guard (e.g. a thread pool running mpmath tasks): that deadlocks.
      Process pools are fine; each process has its own mpmath state and lock.
    * Code that assigns ``mp.dps`` / ``mp.prec`` or uses ``mp.workdps``
      directly bypasses the lock and is not protected.

    Args:
        dps: Requested working precision in decimal digits. If ``None`` or not
            coercible to an int (via ``_coerce_int``), the current precision is
            kept unchanged and yielded as-is.
        clamp_min: Lower bound applied to ``dps`` before it takes effect
            (default ``1``). Callers that require a floor matching mpmath's
            usable range pass ``MIN_MPMATH_DPS`` (10).
        clamp_max: Optional upper bound applied to ``dps`` (default ``None``,
            i.e. no ceiling). Callers guarding against pathological precision
            pass ``MAX_MPMATH_DPS`` (1_000_000).

    The module constants ``MIN_MPMATH_DPS`` (10) and ``MAX_MPMATH_DPS``
    (1_000_000) define the conventional usable precision window; pass them as
    ``clamp_min`` / ``clamp_max`` to enforce it.

    Yields:
        The precision (decimal digits) actually active inside the context —
        either the clamped ``dps`` or the unchanged current precision.

    Example:
        >>> with precision_guard(50, clamp_min=MIN_MPMATH_DPS,
        ...                      clamp_max=MAX_MPMATH_DPS) as dps:
        ...     ...  # mp.dps == dps == 50 here
        ...  # mp.dps restored to its prior value here
    """
    with _PRECISION_LOCK:
        depth = int(getattr(_GUARD_STATE, "depth", 0))
        _GUARD_STATE.depth = depth + 1
        try:
            previous = mp.dps
            if dps is None:
                yield previous
                return
            coerced = _coerce_int(dps)
            if coerced is None:
                yield previous
                return
            clamped = max(int(clamp_min), int(coerced))
            if clamp_max is not None:
                clamped = min(int(clamp_max), clamped)
            mp.dps = max(1, int(clamped))
            try:
                yield mp.dps
            finally:
                mp.dps = previous
        finally:
            _GUARD_STATE.depth = depth


def normal_inverse_cdf(probability: mp.mpf | str | int) -> mp.mpf:
    p = _validate_probability(probability)
    return mp.sqrt(2) * mp.erfinv(2 * p - 1)


def student_t_inverse_cdf(probability: mp.mpf | str | int, dof: mp.mpf | int | str) -> mp.mpf:
    p = _validate_probability(probability)
    nu = mp.mpf(dof)
    if not nu > 0:
        raise ValueError("Student-t degrees of freedom must be > 0.")
    if p == mp.mpf("0.5"):
        return mp.mpf("0")
    if p < mp.mpf("0.5"):
        return -student_t_inverse_cdf(1 - p, nu)

    lo = mp.mpf("0")
    hi = mp.mpf("1")
    while _student_t_cdf_positive(hi, nu) < p:
        hi *= 2

    tolerance = mp.power(10, -max(8, mp.dps - 8))
    for _ in range(max(80, mp.dps * 4)):
        mid = (lo + hi) / 2
        if _student_t_cdf_positive(mid, nu) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo <= tolerance * max(1, abs(mid)):
            break
    return (lo + hi) / 2


def normal_two_sided_critical_value(confidence_level: mp.mpf | str | int) -> mp.mpf:
    level = _validate_confidence_level(confidence_level)
    return normal_inverse_cdf((1 + level) / 2)


def student_t_two_sided_critical_value(
    confidence_level: mp.mpf | str | int,
    dof: mp.mpf | int | str,
) -> mp.mpf:
    level = _validate_confidence_level(confidence_level)
    return student_t_inverse_cdf((1 + level) / 2, dof)


def _student_t_cdf_positive(t_value: mp.mpf, dof: mp.mpf) -> mp.mpf:
    x = dof / (dof + t_value * t_value)
    return 1 - mp.mpf("0.5") * mp.betainc(dof / 2, mp.mpf("0.5"), 0, x, regularized=True)


def _validate_probability(probability: mp.mpf | str | int) -> mp.mpf:
    p = mp.mpf(probability)
    if not (0 < p < 1):
        raise ValueError("Probability must be in (0, 1).")
    return p


def _validate_confidence_level(confidence_level: mp.mpf | str | int) -> mp.mpf:
    level = mp.mpf(confidence_level)
    if not (0 < level < 1):
        raise ValueError("Confidence level must be in (0, 1).")
    return level
