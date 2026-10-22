"""UI-neutral cooperative cancellation shared by services and compute packages."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event
from typing import TypeAlias

CancellationChecker: TypeAlias = Callable[[], bool]


class CoreJobCancelled(Exception):
    """Raised inside migrated core handlers when cooperative cancellation is requested."""


@dataclass
class _CancellationToken:
    request_id: str
    external_checker: CancellationChecker | None = None
    _event: Event = field(default_factory=Event)

    def cancel(self) -> None:
        self._event.set()

    def is_cancelled(self) -> bool:
        if self._event.is_set():
            return True
        if self.external_checker is None:
            return False
        try:
            return bool(self.external_checker())
        except Exception:
            return True


_CURRENT_CANCELLATION_TOKEN: ContextVar[_CancellationToken | None] = ContextVar(
    "datalab_core_current_cancellation_token",
    default=None,
)


def cancellation_requested() -> bool:
    """Return whether the currently submitted core job has been cancelled."""

    token = _CURRENT_CANCELLATION_TOKEN.get()
    return bool(token is not None and token.is_cancelled())


def check_cancelled() -> None:
    """Raise ``CoreJobCancelled`` if the current core job should stop."""

    if cancellation_requested():
        raise CoreJobCancelled("Core job was cancelled.")


@contextmanager
def external_cancellation_scope(checker: CancellationChecker | None) -> Iterator[None]:
    """Make ``check_cancelled()`` honor ``checker`` inside this ``with`` block.

    For compute entry points that run outside ``SessionService`` (e.g. the
    fitting-comparison path, which calls ``run_fitting_comparison`` directly from
    both frontends) but still need cooperative cancellation. Passing ``None``
    leaves the current token untouched. The token is process-local via a
    ContextVar and restored on exit, so nested/concurrent jobs stay isolated.
    """

    if checker is None:
        yield
        return
    token = _CancellationToken(request_id="external", external_checker=checker)
    reset = _CURRENT_CANCELLATION_TOKEN.set(token)
    try:
        yield
    finally:
        _CURRENT_CANCELLATION_TOKEN.reset(reset)


