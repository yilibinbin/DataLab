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
    assert state == {"version": 1, "session_id": data["session_id"], "participants": ["alice", "bob"], "shared_state": {"extrapolation": {"data": "123"}}}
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


def test_interleaved_updates_echo_versions_and_converge(collab):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    bob = join(sio, app, data, "bob")
    for client in (alice, bob):
        snapshot = next(e["args"][0] for e in client.get_received("/collab") if e["name"] == "session_state")
        assert snapshot.get("version") == 0
    # Both edit before either consumes the other client's update.
    for client, value in ((alice, "A"), (bob, "B")):
        client.emit("state_update", {**data, "patch": {"fit": {"data_text": value}}, "client_sequence": 1}, namespace="/collab")
    traces = []
    acknowledgements = []
    for client in (alice, bob):
        events = client.get_received("/collab")
        updates = [e["args"][0] for e in events if e["name"] == "state_update"]
        acknowledgements.append([e["args"][0] for e in events if e["name"] == "state_ack"])
        ack_index = next(i for i, e in enumerate(events) if e["name"] == "state_ack")
        assert events[ack_index - 1]["name"] == "state_update"
        assert events[ack_index - 1]["args"][0]["version"] == events[ack_index]["args"][0]["version"]
        traces.append(updates)
        assert [u["version"] for u in updates] == [1, 2]
        assert [u["patch"]["fit"]["data_text"] for u in updates] == ["A", "B"]
        assert all(set(u) == {"patch", "version"} for u in updates)
    # The submitting connection receives a version-bound acknowledgement;
    # the room-wide packets contain no connection identifier.
    assert acknowledgements == [
        [{"client_sequence": 1, "version": 1}],
        [{"client_sequence": 1, "version": 2}],
    ]
    snapshot = app.test_client().get(f'/collab/session/{data["session_id"]}', headers={"X-Collab-Token": data["join_token"]}).get_json()
    assert snapshot["version"] == 2
    assert snapshot["shared_state"] == {"fit": {"data_text": "B"}}
    # Rejected updates never advance the version.
    bob.emit("state_update", {**data, "patch": {"fit": {"data_text": "x" * 65536}}, "client_sequence": 2}, namespace="/collab")
    error = next(e["args"][0] for e in bob.get_received("/collab") if e["name"] == "error")
    assert error == {"code": "patch_too_large", "client_sequence": 2}
    carol = join(sio, app, data, "carol")
    state = next(e["args"][0] for e in carol.get_received("/collab") if e["name"] == "session_state")
    assert state["version"] == 2 and state["shared_state"] == snapshot["shared_state"]

    # Replay the actual server packets through two isolated production JS clients.
    import json
    from test_fd_l8c_frontend import node
    from test_fd_l8c_review import HARNESS

    node("function makeClient(id) {" + HARNESS + r"""
      socket.id=id;
      return {start, api, patch, handlers, hidden:s.sheet._hiddenEl};
    }
    """ + "const acks=" + json.dumps(acknowledgements) + ";const traces=" + json.dumps(traces) + r""";
    (async()=>{
      const clients = [makeClient('alice'), makeClient('bob')];
      for (let i=0;i<2;i++) {
        const c=clients[i]; await c.start();
        c.hidden.value=i===0?'A':'B'; c.api.sendStateUpdate(c.patch(c.hidden.value));
      }
      // Bob consumes reversed delivery; snapshots allow safe stale dropping.
      traces[1].reverse();
      for (let i=0;i<2;i++) for (const packet of traces[i]) clients[i].handlers.state_update(packet);
      for (let i=0;i<2;i++) clients[i].handlers.state_ack(acks[i][0]);
      for (const c of clients) require('node:assert/strict').equal(c.hidden.value,'B');
    })();
    """)


def test_newer_update_contains_other_pages_when_older_version_is_dropped(collab):
    app, sio, data = collab
    alice = join(sio, app, data, "alice")
    alice.get_received("/collab")
    for patch in ({"fit": {"data_text": "A"}}, {"stats": {"data_text": "B"}}):
        alice.emit("state_update", {**data, "patch": patch}, namespace="/collab")
    updates = [e["args"][0] for e in alice.get_received("/collab") if e["name"] == "state_update"]
    assert updates[-1]["version"] == 2
    assert updates[-1]["patch"] == {"fit": {"data_text": "A"}, "stats": {"data_text": "B"}}


def test_registry_versions_match_atomic_snapshots_under_concurrent_writers():
    from concurrent.futures import ThreadPoolExecutor

    registry = collaborate.SessionRegistry()
    session = registry.create()
    before = registry.get(session.session_id)

    def update(value):
        snapshot = registry.set_state(session.session_id, {"value": value}, session.join_token)
        return value, snapshot

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update, range(12)))
    assert sorted(snapshot.version for _, snapshot in results) == list(range(1, 13))
    for value, snapshot in results:
        assert snapshot.shared_state == {"value": value}
    last = max((snapshot for _, snapshot in results), key=lambda snapshot: snapshot.version)
    current = registry.get(session.session_id)
    assert current.version == 12 and current.shared_state == last.shared_state
    assert before.version == 0 and before.shared_state == {}


def test_text_draft_two_clients_replay_real_server_packets(collab):
    import json
    import shutil
    import subprocess
    from test_fd_l8c_frontend import node, ROOT
    from test_fd_l8c_review import HARNESS

    executable = shutil.which('node')
    if not executable:
        pytest.skip('node unavailable')
    setup = 'function makeClient() {' + HARNESS + r'''
      return {enterUI, handlers, sent, sheet:s.sheet, tick, edit(value) {
        s.sheet._textViewEl.value=value;
        s.sheet._textViewEl.dispatchEvent(new FakeEvent('input'));
        tick(300);
      }, open() {s.sheet._openModal();tick(100);s.sheet._toggleView();tick(300);sent.length=0;}};
    }
    async function prepare() {
      const a=makeClient(), b=makeClient(); await a.enterUI(); await b.enterUI(); a.open();
      const before=a.sheet._hiddenEl.value;
      a.edit(Array(51).fill('x').join('\t'));
      const assert=require('node:assert/strict');
      assert.equal(a.sent.length,0);
      assert.equal(a.sheet._hiddenEl.value,before);
      assert.equal(b.sheet._hiddenEl.value,before);
      assert.equal(a.sheet.serialize(),b.sheet.serialize());
      assert.equal(a.sheet._textViewEl.value,Array(51).fill('x').join('\t'));
      a.edit('A\tB\n7\t8');
      return [a,b];
    }
    '''
    result = subprocess.run([executable, '-e', setup + r'''
      (async()=>{const [a]=await prepare();console.log(JSON.stringify(a.sent));})();
    '''], cwd=ROOT, capture_output=True, text=True, check=True)
    submissions = json.loads(result.stdout)
    assert len(submissions) == 1
    app, sio, data = collab
    clients = [join(sio, app, data, name) for name in ('alice', 'bob')]
    for client in clients:
        client.get_received('/collab')
    submission = submissions[0]
    assert submission.pop('name') == 'state_update'
    clients[0].emit('state_update', {**submission, **data}, namespace='/collab')
    traces = [client.get_received('/collab') for client in clients]
    assert [e['name'] for e in traces[0]] == ['state_update', 'state_ack']
    assert [e['name'] for e in traces[1]] == ['state_update']
    node(setup + 'const traces=' + json.dumps(traces) + r''';
      (async()=>{
        const clients=await prepare();
        clients.forEach((client,i)=>traces[i].forEach(e=>client.handlers[e.name](e.args[0])));
        const assert=require('node:assert/strict');
        for(const c of clients) assert.equal(c.sheet._hiddenEl.value,'A\tB\n7\t8');
        // The sender's text view is committed through its real table toggle.
        clients[0].sheet._toggleView();
        assert.equal(clients[0].sheet.serialize(),clients[1].sheet.serialize());
      })();
    ''')
