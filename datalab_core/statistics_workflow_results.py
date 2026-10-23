"""UI-neutral merging of per-column statistics payloads."""
from collections.abc import Mapping, Sequence
from copy import deepcopy

from shared.bilingual import _dual_msg
from .statistics_bootstrap import BOOTSTRAP_WORKFLOW_MODE
from .statistics_time_series import TIME_SERIES_WORKFLOW_MODE

def merge_statistics_workflow_payloads(workflow: str, payloads: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Merge per-column workflow payloads without losing column metadata."""
    if not payloads:
        raise ValueError(_dual_msg("统计结果载荷不能为空。", "Statistics payloads must not be empty."))
    merged = deepcopy(dict(payloads[0]))
    columns: list[object] = []
    for payload in payloads:
        raw_columns = payload.get("columns")
        if isinstance(raw_columns, Sequence) and not isinstance(raw_columns, (str, bytes, bytearray, memoryview)):
            columns.extend(deepcopy(list(raw_columns)))
    if not columns:
        raise ValueError(_dual_msg("统计列中没有数据。", "No data in the statistics column."))
    merged["columns"] = columns
    if workflow == TIME_SERIES_WORKFLOW_MODE:
        value_columns: list[str] = []
        for payload in payloads:
            raw = payload.get("value_columns")
            if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray, memoryview)):
                value_columns.extend(str(item) for item in raw)
        merged["value_columns"] = list(dict.fromkeys(value_columns))
        for key in ("sigma_columns", "uncertainty_assumptions"):
            item: dict[str, object] = {}
            for payload in payloads:
                raw = payload.get(key)
                if isinstance(raw, Mapping):
                    item.update({str(name): deepcopy(value) for name, value in raw.items()})
            merged[key] = item
        diagnostics: list[object] = []
        for payload in payloads:
            raw = payload.get("diagnostics")
            if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray, memoryview)):
                diagnostics.extend(deepcopy(list(raw)))
        seen: set[str] = set()
        unique = []
        for diagnostic in diagnostics:
            marker = repr(diagnostic)
            if marker not in seen:
                seen.add(marker)
                unique.append(diagnostic)
        merged["diagnostics"] = unique
    elif workflow == BOOTSTRAP_WORKFLOW_MODE:
        diagnostics = []
        for payload in payloads:
            raw = payload.get("diagnostics")
            if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray, memoryview)):
                diagnostics.extend(deepcopy(list(raw)))
        merged["diagnostics"] = list(dict.fromkeys(str(item) for item in diagnostics))
    return merged
