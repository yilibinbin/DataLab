"""Parameter constraint helper utilities."""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, convert_xor
from mpmath import mp

from shared.bilingual import _dual_msg

_logger = logging.getLogger(__name__)

_MIN_SYMPY_VERSION = (1, 13, 0)


def _parse_version_tuple(version_text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for raw in str(version_text or "").split("."):
        num = ""
        for ch in raw:
            if ch.isdigit():
                num += ch
            else:
                break
        if not num:
            break
        parts.append(int(num))
    return tuple(parts)


_sympy_version = _parse_version_tuple(getattr(sp, "__version__", ""))
if _sympy_version and _sympy_version < _MIN_SYMPY_VERSION:
    required = ".".join(map(str, _MIN_SYMPY_VERSION))
    current = getattr(sp, "__version__", "unknown")
    raise ImportError(
        f"sympy>={required} is required for fitting constraints, but sympy=={current} is installed."
    )

_SAFE_TRANSFORMS = standard_transformations + (convert_xor,)
_SAFE_MATH_FUNCS: dict[str, object] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "exp": sp.exp,
    "log": sp.log,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
    "pi": sp.pi,
    "E": sp.E,
}


@dataclass
class DependentDefinition:
    evaluate: Callable[[dict[str, mp.mpf]], mp.mpf]
    dependencies: tuple[str, ...]
    partials: dict[str, Callable[[dict[str, mp.mpf]], mp.mpf]]


@dataclass
class ParameterState:
    free_params: list[str]
    bounds: dict[str, tuple[mp.mpf | None, mp.mpf | None]]
    initial_guess: dict[str, mp.mpf]
    fixed_values: dict[str, mp.mpf]
    dependent_defs: dict[str, DependentDefinition]

    def initial_vector(self) -> tuple[mp.mpf, ...]:
        return tuple(self.initial_guess[name] for name in self.free_params)

    def compose(self, free_vector: tuple[mp.mpf, ...]) -> dict[str, mp.mpf]:
        if len(free_vector) != len(self.free_params):
            raise ValueError(
                _dual_msg(
                    f"自由参数向量长度不匹配：期望 {len(self.free_params)}，收到 {len(free_vector)}。",
                    f"Free-parameter vector length mismatch: expected {len(self.free_params)}, got {len(free_vector)}.",
                )
            )
        params: dict[str, mp.mpf] = {}
        for name, value in zip(self.free_params, free_vector):
            lower, upper = self.bounds.get(name, (None, None))
            if lower is not None and upper is not None and lower > upper:
                raise ValueError(_dual_msg(f"参数 {name} 的最小值不能大于最大值。", f"Parameter {name} minimum cannot exceed maximum."))
            mp_value = mp.mpf(value)
            if not mp.isfinite(mp_value):
                raise ValueError(
                    _dual_msg(
                        f"参数 {name} 的值不是有限数：{mp_value}。",
                        f"Parameter {name} value is not finite: {mp_value}.",
                    )
                )
            if lower is not None and mp_value < lower:
                mp_value = lower
            if upper is not None and mp_value > upper:
                mp_value = upper
            params[name] = mp_value
        params.update(self.fixed_values)
        pending = dict(self.dependent_defs)
        while pending:
            solved = []
            for name, definition in pending.items():
                try:
                    params[name] = mp.mpf(definition.evaluate(params))
                    solved.append(name)
                except KeyError:
                    continue
            for name in solved:
                pending.pop(name, None)
            if not solved:
                unresolved = ", ".join(sorted(pending))
                raise ValueError(
                    f"参数表达式存在循环或缺失依赖，无法求解: {unresolved}。 / Cyclic or unresolved parameter expressions: {unresolved}."
                )
        return params


def _to_mpf(
    value: float | int | str | mp.mpf | None,
    default: mp.mpf = mp.mpf("0"),
) -> mp.mpf:
    """Coerce a numeric-looking value to ``mp.mpf``.

    The narrowed parameter type matches what ``mp.mpf(...)`` actually
    accepts at runtime (``int | float | str | mp.mpf``). ``None`` is
    handled explicitly and falls back to ``default``. Passing any
    other object type would raise ``TypeError`` from ``mp.mpf`` —
    keep this signature narrow so callers don't accidentally pass
    non-numeric configuration values and get an unhelpful error
    deep in mpmath internals.

    Note: enforcement is nominal while ``mpmath`` has no type stubs
    (see the third-party-without-stubs override in ``pyproject.toml``).
    Under the current config ``mp.mpf`` resolves to ``Any`` at type-
    check time, which means callers passing arbitrary objects would
    be accepted by mypy. The narrow union still serves as inline
    documentation for human readers and will become enforced as
    soon as mpmath stubs land.
    """
    if value is None:
        return default
    return mp.mpf(value)


def build_parameter_state(config: Mapping[str, Mapping[str, object]], parameter_names: list[str]) -> ParameterState:
    free_params: list[str] = []
    bounds: dict[str, tuple[mp.mpf | None, mp.mpf | None]] = {}
    initial_guess: dict[str, mp.mpf] = {}
    fixed_values: dict[str, mp.mpf] = {}
    dependent_defs: dict[str, DependentDefinition] = {}

    available_symbols = {name: sp.symbols(name) for name in parameter_names}
    order_index = {name: idx for idx, name in enumerate(parameter_names)}

    for name in parameter_names:
        conf = config.get(name, {}) if config else {}
        if conf.get("expr"):
            expr_text = str(conf["expr"])
            try:
                parsed = _parse_expr_safe(expr_text, available_symbols)
                definition = _build_dependent_definition(
                    name, parsed, available_symbols, order_index
                )
            except Exception as exc:
                raise ValueError(f"无法解析参数 {name} 的表达式: {exc} / Failed to parse expression for {name}: {exc}") from exc

            dependent_defs[name] = definition
            continue
        min_value = conf.get("min")
        max_value = conf.get("max")
        lower = _to_mpf(min_value) if min_value is not None else None
        upper = _to_mpf(max_value) if max_value is not None else None
        if (lower is not None and mp.isnan(lower)) or (upper is not None and mp.isnan(upper)):
            raise ValueError(
                _dual_msg(
                    f"参数 {name} 的边界必须是有限数或无穷。",
                    f"Parameter {name} bounds must be finite or infinite.",
                )
            )
        if lower is not None and upper is not None and lower > upper:
            raise ValueError(
                _dual_msg(
                    f"参数 {name} 的最小值不能大于最大值。",
                    f"Parameter {name} minimum cannot exceed maximum.",
                )
            )
        if conf.get("fixed") is not None:
            fixed = _to_mpf(conf.get("fixed"), mp.mpf("0"))
            if not mp.isfinite(fixed) or (lower is not None and fixed < lower) or (upper is not None and fixed > upper):
                raise ValueError(
                    _dual_msg(
                        f"参数 {name} 的固定值必须位于边界内。",
                        f"Parameter {name} fixed value must lie within its bounds.",
                    )
                )
            fixed_values[name] = fixed
            continue
        free_params.append(name)
        initial_guess[name] = _to_mpf(conf.get("initial", conf.get("value", 1.0)), mp.mpf("1"))
        if not mp.isfinite(initial_guess[name]):
            raise ValueError(
                _dual_msg(
                    f"参数 {name} 的初值必须是有限数。",
                    f"Parameter {name} initial value must be finite.",
                )
            )
        bounds[name] = (lower, upper)
        initial = initial_guess[name]
        if (lower is not None and initial < lower) or (upper is not None and initial > upper):
            raise ValueError(_dual_msg(f"参数 {name} 的初值必须位于边界内。", f"Parameter {name} initial value must lie within its bounds."))

    if not free_params:
        raise ValueError(
            _dual_msg(
                "至少需要一个自由参数以执行拟合。",
                "Need at least one free parameter to fit.",
            )
        )

    return ParameterState(
        free_params=free_params,
        bounds=bounds,
        initial_guess=initial_guess,
        fixed_values=fixed_values,
        dependent_defs=dependent_defs,
    )


def _build_dependent_definition(
    target_name: str,
    expr: Any,  # sympy.Expr — no stubs, so Any (see pyproject mypy overrides).
    available_symbols: dict[str, sp.Symbol],
    order_index: dict[str, int],
) -> DependentDefinition:
    dependencies, evaluator = _lambdify_expression(expr, available_symbols, order_index, exclude=target_name)
    partials: dict[str, Callable[[dict[str, mp.mpf]], mp.mpf]] = {}
    for dep in dependencies:
        derivative = sp.diff(expr, available_symbols[dep])
        _, partial_callable = _lambdify_expression(derivative, available_symbols, order_index)
        partials[dep] = partial_callable
    return DependentDefinition(
        evaluate=evaluator,
        dependencies=dependencies,
        partials=partials,
    )


def _lambdify_expression(
    expr: Any,  # sympy.Expr — no stubs, so Any (see pyproject mypy overrides).
    available_symbols: dict[str, sp.Symbol],
    order_index: dict[str, int],
    exclude: str | None = None,
) -> tuple[tuple[str, ...], Callable[[dict[str, mp.mpf]], mp.mpf]]:
    dependencies: list[str] = []
    for symbol in expr.free_symbols:
        symbol_name = str(symbol)
        if exclude and symbol_name == exclude:
            continue
        if symbol_name not in available_symbols:
            raise ValueError(
                _dual_msg(
                    f"参数表达式引用了未知参数 {symbol_name}。",
                    f"Unknown parameter referenced: {symbol_name}.",
                )
            )
        dependencies.append(symbol_name)
    dependencies = sorted(set(dependencies), key=lambda item: order_index.get(item, 0))
    lambda_symbols = [available_symbols[dep] for dep in dependencies]
    expr_lambda = sp.lambdify(lambda_symbols, expr, "mpmath")

    # Defense-in-depth: sp.lambdify seeds the callable's __globals__ with the
    # full builtins module (including __import__, open, eval, exec). The
    # SymPy parser upstream (_parse_expr_safe) is already whitelist-restricted,
    # but stripping __builtins__ here ensures a bypass of the parser can't
    # reach dangerous primitives via the callable's globals. mpmath-backed
    # lambdify callables do not need Python's builtins — all operators are
    # pulled from the mpmath namespace already present in __globals__.
    try:
        expr_lambda.__globals__["__builtins__"] = {}
    except Exception:
        # Some exotic callables may not expose __globals__ as a writable dict;
        # in that case the parser-level whitelist remains the primary defense.
        # Log at DEBUG so this is discoverable if it ever trips in the wild
        # without changing behavior for callers.
        _logger.debug(
            "Could not strip __builtins__ from lambdify callable; "
            "parser-level whitelist remains primary defense.",
            exc_info=True,
        )

    def _evaluate(
        params: dict[str, mp.mpf],
        deps: tuple[str, ...] = tuple(dependencies),
        # Bind ``expr_lambda`` at definition time — closure-cell freeze idiom.
        _fn: Callable[..., object] = expr_lambda,
    ) -> mp.mpf:
        missing = [dep for dep in deps if dep not in params]
        if missing:
            raise KeyError(missing[0])
        if deps:
            values = [params[dep] for dep in deps]
            return mp.mpf(_fn(*values))
        return mp.mpf(_fn())

    return tuple(dependencies), _evaluate


# AST node types that must never appear in a user constraint expression —
# attribute/subscript/lambda/comprehension gadgets are the standard sympy
# parse_expr sandbox-escape vectors. Mirrors shared.symbolic_math's whitelist
# so constraints get the same protection as every other user-formula path.
_FORBIDDEN_CONSTRAINT_NODES = (
    ast.Attribute,
    ast.Subscript,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
    ast.NamedExpr,
    ast.Tuple,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.Starred,
)


def _validate_constraint_ast(expr_text: str) -> None:
    """Reject sandbox-escape gadgets BEFORE sympy parses the string.

    ``parse_expr`` executes attribute chains and no-arg method calls at parse
    time, so an unguarded constraint like ``a.__class__.__subclasses__()`` is a
    sandbox escape / info-disclosure primitive. Every other user-formula path in
    the repo pre-validates with an AST allowlist; constraints must too.
    """
    try:
        tree = ast.parse(expr_text, mode="eval")
    except SyntaxError as exc:
        raise ValueError(_dual_msg(f"表达式语法无效: {exc}", f"Invalid expression syntax: {exc}")) from exc
    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_CONSTRAINT_NODES):
            raise ValueError(_dual_msg("表达式包含不支持的语法。", "Expression contains unsupported syntax."))
        if isinstance(node, ast.Name) and "__" in node.id:
            raise ValueError(_dual_msg("表达式包含不支持的名称。", "Expression contains an unsupported name."))
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float, complex)):
            raise ValueError(_dual_msg("表达式包含不支持的字面量。", "Expression contains an unsupported literal."))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_MATH_FUNCS:
                raise ValueError(_dual_msg("不支持的函数调用。", "Unsupported function call."))
            if node.keywords:
                raise ValueError(_dual_msg("表达式不支持关键字参数。", "Keyword arguments are not supported."))


def _parse_expr_safe(
    expr_text: str, available_symbols: dict[str, sp.Symbol]
) -> Any:
    """Safely parse user expressions using a restricted Sympy environment.

    Returns a sympy Expr; typed ``Any`` because sympy has no public
    type stubs (and the runtime expression-tree API is too dynamic to
    annotate usefully).
    """
    _validate_constraint_ast(expr_text)
    local_dict: dict[str, object] = {**available_symbols, **_SAFE_MATH_FUNCS}
    try:
        return parse_expr(
            expr_text,
            local_dict=local_dict,
            # auto_number transform emits Integer/Float/Rational, so those names
            # must resolve; without them any numeric literal (2*a, a**2) fails.
            global_dict={
                "__builtins__": {},
                "Symbol": sp.Symbol,
                "Integer": sp.Integer,
                "Float": sp.Float,
                "Rational": sp.Rational,
            },
            transformations=_SAFE_TRANSFORMS,
            evaluate=True,
        )
    except Exception as exc:  # pragma: no cover - delegated to sympy internals
        raise ValueError(
            _dual_msg(f"无法解析表达式: {exc}", f"Unable to parse expression: {exc}")
        ) from exc
