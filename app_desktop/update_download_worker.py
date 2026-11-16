"""Qt worker for installer update downloads."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from inspect import Parameter, signature
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from shared.update_payload import DownloadProgress, InstallerAsset


logger = logging.getLogger(__name__)


class UpdateDownloadWorker(QObject):
    progress = Signal(object)
    finished = Signal(Path)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        asset: InstallerAsset,
        downloader: Callable[..., Path],
    ) -> None:
        super().__init__()
        self._asset = asset
        self._downloader = downloader
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    @Slot()
    def run(self) -> None:
        try:
            kwargs: dict[str, object] = {}
            if _accepts_keyword(self._downloader, "progress_callback"):
                kwargs["progress_callback"] = self._emit_progress
            if _accepts_keyword(self._downloader, "cancel_check"):
                kwargs["cancel_check"] = self._cancel_event.is_set
            path = self._downloader(self._asset, **kwargs) if kwargs else self._downloader(self._asset)
        except Exception as exc:  # noqa: BLE001 - surface injected downloader errors to UI
            if self._cancel_event.is_set():
                self.cancelled.emit()
                return
            self.failed.emit(str(exc) or type(exc).__name__)
            return
        if self._cancel_event.is_set():
            self.cancelled.emit()
            return
        self.finished.emit(path)

    def _emit_progress(self, progress: DownloadProgress) -> None:
        try:
            self.progress.emit(progress)
        except Exception:  # noqa: BLE001 - progress reporting is best-effort
            logger.exception("Update download progress callback failed")


def _accepts_keyword(downloader: Callable[..., Path], name: str) -> bool:
    try:
        parameters = signature(downloader).parameters.values()
    except (TypeError, ValueError):
        return True
    return any(
        parameter.kind is Parameter.VAR_KEYWORD
        or parameter.name == name
        for parameter in parameters
    )


def _accepts_progress_callback(downloader: Callable[..., Path]) -> bool:
    return _accepts_keyword(downloader, "progress_callback")
