"""Keep registry mutations and Socket.IO delivery in the same event order."""
from functools import wraps
from threading import Lock


def ordered_events():
    """One decorator/lock per registry, outside sid and registry locks.

    Handlers must not call another decorated handler synchronously.
    """
    lock = Lock()

    def decorate(handler):
        @wraps(handler)
        def ordered(*args, **kwargs):
            with lock:
                return handler(*args, **kwargs)

        return ordered

    return decorate
