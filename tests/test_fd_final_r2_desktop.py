from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest


def _make_stale_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from app_desktop import update_installer

    monkeypatch.setattr(update_installer.tempfile, "tempdir", str(tmp_path))
    installer = tmp_path / "DataLab.exe"
    installer.write_bytes(b"old installer")
    staged = update_installer._stage_verified(
        installer, hashlib.sha256(installer.read_bytes()).hexdigest(), installer.stat().st_size
    )
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(staged.parent, (old, old))
    return staged.parent


def test_cleanup_never_deletes_unmarked_same_prefix_installer_directory(
    tmp_path: Path,
) -> None:
    from app_desktop import update_installer

    personal = tmp_path / "datalab-update-personal"
    personal.mkdir(mode=0o700)
    (personal / "DataLab.pkg").write_bytes(b"personal file")
    old = time.time() - 2 * 24 * 60 * 60
    os.utime(personal, (old, old))

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert personal.is_dir()
    assert (personal / "DataLab.pkg").read_bytes() == b"personal file"


def test_cleanup_swallows_permission_error_raised_during_directory_iteration() -> None:
    from app_desktop import update_installer

    class UnreadableRoot:
        def iterdir(self):
            yield from ()
            raise PermissionError("cannot enumerate temp root")

    update_installer.cleanup_stale_staging_dirs(UnreadableRoot())  # type: ignore[arg-type]


def test_cleanup_skips_staging_directory_with_non_utf8_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    staged = _make_stale_stage(tmp_path, monkeypatch)
    marker = staged / update_installer._STAGING_MARKER
    marker.write_bytes(b"\xff" * marker.stat().st_size)

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert staged.is_dir()


def test_cleanup_uses_stage_marker_for_windows_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    staged = _make_stale_stage(tmp_path, monkeypatch)
    monkeypatch.setattr(update_installer, "os", SimpleNamespace(name="nt"))

    update_installer.cleanup_stale_staging_dirs(tmp_path, max_age_seconds=24 * 60 * 60)

    assert not staged.exists()


def test_stage_marker_contains_random_validated_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import update_installer

    staged = _make_stale_stage(tmp_path, monkeypatch)
    marker = (staged / update_installer._STAGING_MARKER).read_bytes()
    prefix = b"DataLab installer stage v1\n"

    assert marker.startswith(prefix)
    assert re.fullmatch(rb"[0-9a-f]{32}\n", marker[len(prefix):])


def test_equation_preview_bounds_source_before_splitting_long_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import formula_preview

    original_string_io = formula_preview.StringIO
    observed_lengths: list[int] = []

    def recording_string_io(value: str = ""):
        observed_lengths.append(len(value))
        return original_string_io(value)

    monkeypatch.setattr(formula_preview, "StringIO", recording_string_io)
    rows = formula_preview.equation_preview_rows("x" * 10_000_000)

    assert observed_lengths[0] <= formula_preview._PREVIEW_MAX_ROWS * formula_preview._PREVIEW_MAX_EXPRESSION_CHARS
    assert len(rows) == 1
    assert getattr(rows, "truncated", False)
    assert len(rows[0][0]) <= formula_preview._PREVIEW_MAX_EXPRESSION_CHARS


def test_successfully_rendered_truncated_inline_preview_shows_notice(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtGui import QColor, QPixmap

    from app_desktop import formula_preview
    from datalab_latex.formula_render_service import InputLanguage, RenderResult

    rows = formula_preview.equation_preview_rows("x=1\n" * 21)
    image = QPixmap(2, 2)
    image.fill(QColor("#111827"))

    def load_valid_pixmap(target: QPixmap, _data: bytes) -> bool:
        target.swap(image)
        return True

    monkeypatch.setattr(
        formula_preview,
        "render_formula_rows",
        lambda *_args, **_kwargs: RenderResult(
            ok=True,
            source="x=1",
            language=InputLanguage.DATALAB,
            latex="x=1",
            mathtext="x=1",
            png_bytes=b"png",
            fallback_text="",
        ),
    )
    monkeypatch.setattr(formula_preview, "_load_png_pixmap", load_valid_pixmap)

    label = formula_preview.FormulaPreviewLabel()
    qtbot.addWidget(label)
    formula_preview.update_formula_preview_with_empty_text(label, "x=1", formulas=rows)

    assert not label.pixmap().isNull()
    assert "仅预览前 20 个方程" in label.toolTip()


def test_root_preview_reads_only_bounded_prefix_from_editor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop import formula_preview
    from app_desktop.views import root_solving

    source = "x" * 10_000_000
    observed: list[int] = []
    monkeypatch.setattr(
        root_solving,
        "equation_preview_rows",
        lambda text: observed.append(len(text)) or (),
    )
    monkeypatch.setattr(root_solving, "open_formula_preview_dialog", lambda *_args, **_kwargs: None)
    owner = SimpleNamespace(root_equations_edit=SimpleNamespace(toPlainText=lambda: source))

    root_solving.open_root_formula_preview(owner)

    assert observed[0] <= formula_preview._PREVIEW_MAX_ROWS * formula_preview._PREVIEW_MAX_EXPRESSION_CHARS + 1


def test_cancelled_download_removes_partial_before_releasing_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app_desktop.update_controller import UpdateController, UpdateState

    events: list[str] = []
    partial = tmp_path / "datalab-cancelled.part"
    partial.write_bytes(b"partial")

    class Lock:
        def __exit__(self, *_args: object) -> None:
            events.append("release")

    class Dialog:
        def finish_and_close(self) -> None:
            pass

    controller = UpdateController(type("Window", (), {"is_english": lambda _self: False})())
    controller.state = UpdateState.DOWNLOADING
    controller._download_partial = partial
    controller._download_lock = Lock()  # type: ignore[assignment]
    controller._download_dialog = Dialog()
    original_unlink = Path.unlink

    def recording_unlink(path: Path, *args: object, **kwargs: object) -> None:
        if path == partial:
            events.append("delete")
        original_unlink(path, *args, **kwargs)

    from app_desktop import update_controller

    monkeypatch.setattr(update_controller.Path, "unlink", recording_unlink)
    controller._download_cancelled()

    assert events == ["delete", "release"]
    assert not partial.exists()
    assert controller.state is UpdateState.IDLE
