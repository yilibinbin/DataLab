"""Qt updater defaults must not depend on user preferences or cache locks."""

from pathlib import Path


def test_qt_default_user_state_uses_temporary_paths(qtbot, tmp_path: Path) -> None:
    from shared.settings_store import SettingsStore
    from shared.update_payload import UpdateCacheLock, update_cache_dir
    from shared.update_preferences import UpdatePreferences

    # Fail before accessing settings or locks if the global Qt fixture is absent.
    assert update_cache_dir() == tmp_path / "update-cache"
    store = SettingsStore()
    assert Path(store._store.fileName()) == tmp_path / "settings.ini"
    assert not UpdatePreferences(store).auto_update_enabled()
    with UpdateCacheLock():
        assert (update_cache_dir() / ".update.lock").is_file()
    assert not (update_cache_dir() / ".update.lock").exists()
