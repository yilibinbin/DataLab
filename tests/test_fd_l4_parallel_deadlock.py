"""L4-1 audit: thread-pool maps must not deadlock on the precision lock.

``ParallelMapExecutor._map_thread`` waits for thread-pool futures. If the
calling thread holds ``precision_guard`` and the tasks enter the guard too,
the workers block on the process-wide lock forever. Real path: the core root
solver holds the guard and fans out ``solve_root_batch`` rows; at precision
<= 16 the rows are labelled ``CPU_FLOAT`` and a "thread" parallel config (the
desktop "Prefer threads" option) sends them to the thread pool.

Each scenario runs in a fresh interpreter with a hard timeout: a deadlocked
thread would hold the global precision lock and hang every later test.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest
from mpmath import mp

from shared.precision import precision_guard, precision_guard_held

ROOT = Path(__file__).resolve().parents[1]

_RUNNER = textwrap.dedent(
    """
    import os
    import sys
    import threading

    sys.path.insert(0, {root!r})

    outcome = {{}}

    def body():
    {body}

    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    thread.join(20)
    if thread.is_alive():
        print("DEADLOCK", flush=True)
        os._exit(3)
    print(outcome, flush=True)
    """
)


def _run_isolated(body: str) -> str:
    script = _RUNNER.format(root=str(ROOT), body=textwrap.indent(textwrap.dedent(body), "    "))
    try:
        completed = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=90,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("isolated scenario hung (deadlock)")
    assert "DEADLOCK" not in completed.stdout, "thread-pool map deadlocked on the precision lock"
    assert completed.returncode == 0, completed.stderr
    return completed.stdout.strip()


def test_thread_map_inside_precision_guard_does_not_deadlock() -> None:
    output = _run_isolated(
        """
        from mpmath import mp
        from shared.parallel_backend import LocalWorkerBudget, ParallelMapExecutor
        from shared.parallel_config import ParallelConfig, ParallelMode, ParallelWorkload
        from shared.precision import precision_guard

        def task(value):
            with precision_guard(40 + value):
                return value, mp.dps

        executor = ParallelMapExecutor(
            ParallelConfig(mode=ParallelMode.THREAD, max_workers=2),
            worker_budget=LocalWorkerBudget(total=2),
        )
        with precision_guard(30):
            outcome["results"] = executor.map_pure(task, [1, 2, 3], workload=ParallelWorkload.IO)
            outcome["outer_dps"] = mp.dps
        """
    )
    assert output == "{'results': [(1, 41), (2, 42), (3, 43)], 'outer_dps': 30}"


def test_core_root_solving_with_thread_parallel_mode_does_not_deadlock() -> None:
    output = _run_isolated(
        """
        from datalab_core.root_solving import build_root_solving_request, run_root_solving

        request = build_root_solving_request(
            equations=["x**2 - c"],
            unknown_rows=[{"name": "x", "initial": "1", "source": "manual"}],
            data_headers=["c"],
            data_rows=[[str(index + 2)] for index in range(16)],
            mode="scalar",
            precision_digits=15,
            parallel={"mode": "thread", "max_workers": 4},
            request_id="thread-mode-root-batch",
        )
        envelope = run_root_solving(request)
        outcome["status"] = envelope.status.value
        outcome["rows"] = envelope.payload.get("row_count")
        """
    )
    assert output == "{'status': 'succeeded', 'rows': 16}"


def test_thread_map_outside_guard_still_uses_threads_and_isolates_precision() -> None:
    from shared.parallel_backend import LocalWorkerBudget, ParallelMapExecutor
    from shared.parallel_config import ParallelConfig, ParallelMode, ParallelWorkload

    def task(value: int) -> tuple[int, int, str]:
        with precision_guard(50 + value):
            return value, mp.dps, threading.current_thread().name

    executor = ParallelMapExecutor(
        ParallelConfig(mode=ParallelMode.THREAD, max_workers=2),
        worker_budget=LocalWorkerBudget(total=2),
    )
    initial = mp.dps
    results = executor.map_pure(task, [1, 2, 3, 4], workload=ParallelWorkload.IO)

    assert [(value, dps) for value, dps, _name in results] == [(1, 51), (2, 52), (3, 53), (4, 54)]
    assert all(name != threading.current_thread().name for _value, _dps, name in results)
    assert mp.dps == initial


def test_precision_guard_held_is_per_thread() -> None:
    seen_in_other_thread: list[bool] = []

    assert precision_guard_held() is False
    with precision_guard(35):
        assert precision_guard_held() is True
        with precision_guard(None):
            assert precision_guard_held() is True
        assert precision_guard_held() is True
        other = threading.Thread(target=lambda: seen_in_other_thread.append(precision_guard_held()))
        other.start()
        other.join(5)
    assert precision_guard_held() is False
    assert seen_in_other_thread == [False]
