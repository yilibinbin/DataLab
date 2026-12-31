"""Static guards for the native release build scripts (Lane L1).

L1-5 (S37): UPX must stay off — it triggers antivirus false positives and
breaks macOS code signing / notarisation — and the docs must describe what
the build scripts actually do with ``DataLab.spec``.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8-sig")


def _mac_pyinstaller_invocation() -> str:
    text = _read("build_mac_data_gui.sh")
    match = re.search(r'^pyinstaller "\$ENTRY_FILE"(?:[^\n]*\\\n)*[^\n]*$', text, re.M)
    assert match is not None, "pyinstaller invocation not found in build_mac_data_gui.sh"
    return match.group(0)


def _windows_common_args() -> str:
    text = _read("build_windows_data_gui.ps1")
    match = re.search(r"^\$commonArgs = @\((?P<body>.*?)^\)", text, re.M | re.S)
    assert match is not None, "$commonArgs block not found in build_windows_data_gui.ps1"
    return match.group("body")


def test_mac_build_disables_upx() -> None:
    assert "--noupx" in _mac_pyinstaller_invocation()


def test_windows_onedir_and_onefile_builds_disable_upx() -> None:
    text = _read("build_windows_data_gui.ps1")

    assert '"--noupx"' in _windows_common_args()
    assert text.count("Invoke-WithArgs $pyinstallerBase ($commonArgs") == 2


def test_spec_never_enables_upx() -> None:
    tree = ast.parse(_read("DataLab.spec"), filename="DataLab.spec")
    upx_flags = {
        call.func.id: keyword.value
        for call in ast.walk(tree)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        for keyword in call.keywords
        if keyword.arg == "upx"
    }

    assert set(upx_flags) == {"EXE", "COLLECT"}
    for name, value in upx_flags.items():
        assert isinstance(value, ast.Constant) and value.value is False, name


def test_docs_describe_how_the_build_scripts_use_the_spec() -> None:
    claude = _read("CLAUDE.md")
    spec_doc = ast.get_docstring(ast.parse(_read("DataLab.spec"))) or ""

    assert "do not regenerate" not in claude
    assert "never read" in claude and "DataLab.spec" in claude
    assert "never read" in spec_doc
