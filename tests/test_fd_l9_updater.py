from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path
from typing import Any

import pytest


class _Response:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = iter(chunks)

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_: object) -> bool:
        return False

    def read(self, _size: int) -> bytes:
        return next(self._chunks, b"")


@pytest.fixture(autouse=True)
def _isolate_update_user_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from PySide6.QtCore import QSettings

    from shared import settings_store, update_payload

    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(
        settings_store,
        "QSettings",
        lambda _organization, _application: QSettings(
            str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
        ),
    )
    store = settings_store.SettingsStore()
    assert Path(store._store.fileName()) == tmp_path / "settings.ini"


def _asset(data: bytes, url: str = "https://objects.githubusercontent.com/pkg") -> Any:
    from shared.update_payload import InstallerAsset

    return InstallerAsset(
        platform_key="macos",
        name="DataLab.pkg",
        url=url,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )


def test_default_update_state_is_isolated(tmp_path: Path) -> None:
    from shared.settings_store import SettingsStore
    from shared.update_payload import UpdateCacheLock, update_cache_dir
    from shared.update_preferences import UpdatePreferences

    # Check the cache path before creating a lock or opening any settings file.
    assert update_cache_dir() == tmp_path / "cache"
    store = SettingsStore()
    assert Path(store._store.fileName()) == tmp_path / "settings.ini"
    preferences = UpdatePreferences(store)
    assert not preferences.auto_update_enabled()
    preferences.cache_release_notes(version="2.3.0", notes="test", url="", published_at="")
    assert preferences.cached_release_notes().notes == "test"
    with UpdateCacheLock():
        assert (tmp_path / "cache" / ".update.lock").is_file()
    assert not (tmp_path / "cache" / ".update.lock").exists()


def test_download_can_cancel_and_removes_partial_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from shared import update_payload
    from shared.update_payload import UpdatePayloadError, download_and_verify_installer

    data = b"a" * 8
    checks = iter([False, True])
    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(update_payload, "_urlopen", lambda *_: _Response([data[:4], data[4:]]))

    with pytest.raises(UpdatePayloadError, match="cancel"):
        download_and_verify_installer(_asset(data), cancel_check=lambda: next(checks))

    assert not (tmp_path / "DataLab.pkg.part").exists()
    assert not (tmp_path / "DataLab.pkg").exists()


def test_download_rejects_stalled_stream_and_cleans_partial(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from shared import update_payload
    from shared.update_payload import UpdatePayloadError, download_and_verify_installer

    data = b"a" * 8
    clock = iter([0.0, 0.0, 0.0, 0.0, 5.0])
    monkeypatch.setattr(update_payload.time, "monotonic", lambda: next(clock, 5.0))
    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(update_payload, "_urlopen", lambda *_: _Response([data[:4], data[4:]]))

    with pytest.raises(UpdatePayloadError, match="stalled"):
        download_and_verify_installer(_asset(data), stall_timeout=1.0)

    assert not (tmp_path / "DataLab.pkg.part").exists()


def test_download_rejects_total_timeout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from shared import update_payload
    from shared.update_payload import UpdatePayloadError, download_and_verify_installer

    data = b"a" * 8
    clock = iter([0.0, 0.0, 2.0, 2.0])
    monkeypatch.setattr(update_payload.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(update_payload, "update_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(update_payload, "_urlopen", lambda *_: _Response([data[:4], data[4:]]))

    with pytest.raises(UpdatePayloadError, match="timed out"):
        download_and_verify_installer(_asset(data), total_timeout=1.0)


@pytest.mark.parametrize(
    "url",
    [
        "http://objects.githubusercontent.com/pkg",
        "https://evil.example/pkg",
        "https://github.com.evil.example/pkg",
    ],
)
def test_download_url_policy_rejects_non_https_or_untrusted_host(url: str) -> None:
    from shared.update_payload import UpdatePayloadError, validate_download_url

    with pytest.raises(UpdatePayloadError):
        validate_download_url(url)


def test_download_url_policy_accepts_github_asset_hosts() -> None:
    from shared.update_payload import validate_download_url

    for host in (
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    ):
        assert validate_download_url(f"https://{host}/pkg").startswith("https://")


def test_installer_is_copied_to_private_directory_and_rechecked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app_desktop import update_installer

    source = tmp_path / "DataLab.exe"
    data = b"installer"
    source.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    captured: list[list[str]] = []
    monkeypatch.setattr(update_installer.platform, "system", lambda: "Windows")
    monkeypatch.setattr(update_installer.subprocess, "Popen", lambda argv: captured.append(argv))

    result = update_installer.launch_installer(
        source,
        platform_key="windows-x64",
        expected_sha256=digest,
        expected_size=len(data),
    )

    staged = Path(result.argv[0])
    assert staged != source
    assert staged.read_bytes() == data
    assert captured == [[str(staged), "/VERYSILENT", "/NORESTART"]]
    assert (staged.parent.stat().st_mode & 0o777) == 0o700


def test_installer_rejects_staged_file_tampered_before_launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app_desktop import update_installer

    source = tmp_path / "DataLab.exe"
    data = b"installer"
    source.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(update_installer.platform, "system", lambda: "Windows")
    monkeypatch.setattr(update_installer.subprocess, "Popen", lambda _argv: pytest.fail("must not launch"))

    def tamper(staged: Path) -> None:
        staged.write_bytes(b"tampered!")

    with pytest.raises(update_installer.InstallerLaunchError, match="sha256"):
        update_installer.launch_installer(
            source,
            platform_key="windows-x64",
            expected_sha256=digest,
            expected_size=len(data),
            before_launch=tamper,
        )


def test_verify_worker_runs_launcher_off_gui_thread(qtbot: Any, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QWidget

    from app_desktop.update_controller import UpdateController

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.warnings: list[tuple[str, str]] = []
            self.exited = False

        def is_english(self) -> bool:
            return True

        def warning(self, title: str, message: str) -> None:
            self.warnings.append((title, message))

        def information(self, *_: object) -> None:
            pass

        def exit_for_update(self) -> None:
            self.exited = True

    window = Window()
    qtbot.addWidget(window)
    installer = tmp_path / "DataLab.pkg"
    installer.write_bytes(b"installer")
    caller = threading.get_ident()
    threads: list[int] = []
    controller = UpdateController(
        window,
        launch_installer=lambda _path, _asset: threads.append(threading.get_ident()) or True,
    )
    controller._download_finished(installer, _payload(installer))
    qtbot.waitUntil(lambda: bool(window.exited or window.warnings), timeout=3000)
    assert window.exited, window.warnings
    assert threads and threads[0] != caller
    qtbot.waitUntil(lambda: controller._verify_thread is None, timeout=3000)


def test_qt_update_check_runs_off_gui_thread_and_timer_stays_responsive(qtbot: Any) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QWidget

    from app_desktop.update_controller import UpdateController
    from shared.update_checker import UpdateCheckResult

    class Window(QWidget):
        def is_english(self) -> bool:
            return True

        def warning(self, *_: object) -> None:
            pass

        def information(self, *_: object) -> None:
            pass

        def exit_for_update(self) -> None:
            pass

    window = Window()
    qtbot.addWidget(window)
    ticks: list[bool] = []

    def slow_check() -> UpdateCheckResult:
        time.sleep(0.15)
        return UpdateCheckResult(status="up-to-date", current_version="2.3.0", latest_version="2.3.0")

    controller = UpdateController(window, check_for_updates=slow_check)
    QTimer.singleShot(20, lambda: ticks.append(True))
    controller.check_now()
    qtbot.waitUntil(lambda: controller.state.value == "idle", timeout=2000)
    assert ticks


def test_qt_update_check_reports_total_timeout(qtbot: Any) -> None:
    from PySide6.QtWidgets import QWidget

    from app_desktop.update_controller import UpdateController
    from shared.update_checker import UpdateCheckResult

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.warnings: list[tuple[str, str]] = []

        def is_english(self) -> bool:
            return True

        def warning(self, title: str, message: str) -> None:
            self.warnings.append((title, message))

        def information(self, *_: object) -> None:
            pass

        def exit_for_update(self) -> None:
            pass

    window = Window()
    qtbot.addWidget(window)

    def slow_check() -> UpdateCheckResult:
        time.sleep(0.08)
        return UpdateCheckResult(status="up-to-date", current_version="2.3.0", latest_version="2.3.0")

    controller = UpdateController(window, check_for_updates=slow_check, check_timeout=0.01)
    controller.check_now()
    qtbot.waitUntil(lambda: bool(window.warnings), timeout=2000)
    assert "timed out" in window.warnings[0][1].lower()


def test_qt_manifest_failure_uses_manual_update_fallback(qtbot: Any) -> None:
    from PySide6.QtWidgets import QWidget

    from app_desktop.update_controller import UpdateController
    from shared.update_checker import ReleaseInfo, UpdateCheckResult

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.warnings: list[tuple[str, str]] = []

        def is_english(self) -> bool:
            return True

        def warning(self, title: str, message: str) -> None:
            self.warnings.append((title, message))

        def information(self, *_: object) -> None:
            pass

        def exit_for_update(self) -> None:
            pass

    release = ReleaseInfo("v2.3.0", "2.3.0", "2.3.0", "https://github.com/release", "", "", ())
    result = UpdateCheckResult("update-available", "2.2.0", "2.3.0", release)
    window = Window()
    qtbot.addWidget(window)
    controller = UpdateController(
        window,
        check_for_updates=lambda: result,
        resolve_payload=lambda *_: (_ for _ in ()).throw(OSError("manifest unavailable")),
    )
    controller.check_now()
    qtbot.waitUntil(lambda: bool(window.warnings), timeout=2000)
    assert window.warnings[0][0] == "Manual Update Required"
    assert "manifest unavailable" in window.warnings[0][1]


def test_redirect_handler_rejects_downgrade_and_untrusted_host() -> None:
    from shared.update_payload import _SafeRedirectHandler, UpdatePayloadError

    handler = _SafeRedirectHandler()
    request = __import__("urllib.request", fromlist=["Request"]).Request(
        "https://github.com/pkg"
    )
    with pytest.raises(UpdatePayloadError):
        handler.redirect_request(request, None, 302, "", {}, "http://github.com/pkg")
    with pytest.raises(UpdatePayloadError):
        handler.redirect_request(request, None, 302, "", {}, "https://evil.example/pkg")


def _payload(path: Path) -> Any:
    from shared.update_payload import InstallerAsset, UpdatePayload

    data = path.read_bytes()
    return UpdatePayload(
        version="2.3.0",
        notes="",
        published_at="",
        release_url="https://github.com/yilibinbin/DataLab/releases/tag/v2.3.0",
        asset=InstallerAsset("macos", path.name, "https://objects.githubusercontent.com/pkg", hashlib.sha256(data).hexdigest(), len(data)),
    )
