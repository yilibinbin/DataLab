"""L4-1 (P0-8): ``precision_guard`` must serialize the process-global ``mp.dps``.

The guard used to read ``previous``, write ``mp.dps`` and restore it on exit
with no mutual exclusion, so two threads interleaving guards observed each
other's precision and could leave the process at the wrong precision. These
tests drive the interleaving deterministically with a barrier + events and
bound every wait with a timeout so a regression fails instead of hanging.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from mpmath import mp

from shared.precision import precision_guard

ROOT = Path(__file__).resolve().parents[1]
WAIT = 5.0
# How long thread A keeps its guard open after B has started trying to enter.
# Without serialization B gets in well within this window.
OVERLAP_WINDOW = 0.3


def _run_threads(*targets: Callable[[], None], timeout: float = 10.0) -> None:
    errors: list[BaseException] = []

    def _wrap(target: Callable[[], None]) -> Callable[[], None]:
        def runner() -> None:
            try:
                target()
            except BaseException as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)

        return runner

    threads = [threading.Thread(target=_wrap(target), daemon=True) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout)
    assert not any(thread.is_alive() for thread in threads), "guard threads did not finish (deadlock?)"
    if errors:
        raise errors[0]


def _assert_guard_excludes_other_threads(first_dps: object, expected_first: Callable[[int], int]) -> None:
    """Thread A holds ``precision_guard(first_dps)``; thread B tries guard(77) meanwhile."""
    initial = mp.dps
    observed: dict[str, int] = {}
    start = threading.Barrier(2, timeout=WAIT)
    a_inside = threading.Event()
    a_observed = threading.Event()
    b_attempting = threading.Event()
    b_inside = threading.Event()

    def thread_a() -> None:
        start.wait()
        with precision_guard(first_dps) as active:  # type: ignore[arg-type]
            observed["a_active"] = active
            a_inside.set()
            assert b_attempting.wait(WAIT)
            b_inside.wait(OVERLAP_WINDOW)
            observed["a"] = mp.dps
            a_observed.set()

    def thread_b() -> None:
        start.wait()
        assert a_inside.wait(WAIT)
        b_attempting.set()
        with precision_guard(77):
            b_inside.set()
            # Stay inside until A has looked at mp.dps (or the window closed).
            a_observed.wait(OVERLAP_WINDOW)
            observed["b"] = mp.dps

    _run_threads(thread_a, thread_b)

    expected = expected_first(initial)
    assert observed == {"a_active": expected, "a": expected, "b": 77}
    assert mp.dps == initial


def test_interleaved_guards_31_77_do_not_contaminate_each_other() -> None:
    _assert_guard_excludes_other_threads(31, lambda _initial: 31)


def test_none_dps_branch_holds_the_precision_lock() -> None:
    _assert_guard_excludes_other_threads(None, lambda initial: initial)


@pytest.mark.parametrize("bad_dps", ["garbage", float("inf")])
def test_unparseable_dps_branch_holds_the_precision_lock(bad_dps: object) -> None:
    _assert_guard_excludes_other_threads(bad_dps, lambda initial: initial)


def test_guard_restores_initial_precision_after_concurrent_exits() -> None:
    # Original repro: A=31 then B=77 interleaved; after both exited the
    # process precision used to be 31 instead of the initial value.
    initial = mp.dps
    start = threading.Barrier(2, timeout=WAIT)
    a_inside = threading.Event()
    a_may_exit = threading.Event()

    def thread_a() -> None:
        start.wait()
        with precision_guard(31):
            a_inside.set()
            a_may_exit.wait(OVERLAP_WINDOW)

    def thread_b() -> None:
        start.wait()
        assert a_inside.wait(WAIT)
        with precision_guard(77):
            a_may_exit.set()
            # Hold B open until A has had a chance to exit first.
            threading.Event().wait(OVERLAP_WINDOW)

    _run_threads(thread_a, thread_b)
    assert mp.dps == initial


def test_lock_is_released_when_guarded_body_raises() -> None:
    raised = threading.Event()
    entered = threading.Event()

    def failing() -> None:
        try:
            with precision_guard(40):
                raise RuntimeError("boom")
        except RuntimeError:
            raised.set()

    def follower() -> None:
        assert raised.wait(WAIT)
        with precision_guard(50):
            entered.set()

    _run_threads(failing, follower)
    assert entered.is_set()


def test_nested_guards_in_one_thread_are_reentrant() -> None:
    # Run in a fresh interpreter: a non-reentrant lock would deadlock the
    # thread while holding the lock and poison every later test here.
    script = textwrap.dedent(
        """
        import threading
        from mpmath import mp
        from shared.precision import precision_guard

        result = {}

        def body():
            initial = mp.dps
            with precision_guard(40):
                with precision_guard(90):
                    with precision_guard(None) as active:
                        result["innermost"] = (active, mp.dps)
                    result["inner"] = mp.dps
                result["outer"] = mp.dps
            result["after_matches_initial"] = mp.dps == initial

        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        thread.join(10)
        if thread.is_alive():
            raise SystemExit("nested guard deadlocked")
        assert result == {
            "innermost": (90, 90),
            "inner": 90,
            "outer": 40,
            "after_matches_initial": True,
        }, result
        print("OK")
        """
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "OK"
