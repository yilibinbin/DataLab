"""Regression guards for wheel contents and release signing gates."""

from __future__ import annotations

import ast
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_pyproject_declares_runtime_packages_modules_and_data() -> None:
    data = _pyproject()
    find = data["tool"]["setuptools"]["packages"]["find"]
    assert "datalab_core*" in find["include"]
    assert "examples*" in find["include"]
    assert {
        "data_extrapolation_latex_latest",
        "formula_help",
        "statistics_utils",
        "desktop_doc_loader",
    }.issubset(set(data["tool"]["setuptools"]["py-modules"]))
    package_data = data["tool"]["setuptools"]["package-data"]
    assert "app_web" in package_data
    assert "templates/**" in package_data["app_web"]
    assert "static/**" in package_data["app_web"]
    assert "shared" in package_data and "help_specs.json" in package_data["shared"]
    assert "examples" in package_data and "recipes/*.json" in package_data["examples"]
    data_files = data["tool"]["setuptools"]["data-files"]
    assert data_files["share/datalab/docs/web"] == ["docs/web/*.md"]
    assert data_files["share/datalab/docs/desktop"] == [
        "docs/desktop/*.md",
        "docs/desktop/manifest.json",
    ]


def test_declared_top_level_imports_are_packaged() -> None:
    data = _pyproject()
    declared = set(data["tool"]["setuptools"]["py-modules"])
    declared.update(item.rstrip("*") for item in data["tool"]["setuptools"]["packages"]["find"]["include"])
    repo_modules = {path.stem for path in ROOT.glob("*.py")}
    imported: set[str] = set()
    for path in [*ROOT.glob("*.py"), *ROOT.glob("**/*.py")]:
        if "tests" in path.parts or ".venv" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".", 1)[0])
    missing = sorted((imported & repo_modules) - declared)
    assert not missing, f"top-level repository imports missing from wheel declarations: {missing}"


@pytest.mark.slow
def test_built_wheel_contains_runtime_files(tmp_path: Path) -> None:
    wheel_dir = tmp_path / "wheel"
    wheel_dir.mkdir()
    result = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "-w", str(wheel_dir)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    wheel = next(wheel_dir.glob("*.whl"))
    wheel_version = wheel.name.split("-", 2)[1]
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    required = {
        "datalab_core/__init__.py",
        "app_web/templates/index.html",
        "app_web/static/style.css",
        "shared/help_specs.json",
        "data_extrapolation_latex_latest.py",
        "statistics_utils.py",
        f"datalab-{wheel_version}.data/data/share/datalab/docs/web/index.en.md",
        f"datalab-{wheel_version}.data/data/share/datalab/docs/desktop/manifest.json",
    }
    assert required <= names


def test_release_signing_gates_are_present() -> None:
    mac = (ROOT / "build_mac_data_gui.sh").read_text(encoding="utf-8")
    win = (ROOT / "build_windows_data_gui.ps1").read_text(encoding="utf-8-sig")
    assert "DATALAB_RELEASE" in mac
    for token in ("codesign --verify --deep --strict", "spctl --assess", "pkgutil --check-signature", "xcrun notarytool", "xcrun stapler staple", "exit 1"):
        assert token in mac
    assert "DATALAB_RELEASE" in win or "[switch]$Release" in win
    for token in ("signtool", "Get-AuthenticodeSignature", "$signature.Status -eq 'Valid'", "throw"):
        assert token in win
    workflow = (ROOT / ".github/workflows/update-manifest.yml").read_text(encoding="utf-8")
    assert "verify-platform-signatures" in workflow
    assert "pkgutil --check-signature" in workflow
    assert "Get-AuthenticodeSignature" in workflow
