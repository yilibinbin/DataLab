"""Final round Web backend regressions for the webback lane."""

from __future__ import annotations

import subprocess
import sys
import threading

import pytest


def test_single_fit_error_yield_happens_after_global_lock_release(monkeypatch):
    from app_web.blueprints import sse

    def fail_factory(**_kwargs):
        raise RuntimeError("fit failed")

    monkeypatch.setattr(sse, "_core_fitting_runtime", lambda: (None, None, None, fail_factory))
    events = sse._single_fit_events(["1", "2"], ["2", "4"], "polynomial", 40)
    assert next(events)[0] == "started"
    assert next(events)[0] == "progress"
    event, _payload = next(events)
    assert event == "error"
    acquired = sse._MP_SERIAL_LOCK.acquire(timeout=0.1)
    if acquired:
        sse._MP_SERIAL_LOCK.release()
    assert acquired, "the paused error consumer must not retain the global precision lock"


def test_single_fit_waiter_checks_disconnect_before_locking(monkeypatch):
    from app_web.blueprints import sse

    class NeverAcquire:
        calls = 0

        def acquire(self, **_kwargs):
            self.calls += 1
            return False

    lock = NeverAcquire()
    submitted = []

    def forbidden(*_args, **_kwargs):
        submitted.append(True)
        raise AssertionError("disconnected request reached fitting preparation")

    monkeypatch.setattr(sse, "_client_disconnected", lambda: True)
    monkeypatch.setattr(sse, "_MP_SERIAL_LOCK", lock)
    monkeypatch.setattr(sse, "_core_fitting_runtime", forbidden)
    events = list(sse._single_fit_events(["1", "2"], ["2", "4"], "polynomial", 40))
    assert events[-1][0] == "error"
    assert lock.calls == 0
    assert not submitted


def test_single_fit_checks_disconnect_again_after_lock_acquisition(monkeypatch):
    from app_web.blueprints import sse

    checks = iter((False, True))
    submitted = []
    monkeypatch.setattr(sse, "_client_disconnected", lambda: next(checks))
    monkeypatch.setattr(sse, "_core_fitting_runtime", lambda: submitted.append(True))
    events = list(sse._single_fit_events(["1", "2"], ["2", "4"], "polynomial", 40))
    assert events[-1][0] == "error"
    assert not submitted


@pytest.mark.timeout(2)
@pytest.mark.parametrize(
    "value",
    ["1e1000000000", "-1e999999999", "1_000_000_000_000_000_000"],
)
def test_parse_int_rejects_huge_decimal_exponents_promptly(value):
    script = (
        "from app_web.logic.common import _parse_int; "
        f"_parse_int({value!r})"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=1,
        check=False,
    )
    assert completed.returncode != 0
    assert "ValueError" in completed.stderr


def test_bootstrap_count_compares_decimal_before_integer_conversion(monkeypatch):
    from shared.statistics_workflow_specs import parse_bootstrap_resample_count

    with pytest.raises(ValueError) as exc:
        parse_bootstrap_resample_count("1e1000000000")
    assert "Bootstrap 重采样次数至多为" in str(exc.value)
    assert "1E+1000000000" in str(exc.value)


@pytest.mark.parametrize(
    "page,path,form",
    [
        ("extrapolation", "/", {"data_text": "A B\n1 2", "latex_precision": "1000000000"}),
        ("extrapolation", "/", {"data_text": "A B\n1 2", "result_digits": "1000000000"}),
        ("fit", "/fit", {"fit_data_text": "x y\n1 2", "fit_result_digits": "1000000000"}),
        ("fit", "/fit", {"fit_data_text": "x y\n1 2", "fit_latex_precision": "1000000000"}),
        ("error", "/error", {"uncert_data_text": "A\n1", "error_formula": "A", "error_result_digits": "1000000000"}),
        ("error", "/error", {"uncert_data_text": "A\n1", "error_formula": "A", "error_latex_precision": "1000000000"}),
        ("stats", "/stats", {"stats_data_text": "A\n1\n2", "stats_uncertainty_digits": "1000000000"}),
        ("stats", "/stats", {"stats_data_text": "A\n1\n2", "stats_digits": "1000000000"}),
        ("roots", "/roots", {"root_equations": "x-1", "root_unknowns": "x=1", "root_display_digits": "1000000000"}),
        ("roots", "/roots", {"root_equations": "x-1", "root_unknowns": "x=1", "root_uncertainty_digits": "1000000000"}),
        ("extrapolation", "/", {"data_text": "A B\n1 2", "latex_group_size": "1000000000"}),
        ("error", "/error", {"uncert_data_text": "A\n1", "error_formula": "A", "error_latex_group_size": "1000000000"}),
        ("fit", "/fit", {"fit_data_text": "x y\n1 2", "fit_latex_group_size": "1000000000"}),
        ("stats", "/stats", {"stats_data_text": "A\n1\n2", "stats_latex_group_size": "1000000000"}),
    ],
)
def test_display_digit_limits_are_checked_before_calculation(page, path, form, monkeypatch):
    from app_web.blueprints.page_execution import prepare_page
    from app_web.server import create_app
    from shared.compute_budget import ComputeBudgetError

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "webback"

    def forbidden(*_args, **_kwargs):
        pytest.fail("over-limit display digits reached a compute worker")

    with app.test_request_context(path, method="POST", data=form):
        job = prepare_page(page)
    assert isinstance(job.error, ComputeBudgetError)
    assert " / " in str(job.error)
    monkeypatch.setattr(threading.Thread, "start", forbidden)
    headers = {"X-CSRF-Token": "webback"}
    normal = client.post(path, data=form, headers=headers)
    assert normal.status_code == 200 and "flash error" in normal.get_data(as_text=True)
    stream = client.post(f"/api/run/{page}", data=form, headers=headers)
    assert stream.status_code == 200 and b"flash error" in stream.data


def test_high_precision_weighted_fit_latex_preserves_value_and_uncertainty():
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "webback"
    form = {
        "fit_data_text": (
            "x y sigma\n"
            "0 1.00000000000000000000000000000000000000000000000001 1e-20\n"
            "1 3.00000000000000000000000000000000000000000000000002 1e-20\n"
            "2 5.00000000000000000000000000000000000000000000000003 1e-20"
        ),
        "fit_mode": "polynomial",
        "fit_poly_degree": "1",
        "fit_x_column": "x",
        "fit_target_column": "y",
        "fit_sigma_column": "sigma",
        "fit_weighted": "on",
        "fit_mp_precision": "80",
        "fit_latex_precision": "80",
        "fit_result_digits": "1",
    }
    response = client.post("/fit", data=form, headers={"X-CSRF-Token": "webback"})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "1.00000000000000000000000000000000000000000000000001" in html
    assert "1.000000000000000000000(9)" in html


def test_extrapolation_latex_rendering_uses_request_precision(monkeypatch):
    import mpmath as mp

    from app_web.logic import extrapolation

    original = extrapolation._render_latex
    observed = []

    def capture_precision(*args, **kwargs):
        observed.append(mp.mp.dps)
        return original(*args, **kwargs)

    monkeypatch.setattr(extrapolation, "_render_latex", capture_precision)
    result = extrapolation._run_extrapolation(
        "A B C\n1 2 3\n",
        {"method": "quadratic", "mp_precision": "80", "latex_precision": "60"},
    )
    assert observed == [80]
    assert result.latex_text


def test_root_monte_carlo_samples_are_checked_before_calculation(monkeypatch):
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "webback"
    response = client.post(
        "/roots",
        data={
            "root_equations": "x-1",
            "root_unknowns": "x=1",
            "root_uncertainty_method": "monte_carlo",
            "root_mc_samples": "50001",
        },
        headers={"X-CSRF-Token": "webback"},
    )
    html = response.get_data(as_text=True)
    assert "flash error" in html

    monkeypatch.setattr(
        threading.Thread,
        "start",
        lambda *_args, **_kwargs: pytest.fail("over-budget root request started a worker"),
    )
    streamed = client.post(
        "/api/run/roots",
        data={"root_equations": "x-1", "root_unknowns": "x=1", "root_mc_samples": "50001"},
        headers={"X-CSRF-Token": "webback"},
    )
    assert streamed.status_code == 200 and b"flash error" in streamed.data


def test_root_monte_carlo_work_is_checked_before_calculation():
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "webback"
    response = client.post(
        "/roots",
        data={
            "root_equations": "x-1\ny-1",
            "root_unknowns": "x=1\ny=1",
            "root_uncertainty_method": "monte_carlo",
            "root_mc_samples": "25001",
        },
        headers={"X-CSRF-Token": "webback"},
    )
    assert "flash error" in response.get_data(as_text=True)


def test_huge_root_monte_carlo_count_is_a_budget_error():
    from app_web.blueprints.page_execution import prepare_page
    from app_web.server import create_app
    from shared.compute_budget import ComputeBudgetError

    app = create_app()
    with app.test_request_context(
        "/roots",
        method="POST",
        data={
            "root_equations": "x-1",
            "root_unknowns": "x=1",
            "root_mc_samples": "1e1000000000",
        },
    ):
        job = prepare_page("roots")
    assert isinstance(job.error, ComputeBudgetError)


def test_advanced_statistics_plot_failure_is_logged_and_warned(monkeypatch, caplog):
    from app_web.logic import statistics_advanced
    from datalab_core import statistics_grouped

    def fail(*_args, **_kwargs):
        raise RuntimeError("plot backend failed")

    monkeypatch.setattr(
        statistics_grouped,
        "statistics_grouped_mean_overview_spec_from_payload",
        fail,
        raising=False,
    )
    warnings = []
    plots = statistics_advanced._render_advanced_plots(
        "grouped_statistics", {}, {}, lang="en", warnings=warnings
    )
    assert plots == []
    assert warnings and " / " in warnings[0]
    assert "plot backend failed" in caplog.text


def test_leave_clears_every_name_joined_by_one_socket(monkeypatch):
    pytest.importorskip("flask_socketio")
    monkeypatch.setenv("DATALAB_WEB_SECRET", "test-only-secret")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    from app_web.security import generate_csrf_token
    from app_web.server import create_app_with_socketio

    app, socketio = create_app_with_socketio()
    app.config["TESTING"] = True
    client = app.test_client()
    client.get("/")
    with client.session_transaction() as session:
        token = generate_csrf_token()
        session["csrf_token"] = token
    created = client.post("/collab/session", headers={"X-CSRF-Token": token}).get_json()
    owner = socketio.test_client(app, namespace="/collab")
    for name in ("alice", "alias"):
        owner.emit(
            "join",
            {"session_id": created["session_id"], "join_token": created["join_token"], "participant": name},
            namespace="/collab",
        )
        owner.get_received(namespace="/collab")
    owner.emit("leave", {"session_id": created["session_id"]}, namespace="/collab")
    snapshot = client.get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["participants"] == []
