"""Shared request builders for desktop and Web statistics workflows."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import mpmath as mp

from shared.bilingual import _dual_msg
from shared import statistics_workflow_specs as specs

from .statistics_workflow_results import merge_statistics_workflow_payloads  # noqa: F401
from .jobs import ComputeJobRequest, JobMode, JobOptions
from .statistics import build_multi_column_statistics_requests
from .statistics_bootstrap import BOOTSTRAP_WORKFLOW_MODE
from .statistics_grouped import GROUPED_WORKFLOW_MODE
from .statistics_hypothesis import HYPOTHESIS_WORKFLOW_MODE
from .statistics_matrix import MATRIX_WORKFLOW_MODE
from .statistics_time_series import TIME_SERIES_WORKFLOW_MODE
from .statistics_table_input import (
    statistics_column_values,
    validate_selected_statistics_columns,
    validate_statistics_columns,
    statistics_time_series_parse_numeric_token,
)


@dataclass(frozen=True)
class StatisticsWorkflowRequestPlan:
    workflow_mode: str
    requests: tuple[ComputeJobRequest, ...]
    value_columns: tuple[str, ...]
    source_row_ids: tuple[str, ...]
    merge_metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class _RequestOptions:
    precision_digits: int | None = None
    uncertainty_digits: int | None = None
    parallel: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class BootstrapStatisticsOptions(_RequestOptions):
    target_statistic: str = "mean"
    confidence_level: str = specs.BOOTSTRAP_CONFIDENCE_DEFAULT
    resample_count: int = specs.BOOTSTRAP_RESAMPLE_DEFAULT
    seed: int | None = None
    sample_mode: str = "population"
    trim_fraction: str | None = None


@dataclass(frozen=True)
class MatrixStatisticsOptions(_RequestOptions):
    missing_policy: str = "listwise"
    use_sample: bool = False


@dataclass(frozen=True)
class GroupedStatisticsOptions(_RequestOptions):
    group_column: str = ""
    sigma_column: str | None = None
    stats_mode: str = "mean"
    use_sample: bool = False
    use_weighted_variance: bool = False
    trim_fraction: str | None = None


@dataclass(frozen=True)
class HypothesisStatisticsOptions(_RequestOptions):
    value_column: str = "A"
    test_kind: str = "one_sample_t"
    second_column: str = "B"
    null_parameter: str = specs.HYPOTHESIS_NULL_DEFAULT
    alternative: str = "two_sided"
    alpha: str = specs.HYPOTHESIS_ALPHA_DEFAULT
    expected_source: str = "counts"
    fitted_parameter_count: int = specs.HYPOTHESIS_FITTED_PARAMETER_DEFAULT


@dataclass(frozen=True)
class TimeSeriesStatisticsOptions(_RequestOptions):
    series_method: str = specs.TIME_SERIES_METHOD_DEFAULT
    time_column: str = ""
    sigma_columns: tuple[str, ...] = ()
    window_size: int = specs.TIME_SERIES_WINDOW_DEFAULT
    min_periods: int = specs.TIME_SERIES_MIN_PERIODS_DEFAULT
    alignment: str = specs.TIME_SERIES_ALIGNMENT_DEFAULT
    denominator: str = specs.TIME_SERIES_DENOMINATOR_DEFAULT
    ewma_parameter: str = specs.TIME_SERIES_EWMA_PARAMETER_DEFAULT
    ewma_value: str = ""
    adjust: bool = specs.TIME_SERIES_EWMA_ADJUST_DEFAULT


def _rows_and_headers(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...], tuple[str, ...]]:
    normalized_headers = tuple(str(header) for header in headers)
    normalized_rows = tuple(tuple(str(cell).strip() for cell in row) for row in rows)
    if not normalized_headers or not normalized_rows:
        raise ValueError(_dual_msg("统计表必须包含表头和至少一行数据。", "Statistics table must contain headers and at least one row."))
    if any(len(row) != len(normalized_headers) for row in normalized_rows):
        raise ValueError(_dual_msg("统计表每行的列数必须与表头一致。", "Statistics table rows must match the header width."))
    source_row_ids = tuple(str(index) for index in range(1, len(normalized_rows) + 1))
    return normalized_headers, normalized_rows, source_row_ids


def _job(inputs: Mapping[str, object], *, precision_digits: int | None, uncertainty_digits: int | None, parallel: Mapping[str, object], request_id: str) -> ComputeJobRequest:
    return ComputeJobRequest(
        mode=JobMode.STATISTICS,
        inputs=dict(inputs),
        options=JobOptions(precision_digits=precision_digits, uncertainty_digits=uncertainty_digits, parallel=parallel),
        request_id=request_id,
    )


def build_bootstrap_statistics_requests(*, headers: Sequence[str], rows: Sequence[Sequence[Any]], value_columns: Sequence[str] | str, options: BootstrapStatisticsOptions, precision_digits: int | None = None, uncertainty_digits: int | None = None, sigma_rows: Sequence[Sequence[Any | None]] | None = None, units: Mapping[str, object] | None = None, request_id_prefix: str = "statistics-bootstrap") -> StatisticsWorkflowRequestPlan:
    normalized_headers, normalized_rows, source_row_ids = _rows_and_headers(headers, rows)
    columns = validate_statistics_columns(value_columns, normalized_headers)
    column_groups = build_multi_column_statistics_requests(
        headers=normalized_headers, rows=normalized_rows, sigma_rows=sigma_rows,
        value_columns=columns, stats_mode="mean", use_sample=options.sample_mode == "sample",
        use_weighted_variance=False, precision_digits=precision_digits, uncertainty_digits=uncertainty_digits,
        request_id_prefix=request_id_prefix, units=units,
    )
    requests: list[ComputeJobRequest] = []
    for group in column_groups:
        for batch in group.batches:
            inputs: dict[str, object] = {
                "workflow_mode": BOOTSTRAP_WORKFLOW_MODE,
                "values": tuple(batch.request.inputs["values"]),
                "source_row_ids": tuple(batch.source_row_ids),
                "value_column": group.value_col,
                "column_index": group.column_index,
                "target_statistic": options.target_statistic,
                "confidence_level": options.confidence_level,
                "resample_count": options.resample_count,
                "sample_mode": options.sample_mode,
            }
            if options.seed is not None:
                inputs["seed"] = options.seed
            if options.target_statistic == "trimmed_mean" and options.trim_fraction:
                inputs["trim_fraction"] = options.trim_fraction
            if units is not None:
                inputs["units"] = units
            requests.append(_job(inputs, precision_digits=precision_digits if precision_digits is not None else options.precision_digits, uncertainty_digits=uncertainty_digits if uncertainty_digits is not None else options.uncertainty_digits, parallel=options.parallel, request_id=f"{request_id_prefix}-c{group.column_index}-b{batch.index}"))
    return StatisticsWorkflowRequestPlan(BOOTSTRAP_WORKFLOW_MODE, tuple(requests), tuple(columns), source_row_ids, {"column_count": len(columns)})


def build_matrix_statistics_request(*, headers: Sequence[str], rows: Sequence[Sequence[Any]], value_columns: Sequence[str] | str, options: MatrixStatisticsOptions, precision_digits: int | None = None, uncertainty_digits: int | None = None, units: Mapping[str, object] | None = None, request_id: str = "statistics-matrix") -> StatisticsWorkflowRequestPlan:
    normalized_headers, normalized_rows, source_row_ids = _rows_and_headers(headers, rows)
    columns = validate_statistics_columns(value_columns, normalized_headers)
    if len(columns) < 2:
        raise ValueError(_dual_msg("矩阵统计至少需要两列数值列。", "Matrix statistics requires at least two value columns."))
    inputs: dict[str, object] = {"workflow_mode": MATRIX_WORKFLOW_MODE, "headers": normalized_headers, "rows": normalized_rows, "value_columns": columns, "missing_policy": options.missing_policy, "use_sample": options.use_sample, "source_row_ids": source_row_ids}
    if units is not None:
        inputs["units"] = units
    request = _job(inputs, precision_digits=precision_digits if precision_digits is not None else options.precision_digits, uncertainty_digits=uncertainty_digits if uncertainty_digits is not None else options.uncertainty_digits, parallel=options.parallel, request_id=request_id)
    return StatisticsWorkflowRequestPlan(MATRIX_WORKFLOW_MODE, (request,), tuple(columns), source_row_ids)


def build_grouped_statistics_request(*, headers: Sequence[str], rows: Sequence[Sequence[Any]], value_columns: Sequence[str] | str, options: GroupedStatisticsOptions, precision_digits: int | None = None, uncertainty_digits: int | None = None, units: Mapping[str, object] | None = None, request_id: str = "statistics-grouped") -> StatisticsWorkflowRequestPlan:
    normalized_headers, normalized_rows, source_row_ids = _rows_and_headers(headers, rows)
    columns = validate_statistics_columns(value_columns, normalized_headers)
    if not options.group_column:
        raise ValueError(_dual_msg("必须提供分组列。", "Group column must be provided."))
    validate_selected_statistics_columns(
        normalized_headers,
        tuple(column for column in (options.group_column, options.sigma_column or "") if column),
    )
    inputs: dict[str, object] = {"workflow_mode": GROUPED_WORKFLOW_MODE, "headers": normalized_headers, "rows": normalized_rows, "group_column": options.group_column, "value_columns": columns, "sigma_column": options.sigma_column or None, "stats_mode": options.stats_mode, "use_sample": options.use_sample, "use_weighted_variance": options.use_weighted_variance, "trim_fraction": options.trim_fraction, "source_row_ids": source_row_ids}
    if units is not None:
        inputs["units"] = units
    request = _job(inputs, precision_digits=precision_digits if precision_digits is not None else options.precision_digits, uncertainty_digits=uncertainty_digits if uncertainty_digits is not None else options.uncertainty_digits, parallel=options.parallel, request_id=request_id)
    return StatisticsWorkflowRequestPlan(GROUPED_WORKFLOW_MODE, (request,), tuple(columns), source_row_ids)


def build_hypothesis_statistics_request(*, headers: Sequence[str], rows: Sequence[Sequence[Any]], options: HypothesisStatisticsOptions, precision_digits: int | None = None, uncertainty_digits: int | None = None, units: Mapping[str, object] | None = None, request_id: str = "statistics-hypothesis") -> StatisticsWorkflowRequestPlan:
    normalized_headers, normalized_rows, source_row_ids = _rows_and_headers(headers, rows)
    values, value_ids = statistics_column_values(normalized_headers, normalized_rows, options.value_column)
    inputs: dict[str, object] = {"workflow_mode": HYPOTHESIS_WORKFLOW_MODE, "test_kind": options.test_kind, "values": tuple(values), "source_row_ids": tuple(value_ids), "value_column": options.value_column, "alpha": options.alpha}
    if options.test_kind != "chi_square_gof":
        inputs["alternative"] = options.alternative
    if options.test_kind == "one_sample_t":
        inputs["mu0"] = options.null_parameter
    elif options.test_kind == "sign_test":
        inputs["m0"] = options.null_parameter
        inputs["sign_mode"] = "one_sample"
    elif options.test_kind in {"paired_t", "welch_t"}:
        second_values, second_ids = statistics_column_values(normalized_headers, normalized_rows, options.second_column)
        inputs.update({"delta0": options.null_parameter, "value_column_b": options.second_column, "source_row_ids_b": tuple(second_ids)})
        inputs["paired_values" if options.test_kind == "paired_t" else "values_b"] = tuple(second_values)
    elif options.test_kind == "chi_square_gof":
        expected_values, _ = statistics_column_values(normalized_headers, normalized_rows, options.second_column)
        inputs.update({"expected_column": options.second_column, "fitted_parameter_count": options.fitted_parameter_count})
        inputs["expected_probabilities" if options.expected_source == "probabilities" else "expected_counts"] = tuple(expected_values)
    if units is not None:
        inputs["units"] = units
    request = _job(inputs, precision_digits=precision_digits if precision_digits is not None else options.precision_digits, uncertainty_digits=uncertainty_digits if uncertainty_digits is not None else options.uncertainty_digits, parallel=options.parallel, request_id=request_id)
    return StatisticsWorkflowRequestPlan(HYPOTHESIS_WORKFLOW_MODE, (request,), (options.value_column,), source_row_ids)


def build_time_series_statistics_requests(*, headers: Sequence[str], rows: Sequence[Sequence[Any]], value_columns: Sequence[str] | str, options: TimeSeriesStatisticsOptions, precision_digits: int | None = None, uncertainty_digits: int | None = None, units: Mapping[str, object] | None = None, lang: str = "zh", request_id_prefix: str = "statistics-time-series") -> StatisticsWorkflowRequestPlan:
    normalized_headers, normalized_rows, source_row_ids = _rows_and_headers(headers, rows)
    columns = validate_statistics_columns(value_columns, normalized_headers)
    validate_selected_statistics_columns(
        normalized_headers,
        (*columns, options.time_column, *options.sigma_columns),
    )
    header_index = {header: index for index, header in enumerate(normalized_headers)}
    if options.time_column and options.time_column not in header_index:
        raise ValueError(_dual_msg(f"找不到时间/索引列：{options.time_column}。", f"Time/index column not found: {options.time_column}."))
    sigma_map = dict(zip(columns, options.sigma_columns, strict=False))
    if options.sigma_columns and len(options.sigma_columns) != len(columns):
        raise ValueError(_dual_msg("时间序列必须为每个数值列提供一个 σ 列。", "Time-series requires one sigma column per value column."))
    time_labels = tuple(row[header_index[options.time_column]] for row in normalized_rows) if options.time_column else ()
    requests: list[ComputeJobRequest] = []
    for column_index, value_column in enumerate(columns, 1):
        values = tuple(statistics_time_series_parse_numeric_token(row[header_index[value_column]], lang=lang, precision=precision_digits or options.precision_digits or 16, line_num=row_index) for row_index, row in enumerate(normalized_rows, 2))
        inputs: dict[str, object] = {"workflow_mode": TIME_SERIES_WORKFLOW_MODE, "series_method": options.series_method, "values": values, "source_row_ids": source_row_ids, "value_column": value_column, "column_index": column_index, "time_column": options.time_column}
        if time_labels:
            inputs["time_labels"] = time_labels
        sigma_column = sigma_map.get(value_column)
        if sigma_column:
            if sigma_column not in header_index:
                raise ValueError(_dual_msg(f"找不到时间序列 σ 列：{sigma_column}。", f"Time-series sigma column not found: {sigma_column}."))
            sigmas_list: list[str] = []
            for row_index, row in enumerate(normalized_rows, 2):
                sigma_text = statistics_time_series_parse_numeric_token(row[header_index[sigma_column]], lang=lang, precision=precision_digits or options.precision_digits or 16, line_num=row_index)
                if mp.mpf(sigma_text) < 0:
                    raise ValueError(_dual_msg(f"第 {row_index} 行包含负不确定度: {row[header_index[sigma_column]]}", f"Negative uncertainty on line {row_index}: {row[header_index[sigma_column]]}"))
                sigmas_list.append(sigma_text)
            inputs.update({"sigmas": tuple(sigmas_list), "sigma_column": sigma_column})
        if options.series_method == "ewma":
            inputs[options.ewma_parameter] = options.ewma_value.strip() or specs.time_series_ewma_value_default(options.ewma_parameter)
            inputs["adjust"] = options.adjust
        else:
            inputs.update({"window_size": options.window_size, "min_periods": options.min_periods, "alignment": options.alignment})
            if options.series_method == "rolling_std":
                inputs["denominator"] = options.denominator
        if units is not None:
            inputs["units"] = units
        requests.append(_job(inputs, precision_digits=precision_digits if precision_digits is not None else options.precision_digits, uncertainty_digits=uncertainty_digits if uncertainty_digits is not None else options.uncertainty_digits, parallel=options.parallel, request_id=f"{request_id_prefix}-c{column_index}"))
    return StatisticsWorkflowRequestPlan(TIME_SERIES_WORKFLOW_MODE, tuple(requests), tuple(columns), source_row_ids, {"time_labels": time_labels})


# Short aliases used by callers that prefer the workflow names.
build_bootstrap_requests = build_bootstrap_statistics_requests
build_matrix_request = build_matrix_statistics_request
build_grouped_request = build_grouped_statistics_request
build_hypothesis_request = build_hypothesis_statistics_request
build_time_series_requests = build_time_series_statistics_requests
