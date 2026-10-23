"""Daemon execution for update tasks that may outlive GUI shutdown."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal


class UpdateTaskThread(QObject):
    finished = Signal()

    def __init__(self, run: Callable[[], None]) -> None:
        super().__init__()
        self._run_task = run
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            self._run_task()
        finally:
            self.finished.emit()

    def start(self) -> None:
        self._thread.start()

    def isRunning(self) -> bool:
        return self._thread.is_alive()

    def wait(self, timeout_ms: int) -> bool:
        self._thread.join(max(timeout_ms, 0) / 1000)
        return not self.isRunning()
