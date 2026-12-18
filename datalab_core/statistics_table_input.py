"""UI-neutral parsing helpers for advanced statistics tables."""
from __future__ import annotations

import csv
from collections.abc import Sequence
from io import StringIO

import mpmath as mp

from shared.bilingual import _dual_msg
from shared.precision import precision_guard
from shared.uncertainty import parse_uncertainty_format


def _statistics_raw_table(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [line.strip() for line in str(text).splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(_dual_msg("输入内容需要至少包含表头和一行数据。", "Input must include a header and at least one data row."))
    headers = lines[0].split()
    if not headers:
        raise ValueError(_dual_msg("表头至少需要一列。", "Header must contain at least one column."))
    rows: list[list[str]] = []
    for line_num, line in enumerate(lines[1:], 2):
        parts = line.split()
        if len(parts) != len(headers):
            raise ValueError(
                _dual_msg(
                    f"第 {line_num} 行列数与表头不匹配（期望 {len(headers)} 列，实际 {len(parts)} 列）。",
                    f"Column count mismatch on line {line_num} (expected {len(headers)}, got {len(parts)}).",
                )
            )
        rows.append(parts)
    return headers, rows


def parse_statistics_table(text: str) -> tuple[list[str], list[list[str]]]:
    """Parse a whitespace, tab, comma, or semicolon separated table."""
    lines = [line for line in str(text).splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(_dual_msg("输入内容需要至少包含表头和一行数据。", "Input must include a header and at least one data row."))
    delimiter = next((candidate for candidate in ("\t", ",", ";") if candidate in lines[0]), "")
    if not delimiter:
        return _statistics_raw_table(text)
    table = [[cell.strip() for cell in row] for row in csv.reader(StringIO("\n".join(lines)), delimiter=delimiter)]
    headers = table[0] if table else []
    if not headers or any(not header for header in headers):
        raise ValueError(_dual_msg("表头不能包含空列名。", "Header cannot contain blank column names."))
    rows: list[list[str]] = []
    for line_num, row in enumerate(table[1:], 2):
        if len(row) != len(headers):
            raise ValueError(
                _dual_msg(
                    f"第 {line_num} 行列数与表头不匹配（期望 {len(headers)} 列，实际 {len(row)} 列）。",
                    f"Column count mismatch on line {line_num} (expected {len(headers)}, got {len(row)}).",
                )
            )
        rows.append(row)
    if not rows:
        raise ValueError(_dual_msg("输入内容需要至少包含表头和一行数据。", "Input must include a header and at least one data row."))
    return headers, rows


_statistics_raw_table_preserving_cells = parse_statistics_table
statistics_raw_table_preserving_cells = parse_statistics_table


def statistics_column_names(text: str) -> list[str]:
    return [item.strip() for item in str(text or "").split(",") if item.strip()]


def statistics_first_column_name(text: str, *, default: str = "") -> str:
    return next(iter(statistics_column_names(text)), default)


def statistics_column_values(
    headers: Sequence[str], rows: Sequence[Sequence[object]], column: str,
) -> tuple[list[str], list[str]]:
    normalized_headers = [str(item) for item in headers]
    if not str(column or "").strip():
        raise ValueError(_dual_msg("必须指定统计列名。", "A statistics column name is required."))
    if column not in normalized_headers:
        raise ValueError(_dual_msg(f"找不到统计列: {column}", f"Statistics column not found: {column}"))
    validate_selected_statistics_columns(normalized_headers, (column,))
    index = normalized_headers.index(column)
    values: list[str] = []
    row_ids: list[str] = []
    for row_index, row in enumerate(rows, 1):
        if index >= len(row):
            raise ValueError(_dual_msg(f"第 {row_index} 行缺少列 {column}。", f"Row {row_index} is missing column {column}."))
        values.append(str(row[index]).strip())
        row_ids.append(str(row_index))
    return values, row_ids


def statistics_mpf_text(value: object, precision: int) -> str:
    return str(mp.nstr(mp.mpf(value), max(16, int(precision))))


def statistics_time_series_parse_numeric_token(token: str, *, lang: str = "zh", precision: int = 16, line_num: int = 1) -> str:
    with precision_guard(precision):
        try:
            uncertain = parse_uncertainty_format(str(token), lang=lang, precision=precision)
            embedded_uncertainty = mp.mpf(uncertain.uncertainty)
        except ValueError as exc:
            # Echo the offending token only; inner error text is not user-facing.
            raise ValueError(
                _dual_msg(
                    f"第 {line_num} 行存在无法解析的数字: {token}",
                    f"Cannot parse value on line {line_num}: {token}",
                )
            ) from exc
        if not mp.isfinite(embedded_uncertainty):
            raise ValueError(_dual_msg(f"第 {line_num} 行包含非有限不确定度: {token}", f"Line {line_num} contains non-finite uncertainty: {token}"))
        if embedded_uncertainty != 0:
            raise ValueError(
                _dual_msg(
                    f"第 {line_num} 行包含不支持的内嵌不确定度: {token}。时间序列目前仅支持显式不确定度列。",
                    f"Line {line_num} contains unsupported embedded uncertainty: {token}. Time-series currently requires explicit sigma columns.",
                )
            )
        return statistics_mpf_text(uncertain.value, precision)


def validate_statistics_columns(value_columns: Sequence[str] | str, headers: Sequence[str]) -> tuple[str, ...]:
    """Validate the shared compact column selector with bilingual errors."""
    columns = tuple(part.strip() for part in (value_columns.split(",") if isinstance(value_columns, str) else value_columns) if part.strip())
    if not columns:
        raise ValueError(_dual_msg("必须提供统计数值列。", "Statistics value columns must be provided."))
    if len(set(columns)) != len(columns):
        raise ValueError(_dual_msg("统计数值列不能重复。", "Duplicate statistics value columns are not allowed."))
    missing = [column for column in columns if column not in headers]
    if missing:
        raise ValueError(_dual_msg(f"找不到统计列：{missing[0]}。", f"Statistics column not found: {missing[0]}."))
    validate_selected_statistics_columns(headers, columns)
    return columns


def validate_selected_statistics_columns(headers: Sequence[str], columns: Sequence[str]) -> None:
    """Reject selected names that resolve to more than one table column."""
    normalized_headers = [str(header) for header in headers]
    for column in columns:
        if column and normalized_headers.count(column) > 1:
            raise ValueError(
                _dual_msg(
                    f"所选统计列名“{column}”在表头中重复。",
                    f"Selected statistics column {column!r} appears more than once in the header.",
                )
            )
