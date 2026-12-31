"""Helpers for keeping Socket.IO membership and registry state aligned."""
from __future__ import annotations

from collections.abc import MutableMapping
from typing import Protocol


class _Registry(Protocol):
    def leave(self, session_id: str, participant: str) -> None: ...


def leave_session_memberships(
    lock,
    memberships_by_sid: MutableMapping[str, set[tuple[str, str]]],
    registry: _Registry,
    sid: str | None,
    session_id: str,
) -> list[str]:
    """Remove every name held by one connection for a particular session."""
    if not sid:
        return []
    with lock:
        memberships = memberships_by_sid.get(sid, set())
        names = sorted(name for joined_id, name in memberships if joined_id == session_id)
        if not names:
            return []
        for name in names:
            registry.leave(session_id, name)
            memberships.discard((session_id, name))
        if not memberships:
            memberships_by_sid.pop(sid, None)
    return names
