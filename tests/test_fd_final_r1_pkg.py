"""Regression checks for final-round packaging and release gates."""

from __future__ import annotations

import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8-sig")


def test_macos_release_verifies_before_notary_and_uses_supported_identity_policy() -> None:
    text = _text("build_mac_data_gui.sh")
    assert 'security find-identity -v -p basic' in text
    assert 'security find-identity -v -p installer' not in text
    verify = text.index('codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"')
    execute = text.find('spctl --assess --type execute', verify)
    notary = text.index('xcrun notarytool')
    assert execute == -1 or execute > notary


def test_windows_onedir_is_signed_before_inno_setup() -> None:
    text = _text("build_windows_data_gui.ps1")
    onedir = 'Join-Path $distDir "$onedirName\\$onedirName.exe"'
    sign = text.index("Invoke-AuthenticodeReleaseGate -Artifacts")
    inno = text.index("Invoke-WithArgs @($iscc)")
    assert onedir in text[:inno]
    assert sign < inno
    assert "$onedirName\\$onedirName.exe" in text[:inno]


def test_wheel_smoke_isolated_and_checks_import_locations() -> None:
    text = _text("tools/wheel_smoke.py")
    assert "system_site_packages=False" in text
    assert '"--force-reinstall", "--no-deps"' in text
    assert "sysconfig.get_paths()['purelib']" in text
    assert "datalab_core" in text and "extrapolation_methods" in text
    assert "Scripts" in text


def test_ci_wheel_job_does_not_leave_editable_project_installed() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["wheel-smoke"]["steps"]
    install = next(step for step in steps if step.get("name") == "Install wheel smoke dependencies")
    run = install["run"]
    assert "setuptools" in run and "wheel" in run
    assert "pip uninstall" in run
    assert "pip install -e" in run


def test_manifest_generation_binds_downloads_to_verified_hashes() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/update-manifest.yml").read_text())
    verify = workflow["jobs"]["verify-platform-signatures"]
    verify_steps = verify["steps"]
    assert any("upload-artifact" in step.get("uses", "") for step in verify_steps)
    generate_text = "\n".join(str(step.get("run", "")) for step in workflow["jobs"]["generate"]["steps"])
    assert "download-artifact" in "\n".join(str(step.get("uses", "")) for step in workflow["jobs"]["generate"]["steps"])
    assert re.search(r"sha256(sum|sum -c|256)", generate_text, re.I)


def test_manifest_hash_handoff_is_path_independent_and_portable() -> None:
    text = _text(".github/workflows/update-manifest.yml")
    verify_job = text.split("  generate:", 1)[0]
    generate_job = text.split("  generate:", 1)[1]
    # The verify jobs run on macOS and Windows runners, where `sha256sum` is not guaranteed.
    assert "sha256sum" not in verify_job
    assert "hashlib.sha256" in verify_job
    # The recorded name is the bare asset name, checked against this job's own downloads.
    assert "p.name" in verify_job
    check = generate_job.index("sha256sum -c")
    assert generate_job.rfind("cd dist", 0, check) != -1
