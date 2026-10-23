"""L7b-1 (P1-12): `.datalab` archive members must match the manifest exactly.

Before the fix the reader accepted members the manifest never declared, the
returned object silently dropped them, and the next save deleted them from disk.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from shared.workspace_schema import WorkspaceValidationError, sha256_bytes

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
PLOT_PATH = "attachments/plots/plot-001.png"


def _manifest_with_plot() -> dict[str, Any]:
    return {
        "schema": "datalab.workspace.v1",
        "schema_version": 1,
        "app": {"name": "DataLab", "version": "2.0.2"},
        "created_at": "2026-05-26T00:00:00Z",
        "updated_at": "2026-05-26T00:00:00Z",
        "workspace": {
            "title": "Untitled",
            "current_mode": "fitting",
            "language": "auto",
            "ui": {"main_tab": "results"},
            "data": {
                "source_kind": "manual_table",
                "decoded_text": "A\tB\n1\t2\n",
                "canonical_table": {"headers": ["A", "B"], "rows": [["1", "2"]]},
            },
            "constants": {"enabled": False},
            "config": {"common": {"mpmath_precision": 16}},
            "result_snapshot": {
                "present": True,
                "plots": [{"path": PLOT_PATH, "format": "png", "sha256": sha256_bytes(PNG_BYTES)}],
            },
        },
    }


def _v2_manifest() -> dict[str, Any]:
    return {
        "schema": "datalab.workspace.v2",
        "schema_version": 2,
        "app": {"name": "DataLab", "version": "2.0.2"},
        "created_at": "2026-06-12T00:00:00Z",
        "updated_at": "2026-06-12T00:00:00Z",
        "model": {
            "title": "V2 Case",
            "current_mode": "root_solving",
            "language": "en",
            "compute": {
                "data": {
                    "source_kind": "manual_table",
                    "decoded_text": "A\tB\n1\t2\n",
                    "canonical_table": {"headers": ["A", "B"], "rows": [["1", "2"]]},
                },
                "constants": {"enabled": False},
                "config": {"root_solving": {"equations": "x^2 - A", "mode": "scalar"}},
            },
            "ui": {},
            "result_snapshot": {"present": False},
        },
    }


def _write_valid_workspace(path: Path) -> None:
    from shared.workspace_io import write_workspace

    write_workspace(path, _manifest_with_plot(), {PLOT_PATH: PNG_BYTES})


def _append_member(path: Path, name: str, payload: bytes) -> None:
    with zipfile.ZipFile(path, "a", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr(name, payload)


@pytest.mark.parametrize(
    "extra_name",
    ["attachments/sources/unlisted.bin", "attachments/plots/unlisted.png"],
)
def test_read_workspace_rejects_member_not_declared_in_manifest(tmp_path: Path, extra_name: str) -> None:
    from shared.workspace_io import read_workspace

    target = tmp_path / "extra.datalab"
    _write_valid_workspace(target)
    _append_member(target, extra_name, PNG_BYTES)

    with pytest.raises(WorkspaceValidationError) as excinfo:
        read_workspace(target)

    message = str(excinfo.value)
    assert f"unlisted attachment: {extra_name}" in message
    assert " / " in message, f"expected a bilingual 中文 / English message, got {message!r}"
    assert "未在清单中声明" in message


def test_read_v2_workspace_rejects_member_not_declared_in_manifest(tmp_path: Path) -> None:
    from shared.workspace_io import read_workspace

    target = tmp_path / "v2-extra.datalab"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("manifest.json", json.dumps(_v2_manifest()).encode("utf-8"))
        zf.writestr("attachments/sources/unlisted.bin", b"payload")

    with pytest.raises(WorkspaceValidationError, match="unlisted attachment: attachments/sources/unlisted.bin"):
        read_workspace(target)


def test_unlisted_member_is_not_silently_dropped_by_save_cycle(tmp_path: Path) -> None:
    """The original data-loss path: open → (member dropped) → save → member gone."""
    from shared.workspace_io import read_workspace, write_workspace

    target = tmp_path / "keep.datalab"
    _write_valid_workspace(target)
    _append_member(target, "attachments/sources/unlisted.bin", b"precious")

    with pytest.raises(WorkspaceValidationError):
        loaded = read_workspace(target)
        write_workspace(target, loaded.manifest, loaded.attachments)

    with zipfile.ZipFile(target) as zf:
        assert zf.read("attachments/sources/unlisted.bin") == b"precious"


def test_workspace_save_read_round_trip_is_unchanged(tmp_path: Path) -> None:
    from shared.workspace_io import read_workspace, write_workspace

    first = tmp_path / "first.datalab"
    second = tmp_path / "second.datalab"
    _write_valid_workspace(first)

    loaded = read_workspace(first)
    assert loaded.attachments == {PLOT_PATH: PNG_BYTES}
    write_workspace(second, loaded.manifest, loaded.attachments)

    assert second.read_bytes() == first.read_bytes()
    assert read_workspace(second).manifest == loaded.manifest


def test_read_workspace_still_rejects_missing_declared_member(tmp_path: Path) -> None:
    from shared.workspace_io import read_workspace

    target = tmp_path / "missing.datalab"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("manifest.json", json.dumps(_manifest_with_plot()).encode("utf-8"))

    with pytest.raises(WorkspaceValidationError, match=f"missing attachment: {PLOT_PATH}"):
        read_workspace(target)


def test_shipped_example_workspaces_still_load() -> None:
    from shared.workspace_io import read_workspace

    root = Path(__file__).resolve().parents[1]
    paths = sorted((root / "examples" / "workspaces").glob("*.datalab"))
    paths += sorted((root / "tests" / "fixtures" / "workspaces").glob("*.datalab"))
    assert paths
    for path in paths:
        read_workspace(path)


@pytest.mark.parametrize("unknown_directory", [False, True])
def test_archive_entry_points_use_consistent_bilingual_rejection(tmp_path, unknown_directory):
    from datalab_core.report_bundle import (
        ReportBundleValidationError, read_report_bundle, write_report_bundle,
    )
    from shared.workspace_io import read_workspace

    workspace = tmp_path / "extra.datalab"
    bundle = tmp_path / "extra.zip"
    _write_valid_workspace(workspace)
    write_report_bundle(
        bundle,
        semantic_snapshots={"stats": {"family": "statistics", "kind": "statistics_single"}},
        tables={"summary": "metric,value\nmean,1.25\n"},
        latex_report="report",
    )
    messages = []
    for path, reader, error, prefix in (
        (workspace, read_workspace, WorkspaceValidationError, "attachments/sources/"),
        (bundle, read_report_bundle, ReportBundleValidationError, "sources/"),
    ):
        name = "unknown/unlisted.bin" if unknown_directory else prefix + "unlisted.bin"
        _append_member(path, name, b"x")
        with pytest.raises(error) as excinfo:
            reader(path)
        message = str(excinfo.value)
        assert " / " in message
        assert any("\u4e00" <= ch <= "\u9fff" for ch in message)
        assert name in message
        messages.append(message.replace(name, "<member>"))
    assert messages[0] == messages[1]
