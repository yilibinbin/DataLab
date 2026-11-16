"""Desktop update-check controller and state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import time
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Protocol

from app_desktop.update_dialogs import (
    build_post_update_notice,
    build_update_message,
    build_update_titles,
)
from shared.bilingual import _dual_msg, _split_dual
from app_desktop.update_download_worker import _accepts_keyword
from app_desktop.update_task_thread import UpdateTaskThread
from app_desktop.update_installer import (
    cleanup_stale_staging_dirs,
    launch_installer as launch_platform_installer,
)
from shared.update_checker import (
    RELEASES_URL,
    ReleaseInfo,
    UpdateCheckResult,
    current_version,
    normalize_version_tag,
)
from shared.update_checker import check_for_updates as default_check_for_updates
from shared.update_payload import (
    InstallerAsset,
    UpdateCacheLock,
    UpdatePayload,
    UpdatePayloadError,
    download_and_verify_installer,
    installer_partial_path,
    resolve_update_payload_for_release,
)
from shared.update_preferences import CachedReleaseNotes, UpdatePreferences


logger = logging.getLogger(__name__)


class UpdateState(Enum):
    IDLE = "idle"
    CHECKING = "checking"
    DOWNLOADING = "downloading"
    LAUNCHING = "launching"


class UpdateWindow(Protocol):
    def is_english(self) -> bool: ...
    def ask_update(self, title: str, message: str, *, was_skipped: bool = False) -> str: ...
    def warning(self, title: str, message: str) -> None: ...
    def information(self, title: str, message: str) -> None: ...
    def exit_for_update(self) -> None: ...


class UpdatePreferencesLike(Protocol):
    def auto_update_enabled(self) -> bool: ...
    def set_auto_update_enabled(self, enabled: bool) -> None: ...
    def should_auto_check(self, now: datetime) -> bool: ...
    def mark_checked(self, when: datetime) -> None: ...
    def is_skipped(self, version: str) -> bool: ...
    def skip_version(self, version: str) -> None: ...
    def cached_release_notes(self) -> CachedReleaseNotes | None: ...
    def consume_version_changed_notice(self, current_version: str) -> bool: ...

    def cache_release_notes(
        self,
        *,
        version: str,
        notes: str,
        url: str,
        published_at: str,
    ) -> None: ...


@dataclass
class UpdateController:
    window: UpdateWindow
    preferences: UpdatePreferencesLike | None = None
    check_for_updates: Callable[..., UpdateCheckResult] = default_check_for_updates
    resolve_payload: Callable[[ReleaseInfo, str], UpdatePayload] | None = None
    download_installer: Callable[[InstallerAsset], Path] = download_and_verify_installer
    launch_installer: Callable[[Path, InstallerAsset], bool] | None = None
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    check_timeout: float = 30.0
    state: UpdateState = UpdateState.IDLE
    _download_thread: Any | None = field(default=None, init=False, repr=False)
    _download_worker: Any | None = field(default=None, init=False, repr=False)
    _download_bridge: Any | None = field(default=None, init=False, repr=False)
    _download_dialog: Any | None = field(default=None, init=False, repr=False)
    _download_lock: UpdateCacheLock | None = field(default=None, init=False, repr=False)
    _check_thread: Any | None = field(default=None, init=False, repr=False)
    _check_worker: Any | None = field(default=None, init=False, repr=False)
    _check_bridge: Any | None = field(default=None, init=False, repr=False)
    _verify_thread: Any | None = field(default=None, init=False, repr=False)
    _verify_worker: Any | None = field(default=None, init=False, repr=False)
    _verify_bridge: Any | None = field(default=None, init=False, repr=False)

    _check_generation: int = field(default=0, init=False, repr=False)
    _check_tasks: dict[int, tuple[Any, Any, Any]] = field(default_factory=dict, init=False, repr=False)
    _check_timer: Any | None = field(default=None, init=False, repr=False)
    _check_progress: Any | None = field(default=None, init=False, repr=False)
    _closing: bool = field(default=False, init=False, repr=False)
    _download_partial: Path | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        cleanup_stale_staging_dirs()
        if self.preferences is None:
            self.preferences = UpdatePreferences()
        if self.launch_installer is None:
            self.launch_installer = self._launch_platform

    def auto_update_enabled(self) -> bool:
        return self._preferences.auto_update_enabled()

    def set_auto_update_enabled(self, enabled: bool) -> None:
        self._preferences.set_auto_update_enabled(enabled)

    def check_now(self) -> None:
        if self.state is not UpdateState.IDLE:
            self.window.warning("Update", "An update operation is already in progress.")
            return
        self._run_check(manual=True)

    def maybe_auto_check(self) -> None:
        if self.state is not UpdateState.IDLE:
            return
        if not self._preferences.should_auto_check(self.now()):
            return
        self._run_check(manual=False)

    def maybe_show_startup_update_notice(self) -> None:
        cached = self._preferences.cached_release_notes()
        if cached is None:
            return
        version = current_version()
        if normalize_version_tag(cached.version) != normalize_version_tag(version):
            return
        if not self._preferences.consume_version_changed_notice(version):
            return
        message = build_post_update_notice(
            version=version,
            notes=cached.notes,
            url=cached.url,
            published_at=cached.published_at,
            lang=self._lang(),
        )
        self.window.information("Update Complete", message)

    def _run_check(self, *, manual: bool) -> None:
        self.state = UpdateState.CHECKING
        if self._qt_application_is_running():
            self._start_check_worker(manual)
            return
        try:
            try:
                result = self.check_for_updates()
            except Exception as exc:  # noqa: BLE001 - update checks should degrade gracefully
                result = UpdateCheckResult(
                    status="unavailable",
                    current_version="",
                    error=str(exc) or type(exc).__name__,
                )
            if not manual:
                self._preferences.mark_checked(self.now())
                if result.status == "unavailable":
                    logger.warning("Automatic update check failed: %s", result.error)
            self._handle_result(result, manual=manual)
        finally:
            if self.state not in {UpdateState.DOWNLOADING, UpdateState.LAUNCHING}:
                self.state = UpdateState.IDLE

    def _start_check_worker(self, manual: bool) -> None:
        from PySide6.QtCore import QObject, QTimer, Signal, Slot
        from shiboken6 import isValid

        controller = self
        self._check_generation += 1
        generation = self._check_generation
        deadline = time.monotonic() + self.check_timeout if self.check_timeout > 0 else None
        timeout_message = _dual_msg("检查更新超时", "Update check timed out")

        class CheckWorker(QObject):
            completed = Signal(object, object, str)

            def __init__(self) -> None:
                super().__init__()
                self.cancelled = threading.Event()

            def cancel(self) -> None:
                self.cancelled.set()

            def remaining(self, default: float) -> float:
                if self.cancelled.is_set():
                    raise UpdatePayloadError(_dual_msg("检查已取消", "Update check cancelled"))
                if deadline is None:
                    return default
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(timeout_message)
                return min(default, remaining)

            @Slot()
            def run(self) -> None:
                try:
                    timeout = self.remaining(10.0)
                    check = controller.check_for_updates
                    result = check(timeout=timeout) if _accepts_keyword(check, "timeout") else check()
                    timeout = self.remaining(30.0)
                    payload = None
                    error = ""
                    if result.status == "update-available" and result.release is not None:
                        try:
                            payload = controller._resolve_payload(
                                result.release, result.current_version, timeout=timeout
                            )
                        except Exception as exc:  # noqa: BLE001
                            error = str(exc) or type(exc).__name__
                    self.remaining(30.0)
                    self.completed.emit(result, payload, error)
                except Exception as exc:  # noqa: BLE001
                    self.completed.emit(
                        UpdateCheckResult(status="unavailable", current_version="", error=str(exc)),
                        None,
                        "",
                    )

        class CheckBridge(QObject):
            @Slot()
            def timed_out(self) -> None:
                if controller._closing or generation != controller._check_generation:
                    return
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining > 0:
                        timer.start(max(1, int(remaining * 1000) + 1))
                        return
                controller._check_generation += 1
                worker.cancel()
                if progress is not None and isValid(progress):
                    progress.close()
                controller.state = UpdateState.IDLE
                if manual:
                    controller.window.warning(
                        build_update_titles(controller._lang()).check_failed, timeout_message
                    )
                else:
                    controller._preferences.mark_checked(controller.now())
                    logger.warning("Automatic update check timed out")

            @Slot(object, object, str)
            def completed(self, result: UpdateCheckResult, payload: UpdatePayload | None, error: str) -> None:
                if controller._closing or generation != controller._check_generation:
                    return
                timer.stop()
                if progress is not None and isValid(progress):
                    progress.close()
                if not manual:
                    controller._preferences.mark_checked(controller.now())
                    if error or result.status == "unavailable":
                        logger.warning("Automatic update check failed: %s", error or result.error)
                if error:
                    if manual and result.release is not None:
                        titles = build_update_titles(controller._lang())
                        release_url = result.release.html_url or RELEASES_URL
                        controller.window.warning(
                            titles.manual_update_required,
                            controller._manual_update_required_message(
                                UpdatePayloadError(error), release_url, controller._lang()
                            ),
                        )
                        controller.state = UpdateState.IDLE
                        return
                    result = UpdateCheckResult(
                        status="unavailable", current_version=result.current_version, error=error
                    )
                controller._handle_result(result, manual=manual, resolved_payload=payload)
                if controller.state not in {UpdateState.DOWNLOADING, UpdateState.LAUNCHING}:
                    controller.state = UpdateState.IDLE

            @Slot()
            def thread_finished(self) -> None:
                controller._check_tasks.pop(generation, None)
                if controller._check_thread is thread:
                    controller._clear_check_refs()
                timer.deleteLater()
                if not controller._closing and progress is not None and isValid(progress):
                    progress.deleteLater()
                self.deleteLater()

        progress = None
        if manual:
            from PySide6.QtWidgets import QProgressDialog

            progress = QProgressDialog(
                "Checking for updates…" if self._lang() == "en" else "正在检查更新…",
                "", 0, 0, self.window if hasattr(self.window, "isVisible") else None,
            )
            progress.setCancelButton(None)
            progress.setWindowTitle("Update" if self._lang() == "en" else "更新")
            progress.setMinimumDuration(0)
            progress.show()
        worker = CheckWorker()
        thread = UpdateTaskThread(worker.run)
        bridge = CheckBridge()
        timer = QTimer(bridge)
        timer.setSingleShot(True)
        timer.timeout.connect(bridge.timed_out)
        worker.completed.connect(bridge.completed)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(bridge.thread_finished)
        self._check_thread = thread
        self._check_worker = worker
        self._check_bridge = bridge
        self._check_timer = timer
        self._check_progress = progress
        self._check_tasks[generation] = (thread, worker, bridge)
        if deadline is not None:
            # Round up: Qt millisecond granularity must not fire before the deadline.
            timer.start(max(1, int(max(deadline - time.monotonic(), 0) * 1000) + 1))
        thread.start()

    def _handle_result(
        self,
        result: UpdateCheckResult,
        *,
        manual: bool,
        resolved_payload: UpdatePayload | None = None,
    ) -> None:
        lang = self._lang()
        titles = build_update_titles(lang)
        if result.status == "unavailable":
            if manual:
                self.window.warning(
                    titles.check_failed,
                    self._check_failed_message(result.error, lang),
                )
            return

        if result.status != "update-available" or result.release is None:
            if manual:
                self.window.information(
                    titles.up_to_date,
                    self._up_to_date_message(result.current_version, lang),
                )
            return

        try:
            payload = resolved_payload or self._resolve_payload(result.release, result.current_version)
        except (UpdatePayloadError, OSError) as exc:
            if manual:
                release_url = result.release.html_url or RELEASES_URL
                self.window.warning(
                    titles.manual_update_required,
                    self._manual_update_required_message(exc, release_url, lang),
                )
            return

        was_skipped = self._preferences.is_skipped(payload.version)
        if was_skipped and not manual:
            return

        message = build_update_message(
            payload,
            result.current_version,
            self._lang(),
            was_skipped=was_skipped,
        )
        choice = self.window.ask_update(titles.available, message, was_skipped=was_skipped)
        if choice == "skip":
            self._preferences.skip_version(payload.version)
            return
        if choice != "update":
            return

        self._download_and_launch(payload)

    def _resolve_payload(
        self, release: ReleaseInfo, current_version: str, *, timeout: float = 30.0
    ) -> UpdatePayload:
        if self.resolve_payload is not None:
            if _accepts_keyword(self.resolve_payload, "timeout"):
                return self.resolve_payload(release, current_version, timeout=timeout)
            return self.resolve_payload(release, current_version)
        return resolve_update_payload_for_release(
            release, current_version=current_version, timeout=timeout
        )

    def _download_and_launch(self, payload: UpdatePayload) -> None:
        self.state = UpdateState.DOWNLOADING
        if not self._qt_application_is_running():
            self._download_and_launch_blocking(payload)
            return

        try:
            lock = UpdateCacheLock()
            lock.__enter__()
        except Exception as exc:  # noqa: BLE001 - injected update hooks must not wedge state
            self.state = UpdateState.IDLE
            self.window.warning(
                build_update_titles(self._lang()).update_failed,
                self._update_failed_message(str(exc) or type(exc).__name__),
            )
            return

        try:
            self._start_download_worker(payload, lock)
        except Exception as exc:  # noqa: BLE001 - injected update hooks must not wedge state
            lock.__exit__(None, None, None)
            self.state = UpdateState.IDLE
            self.window.warning(
                build_update_titles(self._lang()).update_failed,
                self._update_failed_message(str(exc) or type(exc).__name__),
            )
            return

    def _download_and_launch_blocking(self, payload: UpdatePayload) -> None:
        try:
            with UpdateCacheLock():
                path = self.download_installer(payload.asset)
                launched = self._cache_launch_result(path, payload)
        except Exception as exc:  # noqa: BLE001 - injected update hooks must not wedge state
            self.state = UpdateState.IDLE
            self.window.warning(
                build_update_titles(self._lang()).update_failed,
                self._update_failed_message(str(exc) or type(exc).__name__),
            )
            return

        if launched:
            self.window.exit_for_update()
        else:
            self.state = UpdateState.IDLE

    def _start_download_worker(self, payload: UpdatePayload, lock: UpdateCacheLock) -> None:
        from PySide6.QtCore import QObject, Slot
        from PySide6.QtWidgets import QWidget

        from app_desktop.update_download_worker import UpdateDownloadWorker
        from app_desktop.update_progress_dialog import UpdateProgressDialog

        controller = self

        class DownloadCompletionBridge(QObject):
            def __init__(self) -> None:
                super().__init__()
                self.path: Path | None = None
                self.error: str | None = None
                self.was_cancelled = False

            @Slot(Path)
            def finished(self, path: Path) -> None:
                self.path = path

            @Slot(str)
            def failed(self, error: str) -> None:
                self.error = error

            @Slot()
            def cancelled(self) -> None:
                self.was_cancelled = True

            @Slot()
            def thread_finished(self) -> None:
                if controller._closing:
                    controller._release_download_lock()
                    return
                if self.was_cancelled:
                    controller._download_cancelled()
                    return
                if worker.is_cancelled():
                    controller._download_cancelled()
                    return
                if self.error is not None:
                    controller._download_failed(self.error)
                    return
                if self.path is not None:
                    controller._download_finished(self.path, payload)

        parent = self.window if isinstance(self.window, QWidget) else None
        dialog = UpdateProgressDialog(payload.asset, self._lang(), parent)
        self._download_partial = installer_partial_path(payload.asset)
        worker = UpdateDownloadWorker(payload.asset, self.download_installer)
        thread = UpdateTaskThread(worker.run)
        bridge = DownloadCompletionBridge()

        self._download_lock = lock
        self._download_dialog = dialog
        self._download_thread = thread
        self._download_worker = worker
        self._download_bridge = bridge

        worker.progress.connect(dialog.update_progress)
        dialog.cancel_clicked.connect(worker.cancel)
        worker.finished.connect(bridge.finished)
        worker.failed.connect(bridge.failed)
        worker.cancelled.connect(bridge.cancelled)
        thread.finished.connect(bridge.thread_finished)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._download_thread_finished)

        dialog.show()
        thread.start()

    def _clear_check_refs(self) -> None:
        self._check_thread = None
        self._check_worker = None
        self._check_bridge = None
        self._check_timer = None
        self._check_progress = None

    def _clear_verify_refs(self) -> None:
        self._verify_thread = None
        self._verify_worker = None
        self._verify_bridge = None

    def _verify_thread_finished(self) -> None:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self._clear_verify_refs)

    def _download_finished(self, path: Path, payload: UpdatePayload) -> None:
        self._close_download_dialog()
        if self._qt_application_is_running():
            self._start_verify_launch_worker(path, payload)
            return
        try:
            launched = self._cache_launch_result(path, payload)
        except Exception as exc:  # noqa: BLE001 - launcher errors should show as update failure
            self.state = UpdateState.IDLE
            self.window.warning(
                build_update_titles(self._lang()).update_failed,
                self._update_failed_message(str(exc) or type(exc).__name__),
            )
            return
        finally:
            self._release_download_lock()
        if launched:
            self.window.exit_for_update()
        else:
            self.state = UpdateState.IDLE

    def _start_verify_launch_worker(self, path: Path, payload: UpdatePayload) -> None:
        from PySide6.QtCore import QObject, Signal, Slot
        from PySide6.QtWidgets import QProgressDialog

        from shared.update_payload import verify_installer_file

        controller = self
        progress = QProgressDialog(
            "Verifying update…" if self._lang() == "en" else "正在验证更新…",
            "", 0, 0, self.window,
        )
        progress.setCancelButton(None)
        progress.setWindowTitle("Update" if self._lang() == "en" else "更新")
        progress.setMinimumDuration(0)
        progress.show()

        class VerifyWorker(QObject):
            completed = Signal(bool, str)

            @Slot()
            def run(self) -> None:
                try:
                    verify_installer_file(path, payload.asset)
                    if controller._closing:
                        return
                    launched = controller._launch_installer(path, payload.asset)
                    self.completed.emit(launched, "")
                except Exception as exc:  # noqa: BLE001
                    self.completed.emit(False, str(exc) or type(exc).__name__)

        class VerifyBridge(QObject):
            @Slot(bool, str)
            def completed(self, launched: bool, error: str) -> None:
                controller._release_download_lock()
                if controller._closing:
                    return
                progress.close()
                if error:
                    controller.state = UpdateState.IDLE
                    controller.window.warning(
                        build_update_titles(controller._lang()).update_failed,
                        controller._update_failed_message(error)
                    )
                elif launched:
                    controller.window.exit_for_update()
                else:
                    controller.state = UpdateState.IDLE

        self._preferences.cache_release_notes(
            version=payload.version,
            notes=payload.notes,
            url=payload.release_url,
            published_at=payload.published_at,
        )
        self.state = UpdateState.LAUNCHING
        worker = VerifyWorker()
        thread = UpdateTaskThread(worker.run)
        bridge = VerifyBridge()
        worker.completed.connect(bridge.completed)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(controller._verify_thread_finished)
        self._verify_thread = thread
        self._verify_worker = worker
        self._verify_bridge = bridge
        thread.start()

    def _download_failed(self, error: str) -> None:
        self._close_download_dialog()
        self._release_download_lock()
        self.state = UpdateState.IDLE
        self.window.warning(
            build_update_titles(self._lang()).update_failed,
            self._update_failed_message(error),
        )

    def _download_cancelled(self) -> None:
        self._close_download_dialog()
        if self._download_partial is not None:
            try:
                self._download_partial.unlink(missing_ok=True)
            except OSError:
                logger.warning("Unable to remove cancelled update partial", exc_info=True)
            self._download_partial = None
        self._release_download_lock()
        self.state = UpdateState.IDLE

    def _cache_launch_result(self, path: Path, payload: UpdatePayload) -> bool:
        self._preferences.cache_release_notes(
            version=payload.version,
            notes=payload.notes,
            url=payload.release_url,
            published_at=payload.published_at,
        )
        self.state = UpdateState.LAUNCHING
        return self._launch_installer(path, payload.asset)

    def _close_download_dialog(self) -> None:
        if self._download_dialog is not None:
            if hasattr(self._download_dialog, "finish_and_close"):
                self._download_dialog.finish_and_close()
            else:
                self._download_dialog.close()
            self._download_dialog = None

    def _release_download_lock(self) -> None:
        if self._download_lock is not None:
            self._download_lock.__exit__(None, None, None)
            self._download_lock = None

    def _download_thread_finished(self) -> None:
        try:
            from PySide6.QtCore import QTimer
        except ImportError:
            self._clear_download_thread_refs()
            return
        QTimer.singleShot(0, self._clear_download_thread_refs)

    def _clear_download_thread_refs(self) -> None:
        self._download_thread = None
        self._download_worker = None
        self._download_bridge = None

    def cancel_and_wait(self, timeout_ms: int = 2000) -> None:
        self._closing = True
        self._check_generation += 1
        if self._check_timer is not None:
            self._check_timer.stop()
        if self._check_progress is not None:
            self._check_progress.close()
        check_tasks = list(self._check_tasks.values())
        workers = [self._download_worker, self._verify_worker, self._check_worker]
        workers.extend(worker for _, worker, _ in check_tasks if worker is not self._check_worker)
        for worker in workers:
            if worker is not None and hasattr(worker, "cancel"):
                worker.cancel()
        all_stopped = True
        threads = [self._download_thread, self._verify_thread, self._check_thread]
        threads.extend(thread for thread, _, _ in check_tasks if thread is not self._check_thread)
        for thread in threads:
            if thread is None:
                continue
            try:
                if thread.isRunning() and not thread.wait(timeout_ms):
                    logger.warning("Update task still running after shutdown wait; leaving daemon to finish")
                    all_stopped = False
            except RuntimeError:
                all_stopped = False
        if self._download_partial is not None:
            try:
                self._download_partial.unlink(missing_ok=True)
            except OSError:
                logger.warning("Unable to remove partial update during shutdown", exc_info=True)
        self._close_download_dialog()
        if all_stopped:
            self._release_download_lock()

    def _qt_application_is_running(self) -> bool:
        try:
            from PySide6.QtWidgets import QApplication, QWidget
        except ImportError:
            return False
        return QApplication.instance() is not None and isinstance(self.window, QWidget)

    def _launch_platform(self, path: Path, asset: InstallerAsset) -> bool:
        launch_platform_installer(
            path,
            platform_key=asset.platform_key,
            expected_sha256=asset.sha256,
            expected_size=asset.size_bytes,
        )
        return True

    def _launch_installer(self, path: Path, asset: InstallerAsset) -> bool:
        if self.launch_installer is None:
            return self._launch_platform(path, asset)
        return self.launch_installer(path, asset)

    def _update_failed_message(self, error: str) -> str:
        if " / " not in error:
            error = _dual_msg(
                f"更新失败：{error or '未知错误'}", f"Update failed: {error or 'unknown error'}"
            )
        zh, en = _split_dual(error)
        return en if self._lang() == "en" else zh

    def _check_failed_message(self, error: str | None, lang: str) -> str:
        if lang == "en":
            return (
                f"Unable to check for updates: {error or 'unknown error'}\n\n"
                f"{RELEASES_URL}"
            )
        return f"无法检查更新：{error or '未知错误'}\n\n{RELEASES_URL}"

    def _up_to_date_message(self, current_version: str, lang: str) -> str:
        if lang == "en":
            return f"Version {current_version} is already up to date."
        return f"版本 {current_version} 已是最新版本。"

    def _manual_update_required_message(
        self,
        error: Exception,
        release_url: str,
        lang: str,
    ) -> str:
        if lang == "en":
            return f"Automatic installation is unavailable: {error}\n\n{release_url}"
        return f"自动安装不可用：{error}\n\n{release_url}"

    def _lang(self) -> str:
        return "en" if self.window.is_english() else "zh"

    @property
    def _preferences(self) -> UpdatePreferencesLike:
        if self.preferences is None:
            self.preferences = UpdatePreferences()
        return self.preferences
