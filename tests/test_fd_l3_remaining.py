from __future__ import annotations

from mpmath import mp
import pytest

from datalab_core.fitting_comparison import _snapshot_clean_text as fitting_clean
from datalab_core.root_solving import _snapshot_clean_text as root_clean
from datalab_core.statistics import _snapshot_clean_text as stats_clean
from datalab_core.statistics_helpers import _snapshot_clean_text as shared_clean
from extrapolation_methods.accelerators import SequenceAcceleratorConfig, apply_sequence_accelerator
from shared.extrapolation_engine import ExtrapolationOptions, process_extrapolation_rows
from shared.parallel_backend import KillableHandle, LocalWorkerBudget


def test_levin_fallback_exposes_bilingual_warning_and_core_propagates_it() -> None:
    result = apply_sequence_accelerator(
        "levin_u", [mp.mpf("1"), mp.mpf("1"), mp.mpf("1")], SequenceAcceleratorConfig(precision=40)
    )
    warning = result.metadata.get("warning")
    assert isinstance(warning, str)
    assert " / " in warning

    options = ExtrapolationOptions(method="levin_u", mp_precision=40)
    _, results = process_extrapolation_rows(
        ["S1", "S2", "S3"], [[mp.mpf("1"), mp.mpf("1"), mp.mpf("1")]], options=options
    )
    assert results
    assert any(" / " in warning for warning in options.warnings)


def test_snapshot_clean_text_is_shared_and_preserves_scalar_values() -> None:
    values = [(None, ""), ("", ""), ("  a ", "a"), (0, "0"), (False, "False"), (1.5, "1.5")]
    for value, expected in values:
        assert shared_clean(value) == expected
        assert fitting_clean(value) == expected
        assert root_clean(value) == expected
        assert stats_clean(value) == expected


def test_killable_handle_releases_budget_when_process_remains_alive() -> None:
    budget = LocalWorkerBudget(total=1)

    class AliveProcess:
        exitcode = None

        def is_alive(self) -> bool:
            return True

        def join(self, timeout: float | None = None) -> None:
            return None

        def terminate(self) -> None:
            return None

        def kill(self) -> None:
            return None

    class Queue:
        def close(self) -> None:
            return None

        def join_thread(self) -> None:
            return None

    assert budget.try_acquire()
    handle = KillableHandle(
        _process=AliveProcess(),
        _result_queue=Queue(),
        _release_budget=lambda: budget.release(),
    )
    handle.terminate()
    assert budget.available == 1
    handle.terminate()
    assert budget.available == 1


@pytest.mark.parametrize("entry", ["wait", "terminate", "kill"])
def test_killable_handle_releases_budget_when_stop_raises(entry: str) -> None:
    budget = LocalWorkerBudget(total=1)

    class PermissionDeniedProcess:
        exitcode = None

        def is_alive(self) -> bool:
            return True

        def join(self, timeout: float | None = None) -> None:
            return None

        def terminate(self) -> None:
            raise PermissionError("terminate denied")

        def kill(self) -> None:
            raise PermissionError("kill denied")

    class ResultQueue:
        def get(self, timeout: float | None = None) -> tuple[str, object]:
            return ("ok", "result")

        def close(self) -> None:
            return None

        def join_thread(self) -> None:
            return None

    assert budget.try_acquire()
    handle = KillableHandle(
        _process=PermissionDeniedProcess(),
        _result_queue=ResultQueue(),
        _release_budget=lambda: budget.release(),
    )

    for _ in range(2):
        with pytest.raises(PermissionError):
            if entry == "wait":
                handle.wait()
            elif entry == "terminate":
                handle.terminate()
            else:
                handle.kill()
        assert budget.available == 1


def test_killable_wait_keeps_the_first_stop_error_when_cleanup_stop_also_fails() -> None:
    import queue as queue_module

    budget = LocalWorkerBudget(total=1)
    errors = [PermissionError("first stop"), ProcessLookupError("cleanup retry")]

    class FailingStopProcess:
        exitcode = None

        def is_alive(self) -> bool:
            return True

        def join(self, timeout: float | None = None) -> None:
            return None

        def terminate(self) -> None:
            raise errors.pop(0) if errors else ProcessLookupError("later retry")

        def kill(self) -> None:
            raise ProcessLookupError("kill retry")

    class EmptyQueue:
        def get(self, timeout: float | None = None) -> tuple[str, object]:
            raise queue_module.Empty

        def close(self) -> None:
            return None

        def join_thread(self) -> None:
            return None

    assert budget.try_acquire()
    handle = KillableHandle(
        _process=FailingStopProcess(),
        _result_queue=EmptyQueue(),
        _release_budget=lambda: budget.release(),
    )

    with pytest.raises(PermissionError, match="first stop"):
        handle.wait(timeout_seconds=0)
    assert budget.try_acquire()
