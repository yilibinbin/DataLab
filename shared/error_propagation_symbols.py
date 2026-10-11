"""Symbol-table validation for error propagation requests.

Data columns, constants, the legacy ``x1``/``x2`` column aliases and the reserved
expression-engine names share one namespace. Any collision is rejected so that the
value, the sigma and the sensitivity of every symbol always come from one input.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from shared.bilingual import _dual_msg
from shared.expression_registry import is_reserved_expression_name

__all__ = ["reject_symbol_conflicts"]

_SYMBOL_ROLE_LABELS: dict[str, tuple[str, str]] = {
    "data": ("数据列", "data column"),
    "constant": ("常数", "constant"),
    "alias": ("x1/x2 别名", "x1/x2 alias"),
    "reserved": ("表达式保留名", "reserved expression name"),
}


def reject_symbol_conflicts(
    canonical_vars: Iterable[str],
    alias_map: Mapping[str, str],
    constant_names: Iterable[str],
) -> None:
    """Raise a bilingual ``ValueError`` listing every ambiguous symbol name."""

    roles: dict[str, list[str]] = {}

    def add_role(name: str, role: str) -> None:
        name_roles = roles.setdefault(name, [])
        if role not in name_roles:
            name_roles.append(role)

    for symbol in canonical_vars:
        add_role(symbol, "data")
    for name in constant_names:
        add_role(str(name), "constant")
    for alias, symbol in alias_map.items():
        # An alias naming its own column (header "x1" in column 1) is the same identity.
        if alias != symbol:
            add_role(alias, "alias")
    for name in list(roles):
        if is_reserved_expression_name(name):
            add_role(name, "reserved")
    conflicts = [(name, name_roles) for name, name_roles in roles.items() if len(name_roles) > 1]
    if not conflicts:
        return
    zh_items = "；".join(
        f"{name}（{'、'.join(_SYMBOL_ROLE_LABELS[role][0] for role in name_roles)}）"
        for name, name_roles in conflicts
    )
    en_items = "; ".join(
        f"{name} ({', '.join(_SYMBOL_ROLE_LABELS[role][1] for role in name_roles)})"
        for name, name_roles in conflicts
    )
    raise ValueError(
        _dual_msg(
            f"误差传递符号名冲突：{zh_items}。数据列、常数、x1/x2 别名与表达式保留名不能重名，请重命名后重试。",
            f"Error-propagation symbol name conflict: {en_items}. Data columns, constants, x1/x2 aliases "
            "and reserved expression names must be distinct; rename and retry.",
        )
    )
