"""Opt-in factories and development entrypoint; never binds a port."""
from unittest.mock import Mock

import pytest

from app_web import server


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_SECRET", "l8c-test-secret")
    monkeypatch.delenv("DATALAB_ENABLE_COLLAB", raising=False)
    monkeypatch.delenv("DATALAB_DEBUG", raising=False)
    monkeypatch.delenv("DATALAB_HOST", raising=False)


def test_default_factory_disables_collab():
    app, sio = server.create_app_with_socketio()
    assert app.test_client().get("/collab/session/missing").status_code == 404
    assert "collab" not in app.blueprints
    assert sio is None
    assert 'id="collab-open"' not in app.test_client().get("/").text


@pytest.mark.parametrize("flag", ["1", "true", "yes"])
def test_enabled_factory_registers_collab(monkeypatch, flag):
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", flag)
    app, sio = server.create_app_with_socketio()
    assert sio is not None
    assert "collab" in app.blueprints
    assert app.config["COLLAB_ENABLED"] is True


@pytest.mark.parametrize("enabled,host,debug,allowed", [
    (False, "0.0.0.0", False, True),
    (True, "127.0.0.1", False, True),
    (True, "localhost", False, True),
    (True, "::1", False, True),
    (True, "0.0.0.0", False, False),
    (True, "0.0.0.0", True, True),
])
def test_main_startup_policy(monkeypatch, capsys, enabled, host, debug, allowed):
    app, sio = Mock(), Mock()
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1" if enabled else "0")
    monkeypatch.setenv("DATALAB_HOST", host)
    monkeypatch.setenv("DATALAB_DEBUG", "1" if debug else "0")
    monkeypatch.setattr(server, "create_app", lambda: app)
    monkeypatch.setattr(server, "create_app_with_socketio", lambda: (app, sio))
    assert server.main() == (0 if allowed else 1)
    if not enabled:
        app.run.assert_called_once()
        sio.run.assert_not_called()
    elif allowed:
        assert sio.run.call_args.kwargs["allow_unsafe_werkzeug"] is True
    else:
        sio.run.assert_not_called()
        assert "生产" in capsys.readouterr().err
