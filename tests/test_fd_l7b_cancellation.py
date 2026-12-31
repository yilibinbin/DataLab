from __future__ import annotations

import ast
import threading
import time
from pathlib import Path

import pytest


@pytest.mark.parametrize("model", ["polynomial", "inverse_power"])
def test_real_sse_deadline_interrupts_point_loop(monkeypatch, model):
    from app_web import server
    from app_web.blueprints import sse
    from fitting import auto_models

    # Warm imports before the deadline; keep the entire service/solver path real.
    sse._core_fitting_runtime()
    original_power = auto_models.mp.power
    calls = []

    real_monotonic = time.monotonic
    deadline_start = None

    def slow_power(*args, **kwargs):
        nonlocal deadline_start
        if deadline_start is None:
            deadline_start = real_monotonic()
        calls.append(1)
        time.sleep(0.01)
        return original_power(*args, **kwargs)

    def point_clock():
        if deadline_start is not None:
            return real_monotonic() - deadline_start
        return 0.0

    monkeypatch.setattr(auto_models.mp, "power", slow_power)
    monkeypatch.setattr(sse, "time", type("Clock", (), {"monotonic": staticmethod(point_clock)}))
    # Start the deadline on entering the point loop so runner setup jitter cannot expire before the first call;
    # 0.15 s / 10 ms per call still interrupts far below 100 rows.
    monkeypatch.setattr(sse, "MAX_SSE_WALLCLOCK_SECONDS", 0.15)
    app = server.create_app()
    app.config["TESTING"] = True
    values = ",".join(str(i) for i in range(1, 101))
    response = app.test_client().get(
        "/api/fit/stream", query_string={"x": values, "y": values, "model": model},
        buffered=True,
    )
    assert b'"error": "Timeout"' in response.data
    assert calls, "must reach the real per-point basis evaluation"
    assert deadline_start is not None
    elapsed = real_monotonic() - deadline_start
    assert elapsed < 1.0, f"deadline did not interrupt the fit: {elapsed:.3f}s"
    assert len(calls) < 100, "must stop before constructing all rows"

    # A different thread must acquire the shared RLock after stream exhaustion.
    acquired = []

    def acquire_after_timeout():
        locked = sse._MP_SERIAL_LOCK.acquire(timeout=0.2)
        acquired.append(locked)
        if locked:
            sse._MP_SERIAL_LOCK.release()

    waiter = threading.Thread(target=acquire_after_timeout)
    waiter.start()
    waiter.join(timeout=1)
    assert acquired == [True]


def test_compute_packages_do_not_import_upper_layers():
    root = Path(__file__).resolve().parents[1]
    violations = []
    for package in ("fitting", "extrapolation_methods", "root_solving"):
        for path in sorted((root / package).rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    modules = [node.module or ""]
                else:
                    continue
                for module in modules:
                    top = module.split(".")[0]
                    if top == "datalab_core" or top.startswith("app_"):
                        violations.append(f"{path.relative_to(root)}:{node.lineno}: {module}")
    assert not violations, "\n".join(violations)


def test_linear_fit_stops_between_decompositions(monkeypatch):
    from datalab_core.session import CoreJobCancelled, external_cancellation_scope
    from fitting import auto_models

    cancelled = False
    qr = auto_models.mp.qr

    def cancel_after_qr(matrix, *args, **kwargs):
        nonlocal cancelled
        result = qr(matrix, *args, **kwargs)
        cancelled = True
        return result

    monkeypatch.setattr(auto_models.mp, "qr", cancel_after_qr)
    with external_cancellation_scope(lambda: cancelled):
        with pytest.raises(CoreJobCancelled):
            auto_models.fit_linear_model(
                auto_models.build_polynomial_definition(1), [1, 2, 3], [2, 4, 6],
            )


def test_linear_systematic_refit_does_not_swallow_cancellation(monkeypatch):
    from datalab_core.session import CoreJobCancelled, external_cancellation_scope
    from fitting import auto_models

    qr = auto_models.mp.qr
    decompositions = 0

    def cancel_on_refit(matrix, *args, **kwargs):
        nonlocal decompositions
        result = qr(matrix, *args, **kwargs)
        decompositions += 1
        return result

    monkeypatch.setattr(auto_models.mp, "qr", cancel_on_refit)
    with external_cancellation_scope(lambda: decompositions >= 2):
        with pytest.raises(CoreJobCancelled):
            auto_models.fit_linear_model(
                auto_models.build_polynomial_definition(1), [1, 2, 3], [2, 4, 6],
                data_sigmas=[0.1, 0.1, 0.1],
            )


def test_session_reexports_shared_cancellation_identity():
    from datalab_core import session
    from shared import cancellation

    for name in (
        "CancellationChecker", "CoreJobCancelled", "_CancellationToken",
        "_CURRENT_CANCELLATION_TOKEN", "cancellation_requested", "check_cancelled",
        "external_cancellation_scope",
    ):
        assert getattr(session, name) is getattr(cancellation, name)
    with session.external_cancellation_scope(lambda: True):
        with pytest.raises(session.CoreJobCancelled):
            cancellation.check_cancelled()
    assert not cancellation.cancellation_requested()


def test_real_sse_deadline_interrupts_qr(monkeypatch):
    from app_web import server
    from app_web.blueprints import sse
    from fitting import auto_models

    sse._core_fitting_runtime()
    qr = auto_models.mp.qr
    real_fsum = auto_models.mp.fsum
    in_qr = False
    entered = []
    reductions = []
    completed = []

    def observe_qr(matrix, *args, **kwargs):
        nonlocal in_qr, deadline_start
        entered.append(True)
        deadline_start = real_monotonic()
        in_qr = True
        try:
            result = qr(matrix, *args, **kwargs)
            completed.append(True)
            return result
        finally:
            in_qr = False

    def slow_qr_sum(*args, **kwargs):
        if in_qr:
            reductions.append(True)
            time.sleep(0.02)
        return real_fsum(*args, **kwargs)

    monkeypatch.setattr(auto_models.mp, "qr", observe_qr)
    monkeypatch.setattr(auto_models.mp, "fsum", slow_qr_sum)
    # Ensure the deadline starts on entering QR, irrespective of setup load.
    real_monotonic = time.monotonic
    deadline_start = None

    def qr_clock():
        if deadline_start is not None:
            return real_monotonic() - deadline_start
        return 0.0

    monkeypatch.setattr(sse, "time", type("Clock", (), {"monotonic": staticmethod(qr_clock)}))
    monkeypatch.setattr(sse, "MAX_SSE_WALLCLOCK_SECONDS", 0.05)
    app = server.create_app()
    app.config["TESTING"] = True
    values = ",".join(str(i) for i in range(1, 101))
    started = real_monotonic()
    response = app.test_client().get(
        "/api/fit/stream", query_string={"x": values, "y": values, "model": "polynomial"},
        buffered=True,
    )
    assert b'"error": "Timeout"' in response.data
    assert entered and reductions
    assert real_monotonic() - started < 1.0
    assert len(reductions) < 10, "must interrupt QR, not just check after it"
    assert not completed, "must cancel inside QR before it returns"
