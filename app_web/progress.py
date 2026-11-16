"""Request-local progress hooks; ordinary POSTs need no callback."""
from contextlib import contextmanager
from contextvars import ContextVar
from collections.abc import Callable, Iterator

from shared.cancellation import check_cancelled

_REPORTER: ContextVar[Callable[[str], None] | None] = ContextVar('web_stage_reporter', default=None)


@contextmanager
def stage_reporting(callback: Callable[[str], None]) -> Iterator[None]:
    token = _REPORTER.set(callback)
    try:
        yield
    finally:
        _REPORTER.reset(token)


def report_stage(name: str) -> None:
    check_cancelled()
    callback = _REPORTER.get()
    if callback is not None:
        callback(name)
