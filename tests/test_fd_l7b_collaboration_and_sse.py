from __future__ import annotations

import time
import threading

import pytest

pytest.importorskip("flask_socketio")


@pytest.fixture
def collab_app(monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_SECRET", "test-only-secret-do-not-use")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    from app_web.server import create_app_with_socketio

    app, socketio = create_app_with_socketio()
    app.config["TESTING"] = True
    return app, socketio


def _post_session(client, app):
    from app_web.security import generate_csrf_token

    client.get("/")
    with app.test_request_context():
        with client.session_transaction() as sess:
            token = generate_csrf_token()
            sess["csrf_token"] = token
    return client.post("/collab/session", headers={"X-CSRF-Token": token})


def _join(client, session_id, token, name):
    client.emit(
        "join",
        {"session_id": session_id, "join_token": token, "participant": name},
        namespace="/collab",
    )
    client.get_received(namespace="/collab")


def test_leave_from_unjoined_socket_does_not_remove_participant(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    alice = sio.test_client(app, namespace="/collab")
    attacker = sio.test_client(app, namespace="/collab")
    _join(alice, created["session_id"], created["join_token"], "alice")

    attacker.emit("leave", {"session_id": created["session_id"], "participant": "alice"}, namespace="/collab")

    snapshot = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["participants"] == ["alice"]


def test_leave_only_removes_own_membership_and_broadcasts(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    alice = sio.test_client(app, namespace="/collab")
    bob = sio.test_client(app, namespace="/collab")
    _join(alice, created["session_id"], created["join_token"], "alice")
    _join(bob, created["session_id"], created["join_token"], "bob")

    bob.emit("leave", {"session_id": created["session_id"], "participant": "alice"}, namespace="/collab")

    events = alice.get_received(namespace="/collab")
    assert any(e["name"] == "left" and e["args"][0]["participant"] == "bob" for e in events)
    snapshot = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["participants"] == ["alice"]


def test_leave_cannot_target_a_different_session(collab_app):
    app, sio = collab_app
    first = _post_session(app.test_client(), app).get_json()
    alice = sio.test_client(app, namespace="/collab")
    _join(alice, first["session_id"], first["join_token"], "alice")
    second = _post_session(app.test_client(), app).get_json()

    alice.emit("leave", {"session_id": second["session_id"], "participant": "alice"}, namespace="/collab")

    response = app.test_client().get(
        f"/collab/session/{first['session_id']}",
        headers={"X-Collab-Token": first["join_token"]},
    )
    assert response.status_code == 200
    assert response.get_json()["participants"] == ["alice"]


def test_normal_leave_removes_sender_and_broadcasts(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    alice = sio.test_client(app, namespace="/collab")
    bob = sio.test_client(app, namespace="/collab")
    _join(alice, created["session_id"], created["join_token"], "alice")
    _join(bob, created["session_id"], created["join_token"], "bob")

    bob.emit("leave", {"session_id": created["session_id"], "participant": "bob"}, namespace="/collab")

    events = alice.get_received(namespace="/collab")
    assert any(e["name"] == "left" and e["args"][0]["participant"] == "bob" for e in events)
    snapshot = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["participants"] == ["alice"]


def test_collab_create_rate_limit_is_enabled_explicitly_in_testing(collab_app, monkeypatch):
    app, _ = collab_app
    monkeypatch.setenv("DATALAB_COLLAB_ENABLE_RATE_LIMIT", "1")
    monkeypatch.setattr("app_web.blueprints.collaborate.COLLAB_RATE_MAX_REQUESTS", 1)
    client = app.test_client()

    assert _post_session(client, app).status_code == 200
    response = _post_session(client, app)
    assert response.status_code == 429
    assert " / " in response.get_json()["error"]


def test_collab_capacity_refuses_to_evict_online_session(collab_app, monkeypatch):
    app, sio = collab_app
    from app_web.blueprints import collaborate

    monkeypatch.setattr(collaborate, "MAX_LIVE_SESSIONS", 1)
    created = _post_session(app.test_client(), app).get_json()
    owner = sio.test_client(app, namespace="/collab")
    _join(owner, created["session_id"], created["join_token"], "alice")

    response = _post_session(app.test_client(), app)

    assert response.status_code == 503
    existing = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    )
    assert existing.status_code == 200
    assert existing.get_json()["participants"] == ["alice"]


def test_collab_capacity_reclaims_empty_sessions(collab_app, monkeypatch):
    app, _ = collab_app
    from app_web.blueprints import collaborate

    monkeypatch.setattr(collaborate, "MAX_LIVE_SESSIONS", 1)
    assert _post_session(app.test_client(), app).status_code == 200
    assert _post_session(app.test_client(), app).status_code == 200


def test_sse_deadline_cancels_submit_and_releases_lock(monkeypatch):
    from app_web import server
    from app_web.blueprints import sse

    # Cold scientific imports are outside the generator's deadline budget.
    sse._core_fitting_runtime()

    class Status:
        SUCCEEDED = object()
        CANCELLED = object()

    class Envelope:
        status = Status.CANCELLED
        payload = {"message": "cancelled"}

    observed = []

    def service_factory(cancellation_checker=None):
        class Service:
            def submit(self, request):
                started = time.monotonic()
                while time.monotonic() - started < 1:
                    if cancellation_checker and cancellation_checker():
                        observed.append(True)
                        return Envelope()
                    time.sleep(0.005)
                return Envelope()
        return Service()

    monkeypatch.setattr(sse, "MAX_SSE_WALLCLOCK_SECONDS", 0.03)
    monkeypatch.setattr(sse, "_core_fitting_runtime", lambda: (lambda **kw: object(), lambda p: p, Status, service_factory))
    app = server.create_app()
    app.config["TESTING"] = True
    started = time.monotonic()
    response = app.test_client().get(
        "/api/fit/stream?x=1,2,3&y=2,4,6&model=polynomial", buffered=True,
    )
    body = response.data.decode("utf-8")
    elapsed = time.monotonic() - started

    assert '"error": "Timeout"' in body
    assert observed
    assert elapsed < 0.8
    assert sse._MP_SERIAL_LOCK.acquire(timeout=0.05)
    sse._MP_SERIAL_LOCK.release()


def test_sse_deadline_covers_lock_wait(monkeypatch):
    from app_web.blueprints import sse

    monkeypatch.setattr(sse, "MAX_SSE_WALLCLOCK_SECONDS", 0.03)
    class Status:
        SUCCEEDED = object()
        CANCELLED = object()

    class Envelope:
        status = object()
        payload = {"message": "not cancelled"}

    class Service:
        def submit(self, request):
            return Envelope()

    monkeypatch.setattr(
        sse,
        "_core_fitting_runtime",
        lambda: (lambda **kwargs: object(), lambda payload: payload, Status, lambda **kwargs: Service()),
    )
    lock_held = threading.Event()

    def hold_lock() -> None:
        with sse._MP_SERIAL_LOCK:
            lock_held.set()
            time.sleep(0.5)

    holder = threading.Thread(target=hold_lock)
    holder.start()
    assert lock_held.wait(timeout=0.05)
    started = time.monotonic()
    events = list(sse._single_fit_events(["0", "1"], ["1", "2"], "polynomial", 50))
    elapsed = time.monotonic() - started
    holder.join()

    assert events[-1][0] == "error"
    assert events[-1][1]["error"] == "Timeout"
    assert elapsed < 0.5


def test_sse_client_disconnect_signal_is_available(monkeypatch):
    from app_web import server
    from app_web.blueprints import sse
    from flask import has_request_context

    class ClosedInput:
        closed = True

    app = server.create_app()
    observed = []

    def events():
        observed.append(has_request_context())
        yield ("started", {})

    with app.test_request_context("/"):
        monkeypatch.setitem(sse.request.environ, "wsgi.input", ClosedInput())
        assert sse._client_disconnected()
        response = sse.build_sse_response(events())
        next(iter(response.response))
    assert observed == [True]


def test_fitter_gradient_checks_cancellation():
    from datalab_core.session import CoreJobCancelled, external_cancellation_scope
    from fitting.hp_fitter import _solve_seed_from_gradients

    with external_cancellation_scope(lambda: True):
        with pytest.raises(CoreJobCancelled):
            _solve_seed_from_gradients((lambda value: value - 1,), (0,))


def test_expired_online_session_survives_sweep_and_full_capacity(collab_app, monkeypatch):
    from app_web.blueprints import collaborate

    app, sio = collab_app
    monkeypatch.setattr(collaborate, "MAX_LIVE_SESSIONS", 1)
    created = _post_session(app.test_client(), app).get_json()
    owner = sio.test_client(app, namespace="/collab")
    _join(owner, created["session_id"], created["join_token"], "alice")
    future = collaborate._monotonic() + collaborate.SESSION_IDLE_TTL_SECONDS + 1
    monkeypatch.setattr(collaborate, "_monotonic", lambda: future)

    def snapshot():
        return app.test_client().get(
            f"/collab/session/{created['session_id']}",
            headers={"X-Collab-Token": created["join_token"]},
        )

    # authenticate/get triggers the TTL sweep, without refreshing activity.
    assert snapshot().status_code == 200
    assert _post_session(app.test_client(), app).status_code == 503
    assert snapshot().get_json()["participants"] == ["alice"]
    owner.disconnect(namespace="/collab")


def _socket_session(app, sio, client):
    from flask import session

    captured = []

    @sio.on("test_capture_session", namespace="/collab")
    def capture_session():
        captured.append(session._get_current_object())

    client.emit("test_capture_session", namespace="/collab")
    return captured[0]


def test_leave_revokes_authorization_and_rejects_state_update(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    alice = sio.test_client(app, namespace="/collab")
    bob = sio.test_client(app, namespace="/collab")
    _join(alice, created["session_id"], created["join_token"], "alice")
    _join(bob, created["session_id"], created["join_token"], "bob")
    auth = _socket_session(app, sio, bob)
    bob.emit("leave", {"session_id": created["session_id"]}, namespace="/collab")
    bob.get_received(namespace="/collab")
    alice.get_received(namespace="/collab")
    bob.emit("state_update", {
        **created, "patch": {"title": "after leave"},
    }, namespace="/collab")
    assert any(e["name"] == "error" and e["args"][0]["code"] == "not_joined"
               for e in bob.get_received(namespace="/collab"))
    assert created["session_id"] not in auth.get("collab_joined_sessions", [])
    snapshot = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["shared_state"] == {}
    assert not any(e["name"] == "state_update" for e in alice.get_received(namespace="/collab"))
    # A new successful join restores the connection's authorization.
    _join(bob, created["session_id"], created["join_token"], "bob")
    bob.emit("state_update", {**created, "patch": {"title": "rejoined"}}, namespace="/collab")
    assert any(e["name"] == "state_update" for e in alice.get_received(namespace="/collab"))


def test_state_update_requires_current_sid_membership(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    client = sio.test_client(app, namespace="/collab")
    auth = _socket_session(app, sio, client)
    # Simulate a stale Flask grant without a live sid membership.
    auth["collab_joined_sessions"] = [created["session_id"]]
    client.emit("state_update", {**created, "patch": {"title": "stale"}}, namespace="/collab")
    assert any(e["name"] == "error" and e["args"][0]["code"] == "not_joined"
               for e in client.get_received(namespace="/collab"))
    snapshot = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    ).get_json()
    assert snapshot["shared_state"] == {}


def test_disconnect_clears_all_session_authorizations(collab_app):
    app, sio = collab_app
    client = sio.test_client(app, namespace="/collab")
    for _ in range(2):
        created = _post_session(app.test_client(), app).get_json()
        _join(client, created["session_id"], created["join_token"], "alice")
    auth = _socket_session(app, sio, client)
    assert len(auth["collab_joined_sessions"]) == 2
    client.disconnect(namespace="/collab")
    assert not auth.get("collab_joined_sessions")


def test_repeated_join_from_one_socket_does_not_leave_a_ghost_participant(collab_app, monkeypatch):
    from app_web.blueprints import collaborate

    app, sio = collab_app
    monkeypatch.setattr(collaborate, "MAX_LIVE_SESSIONS", 1)
    created = _post_session(app.test_client(), app).get_json()
    client = sio.test_client(app, namespace="/collab")
    _join(client, created["session_id"], created["join_token"], "alice")
    _join(client, created["session_id"], created["join_token"], "alice")
    client.disconnect(namespace="/collab")
    future = collaborate._monotonic() + collaborate.SESSION_IDLE_TTL_SECONDS + 1
    monkeypatch.setattr(collaborate, "_monotonic", lambda: future)

    response = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    )
    assert response.status_code == 404
    assert _post_session(app.test_client(), app).status_code == 200


def test_two_sockets_with_the_same_name_each_hold_a_slot(collab_app):
    app, sio = collab_app
    created = _post_session(app.test_client(), app).get_json()
    first = sio.test_client(app, namespace="/collab")
    second = sio.test_client(app, namespace="/collab")
    _join(first, created["session_id"], created["join_token"], "alice")
    _join(second, created["session_id"], created["join_token"], "alice")
    first.disconnect(namespace="/collab")
    response = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    )
    assert response.get_json()["participants"] == ["alice"]
    second.disconnect(namespace="/collab")


def test_concurrent_duplicate_joins_from_one_socket_count_once(collab_app, monkeypatch):
    from app_web.blueprints import collaborate

    app, sio = collab_app
    monkeypatch.setattr(collaborate, "MAX_LIVE_SESSIONS", 1)
    created = _post_session(app.test_client(), app).get_json()
    client = sio.test_client(app, namespace="/collab")

    counts: list[bool] = []
    original_join = collaborate.SessionRegistry.join

    def slow_join(self, session_id, participant, token, *, count=True):
        counts.append(count)
        time.sleep(0.2)  # widen the check-then-act window
        return original_join(self, session_id, participant, token, count=count)

    monkeypatch.setattr(collaborate.SessionRegistry, "join", slow_join)
    payload = {"session_id": created["session_id"], "join_token": created["join_token"], "participant": "alice"}
    workers = [
        threading.Thread(target=client.emit, args=("join", payload), kwargs={"namespace": "/collab"})
        for _ in range(2)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=5)
    assert sorted(counts) == [False, True]

    client.disconnect(namespace="/collab")
    future = collaborate._monotonic() + collaborate.SESSION_IDLE_TTL_SECONDS + 1
    monkeypatch.setattr(collaborate, "_monotonic", lambda: future)
    response = app.test_client().get(
        f"/collab/session/{created['session_id']}",
        headers={"X-Collab-Token": created["join_token"]},
    )
    assert response.status_code == 404
