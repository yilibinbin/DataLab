"""Lightweight AST-backed formula-to-LaTeX export helpers."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass
import io
import re
import tokenize
from typing import Final, NoReturn

from shared.bilingual import _dual_msg
from shared.expression_registry import normalize_expression as _normalize_datalab_expression
from shared.expression_registry import allowed_function_names


_IDENTIFIER_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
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
_FUNCTION_COMMANDS: Final = {
    name.lower(): command for name, command in FUNCTION_LATEX_MAP.items() if command
}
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
_MATHEMATICA_FUNCTION_ALIASES: Final = {
    "arcsin": "asin",
    "arccos": "acos",
    "arctan": "atan",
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
    grouped: bool = False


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

    normalized = normalize_expression(source, language=language)
    try:
        return _FormulaParser(normalized, name_latex_overrides or {}).parse()
    except FormulaLatexExportError:
        raise
    except tokenize.TokenError as exc:
        raise FormulaLatexExportError(
            _dual_msg("公式语法无效。", "Invalid formula syntax.")
        ) from exc
    except Exception as exc:  # pragma: no cover - defensive parser boundary
        raise FormulaLatexExportError(
            _dual_msg("公式语法不受支持。", "Unsupported formula syntax.")
        ) from exc


def normalize_expression(source: str, *, language: str = "datalab") -> str:
    """Normalize supported DataLab/Mathematica syntax to Python AST syntax."""

    text = (source or "").strip()
    if not text:
        raise FormulaLatexExportError(_dual_msg("公式为空。", "Formula is empty."))

    language_key = language.lower()
    if language_key not in {"datalab", "python", "mathematica"}:
        raise FormulaLatexExportError(
            _dual_msg(f"不支持的公式语言: {language}。", f"Unsupported formula language: {language}.")
        )

    text = text.replace("^", "**")
    if language_key in {"datalab", "mathematica"}:
        text = _normalize_datalab_expression(text)
    return text


class _FormulaParser:
    """Small tokenizer-based expression parser that never invokes Python compile/eval."""

    def __init__(self, source: str, overrides: Mapping[str, str]) -> None:
        self._overrides = overrides
        self._tokens = [
            token
            for token in tokenize.generate_tokens(io.StringIO(source).readline)
            if token.type not in {tokenize.ENDMARKER, tokenize.NL, tokenize.NEWLINE}
        ]
        self._index = 0

    def parse(self) -> str:
        if not self._tokens:
            raise FormulaLatexExportError(_dual_msg("公式为空。", "Formula is empty."))
        rendered = self._parse_add()
        if self._index != len(self._tokens):
            self._unsupported("公式包含不支持的语法。", "Formula contains unsupported syntax.")
        return rendered.text

    def _peek(self, value: str | None = None) -> tokenize.TokenInfo | None:
        if self._index >= len(self._tokens):
            return None
        token = self._tokens[self._index]
        if value is None or token.string == value:
            return token
        return None

    def _take(self, value: str | None = None) -> tokenize.TokenInfo:
        token = self._peek(value)
        if token is None:
            self._unsupported("公式语法无效。", "Invalid formula syntax.")
        assert token is not None
        self._index += 1
        return token

    def _parse_add(self) -> _Rendered:
        left = self._parse_mul()
        while self._peek("+") is not None or self._peek("-") is not None:
            operator = self._take().string
            right = self._parse_mul()
            left_text = self._child_text(left, _PREC_ADD)
            right_text = self._child_text(right, _PREC_ADD)
            left = _Rendered(f"{left_text} {operator} {right_text}", _PREC_ADD)
        return left

    def _parse_mul(self) -> _Rendered:
        left = self._parse_unary()
        while self._peek("*") is not None or self._peek("/") is not None:
            operator = self._take().string
            if operator == "*" and self._peek("*") is not None:
                self._unsupported("公式幂运算符无效。", "Invalid formula power operator.")
            right = self._parse_unary()
            if operator == "*":
                left = _Rendered(
                    f"{self._child_text(left, _PREC_MUL)} \\cdot {self._child_text(right, _PREC_MUL)}",
                    _PREC_MUL,
                )
            else:
                left = _Rendered(rf"\frac{{{left.text}}}{{{right.text}}}", _PREC_ATOM)
        return left

    def _parse_unary(self) -> _Rendered:
        if self._peek("+") is not None or self._peek("-") is not None:
            operator = self._take().string
            operand = self._parse_unary()
            text = operand.text if operand.precedence >= _PREC_UNARY else f"({self._compact(operand.text)})"
            return _Rendered(f"{operator}{text}", _PREC_UNARY)
        return self._parse_power()

    def _parse_power(self) -> _Rendered:
        left = self._parse_primary()
        if self._peek("**") is None:
            return left
        self._take("**")
        right = self._parse_unary()
        base = left.text
        if left.grouped or left.precedence < _PREC_POW:
            base = f"({self._compact(base)})"
        return _Rendered(f"{base}^{{{right.text}}}", _PREC_POW)

    def _parse_primary(self) -> _Rendered:
        token = self._peek()
        if token is None:
            self._unsupported("公式缺少操作数。", "Formula is missing an operand.")
        assert token is not None
        if token.type == tokenize.NUMBER:
            self._take()
            return _Rendered(token.string, _PREC_ATOM, simple=True)
        if token.type == tokenize.STRING:
            self._unsupported("不允许字符串字面量。", "String literals are not allowed.")
        if token.type == tokenize.NAME:
            name = self._take().string
            if self._peek("(") is not None:
                return self._parse_call(name)
            return _Rendered(self._overrides.get(name, _format_identifier(name)), _PREC_ATOM, simple=True)
        if token.string == "(":
            self._take("(")
            rendered = self._parse_add()
            self._take(")")
            return _Rendered(rendered.text, rendered.precedence, rendered.simple, grouped=True)
        self._unsupported("公式包含不支持的语法。", "Formula contains unsupported syntax.")

    def _parse_call(self, name: str) -> _Rendered:
        self._take("(")
        args: list[_Rendered] = []
        if self._peek(")") is None:
            while True:
                args.append(self._parse_add())
                if self._peek(",") is None:
                    break
                self._take(",")
        self._take(")")
        canonical = _FUNCTION_ALIASES.get(name.lower())
        if canonical is None:
            self._unsupported("不支持的函数调用。", "Unsupported function call.")
        assert canonical is not None
        if canonical == "Sqrt":
            self._require_args(name, args, 1)
            return _Rendered(rf"\sqrt{{{args[0].text}}}", _PREC_ATOM)
        if canonical == "Abs":
            self._require_args(name, args, 1)
            return _Rendered(rf"\left|{args[0].text}\right|", _PREC_ATOM)
        if canonical == "Power":
            self._require_args(name, args, 2)
            base = (
                args[0].text
                if not args[0].grouped and args[0].precedence >= _PREC_POW
                else f"({self._compact(args[0].text)})"
            )
            return _Rendered(f"{base}^{{{args[1].text}}}", _PREC_POW)
        if canonical in {"BesselJ", "BesselY"}:
            self._require_args(name, args, 2)
            return _Rendered(f"{FUNCTION_LATEX_MAP[canonical]}_{{{args[0].text}}}({args[1].text})", _PREC_ATOM)
        if canonical == "PolyLog":
            self._require_args(name, args, 2)
            return _Rendered(rf"\operatorname{{Li}}_{{{args[0].text}}}({args[1].text})", _PREC_ATOM)
        command = FUNCTION_LATEX_MAP[canonical]
        rendered_args = ", ".join(arg.text for arg in args)
        return _Rendered(rf"{command}\left({rendered_args}\right)", _PREC_ATOM)

    def _require_args(self, name: str, args: list[_Rendered], expected: int) -> None:
        if len(args) != expected:
            self._unsupported(
                f"函数 {name} 需要 {expected} 个参数。",
                f"Function {name} expects {expected} argument(s).",
            )

    def _child_text(self, rendered: _Rendered, precedence: int) -> str:
        if rendered.grouped or rendered.precedence < precedence:
            return f"({self._compact(rendered.text)})"
        return rendered.text

    @staticmethod
    def _compact(text: str) -> str:
        return text.replace(" + ", "+").replace(" - ", "-").replace(" \\cdot ", r"\cdot ")

    @staticmethod
    def _unsupported(zh: str, en: str) -> NoReturn:
        raise UnsupportedFormulaSyntaxError(_dual_msg(zh, en))


def _render_node(node: ast.AST, name_latex_overrides: Mapping[str, str] | None = None) -> _Rendered:
    overrides = name_latex_overrides or {}
    if isinstance(node, ast.BinOp):
        return _render_binop(node, overrides)
    if isinstance(node, ast.UnaryOp):
        return _render_unary(node, overrides)
    if isinstance(node, ast.Call):
        return _render_call(node, overrides)
    if isinstance(node, ast.Name):
        if node.id in overrides:
            return _Rendered(overrides[node.id], _PREC_ATOM, simple=True)
        return _Rendered(_format_identifier(node.id), _PREC_ATOM, simple=True)
    if isinstance(node, ast.Constant):
        return _render_constant(node)
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula syntax node: {node.__class__.__name__}.")


def _render_binop(node: ast.BinOp, name_latex_overrides: Mapping[str, str]) -> _Rendered:
    if isinstance(node.op, ast.Add):
        return _render_add_sub(node.left, node.right, " + ", name_latex_overrides=name_latex_overrides)
    if isinstance(node.op, ast.Sub):
        return _render_add_sub(
            node.left,
            node.right,
            " - ",
            subtract=True,
            name_latex_overrides=name_latex_overrides,
        )
    if isinstance(node.op, ast.Mult):
        left = _render_child(
            node.left,
            _PREC_MUL,
            compact_when_wrapped=True,
            name_latex_overrides=name_latex_overrides,
        )
        right = _render_child(
            node.right,
            _PREC_MUL,
            compact_when_wrapped=True,
            name_latex_overrides=name_latex_overrides,
        )
        return _Rendered(f"{left} \\cdot {right}", _PREC_MUL)
    if isinstance(node.op, ast.Div):
        numerator = _render_node(node.left, name_latex_overrides).text
        denominator = _render_node(node.right, name_latex_overrides).text
        return _Rendered(rf"\frac{{{numerator}}}{{{denominator}}}", _PREC_ATOM)
    if isinstance(node.op, ast.Pow):
        return _render_power(node, name_latex_overrides)
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula operator: {node.op.__class__.__name__}.")


def _render_add_sub(
    left_node: ast.AST,
    right_node: ast.AST,
    operator: str,
    *,
    subtract: bool = False,
    name_latex_overrides: Mapping[str, str],
) -> _Rendered:
    left = _render_child(
        left_node,
        _PREC_ADD,
        compact_when_wrapped=True,
        name_latex_overrides=name_latex_overrides,
    )
    right_rendered = _render_node(right_node, name_latex_overrides)
    right = right_rendered.text
    if right_rendered.precedence < _PREC_ADD or (
        subtract and isinstance(right_node, ast.BinOp) and isinstance(right_node.op, ast.Add | ast.Sub)
    ):
        right = f"({_render_compact(right_node, name_latex_overrides=name_latex_overrides)})"
    return _Rendered(f"{left}{operator}{right}", _PREC_ADD)


def _render_power(node: ast.BinOp, name_latex_overrides: Mapping[str, str]) -> _Rendered:
    base_rendered = _render_node(node.left, name_latex_overrides)
    base = base_rendered.text
    if base_rendered.precedence < _PREC_POW or isinstance(node.left, ast.BinOp | ast.UnaryOp):
        base = f"({_render_compact(node.left, name_latex_overrides=name_latex_overrides)})"

    exponent_rendered = _render_node(node.right, name_latex_overrides)
    if isinstance(node.right, ast.BinOp) and isinstance(node.right.op, ast.Add | ast.Sub):
        exponent_body = f"({_render_compact(node.right, name_latex_overrides=name_latex_overrides)})"
    else:
        exponent_body = exponent_rendered.text
    exponent = f"{{{exponent_body}}}"
    return _Rendered(f"{base}^{exponent}", _PREC_POW)


def _render_unary(node: ast.UnaryOp, name_latex_overrides: Mapping[str, str]) -> _Rendered:
    operand = _render_node(node.operand, name_latex_overrides)
    if isinstance(node.op, ast.UAdd):
        return _Rendered(
            f"+{_wrap_unary_operand(node.operand, operand, name_latex_overrides=name_latex_overrides)}",
            _PREC_UNARY,
        )
    if isinstance(node.op, ast.USub):
        return _Rendered(
            f"-{_wrap_unary_operand(node.operand, operand, name_latex_overrides=name_latex_overrides)}",
            _PREC_UNARY,
        )
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula unary operator: {node.op.__class__.__name__}.")


def _render_call(node: ast.Call, name_latex_overrides: Mapping[str, str]) -> _Rendered:
    if not isinstance(node.func, ast.Name):
        raise UnsupportedFormulaSyntaxError("Unsupported formula function call.")
    if node.keywords:
        raise UnsupportedFormulaSyntaxError("Formula function keyword arguments are not supported.")

    name = node.func.id
    lower = _MATHEMATICA_FUNCTION_ALIASES.get(name.lower(), name.lower())
    args = [_render_node(arg, name_latex_overrides).text for arg in node.args]

    if lower == "sqrt":
        _require_arg_count(name, args, 1)
        return _Rendered(rf"\sqrt{{{args[0]}}}", _PREC_ATOM)
    if lower == "abs":
        _require_arg_count(name, args, 1)
        return _Rendered(rf"\left|{args[0]}\right|", _PREC_ATOM)
    if lower == "power":
        _require_arg_count(name, args, 2)
        synthetic = ast.BinOp(left=node.args[0], op=ast.Pow(), right=node.args[1])
        return _render_power(synthetic, name_latex_overrides)

    rendered_args = ", ".join(args)
    command = _FUNCTION_COMMANDS.get(lower)
    if command is not None:
        return _Rendered(rf"{command}\left({rendered_args}\right)", _PREC_ATOM)
    return _Rendered(rf"{_format_identifier(name)}({rendered_args})", _PREC_ATOM)


def _render_constant(node: ast.Constant) -> _Rendered:
    value = node.value
    if isinstance(value, bool) or value is None:
        raise UnsupportedFormulaSyntaxError("Formula constants must be numeric.")
    if isinstance(value, int | float):
        return _Rendered(str(value), _PREC_ATOM, simple=True)
    raise UnsupportedFormulaSyntaxError(f"Unsupported formula literal: {value!r}.")


def _render_child(
    node: ast.AST,
    parent_precedence: int,
    *,
    compact_when_wrapped: bool,
    name_latex_overrides: Mapping[str, str],
) -> str:
    rendered = _render_node(node, name_latex_overrides)
    if rendered.precedence < parent_precedence:
        body = (
            _render_compact(node, name_latex_overrides=name_latex_overrides)
            if compact_when_wrapped
            else rendered.text
        )
        return f"({body})"
    return rendered.text


def _render_compact(node: ast.AST, *, name_latex_overrides: Mapping[str, str] | None = None) -> str:
    rendered = _render_node(node, name_latex_overrides or {})
    text = rendered.text
    text = text.replace(" + ", "+").replace(" - ", "-")
    text = text.replace(" \\cdot ", r"\cdot ")
    return text


def _wrap_unary_operand(
    node: ast.AST,
    rendered: _Rendered,
    *,
    name_latex_overrides: Mapping[str, str],
) -> str:
    if rendered.precedence < _PREC_UNARY or isinstance(node, ast.BinOp):
        return f"({_render_compact(node, name_latex_overrides=name_latex_overrides)})"
    return rendered.text


def _require_arg_count(name: str, args: list[str], expected: int) -> None:
    if len(args) != expected:
        raise UnsupportedFormulaSyntaxError(f"{name} expects {expected} argument(s).")


def _format_identifier(identifier: str) -> str:
    if not _IDENTIFIER_RE.fullmatch(identifier):
        raise UnsupportedFormulaSyntaxError(f"Unsupported formula identifier: {identifier!r}.")
    if identifier == "Pi":
        return r"\pi"
    if identifier == "E":
        return "e"
    if "_" in identifier:
        raise UnsupportedFormulaSyntaxError(f"Unsupported formula identifier: {identifier!r}.")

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
