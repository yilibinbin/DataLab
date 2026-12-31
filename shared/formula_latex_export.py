"""Lightweight AST-backed formula-to-LaTeX export helpers."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Final

from shared.bilingual import _dual_msg
from shared.expression_registry import allowed_function_names


_LOWERCASE_GREEK: Final = frozenset(
    {
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "theta",
        "lambda",
        "mu",
        "pi",
        "sigma",
        "omega",
    }
)
_UPPERCASE_GREEK: Final = frozenset({"gamma", "delta", "theta", "lambda", "pi", "sigma", "omega"})
FUNCTION_LATEX_MAP: Final[dict[str, str]] = {
    "Sin": r"\sin",
    "Cos": r"\cos",
    "Tan": r"\tan",
    "Asin": r"\arcsin",
    "Acos": r"\arccos",
    "Atan": r"\arctan",
    "Sinh": r"\sinh",
    "Cosh": r"\cosh",
    "Tanh": r"\tanh",
    "Asinh": r"\operatorname{asinh}",
    "Acosh": r"\operatorname{acosh}",
    "Atanh": r"\operatorname{atanh}",
    "Exp": r"\exp",
    "Log": r"\ln",
    "Ln": r"\ln",
    "Log10": r"\log_{10}",
    "Sqrt": r"\sqrt",
    # These two have structural renderers below; the values keep the allowlist
    # mapping total and document their canonical LaTeX family.
    "Power": r"\operatorname{Power}",
    "Abs": r"\left|",
    "Erf": r"\operatorname{erf}",
    "Gamma": r"\Gamma",
    "Zeta": r"\zeta",
    "Hyp0f1": r"{}_0F_1",
    "Hyp1f1": r"{}_1F_1",
    "Hyp2f1": r"{}_2F_1",
    "PolyLog": r"\operatorname{Li}",
    "BesselJ": "J",
    "BesselY": "Y",
    "Airy": r"\operatorname{Ai}",
}
if set(FUNCTION_LATEX_MAP) != set(allowed_function_names()):
    raise RuntimeError("Formula LaTeX mapping drifted from the expression allowlist.")

_FUNCTION_BY_LOWER: Final = {name.lower(): name for name in FUNCTION_LATEX_MAP}
_FUNCTION_ALIASES: Final = {
    **_FUNCTION_BY_LOWER,
    "arcsin": "Asin",
    "arccos": "Acos",
    "arctan": "Atan",
    "sin": "Sin",
    "cos": "Cos",
    "tan": "Tan",
    "sinh": "Sinh",
    "cosh": "Cosh",
    "tanh": "Tanh",
    "asin": "Asin",
    "acos": "Acos",
    "atan": "Atan",
    "asinh": "Asinh",
    "acosh": "Acosh",
    "atanh": "Atanh",
    "exp": "Exp",
    "log": "Log",
    "ln": "Ln",
    "log10": "Log10",
    "sqrt": "Sqrt",
    "power": "Power",
    "abs": "Abs",
    "erf": "Erf",
    "gamma": "Gamma",
    "zeta": "Zeta",
    "hyp0f1": "Hyp0f1",
    "hyp1f1": "Hyp1f1",
    "hyp2f1": "Hyp2f1",
    "polylog": "PolyLog",
    "besselj": "BesselJ",
    "bessely": "BesselY",
    "airy": "Airy",
}
_PREC_ADD: Final = 10
_PREC_MUL: Final = 20
_PREC_POW: Final = 30
_PREC_UNARY: Final = 40
_PREC_ATOM: Final = 100


class FormulaLatexExportError(ValueError):
    """Base error for unsupported lightweight formula export syntax."""


class UnsupportedFormulaSyntaxError(FormulaLatexExportError):
    """Raised when Python AST parsing succeeds but the node is unsupported."""


@dataclass(frozen=True)
class _Rendered:
    text: str
    precedence: int
    simple: bool = False


def expression_to_latex(
    source: str,
    *,
    language: str = "datalab",
    name_latex_overrides: Mapping[str, str] | None = None,
) -> str:
    """Render supported DataLab/Python/Mathematica expression syntax as LaTeX.

    The returned string is delimiter-free: callers add ``$...$`` or other display
    delimiters at their boundary. Unsupported syntax raises ``ValueError`` with
    a short diagnostic instead of returning partially converted LaTeX.
    """

    body, normalized = _parse_formula(source, language=language)
    return _render_node(body, name_latex_overrides or {}, normalized).text


def normalize_expression(source: str, *, language: str = "datalab") -> str:
    """Return the engine-normalized source for the formula export DTO."""
    return _parse_formula(source, language=language)[1]


def _parse_formula(source: str, *, language: str) -> tuple[ast.AST, str]:
    # Lazy import preserves the metadata-only import boundary for preview UIs.
    from shared.expression_engine import parse_validated_expression

    if language.lower() not in {"datalab", "python", "mathematica"}:
        raise FormulaLatexExportError(_dual_msg(
            f"不支持的公式语言: {language}。", f"Unsupported formula language: {language}.",
        ))
    try:
        return parse_validated_expression(source)
    except ValueError as exc:
        raise FormulaLatexExportError(str(exc)) from exc


def _render_node(node: ast.AST, name_latex_overrides: Mapping[str, str], source: str) -> _Rendered:
    # Children are rendered before parents, without consuming Python stack depth.
    # The engine already bounds AST size/depth; do not impose a tighter limit here.
    rendered: dict[ast.AST, _Rendered] = {}
    for child in reversed(list(ast.walk(node))):
        if isinstance(child, ast.BinOp):
            rendered[child] = _render_binop(child, rendered)
        elif isinstance(child, ast.UnaryOp):
            rendered[child] = _render_unary(child, rendered)
        elif isinstance(child, ast.Call):
            rendered[child] = _render_call(child, rendered)
        elif isinstance(child, ast.Name):
            text = (name_latex_overrides[child.id] if child.id in name_latex_overrides
                    else _format_identifier(child.id))
            rendered[child] = _Rendered(text, _PREC_ATOM, simple=True)
        elif isinstance(child, ast.Constant):
            rendered[child] = _render_constant(child, source)
    return rendered[node]


def _render_binop(node: ast.BinOp, rendered: Mapping[ast.AST, _Rendered]) -> _Rendered:
    if isinstance(node.op, ast.Add):
        return _render_add_sub(node.left, node.right, " + ", rendered=rendered)
    if isinstance(node.op, ast.Sub):
        return _render_add_sub(
            node.left,
            node.right,
            " - ",
            subtract=True,
            rendered=rendered,
        )
    if isinstance(node.op, ast.Mult):
        left = _render_child(
            node.left,
            _PREC_MUL,
            compact_when_wrapped=True,
            rendered=rendered,
        )
        right = _render_child(
            node.right,
            _PREC_MUL + int(isinstance(node.right, ast.BinOp) and isinstance(node.right.op, ast.Mod)),
            compact_when_wrapped=True,
            rendered=rendered,
        )
        return _Rendered(f"{left} \\cdot {right}", _PREC_MUL)
    if isinstance(node.op, ast.Mod):
        left = _render_child(node.left, _PREC_MUL, compact_when_wrapped=True,
                             rendered=rendered)
        right = _render_child(node.right, _PREC_MUL + 1, compact_when_wrapped=True,
                              rendered=rendered)
        return _Rendered(rf"{left} \bmod {right}", _PREC_MUL)
    if isinstance(node.op, ast.Div):
        numerator = rendered[node.left].text
        denominator = rendered[node.right].text
        return _Rendered(rf"\frac{{{numerator}}}{{{denominator}}}", _PREC_ATOM)
    if isinstance(node.op, ast.Pow):
        return _render_power(node.left, node.right, rendered)
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula operator: {node.op.__class__.__name__}.")


def _render_add_sub(
    left_node: ast.AST,
    right_node: ast.AST,
    operator: str,
    *,
    subtract: bool = False,
    rendered: Mapping[ast.AST, _Rendered],
) -> _Rendered:
    left = _render_child(
        left_node,
        _PREC_ADD,
        compact_when_wrapped=True,
        rendered=rendered,
    )
    right_rendered = rendered[right_node]
    right = right_rendered.text
    if right_rendered.precedence < _PREC_ADD or (
        subtract and isinstance(right_node, ast.BinOp) and isinstance(right_node.op, ast.Add | ast.Sub)
    ):
        right = f"({_render_compact(right_node, rendered=rendered)})"
    return _Rendered(f"{left}{operator}{right}", _PREC_ADD)


def _render_power(
    base_node: ast.AST, exponent_node: ast.AST,
    rendered: Mapping[ast.AST, _Rendered],
) -> _Rendered:
    base = rendered[base_node]
    exponent = rendered[exponent_node]
    wrap_base = (
        isinstance(base_node, (ast.BinOp, ast.UnaryOp))
        or base.precedence <= _PREC_POW
        or (isinstance(base_node, ast.Constant)
            and isinstance(base_node.value, (int, float)) and base_node.value < 0)
    )
    return _render_function("Power", [base.text, exponent.text], wrap_power_base=wrap_base)


def _render_unary(node: ast.UnaryOp, rendered: Mapping[ast.AST, _Rendered]) -> _Rendered:
    operand = rendered[node.operand]
    if isinstance(node.op, ast.UAdd):
        return _Rendered(
            f"+{_wrap_unary_operand(node.operand, operand, rendered=rendered)}",
            _PREC_UNARY,
        )
    if isinstance(node.op, ast.USub):
        return _Rendered(
            f"-{_wrap_unary_operand(node.operand, operand, rendered=rendered)}",
            _PREC_UNARY,
        )
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula unary operator: {node.op.__class__.__name__}.")


def _render_call(node: ast.Call, rendered: Mapping[ast.AST, _Rendered]) -> _Rendered:
    # Calls have already passed the expression engine's whitelist validation.
    assert isinstance(node.func, ast.Name)
    name = node.func.id
    if name == "Power" and len(node.args) == 2:
        return _render_power(node.args[0], node.args[1], rendered)
    args = [rendered[arg].text for arg in node.args]
    return _render_function(name, args)


def _render_function(name: str, args: list[str], *, wrap_power_base: bool = True) -> _Rendered:
    """Shared structural rendering for validated AST calls and preview fragments."""
    command = FUNCTION_LATEX_MAP[name]
    if name in {"Log", "Ln"} and len(args) == 2:
        return _Rendered(rf"\log_{{{args[1]}}}\left({args[0]}\right)", _PREC_ATOM)
    if name == "Sqrt" and len(args) == 1:
        return _Rendered(rf"\sqrt{{{args[0]}}}", _PREC_ATOM)
    if name == "Abs" and len(args) == 1:
        return _Rendered(rf"\left|{args[0]}\right|", _PREC_ATOM)
    if name == "Power" and len(args) == 2:
        base = rf"\left({args[0]}\right)" if wrap_power_base else args[0]
        return _Rendered(rf"{base}^{{{args[1]}}}", _PREC_POW)
    if name in {"BesselJ", "BesselY", "PolyLog"} and len(args) == 2:
        return _Rendered(rf"{command}_{{{args[0]}}}({args[1]})", _PREC_ATOM)
    if name == "Abs":
        command = r"\operatorname{Abs}"
    rendered_args = ", ".join(args)
    return _Rendered(rf"{command}\left({rendered_args}\right)", _PREC_ATOM)


def _render_constant(node: ast.Constant, source: str) -> _Rendered:
    text = ast.get_source_segment(source, node)
    if text is None:
        raise FormulaLatexExportError(_dual_msg(
            "无法恢复数值字面量的原始文本。", "Numeric literal source text is unavailable.",
        ))
    text = text.replace("_", "")
    if text.lower().startswith(("0x", "0o", "0b")):
        text = str(node.value)
    elif "e" in text.lower():
        mantissa, exponent = re.split("[eE]", text)
        text = rf"{mantissa} \times 10^{{{int(exponent)}}}"
        return _Rendered(text, _PREC_MUL)
    return _Rendered(text, _PREC_ATOM, simple=True)


def _render_child(
    node: ast.AST,
    parent_precedence: int,
    *,
    compact_when_wrapped: bool,
    rendered: Mapping[ast.AST, _Rendered],
) -> str:
    child = rendered[node]
    if child.precedence < parent_precedence:
        body = (
            _render_compact(node, rendered=rendered)
            if compact_when_wrapped
            else child.text
        )
        return f"({body})"
    return child.text


def _render_compact(node: ast.AST, *, rendered: Mapping[ast.AST, _Rendered]) -> str:
    child = rendered[node]
    text = child.text
    text = text.replace(" + ", "+").replace(" - ", "-")
    text = text.replace(" \\cdot ", r"\cdot ")
    return text


def _wrap_unary_operand(
    node: ast.AST,
    child: _Rendered,
    *,
    rendered: Mapping[ast.AST, _Rendered],
) -> str:
    if child.precedence < _PREC_UNARY or isinstance(node, ast.BinOp):
        return f"({_render_compact(node, rendered=rendered)})"
    return child.text


def _format_identifier(identifier: str) -> str:
    if identifier == "Pi":
        return r"\pi"
    if identifier == "E":
        return "e"
    if "_" in identifier:
        parts = identifier.split("_")
        result = _format_identifier(parts[-1])
        for part in reversed(parts[:-1]):
            base = _format_identifier(part)
            if "_" in base:
                base = "{" + base + "}"
            result = rf"{base}_{{{result}}}"
        return result

    match = re.fullmatch(r"([A-Za-z]+)([0-9]+)", identifier)
    if match is not None:
        base = _format_identifier(match.group(1))
        return rf"{base}_{{{match.group(2)}}}"

    lower = identifier.lower()
    if lower in _LOWERCASE_GREEK:
        if identifier[:1].isupper() and identifier[1:].islower() and lower in _UPPERCASE_GREEK:
            return "\\" + identifier[:1].upper() + identifier[1:].lower()
        return "\\" + lower
    return identifier
