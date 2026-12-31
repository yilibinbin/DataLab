from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Ensure the DataLab project root is importable regardless of pytest rootdir/import-mode.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Test environment: default DATALAB_DEBUG=1 so the _security_shim
# unsafe-mode fallback is available when a future refactor breaks
# ``app_web.security``. Production keeps this unset — a broken
# security import raises RuntimeError and refuses to start.
# Contributors running the full suite don't need to remember the env
# var; specific tests can still override via
# ``DATALAB_DEBUG=0 pytest tests/...``.
#
# Limitation: a test that wants to pin the *production fail-fast*
# behaviour cannot ``monkeypatch.delenv("DATALAB_DEBUG")`` and re-
# import ``_security_shim`` — Python's import cache makes the env
# var only read once at first import, and that import is already
# done by the time the test runs. Such tests must spawn a fresh
# Python subprocess with a clean environment, e.g.::
#
#     subprocess.run(
#         [sys.executable, "-c", "import app_web.server"],
#         env={"PATH": os.environ["PATH"]},  # NO DATALAB_DEBUG
#         check=False,
#     )
#
# and inspect the return code / stderr there.
os.environ.setdefault("DATALAB_DEBUG", "1")


@pytest.fixture(autouse=True)
def _restore_mpmath_precision():
    """Tests that set the process-wide mpmath precision must not leak it into later tests."""
    from mpmath import mp

    previous = mp.prec
    yield
    mp.prec = previous


@pytest.fixture(autouse=True)
def _isolate_qt_user_state(request, tmp_path, monkeypatch):
    if not {"qtbot", "qapp"}.intersection(request.fixturenames):
        return

    from PySide6.QtCore import QSettings

    from shared import settings_store, update_payload

    # NativeFormat ignores QSettings.setPath() on macOS; use an explicit INI file.
    monkeypatch.setattr(
        settings_store,
        "QSettings",
        lambda _organization, _application: QSettings(
            str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
        ),
    )
    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path / "update-cache")


@pytest.fixture(autouse=True)
def _flush_deferred_qt_deletes(_isolate_qt_user_state):
    """Destroy widgets pytest-qt closed with deleteLater() before the next test starts.

    pytest-qt only calls processEvents(), which skips deferred deletions, so closed
    windows otherwise accumulate until a later test spins an event loop and pays for
    hundreds of them at once (seen as a multi-second stall that timed out waitUntil).
    Depends on _isolate_qt_user_state so LIFO teardown flushes deletions after qtbot
    closes widgets and while monkeypatched QSettings/cache paths are still active,
    with a bounded loop for chained destroyed -> deleteLater() signals.
    """
    yield
    qtcore = sys.modules.get("PySide6.QtCore")
    if qtcore is not None and qtcore.QCoreApplication.instance() is not None:
        for _ in range(3):
            qtcore.QCoreApplication.sendPostedEvents(None, qtcore.QEvent.Type.DeferredDelete)
