"""Web orchestration for the shared advanced statistics workflows."""
from __future__ import annotations

from app_web.progress import report_stage

import tempfile
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import mpmath as mp

from .._security_shim import compile_latex_safe, mpmath_synchronized, validate_latex_engine
from datalab_core.results import ResultStatus
from datalab_core.service_factory import create_core_session_service
from datalab_core.statistics import build_statistics_result_snapshot, render_statistics_snapshot_outputs
from datalab_core.statistics_workflow_requests import (
    BootstrapStatisticsOptions, GroupedStatisticsOptions, HypothesisStatisticsOptions,
    MatrixStatisticsOptions, TimeSeriesStatisticsOptions,
    build_bootstrap_statistics_requests, build_grouped_statistics_request,
    build_hypothesis_statistics_request, build_matrix_statistics_request,
    build_time_series_statistics_requests, merge_statistics_workflow_payloads,
)
from datalab_core.statistics_table_input import parse_statistics_table
from statistics_utils import (
    generate_statistics_bootstrap_latex, generate_statistics_hypothesis_latex,
    generate_statistics_time_series_latex,
)
from datalab_latex.latex_tables_statistics_grouped import generate_statistics_grouped_latex
from datalab_latex.latex_tables_statistics_matrix import generate_statistics_matrix_latex
from .common import (
    _core_failure_message, _encode_b64, _generate_csv_from_rows, _is_checked,
    _merged_core_warnings, _parse_bootstrap_seed, _parse_int, _serialize_number,
    parse_web_precision,
)
from shared import statistics_workflow_specs as specs
from shared.bilingual import _dual_msg
from .statistics_advanced_limits import prepare_advanced_statistics_form
from shared.precision import MAX_MPMATH_DPS, MIN_MPMATH_DPS, precision_guard

_logger = logging.getLogger(__name__)


@dataclass
class AdvancedStatsResultBundle:
    headers: list[str]
    rows: list[tuple[str, ...]]
    result: dict[str, object]
    latex_text: str
    pdf_b64: str | None
    plot_b64: str | None
    plot_b64_list: list[str] | None
    csv_data: str | None
    raw_csv_data: str | None
    warnings: list[str]
    stats_mode: str
    mp_precision: int | None


def _int_or_default(raw, default: int) -> int:
    """0 is a real choice here (no grouping), as on the standard statistics page."""
    value = _parse_int(raw)
    return default if value is None else value


def _text(form, name: str, default: str = "") -> str:
    return str(form.get(name, default) or default).strip()


def _advanced_options(form, workflow: str, precision: int, uncertainty_digits: int, *, bootstrap_resamples: int | None = None):
    parallel = {"mode": "serial"}
    if workflow == "bootstrap_confidence_intervals":
        seed_text = _text(form, "stats_bootstrap_seed")
        return BootstrapStatisticsOptions(
            target_statistic=_text(form, "stats_bootstrap_target", "mean"),
            confidence_level=_text(form, "stats_bootstrap_confidence", specs.BOOTSTRAP_CONFIDENCE_DEFAULT),
            resample_count=bootstrap_resamples if bootstrap_resamples is not None else specs.parse_bootstrap_resample_count(form.get("stats_bootstrap_resamples")),
            seed=_parse_bootstrap_seed(seed_text),
            sample_mode="sample" if _is_checked(form, "stats_use_sample", False) else "population",
            trim_fraction=_text(form, "stats_trim_fraction") or None,
            precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel,
        )
    if workflow == "covariance_correlation":
        return MatrixStatisticsOptions(
            missing_policy=_text(form, "stats_matrix_missing_policy", "listwise"),
            use_sample=_is_checked(form, "stats_use_sample", False),
            precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel,
        )
    if workflow == "grouped_statistics":
        return GroupedStatisticsOptions(
            group_column=_text(form, "stats_group_column"),
            sigma_column=_text(form, "stats_sigma_column") or None,
            stats_mode=_text(form, "stats_mode", "mean"),
            use_sample=_is_checked(form, "stats_use_sample", False),
            use_weighted_variance=_is_checked(form, "stats_use_weighted_variance", False),
            trim_fraction=_text(form, "stats_trim_fraction") or None,
            precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel,
        )
    if workflow == "hypothesis_tests":
        return HypothesisStatisticsOptions(
            value_column=_text(form, "stats_value_columns", "A").split(",", 1)[0].strip() or "A",
            test_kind=_text(form, "stats_hypothesis_test", "one_sample_t"),
            second_column=_text(form, "stats_hypothesis_b_column", "B"),
            null_parameter=_text(form, "stats_hypothesis_null", specs.HYPOTHESIS_NULL_DEFAULT),
            alternative=_text(form, "stats_hypothesis_alternative", "two_sided"),
            alpha=_text(form, "stats_hypothesis_alpha", specs.HYPOTHESIS_ALPHA_DEFAULT),
            expected_source=_text(form, "stats_hypothesis_expected_source", "counts"),
            fitted_parameter_count=_parse_int(form.get("stats_hypothesis_fitted_parameters")) or specs.HYPOTHESIS_FITTED_PARAMETER_DEFAULT,
            precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel,
        )
    window_value = _parse_int(form.get("stats_time_series_window_size"))
    min_periods_value = _parse_int(form.get("stats_time_series_min_periods"))
    ewma_parameter = _text(form, "stats_time_series_ewma_parameter", specs.TIME_SERIES_EWMA_PARAMETER_DEFAULT)
    return TimeSeriesStatisticsOptions(
        series_method=_text(form, "stats_time_series_method", specs.TIME_SERIES_METHOD_DEFAULT),
        time_column=_text(form, "stats_time_series_time_column"),
        sigma_columns=tuple(item.strip() for item in _text(form, "stats_sigma_column").split(",") if item.strip()),
        window_size=specs.TIME_SERIES_WINDOW_DEFAULT if window_value is None else window_value,
        min_periods=specs.TIME_SERIES_MIN_PERIODS_DEFAULT if min_periods_value is None else min_periods_value,
        alignment=_text(form, "stats_time_series_alignment", specs.TIME_SERIES_ALIGNMENT_DEFAULT),
        denominator=_text(form, "stats_time_series_denominator", specs.TIME_SERIES_DENOMINATOR_DEFAULT),
        ewma_parameter=ewma_parameter,
        ewma_value=_text(form, "stats_time_series_ewma_value") or specs.time_series_ewma_value_default(ewma_parameter),
        adjust=_is_checked(form, "stats_time_series_adjust", specs.TIME_SERIES_EWMA_ADJUST_DEFAULT),
        precision_digits=precision, uncertainty_digits=uncertainty_digits, parallel=parallel,
    )


def _raw_csv(headers: Sequence[str], rows: Sequence[Sequence[str]], precision: int) -> str:
    raw_rows: list[dict[str, object]] = []
    for index, row in enumerate(rows, 1):
        item: dict[str, object] = {"index": index}
        for column, cell in zip(headers, row, strict=False):
            try:
                parsed = mp.mpf(str(cell))
                item[str(column)] = _serialize_number(parsed, precision)
            except Exception:
                item[str(column)] = str(cell)
        raw_rows.append(item)
    return _generate_csv_from_rows(raw_rows, headers=["index", *map(str, headers)]) if raw_rows else ""


def _display_result(snapshot: Mapping[str, object], *, mode: str, precision: int, fallback_rows: Sequence[Mapping[str, object]] = (), table_headers: Sequence[str] = ()) -> dict[str, object]:
    metric_rows = list(snapshot.get("metric_rows") or ())
    diagnostic_rows = list(snapshot.get("diagnostic_rows") or ())
    if mode == "grouped_statistics":
        metric_rows = [
            {"key": f"{row.get('group', '')}:{row.get('column', '')}:{row.get('metric', '')}",
             "label_key": f"{row.get('group', '')} / {row.get('column', '')} / {row.get('metric', '')}",
             "value": row.get("value"), "uncertainty": row.get("uncertainty", ""), "note": row.get("batch", "")}
            for row in fallback_rows if row.get("metric") not in {"warning", "diagnostic"}
        ]
    elif mode == "covariance_correlation":
        metric_rows = [
            {"key": f"{row.get('matrix', '')}:{row.get('row_column', '')}:{row.get('column', '')}",
             "label_key": f"{row.get('matrix', '')} / {row.get('row_column', '')} / {row.get('column', '')}",
             "value": row.get("value"), "note": row.get("count", "")}
            for row in fallback_rows
        ]
    elif mode == "time_series_rolling":
        metric_rows = [
            {"key": f"{row.get('column', '')}:{row.get('row', '')}:{row.get('status', '')}",
             "label_key": f"{row.get('column', '')} / row {row.get('row', '')} / {row.get('time', '')} / {row.get('status', '')}",
             "value": row.get("value"), "uncertainty": row.get("uncertainty", ""), "note": row.get("status", "")}
            for row in fallback_rows if row.get("column")
        ]
    elif not metric_rows:
        metric_rows = [{"key": f"{row.get('test', row.get('metric', 'metric'))}:{row.get('metric', '')}", "label_key": f"{row.get('test', '')} / {row.get('metric', '')}", "value": row.get("value"), "note": row.get("note", "")} for row in fallback_rows]
    table_rows = []
    for row in fallback_rows:
        if str(row.get("metric", "")).startswith(("diagnostic", "warning")):
            diagnostic_rows.append({"value": row.get("value"), "source": row.get("column", ""), "key": row.get("metric")})
        else:
            table_rows.append(dict(row))
    values: dict[str, object] = {"advanced": True, "method_label": mode, "workflow_mode": mode, "metrics": metric_rows, "diagnostics": diagnostic_rows, "table_headers": list(table_headers), "table_rows": table_rows}
    for row in metric_rows:
        if isinstance(row, Mapping):
            key = str(row.get("key") or "")
            if key and "value" in row:
                values[key] = row["value"]
    return values


def _render_advanced_plots(workflow: str, payload: Mapping[str, object], snapshot: Mapping[str, object], *, lang: str, warnings: list[str] | None = None) -> list[str]:
    """Render optional workflow plots without importing plotting at Web startup."""
    try:
        if workflow == "covariance_correlation":
            from shared.plotting import render_correlation_heatmap_from_spec, statistics_matrix_correlation_heatmap_spec_from_payload
            spec = statistics_matrix_correlation_heatmap_spec_from_payload(payload, title="Correlation Matrix" if lang == "en" else "相关矩阵")
            image = render_correlation_heatmap_from_spec(spec) if spec is not None else None
            return [_encode_b64(image)] if image else []
        if workflow == "grouped_statistics":
            from shared.plotting import render_statistics_grouped_mean_overview_from_spec
            from datalab_core.statistics_grouped import statistics_grouped_mean_overview_spec_from_payload
            spec = statistics_grouped_mean_overview_spec_from_payload(payload)
            image = render_statistics_grouped_mean_overview_from_spec(spec) if spec is not None else None
            return [_encode_b64(image)] if image else []
        if workflow == "bootstrap_confidence_intervals":
            from shared.plotting import monte_carlo_distribution_plot_spec_from_summary, render_monte_carlo_distribution_plot_from_spec, MonteCarloDistributionPlotLabels
            bootstrap = snapshot.get("bootstrap") if isinstance(snapshot.get("bootstrap"), Mapping) else {}
            columns = bootstrap.get("columns") if isinstance(bootstrap, Mapping) else ()
            output: list[str] = []
            for column in columns or ():
                if not isinstance(column, Mapping) or not isinstance(column.get("distribution"), Mapping):
                    continue
                labels = MonteCarloDistributionPlotLabels(title="Bootstrap distribution", x_axis="Statistic", y_axis="Count")
                spec = monte_carlo_distribution_plot_spec_from_summary(column["distribution"], labels, title_suffix=str(column.get("value_column") or ""))
                image = render_monte_carlo_distribution_plot_from_spec(spec) if spec is not None else None
                if image:
                    output.append(_encode_b64(image))
            return output
        if workflow == "time_series_rolling":
            from shared.plotting import render_statistics_time_series_plot_from_spec, statistics_time_series_plot_specs_from_payload, StatisticsTimeSeriesPlotLabels
            from datalab_core.statistics_time_series import time_series_payload_from_snapshot
            series_payload = time_series_payload_from_snapshot(snapshot)
            labels = StatisticsTimeSeriesPlotLabels(observed="Observed", result="Rolling / smoothed", uncertainty_band="Uncertainty band", x_axis="Time / index", y_axis="Value", title="Time-series statistics")
            output: list[str] = []
            for spec in statistics_time_series_plot_specs_from_payload(series_payload, labels):
                image = render_statistics_time_series_plot_from_spec(spec)
                if image:
                    output.append(_encode_b64(image))
            return output
    except Exception:
        _logger.exception("Advanced statistics plot rendering failed: workflow=%s", workflow)
        if warnings is not None:
            warnings.append(_dual_msg(
                "高级统计绘图失败，结果数据仍可用。",
                "Advanced statistics plot rendering failed; result data is still available.",
            ))
        return []
    return []


def _latex_for(workflow: str, snapshot: Mapping[str, object], payload: Mapping[str, object], form, tmp: Path) -> str:
    digits = _parse_int(form.get("stats_digits")) or 12
    uncertainty_digits = _int_or_default(form.get("stats_uncertainty_digits"), 1)
    use_dcolumn = _is_checked(form, "stats_use_dcolumn", True)
    caption = _text(form, "stats_caption") or None
    group_size = _int_or_default(form.get("stats_latex_group_size"), 3)
    if workflow == "bootstrap_confidence_intervals":
        path = tmp / "bootstrap.tex"
        generate_statistics_bootstrap_latex(snapshot, str(path), use_dcolumn, digits, caption=caption, uncertainty_digits=uncertainty_digits, latex_group_size=group_size)
    elif workflow == "hypothesis_tests":
        path = tmp / "hypothesis.tex"
        generate_statistics_hypothesis_latex(snapshot, str(path), use_dcolumn, digits, caption=caption, uncertainty_digits=uncertainty_digits, latex_group_size=group_size)
    elif workflow == "time_series_rolling":
        path = tmp / "time_series.tex"
        generate_statistics_time_series_latex(snapshot, str(path), use_dcolumn, digits, caption=caption, uncertainty_digits=uncertainty_digits, latex_group_size=group_size)
    elif workflow == "covariance_correlation":
        path = tmp / "matrix.tex"
        generate_statistics_matrix_latex(payload, path, caption_text=caption or "Statistics covariance/correlation matrix", use_dcolumn=use_dcolumn, latex_group_size=group_size, units=snapshot.get("units") if isinstance(snapshot.get("units"), Mapping) else None)
    else:
        path = tmp / "grouped.tex"
        generate_statistics_grouped_latex(payload, path, caption_text=caption or "Grouped statistics", use_dcolumn=use_dcolumn, digits=digits, uncertainty_digits=uncertainty_digits, latex_group_size=group_size, units=snapshot.get("units") if isinstance(snapshot.get("units"), Mapping) else None)
    return path.read_text(encoding="utf-8")


def _run_advanced_statistics_impl(data_text: str, form, *, lang: str = "zh", precision_override: int | None = None, bootstrap_resamples: int | None = None) -> AdvancedStatsResultBundle:
    workflow = _text(form, "stats_workflow", "standard")
    if workflow == "standard":
        raise ValueError("standard statistics must use the standard Web path. / standard statistics must use the standard Web path.")
    precision = precision_override if precision_override is not None else parse_web_precision(form.get("stats_mp_precision"), default=16)
    uncertainty_digits = _int_or_default(form.get("stats_uncertainty_digits"), 1)
    headers, raw_rows = parse_statistics_table(data_text)
    value_columns = _text(form, "stats_value_columns", "A")
    options = _advanced_options(form, workflow, precision, uncertainty_digits, bootstrap_resamples=bootstrap_resamples)
    kwargs = {"headers": headers, "rows": raw_rows, "value_columns": value_columns, "options": options, "precision_digits": precision, "uncertainty_digits": uncertainty_digits, "units": None}
    if workflow == "bootstrap_confidence_intervals":
        plan = build_bootstrap_statistics_requests(**kwargs, request_id_prefix="web-statistics-bootstrap")
    elif workflow == "covariance_correlation":
        plan = build_matrix_statistics_request(**kwargs, request_id="web-statistics-matrix")
    elif workflow == "grouped_statistics":
        plan = build_grouped_statistics_request(**kwargs, request_id="web-statistics-grouped")
    elif workflow == "hypothesis_tests":
        kwargs.pop("value_columns")
        plan = build_hypothesis_statistics_request(headers=headers, rows=raw_rows, options=options, precision_digits=precision, uncertainty_digits=uncertainty_digits, request_id="web-statistics-hypothesis")
    elif workflow == "time_series_rolling":
        plan = build_time_series_statistics_requests(**kwargs, lang=lang, request_id_prefix="web-statistics-time-series")
    else:
        raise ValueError(f"Unsupported statistics workflow: {workflow} / Unsupported statistics workflow: {workflow}")
    service = create_core_session_service()
    payloads: list[dict[str, object]] = []
    warnings: list[str] = []
    for request in plan.requests:
        envelope = service.submit(request)
        if envelope.status is not ResultStatus.SUCCEEDED:
            raise ValueError(_core_failure_message(envelope.payload, "Statistics failed. / Statistics failed."))
        if isinstance(envelope.payload, Mapping):
            payloads.append(dict(envelope.payload))
        warnings.extend(_merged_core_warnings(envelope.payload, envelope.warnings))
    if not payloads:
        raise ValueError("Statistics produced no result. / Statistics produced no result.")
    payload = payloads[0]
    if workflow in {"bootstrap_confidence_intervals", "time_series_rolling"} and len(payloads) > 1:
        payload = merge_statistics_workflow_payloads(workflow, payloads)
    snapshot_kind = "statistics_bootstrap" if workflow == "bootstrap_confidence_intervals" else workflow
    snapshot = build_statistics_result_snapshot(snapshot_kind, payload, precision={"compute_digits": precision, "uncertainty_digits": uncertainty_digits})
    if snapshot is None:
        raise ValueError("无法生成统计结果快照。 / Could not build statistics result snapshot.")
    rendered = render_statistics_snapshot_outputs(snapshot)
    if rendered is None:
        raise ValueError("无法渲染统计结果。 / Could not render statistics result.")
    text, csv_rows, csv_headers = rendered
    csv_data = _generate_csv_from_rows(csv_rows, headers=csv_headers)
    report_stage("latex")
    with tempfile.TemporaryDirectory() as temp_dir:
        latex_text = _latex_for(workflow, snapshot, payload, form, Path(temp_dir))
    pdf_b64 = None
    if _is_checked(form, "stats_compile_pdf", False):
        report_stage("pdf")
        engine = validate_latex_engine(_text(form, "stats_latex_engine", "xelatex"))
        pdf_bytes = compile_latex_safe(latex_text, engine, warnings, "stats")
        if pdf_bytes:
            pdf_b64 = _encode_b64(pdf_bytes)
    if _is_checked(form, "stats_generate_plots", False):
        report_stage("plots")
    plot_b64_list = _render_advanced_plots(workflow, payload, snapshot, lang=lang, warnings=warnings) if _is_checked(form, "stats_generate_plots", False) else []
    return AdvancedStatsResultBundle(
        headers=list(headers), rows=[tuple(row) for row in raw_rows], result=_display_result(snapshot, mode=workflow, precision=precision, fallback_rows=csv_rows, table_headers=csv_headers),
        latex_text=latex_text, pdf_b64=pdf_b64, plot_b64=(plot_b64_list[0] if plot_b64_list else None), plot_b64_list=plot_b64_list or None,
        csv_data=csv_data, raw_csv_data=_raw_csv(headers, raw_rows, precision), warnings=warnings,
        stats_mode=workflow, mp_precision=precision,
    )


def _run_advanced_statistics(data_text: str, form, *, lang: str = "zh") -> AdvancedStatsResultBundle:
    precision = parse_web_precision(form.get("stats_mp_precision"), default=16)
    normalized = prepare_advanced_statistics_form(data_text, form)
    resamples = int(normalized["stats_bootstrap_resamples"]) if _text(form, "stats_workflow") == "bootstrap_confidence_intervals" else None
    return _run_advanced_statistics_guarded(data_text, normalized, lang=lang, precision=precision, resamples=resamples)


@mpmath_synchronized
def _run_advanced_statistics_guarded(data_text, form, *, lang, precision, resamples):
    """Cover parsing, construction, computation, snapshots and export with one guard."""
    with precision_guard(precision, clamp_min=MIN_MPMATH_DPS, clamp_max=MAX_MPMATH_DPS):
        return _run_advanced_statistics_impl(data_text, form, lang=lang, precision_override=precision, bootstrap_resamples=resamples)
