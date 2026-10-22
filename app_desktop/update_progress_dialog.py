"""Installer update download progress dialog."""

from __future__ import annotations

from PySide6.QtGui import QCloseEvent
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QProgressBar, QVBoxLayout, QWidget

from shared.update_payload import DownloadProgress, InstallerAsset


class UpdateProgressDialog(QDialog):
    cancel_clicked = Signal()
    def __init__(self, asset: InstallerAsset, lang: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lang = lang
        self._allow_close = False
        self.setWindowTitle("Updating DataLab" if lang == "en" else "正在更新 DataLab")
        self.setModal(True)

        self._label = QLabel(self)
        self._bar = QProgressBar(self)
        self._bar.setRange(0, 100)
        self.cancel_requested = False
        self.cancel_button = QPushButton("Cancel" if lang == "en" else "取消", self)
        self.cancel_button.clicked.connect(self._cancel)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)
        layout.addWidget(self.cancel_button)

        self.update_progress(DownloadProgress(0, asset.size_bytes, 0.0))

    def reject(self) -> None:
        if self._allow_close:
            super().reject()
        else:
            self._cancel()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self._cancel()

    def _cancel(self) -> None:
        if self.cancel_requested:
            return
        self.cancel_requested = True
        self.cancel_clicked.emit()
        self.cancel_button.setEnabled(False)
        self._label.setText("Cancelling…" if self._lang == "en" else "正在取消…")

    def finish_and_close(self) -> None:
        self._allow_close = True
        self.close()

    def update_progress(self, progress: DownloadProgress) -> None:
        percent = int(progress.fraction * 100)
        done = progress.downloaded_bytes / (1024 * 1024)
        total = progress.total_bytes / (1024 * 1024) if progress.total_bytes else 0.0
        speed = progress.bytes_per_second / (1024 * 1024)
        self._bar.setValue(percent)
        if self._lang == "en":
            self._label.setText(
                f"Downloading update: {done:.2f} / {total:.2f} MB, {speed:.2f} MB/s"
            )
            return
        self._label.setText(f"正在下载更新：{done:.2f} / {total:.2f} MB，{speed:.2f} MB/s")
