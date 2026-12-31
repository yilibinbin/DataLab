"""The per-user process limit for LaTeX is opt-in (user decision 2026-11-16).

RLIMIT_NPROC counts every process of the user, so a fixed default broke XeLaTeX
("I can't write on file document.pdf") on busy desktops. CPU, memory and file-size
limits stay on by default.
"""

from __future__ import annotations

import importlib

import pytest

resource = pytest.importorskip("resource")


def _reload(monkeypatch: pytest.MonkeyPatch, value: str | None):
    if value is None:
        monkeypatch.delenv("DATALAB_LATEX_MAX_PROC", raising=False)
    else:
        monkeypatch.setenv("DATALAB_LATEX_MAX_PROC", value)
    import app_web.latex_security as latex_security

    return importlib.reload(latex_security)


def _applied_limits(monkeypatch: pytest.MonkeyPatch, module) -> dict[int, int]:
    applied: dict[int, int] = {}
    monkeypatch.setattr(module.resource, "getrlimit", lambda _kind: (module.resource.RLIM_INFINITY, module.resource.RLIM_INFINITY))
    monkeypatch.setattr(module.resource, "setrlimit", lambda kind, limits: applied.__setitem__(kind, limits[0]))
    module._preexec_limit_resources()
    return applied


@pytest.fixture(autouse=True)
def _restore_module(monkeypatch: pytest.MonkeyPatch):
    yield
    monkeypatch.undo()
    import app_web.latex_security as latex_security

    importlib.reload(latex_security)


@pytest.mark.parametrize("value", [None, "", "  "])
def test_process_limit_is_off_unless_configured(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    module = _reload(monkeypatch, value)
    assert module.LATEX_MAX_PROCESSES is None
    applied = _applied_limits(monkeypatch, module)
    assert resource.RLIMIT_NPROC not in applied
    assert applied[resource.RLIMIT_CPU] == module.LATEX_MAX_CPU_TIME
    assert applied[resource.RLIMIT_AS] == module.LATEX_MAX_MEMORY
    assert applied[resource.RLIMIT_FSIZE] == module.LATEX_MAX_FILE_SIZE


def test_explicit_process_limit_is_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _reload(monkeypatch, "4096")
    assert module.LATEX_MAX_PROCESSES == 4096
    assert _applied_limits(monkeypatch, module)[resource.RLIMIT_NPROC] == 4096
