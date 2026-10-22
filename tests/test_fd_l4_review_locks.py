"""Bounded regressions for fork and desktop precision lock ownership."""
import multiprocessing
import threading

import pytest

from shared.precision import precision_guard, precision_guard_held


def _fork_task(_):
    held_before = precision_guard_held()
    with precision_guard(31) as dps:
        return held_before, dps, precision_guard_held()


@pytest.mark.skipif("fork" not in multiprocessing.get_all_start_methods(), reason="fork unavailable")
@pytest.mark.parametrize("owner", ["other_thread", "forking_thread"])
def test_fork_pool_resets_precision_lock_and_depth(owner):
    ready = threading.Event()
    release = threading.Event()

    def hold():
        with precision_guard(77):
            ready.set()
            assert release.wait(15)

    def run_pool():
        pool = multiprocessing.get_context("fork").Pool(1)
        try:
            assert pool.apply_async(_fork_task, (0,)).get(timeout=5) == (False, 31, True)
        finally:
            pool.terminate()
            pool.join()

    if owner == "forking_thread":
        with precision_guard(77):
            run_pool()
        assert not precision_guard_held()
    else:
        thread = threading.Thread(target=hold, daemon=True)
        thread.start()
        try:
            assert ready.wait(5)
            run_pool()
        finally:
            release.set()
            thread.join(5)
        assert not thread.is_alive()


def test_worker_none_guard_waits_for_other_thread():
    from app_desktop.workers_core import _mp_precision_guard

    ready = threading.Event()
    entered = threading.Event()
    observations = []

    def worker():
        ready.set()
        with _mp_precision_guard(None) as dps:
            observations.append((dps, precision_guard_held()))
            entered.set()

    with precision_guard(77):
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        assert ready.wait(5)
        blocked = not entered.wait(0.3)
    thread.join(5)
    assert not thread.is_alive()
    assert blocked, "worker entered None guard while another thread owned precision lock"
    assert observations and observations[0][1] is True
