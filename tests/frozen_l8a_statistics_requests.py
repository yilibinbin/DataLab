"""Frozen pre-migration desktop request oracle (no Qt or frontend imports).

Source: dccdf44:app_desktop/window_statistics_mixin.py, helpers lines 78-84,
100-101 and 113-240; request methods lines 479-534 (grouped), 588-637
(matrix), 767-921 (time series), 1098-1192 (hypothesis), 1236-1310
(bootstrap). Extracted from the committed source, NOT the migrated builders.

Adaptation only: widget reads become entries in ``options``; source text,
precision, units and parallel settings become arguments; UI job wrappers
return their request tuple. Defaults/branches/IDs and all input assignments
remain the legacy expressions. Round-2 correction against dccdf44 restores
missing-widget fallbacks: matrix/grouped sample=True, grouped trim=None,
min_periods=window_size, and empty EWMA value before the parameter fallback.
Table/token helpers below are frozen copies.
Bootstrap retains its pre-existing core batch helper, which predates L8a;
none of the five new workflow builders or migrated table helpers are imported.
"""
from __future__ import annotations

import csv
from collections.abc import Sequence
from io import StringIO

import mpmath as mp

from datalab_core.jobs import ComputeJobRequest, JobMode, JobOptions
from datalab_core.statistics import build_multi_column_statistics_requests
from shared.bilingual import _dual_msg
from shared.uncertainty import parse_uncertainty_format

GROUPED_WORKFLOW_MODE = "grouped_statistics"
MATRIX_WORKFLOW_MODE = "covariance_correlation"
TIME_SERIES_WORKFLOW_MODE = "time_series_rolling"

def _statistics_first_column_name(text: str, *, default: str = "") -> str:
    for item in str(text or "").split(","):
        column = item.strip()
        if column:
            return column
    return default

def _statistics_column_names(text: str) -> list[str]:
    return [item.strip() for item in str(text or "").split(",") if item.strip()]

def _statistics_column_values(
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    column: str,
) -> tuple[list[str], list[str]]:
    if column not in headers:
        raise ValueError(f"Statistics column not found: {column}")
    index = list(headers).index(column)
    values: list[str] = []
    row_ids: list[str] = []
    for row_index, row in enumerate(rows, 1):
        values.append(str(row[index]))
        row_ids.append(str(row_index))
    return values, row_ids

def _statistics_raw_table(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(
            _dual_msg(
                "输入内容需要至少包含表头和一行数据。",
                "Input must include a header and at least one data row.",
            )
        )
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

def _statistics_raw_table_preserving_cells(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(
            _dual_msg(
                "输入内容需要至少包含表头和一行数据。",
                "Input must include a header and at least one data row.",
            )
        )
    delimiter = next((candidate for candidate in ("\t", ",", ";") if candidate in lines[0]), "")
    if not delimiter:
        return _statistics_raw_table(text)

    reader = csv.reader(StringIO("\n".join(lines)), delimiter=delimiter)
    table = [[cell.strip() for cell in row] for row in reader]
    if not table:
        raise ValueError(_dual_msg("表头至少需要一列。", "Header must contain at least one column."))
    headers = table[0]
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
        raise ValueError(
            _dual_msg(
                "输入内容需要至少包含表头和一行数据。",
                "Input must include a header and at least one data row.",
            )
        )
    return headers, rows

def _statistics_mpf_text(value: object, precision: int) -> str:
    return mp.nstr(mp.mpf(value), max(16, int(precision)))

def _statistics_time_series_parse_numeric_token(token: str, *, lang: str, precision: int, line_num: int) -> str:
    try:
        uncertain = parse_uncertainty_format(token, lang=lang, precision=precision)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(
            _dual_msg(
                f"第 {line_num} 行存在无法解析的数字: {token} ({exc})",
                f"Cannot parse value on line {line_num}: {token} ({exc})",
            )
        ) from exc
    try:
        embedded_uncertainty = mp.mpf(uncertain.uncertainty)
    except Exception as exc:
        raise ValueError(
            _dual_msg(
                f"第 {line_num} 行包含无效不确定度: {token} ({exc})",
                f"Invalid uncertainty on line {line_num}: {token} ({exc})",
            )
        ) from exc
    if not mp.isfinite(embedded_uncertainty):
        raise ValueError(
            _dual_msg(
                f"第 {line_num} 行包含非有限不确定度: {token}",
                f"Line {line_num} contains non-finite uncertainty: {token}",
            )
        )
    if embedded_uncertainty != 0:
        raise ValueError(
            _dual_msg(
                f"第 {line_num} 行包含不支持的内嵌不确定度: {token}。时间序列目前仅支持显式不确定度列。",
                f"Line {line_num} contains unsupported embedded uncertainty: {token}. Time-series currently requires explicit sigma columns.",
            )
        )
    try:
        return _statistics_mpf_text(uncertain.value, precision)
    except Exception as exc:
        raise ValueError(
            _dual_msg(
                f"第 {line_num} 行包含无效数字: {exc}",
                f"Invalid numeric value on line {line_num}: {exc}",
            )
        ) from exc

def legacy_bootstrap_requests(*, source_text='', headers=(), rows=(), sigma_rows=None, value_columns_text='A', precision=60, uncertainty_digits=2, parallel=None, units=None, options=None):
    options = options or {}
    parallel = parallel or {}
    column_groups = build_multi_column_statistics_requests(headers=headers, rows=rows, sigma_rows=sigma_rows, value_columns=value_columns_text, sigma_col=None, stats_mode='mean', use_sample=options.get('use_sample', False), use_weighted_variance=False, trim_fraction=None, precision_digits=precision, uncertainty_digits=uncertainty_digits, request_id_prefix='desktop-statistics-bootstrap')
    target = str(options.get('target_statistic', 'mean') or 'mean')
    resample_count = int(options.get('resample_count', 2000))
    seed_text = options.get('seed_text', '').strip()
    seed: int | None = int(seed_text) if seed_text else None
    trim_fraction = options.get('trim_fraction', '').strip()
    sample_mode = 'sample' if options.get('use_sample', False) else 'population'
    stats_units_config = units
    requests: list[ComputeJobRequest] = []
    for column_group in column_groups:
        for core_batch in column_group.batches:
            inputs: dict[str, object] = {'workflow_mode': 'bootstrap_confidence_intervals', 'values': tuple(core_batch.request.inputs['values']), 'source_row_ids': tuple(core_batch.source_row_ids), 'value_column': column_group.value_col, 'column_index': column_group.column_index, 'target_statistic': target, 'confidence_level': '0.95', 'resample_count': resample_count, 'sample_mode': sample_mode}
            if stats_units_config is not None:
                inputs['units'] = stats_units_config
            if seed is not None:
                inputs['seed'] = seed
            if target == 'trimmed_mean' and trim_fraction:
                inputs['trim_fraction'] = trim_fraction
            requests.append(ComputeJobRequest(mode=JobMode.STATISTICS, inputs=inputs, options=JobOptions(precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel), request_id=f'desktop-statistics-bootstrap-c{column_group.column_index}-b{core_batch.index}'))
    return tuple(requests)

def legacy_matrix_requests(*, source_text='', headers=(), rows=(), sigma_rows=None, value_columns_text='A', precision=60, uncertainty_digits=2, parallel=None, units=None, options=None):
    options = options or {}
    parallel = parallel or {}
    headers, raw_rows = _statistics_raw_table_preserving_cells(source_text)
    value_columns = _statistics_column_names(value_columns_text)
    if len(value_columns) < 2:
        raise ValueError(_dual_msg('协方差/相关矩阵需要至少两个数值列。', 'Covariance/correlation matrix requires at least two value columns.'))
    missing_policy = str(options.get('missing_policy', 'listwise') or 'listwise')
    stats_units_config = units
    inputs: dict[str, object] = {'workflow_mode': MATRIX_WORKFLOW_MODE, 'headers': tuple(headers), 'rows': tuple((tuple(row) for row in raw_rows)), 'value_columns': tuple(value_columns), 'missing_policy': missing_policy, 'use_sample': bool(options.get('use_sample', True)), 'source_row_ids': tuple((str(index) for index in range(1, len(raw_rows) + 1)))}
    if stats_units_config is not None:
        inputs['units'] = stats_units_config
    request = ComputeJobRequest(mode=JobMode.STATISTICS, inputs=inputs, options=JobOptions(precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel), request_id='desktop-statistics-matrix')
    return (request,)

def legacy_grouped_requests(*, source_text='', headers=(), rows=(), sigma_rows=None, value_columns_text='A', precision=60, uncertainty_digits=2, parallel=None, units=None, options=None):
    options = options or {}
    parallel = parallel or {}
    sigma_col = options.get('sigma_column', '')
    headers, raw_rows = _statistics_raw_table_preserving_cells(source_text)
    value_columns = _statistics_column_names(value_columns_text)
    if not value_columns:
        raise ValueError(_dual_msg('请指定至少一个数值列。', 'Please specify at least one value column.'))
    group_column = options.get('group_column', '').strip()
    if not group_column:
        raise ValueError(_dual_msg('请指定分组列。', 'Please specify the group column.'))
    stats_units_config = units
    inputs: dict[str, object] = {'workflow_mode': GROUPED_WORKFLOW_MODE, 'headers': tuple(headers), 'rows': tuple((tuple(row) for row in raw_rows)), 'group_column': group_column, 'value_columns': tuple(value_columns), 'sigma_column': sigma_col if sigma_col else None, 'stats_mode': str(options.get('stats_mode', 'mean') or 'mean'), 'use_sample': bool(options.get('use_sample', True)), 'use_weighted_variance': bool(options.get('use_weighted_variance', False)), 'trim_fraction': options.get('trim_fraction', None), 'source_row_ids': tuple((str(index) for index in range(1, len(raw_rows) + 1)))}
    if stats_units_config is not None:
        inputs['units'] = stats_units_config
    request = ComputeJobRequest(mode=JobMode.STATISTICS, inputs=inputs, options=JobOptions(precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel), request_id='desktop-statistics-grouped')
    return (request,)

def legacy_hypothesis_requests(*, source_text='', headers=(), rows=(), sigma_rows=None, value_columns_text='A', precision=60, uncertainty_digits=2, parallel=None, units=None, options=None):
    options = options or {}
    parallel = parallel or {}
    value_column = _statistics_first_column_name(options.get('value_column', 'A'), default='A')
    values, source_row_ids = _statistics_column_values(headers, rows, value_column)
    test_kind = str(options.get('test_kind', 'one_sample_t') or 'one_sample_t')
    alternative = str(options.get('alternative', 'two_sided') or 'two_sided')
    alpha_text = options.get('alpha', '0.05').strip()
    null_text = options.get('null_parameter', '0').strip()
    inputs: dict[str, object] = {'workflow_mode': 'hypothesis_tests', 'test_kind': test_kind, 'values': tuple(values), 'source_row_ids': tuple(source_row_ids), 'value_column': value_column, 'alpha': alpha_text or '0.05'}
    stats_units_config = units
    if stats_units_config is not None:
        inputs['units'] = stats_units_config
    if test_kind != 'chi_square_gof':
        inputs['alternative'] = alternative
    if test_kind == 'one_sample_t':
        inputs['mu0'] = null_text or '0'
    elif test_kind == 'sign_test':
        inputs['m0'] = null_text or '0'
        inputs['sign_mode'] = 'one_sample'
    elif test_kind in {'paired_t', 'welch_t'}:
        inputs['delta0'] = null_text or '0'
        second_column = _statistics_first_column_name(options.get('second_column', 'B'), default='B')
        second_values, second_source_row_ids = _statistics_column_values(headers, rows, second_column)
        inputs['value_column_b'] = second_column
        inputs['source_row_ids_b'] = tuple(second_source_row_ids)
        if test_kind == 'paired_t':
            inputs['paired_values'] = tuple(second_values)
        else:
            inputs['values_b'] = tuple(second_values)
    elif test_kind == 'chi_square_gof':
        second_column = _statistics_first_column_name(options.get('second_column', 'B'), default='B')
        expected_values, _expected_source_row_ids = _statistics_column_values(headers, rows, second_column)
        expected_source = str(options.get('expected_source', 'counts') or 'counts')
        inputs['expected_column'] = second_column
        inputs['fitted_parameter_count'] = int(options.get('fitted_parameter_count', 0))
        if expected_source == 'probabilities':
            inputs['expected_probabilities'] = tuple(expected_values)
        else:
            inputs['expected_counts'] = tuple(expected_values)
    request = ComputeJobRequest(mode=JobMode.STATISTICS, inputs=inputs, options=JobOptions(precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel), request_id='desktop-statistics-hypothesis')
    return (request,)

def legacy_time_series_requests(*, source_text='', headers=(), rows=(), sigma_rows=None, value_columns_text='A', precision=60, uncertainty_digits=2, parallel=None, units=None, options=None):
    options = options or {}
    parallel = parallel or {}
    headers, raw_rows = _statistics_raw_table_preserving_cells(source_text)
    value_columns = _statistics_column_names(value_columns_text)
    if not value_columns:
        raise ValueError(_dual_msg('请指定至少一个数值列。', 'Please specify at least one value column.'))
    header_index = {header: index for index, header in enumerate(headers)}
    missing_columns = [column for column in value_columns if column not in header_index]
    if missing_columns:
        raise ValueError(_dual_msg(f"找不到时间序列数值列: {', '.join(missing_columns)}", f"Time-series value column(s) not found: {', '.join(missing_columns)}"))
    method = str(options.get('series_method', 'rolling_mean') or 'rolling_mean')
    sigma_columns = (dict(zip(value_columns, options['sigma_columns'], strict=True)) if options.get('sigma_columns') else {}) if method == 'rolling_mean' else {}
    missing_sigma_columns = [column for column in sigma_columns.values() if column not in header_index]
    if missing_sigma_columns:
        raise ValueError(_dual_msg(f"找不到时间序列不确定度列: {', '.join(missing_sigma_columns)}", f"Time-series sigma column(s) not found: {', '.join(missing_sigma_columns)}"))
    time_column = options.get('time_column', '').strip()
    if time_column and time_column not in header_index:
        raise ValueError(_dual_msg(f'找不到时间/索引列: {time_column}', f'Time/index column not found: {time_column}'))
    lang = 'en'
    source_row_ids = [str(index) for index in range(1, len(raw_rows) + 1)]
    time_labels = [row[header_index[time_column]] for row in raw_rows] if time_column else []
    requests: list[ComputeJobRequest] = []
    stats_units_config = units
    for column_index, value_column in enumerate(value_columns, 1):
        value_index = header_index[value_column]
        values = [_statistics_time_series_parse_numeric_token(row[value_index], lang=lang, precision=precision, line_num=row_index) for row_index, row in enumerate(raw_rows, 2)]
        inputs: dict[str, object] = {'workflow_mode': TIME_SERIES_WORKFLOW_MODE, 'series_method': method, 'values': tuple(values), 'source_row_ids': tuple(source_row_ids), 'value_column': value_column, 'column_index': column_index, 'time_column': time_column}
        if stats_units_config is not None:
            inputs['units'] = stats_units_config
        if time_labels:
            inputs['time_labels'] = tuple(time_labels)
        sigma_column = sigma_columns.get(value_column)
        if sigma_column:
            sigma_index = header_index[sigma_column]
            sigmas: list[str] = []
            for row_index, row in enumerate(raw_rows, 2):
                sigma_text = _statistics_time_series_parse_numeric_token(row[sigma_index], lang=lang, precision=precision, line_num=row_index)
                sigma_value = mp.mpf(sigma_text)
                if sigma_value < 0:
                    raise ValueError(_dual_msg(f'第 {row_index} 行包含负不确定度: {row[sigma_index]}', f'Negative uncertainty on line {row_index}: {row[sigma_index]}'))
                sigmas.append(sigma_text)
            inputs['sigmas'] = tuple(sigmas)
            inputs['sigma_column'] = sigma_column
        if method == 'ewma':
            parameter = str(options.get('ewma_parameter', 'alpha') or 'alpha')
            parameter_value = options.get('ewma_value', '').strip()
            inputs[parameter] = parameter_value or ('0.5' if parameter == 'alpha' else '3')
            inputs['adjust'] = bool(options.get('adjust', False))
        else:
            window_size = int(options.get('window_size', 3))
            min_periods = int(options.get('min_periods', window_size))
            inputs['window_size'] = window_size
            inputs['min_periods'] = min_periods
            inputs['alignment'] = str(options.get('alignment', 'right') or 'right')
            if method == 'rolling_std':
                inputs['denominator'] = str(options.get('denominator', 'sample') or 'sample')
        requests.append(ComputeJobRequest(mode=JobMode.STATISTICS, inputs=inputs, options=JobOptions(precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel), request_id=f'desktop-statistics-time-series-c{column_index}'))
    return tuple(requests)

