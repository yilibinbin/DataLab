"""L7b-1 (P1-12): the exact archive-membership rule is shared by `.datalab`
workspaces and report bundles (one implementation in ``shared.archive_validation``)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from datalab_core.report_bundle import (
    ReportBundleValidationError,
    read_report_bundle,
    write_report_bundle,
)


def _write_bundle(path: Path) -> None:
    write_report_bundle(
        path,
        semantic_snapshots={"stats": {"family": "statistics", "kind": "statistics_single"}},
        tables={"summary": "metric,value\nmean,1.25\n"},
        latex_report="report",
    )


def _rewrite_archive(path: Path, *, drop: str | None = None, add: tuple[str, bytes] | None = None) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as dst:
        for info in src.infolist():
            if info.filename != drop:
                dst.writestr(info, src.read(info))
        if add is not None:
            dst.writestr(add[0], add[1])
    path.write_bytes(buffer.getvalue())


def test_report_bundle_rejects_member_not_declared_in_manifest(tmp_path: Path) -> None:
    target = tmp_path / "bundle.zip"
    _write_bundle(target)
    _rewrite_archive(target, add=("sources/unlisted.bin", b"x"))

    with pytest.raises(ReportBundleValidationError, match="未在清单中声明.* / unlisted attachment: sources/unlisted.bin$"):
        read_report_bundle(target)


def test_report_bundle_rejects_missing_declared_member(tmp_path: Path) -> None:
    target = tmp_path / "bundle.zip"
    _write_bundle(target)
    _rewrite_archive(target, drop="tables/summary.csv")

    with pytest.raises(ReportBundleValidationError, match="归档缺少清单中声明的附件：tables/summary.csv / missing attachment: tables/summary.csv$"):
        read_report_bundle(target)


def test_report_bundle_round_trip_still_reads(tmp_path: Path) -> None:
    target = tmp_path / "bundle.zip"
    _write_bundle(target)

    loaded = read_report_bundle(target)

    assert set(loaded.attachments) == {"snapshots/stats.json", "tables/summary.csv", "latex/report.tex"}


def test_exact_member_helper_reports_extra_before_missing() -> None:
    from shared.archive_validation import ArchiveValidationError, validate_exact_archive_members

    with pytest.raises(ArchiveValidationError, match="未在清单中声明.* / unlisted attachment: b/extra$"):
        validate_exact_archive_members({"manifest.json", "b/extra"}, {"a/declared"})


def test_exact_member_helper_reports_missing_and_uses_custom_templates() -> None:
    from shared.archive_validation import ArchiveValidationError, validate_exact_archive_members

    with pytest.raises(ArchiveValidationError, match="^gone: a/declared$"):
        validate_exact_archive_members({"manifest.json"}, {"a/declared"}, missing_error="gone: {name}")
    with pytest.raises(ArchiveValidationError, match="^extra: b/x$"):
        validate_exact_archive_members({"manifest.json", "b/x"}, set(), unlisted_error="extra: {name}")


def test_exact_member_helper_accepts_exact_match_and_fixed_members() -> None:
    from shared.archive_validation import validate_exact_archive_members

    validate_exact_archive_members({"manifest.json", "a/declared"}, {"a/declared"})
    validate_exact_archive_members({"index.json"}, set(), fixed_members=("index.json",))


@pytest.mark.parametrize("fixed", [("manifest.json",), ("index.json", "metadata.json")])
def test_exact_member_helper_requires_fixed_members(fixed):
    from shared.archive_validation import ArchiveValidationError, validate_exact_archive_members

    with pytest.raises(ArchiveValidationError, match=fixed[-1]):
        validate_exact_archive_members(set(fixed[:-1]), set(), fixed_members=fixed)
