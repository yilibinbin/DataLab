"""Real Socket.IO test clients; no listening server."""
import pytest

from app_web.blueprints import collaborate
from app_web.server import create_app_with_socketio


@pytest.fixture
def collab(monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_SECRET", "l8c-secret")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    app, sio = create_app_with_socketio()
    app.config["TESTING"] = True
    client = app.test_client()
    client.get("/")
    with client.session_transaction() as sess:
        token = sess["csrf_token"]
    data = client.post("/collab/session", headers={"X-CSRF-Token": token}).get_json()
    return app, sio, data


def join(sio, app, data, name):
    client = sio.test_client(app, namespace="/collab")
    client.emit("join", {**data, "participant": name}, namespace="/collab")
    return client


def test_joiner_receives_snapshot_only_itself(collab):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    alice.get_received("/collab")
    alice.emit("state_update", {**data, "patch": {"extrapolation": {"data": "123"}}}, namespace="/collab")
    bob = join(sio, app, data, "bob")
    events = bob.get_received("/collab")
    state = next((e["args"][0] for e in events if e["name"] == "session_state"), None)
    assert state == {"session_id": data["session_id"], "participants": ["alice", "bob"], "shared_state": {"extrapolation": {"data": "123"}}}
    peers = alice.get_received("/collab")
    assert any(e["name"] == "joined" for e in peers)
    assert not any(e["name"] == "session_state" for e in peers)


def test_disconnect_broadcasts_left(collab):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    bob = join(sio, app, data, "bob")
    alice.get_received("/collab")
    bob.disconnect(namespace="/collab")
    assert any(e["name"] == "left" and e["args"][0]["participant"] == "bob" for e in alice.get_received("/collab"))


def test_empty_room_survives_refresh_then_expires(collab, monkeypatch):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    alice.disconnect(namespace="/collab")
    again = join(sio, app, data, "alice")
    assert any(e["name"] == "joined" for e in again.get_received("/collab"))
    again.emit("leave", data, namespace="/collab")
    again.disconnect(namespace="/collab")
    future = collaborate._monotonic() + collaborate.SESSION_IDLE_TTL_SECONDS + 1
    monkeypatch.setattr(collaborate, "_monotonic", lambda: future)
    assert app.test_client().get(f'/collab/session/{data["session_id"]}', headers={"X-Collab-Token": data["join_token"]}).status_code == 404


def test_query_token_is_rejected(collab):
    app, _, data = collab
    client = app.test_client()
    url = f'/collab/session/{data["session_id"]}'
    assert client.get(url, query_string={"token": data["join_token"]}).status_code == 404
    assert client.get(url, headers={"X-Collab-Token": data["join_token"]}).status_code == 200


def test_voluntary_leaver_no_longer_receives_room_patches(collab):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    bob = join(sio, app, data, "bob")
    bob.emit("leave", data, namespace="/collab")
    bob.get_received("/collab")
    alice.emit("state_update", {**data, "patch": {"fit": {"x": "1"}}}, namespace="/collab")
    assert not any(e["name"] == "state_update" for e in bob.get_received("/collab"))


@pytest.mark.parametrize("after_room_entry", [False, True])
def test_join_snapshot_is_ordered_with_concurrent_updates(collab, monkeypatch, after_room_entry):
    import threading

    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    bob = sio.test_client(app, namespace="/collab")
    gate, release, update_done = threading.Event(), threading.Event(), threading.Event()
    original = collaborate.join_room

    def gated_join(room):
        if after_room_entry:
            original(room)
        gate.set()
        assert release.wait(5)
        if not after_room_entry:
            original(room)

    monkeypatch.setattr(collaborate, "join_room", gated_join)
    joining = threading.Thread(target=lambda: bob.emit("join", {**data, "participant": "bob"}, namespace="/collab"))

    def update():
        alice.emit("state_update", {**data, "patch": {"fit": {"x": "new"}}}, namespace="/collab")
        update_done.set()

    joining.start()
    assert gate.wait(5)
    updating = threading.Thread(target=update)
    updating.start()
    update_done.wait(.2)
    release.set()
    joining.join(5)
    updating.join(5)
    assert not joining.is_alive() and not updating.is_alive()
    replay = {}
    for event in bob.get_received("/collab"):
        if event["name"] == "session_state":
            replay = event["args"][0]["shared_state"]
        if event["name"] == "state_update":
            replay.update(event["args"][0]["patch"])
    assert replay == {"fit": {"x": "new"}}
