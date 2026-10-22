from __future__ import annotations

import ast
import builtins
from pathlib import Path
import shutil
import subprocess

import pytest


def test_format_formula_latex_uses_no_dynamic_python_evaluation(monkeypatch: pytest.MonkeyPatch) -> None:
    from datalab_latex.formula_render_service import format_formula_latex

    from shared.expression_engine import _parse_validated_expression

    _parse_validated_expression.cache_clear()
    ast_only_calls = []
    calls = {"eval": 0, "exec": 0, "compile": 0}
    originals = {name: getattr(builtins, name) for name in calls}

    def _watch(name: str):
        def wrapper(*args, **kwargs):
            flags = kwargs.get("flags", args[3] if len(args) > 3 else 0)
            if name == "compile" and flags & ast.PyCF_ONLY_AST:
                ast_only_calls.append(flags)
            else:
                calls[name] += 1
            return originals[name](*args, **kwargs)

        return wrapper

    for name in calls:
        monkeypatch.setattr(builtins, name, _watch(name))

    assert r"\sin\left(x\right)" in format_formula_latex("Sin[x] + x^2")
    assert r"\sqrt{a}" in format_formula_latex("Sqrt[a]/b")
    assert calls == {"eval": 0, "exec": 0, "compile": 0}
    assert len(ast_only_calls) == 2  # Cold-cache ast.parse, never executable code.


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

    monkeypatch.setenv("TEXMFOUTPUT", "/test-only/inherited-output")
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
def test_compile_latex_safe_labels_stay_metadata_only(
    label: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("No pdflatex engine found.")
    import app_web.latex_security as security
    from app_web.latex_security import compile_latex_safe

    temporary_directory = security.tempfile.TemporaryDirectory
    workdirs = []

    def isolated_directory():
        directory = temporary_directory(dir=tmp_path)
        workdirs.append(Path(directory.name))
        return directory

    run = security.subprocess.run

    def checked_run(*args, **kwargs):
        try:
            return run(*args, **kwargs)
        finally:
            assert set(tmp_path.iterdir()) == set(workdirs)
            assert Path(kwargs["cwd"]) in workdirs

    monkeypatch.setattr(security.tempfile, "TemporaryDirectory", isolated_directory)
    monkeypatch.setattr(security.subprocess, "run", checked_run)
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.iterdir())
    warnings: list[str] = []
    pdf = compile_latex_safe(
        "\\documentclass{article}\\begin{document}x\\end{document}",
        Path(engine).name,
        warnings,
        label,
    )
    assert pdf is not None, warnings
    assert pdf.startswith(b"%PDF")
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize(("source", "expected"), [
    ("1e-3*x", r"1 \times 10^{-3} \cdot x"),
    ("温度+x", "温度 + x"),
    ("a_b+x", "a_{b} + x"),
    ("Power(-x,2)", r"\left(-x\right)^{2}"),
    ("Power(x^2,3)", r"\left(x^{2}\right)^{3}"),
    ("Power(a+b,2)", r"\left(a + b\right)^{2}"),
    ("Power[a+b,2]", r"\left(a + b\right)^{2}"),
    ("(-x)^2", r"\left(-x\right)^{2}"),
    ("(x^2)^3", r"\left(x^{2}\right)^{3}"),
    ("Power(Power(x,2),3)", r"\left(x^{2}\right)^{3}"),
    ("Power(a*b,2)", r"\left(a \cdot b\right)^{2}"),
    ("Power(a/b,2)", r"\left(\frac{a}{b}\right)^{2}"),
    ("Power(-2,3)", r"\left(-2\right)^{3}"),
    ("x%2", r"x \bmod 2"),
    ("x%(a+b)", r"x \bmod (a+b)"),
    ("1_000*x", r"1000 \cdot x"),
    ("0x10+x", "16 + x"),
    ("0o10+x", "8 + x"),
    ("0b10+x", "2 + x"),
    ("1.234567890123456789012345*x", r"1.234567890123456789012345 \cdot x"),
    ("1.2300e+40*x", r"1.2300 \times 10^{40} \cdot x"),
    ("1e400*x", r"1 \times 10^{400} \cdot x"),
])
def test_review_formula_semantics(source: str, expected: str) -> None:
    from datalab_latex.formula_render_service import format_formula_latex
    from shared.formula_latex_export import expression_to_latex

    assert format_formula_latex(source) == expected
    assert expression_to_latex(source) == expected


@pytest.mark.parametrize("source", [
    "True", "2j", "sin(x)", "foo(x)", '"text"', "a.b", "a[0]",
    "lambda x: x", "[x for x in y]", "Sin(x=1)", "x//2", "x<2",
])
def test_review_rejections_are_bilingual(source: str) -> None:
    from shared.formula_latex_export import expression_to_latex

    with pytest.raises(ValueError, match=" / "):
        expression_to_latex(source)


@pytest.mark.parametrize("source", [
    "温度+x", "a_b+x", "x%2", "1e-3*x", "1_000*x", "0x10+x", "0o10+x", "0b10+x",
    "1.234567890123456789012345*x", "Sin[x]", "Power(-x,2)",
    "BesselJ[Log[8,2],x]", "True", "2j", "sin(x)", "foo(x)",
    '"text"', "a.b", "a[0]", "lambda x: x", "Sin(x=1)", "x//2",
])
def test_review_engine_and_formatter_accept_same_syntax(source: str) -> None:
    from shared.expression_engine import compile_expression, safe_eval
    from shared.formula_latex_export import expression_to_latex

    variables = {"x": 2, "温度": 3, "a_b": 4, "a": 5}

    def accepted(action):
        try:
            action()
        except ValueError:
            return False
        return True

    engine_accepts = accepted(lambda: safe_eval(source, variables))
    assert accepted(lambda: compile_expression(source)) == engine_accepts
    assert accepted(lambda: expression_to_latex(source)) == engine_accepts


def test_review_identifier_overrides_precede_default_formatting() -> None:
    from shared.formula_latex_export import expression_to_latex

    assert expression_to_latex("a_b+温度", name_latex_overrides={
        "a_b": r"\alpha", "温度": "T",
    }) == r"\alpha + T"


@pytest.mark.parametrize(("source", "expected"), [
    ("Power(a+b,2)", r"\left(a + b\right)^{2}"),
    ("Power[a+b,2]", r"\left(a + b\right)^{2}"),
    ("BesselJ(0,x)", r"J_{0}(x)"),
    ("BesselJ[Log[8,2],x]", r"J_{\ln\left(8, 2\right)}(x)"),
    ("PolyLog[2,x]", r"\operatorname{Li}_{2}(x)"),
    ("Hyp2f1[1,2,3,x]", r"{}_2F_1\left(1, 2, 3, x\right)"),
])
def test_review_preview_shares_structured_function_renderer(source: str, expected: str) -> None:
    from datalab_latex.formula_render_service import RenderRequest, render_formula_metadata

    result = render_formula_metadata(RenderRequest(source=source))
    assert result.ok, result.error_message
    assert result.latex == expected
    assert result.latex.count(r"\left") == result.latex.count(r"\right")
    assert result.latex.count("{") == result.latex.count("}")


@pytest.mark.parametrize("source", [
    "BesselJ[Log[8,2],f[x]]", "BesselJ(Log(8,2),f(x))",
])
def test_review_preview_fallback_splits_source_arguments_structurally(source: str) -> None:
    from datalab_latex.formula_render_service import RenderRequest, render_formula_metadata

    result = render_formula_metadata(RenderRequest(source=source))
    assert result.ok, result.error_message
    assert r"J_{\ln\left(8,2\right)}" in result.latex.replace(" ", "")
    assert result.latex.count(r"\left") == result.latex.count(r"\right")
    assert result.latex.count("{") == result.latex.count("}")


def test_review_multiplication_preserves_modulo_rhs_grouping() -> None:
    from shared.formula_latex_export import expression_to_latex

    assert expression_to_latex("a*(b%c)") == r"a \cdot (b \bmod c)"


def test_review_formatter_handles_engine_accepted_depth() -> None:
    from shared.expression_engine import safe_eval
    from shared.formula_latex_export import expression_to_latex

    source = "*".join(["x"] * 350)
    assert safe_eval(source, {"x": 1}) == 1
    assert expression_to_latex(source) == r" \cdot ".join(["x"] * 350)


def test_review_formatter_handles_long_subscript_identifier() -> None:
    from shared.expression_engine import safe_eval
    from shared.formula_latex_export import expression_to_latex

    source = "a_" * 1000 + "b"
    assert safe_eval(source, {source: 2}) == 2
    assert expression_to_latex(source) == "a_{" * 1000 + "b" + "}" * 1000


@pytest.mark.parametrize("source", ["Abs()", "Abs[f[x],2]"])
def test_review_preview_incomplete_abs_call_keeps_delimiters_paired(source: str) -> None:
    from datalab_latex.formula_render_service import RenderRequest, render_formula_metadata

    result = render_formula_metadata(RenderRequest(source=source))
    assert result.ok, result.error_message
    assert result.latex.count(r"\left") == result.latex.count(r"\right")


def test_review_identifier_numeric_suffix_and_subscript_compile_without_double_subscript() -> None:
    from shared.formula_latex_export import expression_to_latex

    assert expression_to_latex("a1_b") == r"{a_{1}}_{b}"


@pytest.mark.parametrize(("language", "source", "preserved"), [
    ("python", "Power(x,2)+Sin[x]", "Sin[x]"),
    ("mathematica", "Power[x,2]+Sin(x)", "Sin(x)"),
])
def test_review_structured_preview_preserves_input_language_boundaries(
    language: str, source: str, preserved: str,
) -> None:
    from datalab_latex.formula_render_service import InputLanguage, RenderRequest, render_formula_metadata

    result = render_formula_metadata(RenderRequest(source=source, language=InputLanguage(language)))
    assert result.ok, result.error_message
    assert preserved in result.latex
    assert r"\sin" not in result.latex
    assert "^{2}" in result.latex
