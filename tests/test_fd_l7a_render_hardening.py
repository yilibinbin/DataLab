from __future__ import annotations

import builtins
from pathlib import Path
import shutil
import subprocess

import pytest


def test_format_formula_latex_uses_no_dynamic_python_evaluation(monkeypatch: pytest.MonkeyPatch) -> None:
    from datalab_latex.formula_render_service import format_formula_latex

    calls = {"eval": 0, "exec": 0, "compile": 0}
    originals = {name: getattr(builtins, name) for name in calls}

    def _watch(name: str):
        def wrapper(*args, **kwargs):
            calls[name] += 1
            return originals[name](*args, **kwargs)

        return wrapper

    for name in calls:
        monkeypatch.setattr(builtins, name, _watch(name))

    assert r"\sin\left(x\right)" in format_formula_latex("Sin[x] + x^2")
    assert r"\sqrt{a}" in format_formula_latex("Sqrt[a]/b")
    assert calls == {"eval": 0, "exec": 0, "compile": 0}


@pytest.mark.parametrize("source", ["foo(x)", '"text"', "a.b", "a[0]", "lambda x: x"])
def test_format_formula_latex_rejects_non_whitelisted_syntax_with_bilingual_error(source: str) -> None:
    from datalab_latex.formula_render_service import format_formula_latex

    with pytest.raises(ValueError, match=r" / "):
        format_formula_latex(source)


def test_special_function_mapping_covers_expression_engine_allowlist() -> None:
    from datalab_latex.formula_render_service import format_formula_latex
    from shared.expression_engine import list_allowed_functions
    from shared.formula_latex_export import FUNCTION_LATEX_MAP

    names = list_allowed_functions()["functions"]
    assert set(names) <= set(FUNCTION_LATEX_MAP)
    assert r"\operatorname{erf}" in format_formula_latex("Erf(x)")
    assert r"\zeta" in format_formula_latex("Zeta(x)")
    assert r"J_{0}(x)" in format_formula_latex("BesselJ[0, x]")
    assert r"Y_{1}(x)" in format_formula_latex("BesselY[1, x]")
    assert r"\operatorname{Li}_{2}(z)" in format_formula_latex("PolyLog[2, z]")
    assert r"\log_{10}" in format_formula_latex("Log10(x)")
    assert r"a^{b}" in format_formula_latex("Power(a, b)")


def test_compile_latex_safe_uses_fixed_name_and_paranoid_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    import app_web.latex_security as security

    seen: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen["command"] = command
        seen["env"] = kwargs["env"]
        Path(str(kwargs["cwd"])) .joinpath("document.pdf").write_bytes(b"%PDF-fake")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(security.subprocess, "run", fake_run)
    warnings: list[str] = []
    assert security.compile_latex_safe("\\documentclass{article}", "pdflatex", warnings, "../x") == b"%PDF-fake"
    command = seen["command"]
    assert isinstance(command, list)
    assert "-no-shell-escape" in command
    assert command[-1] == "document.tex"
    env = seen["env"]
    assert isinstance(env, dict)
    assert env["openin_any"] == "p"
    assert env["openout_any"] == "p"
    assert env["shell_escape"] == "f"
    assert "TEXMFOUTPUT" not in env


def test_extract_latex_error_returns_only_error_lines() -> None:
    from app_web.latex_security import _extract_latex_error

    assert _extract_latex_error("! first error\ncontext line\n! second error\nmore") == "! first error"


@pytest.mark.parametrize("label", ["English caption", "../x"])
def test_compile_latex_safe_labels_stay_metadata_only(label: str) -> None:
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("No pdflatex engine found.")
    from app_web.latex_security import compile_latex_safe

    warnings: list[str] = []
    pdf = compile_latex_safe(
        "\\documentclass{article}\\begin{document}x\\end{document}",
        Path(engine).name,
        warnings,
        label,
    )
    assert pdf is not None, warnings
    assert pdf.startswith(b"%PDF")
