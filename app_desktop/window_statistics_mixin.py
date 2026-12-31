from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import mpmath as mp

from data_extrapolation_latex_latest import _dual_msg
from datalab_core.results import ResultStatus
from datalab_core.service_factory import create_core_session_service
from datalab_core.statistics_workflow_requests import (
    BootstrapStatisticsOptions,
    GroupedStatisticsOptions,
    HypothesisStatisticsOptions,
    MatrixStatisticsOptions,
    TimeSeriesStatisticsOptions,
    build_bootstrap_statistics_requests,
    build_grouped_statistics_request,
    build_hypothesis_statistics_request,
    build_matrix_statistics_request,
    build_time_series_statistics_requests,
    merge_statistics_workflow_payloads,
)
from datalab_core.statistics_table_input import (
    statistics_column_names,
    statistics_column_values,
    statistics_first_column_name,
    statistics_raw_table_preserving_cells,
    statistics_time_series_parse_numeric_token,
)
from datalab_core.statistics import (
    build_multi_column_statistics_requests,
    build_statistics_result_snapshot,
    render_statistics_snapshot_outputs,
    statistics_csv_rows_from_result,
    statistics_outlier_flag_display_texts,
    statistics_output_value_unit,
    statistics_payload_to_compute_result,
    statistics_warning_display_text,
)
from datalab_core.statistics_grouped import GROUPED_RESULT_CACHE_KIND, GROUPED_WORKFLOW_MODE
from datalab_core.statistics_matrix import MATRIX_RESULT_CACHE_KIND, MATRIX_WORKFLOW_MODE
from datalab_core.statistics_time_series import (
    TIME_SERIES_RESULT_CACHE_KIND,
    TIME_SERIES_WORKFLOW_MODE,
    time_series_payload_from_snapshot,
    validate_statistics_time_series_payload,
)
from shared import statistics_workflow_specs as stats_specs
from shared.unit_annotations import unit_annotation_text, unit_annotations_for_labels
from statistics_utils import (
    generate_statistics_bootstrap_latex,
    generate_statistics_hypothesis_latex,
    generate_statistics_latex,
    generate_statistics_latex_batches,
    generate_statistics_time_series_latex,
)
from datalab_latex.latex_tables_statistics_grouped import generate_statistics_grouped_latex
from datalab_latex.latex_tables_statistics_matrix import generate_statistics_matrix_latex

from .parallel_preferences import current_parallel_config_from_widgets
from .result_csv_spec import result_csv_filename, result_csv_headers
from .workers_core import CalcResult, _mp_precision_guard, _safe_read_text
from .workers_statistics import StatisticsWorkflowJob, execute_statistics_workflow_job


def _statistics_batch_value_columns(batches: list[Mapping[str, object]]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for entry in batches:
        column = str(entry.get("value_col") or "").strip()
        if not column or column in seen:
            continue
        seen.add(column)
        columns.append(column)
    return columns


def _statistics_values_from_source_rows(
    rows: list[tuple[mp.mpf, ...]],
    *,
    value_index: int,
    source_row_ids: Sequence[object],
) -> list[mp.mpf]:
    values: list[mp.mpf] = []
    for source_row_id in source_row_ids:
        row_index = int(str(source_row_id)) - 1
        cell = rows[row_index][value_index]
        values.append(cell if isinstance(cell, mp.mpf) else mp.mpf(str(cell)))
    return values


_statistics_first_column_name = statistics_first_column_name
_statistics_column_names = statistics_column_names
_statistics_column_values = statistics_column_values
_statistics_raw_table_preserving_cells = statistics_raw_table_preserving_cells
_statistics_time_series_parse_numeric_token = statistics_time_series_parse_numeric_token


def _statistics_output_unit_from_snapshot(snapshot: Mapping[str, object], *keys: object) -> str:
    units = snapshot.get("units") if isinstance(snapshot.get("units"), Mapping) else None
    if not isinstance(units, Mapping):
        return ""
    for key in keys:
        text = str(key or "").strip()
        if not text:
            continue
        unit = statistics_output_value_unit(units, text)
        if unit:
            return unit
    return ""


def _statistics_value_unit_for_label(units: object, value_col: object) -> str:
    label = str(value_col or "").strip()
    if not isinstance(units, Mapping):
        return ""
    if label:
        input_units = unit_annotations_for_labels(units, "inputs", [label], fallback_prefix="column")
        if input_units.get(label):
            return input_units[label]
    return unit_annotation_text(units, "outputs", "mean") or unit_annotation_text(units, "outputs", "result")


class WindowStatisticsMixin:
    def _parallel_options_mapping(self) -> dict[str, object]:
        config_getter = getattr(self, "_current_parallel_config", None)
        config = config_getter() if callable(config_getter) else current_parallel_config_from_widgets(self)
        return {
            "mode": config.mode,
            "max_workers": config.max_workers,
            "reserve_cores": config.reserve_cores,
            "default_worker_cap": config.default_worker_cap,
            "min_process_tasks": config.min_process_tasks,
            "nested_policy": config.nested_policy,
            "process_start_method": config.process_start_method,
        }

    def _statistics_warning_texts(self, result: dict) -> list[str]:
        warnings: list[str] = []
        seen: set[str] = set()

        def _add(value: object, *, fallback: object = None) -> None:
            text = statistics_warning_display_text(value, fallback=fallback).strip()
            if not text or text in seen:
                return
            seen.add(text)
            warnings.append(text)

        raw_warnings = result.get("warnings")
        if isinstance(raw_warnings, (list, tuple)):
            for warning in raw_warnings:
                _add(warning)
        analysis_rows = result.get("analysis_rows")
        if isinstance(analysis_rows, (list, tuple)):
            for row in analysis_rows:
                if not isinstance(row, dict):
                    continue
                severity = str(row.get("severity") or "")
                key = str(row.get("key") or "")
                if severity == "warning" or key.startswith("warning."):
                    _add(row.get("value"), fallback=row.get("message_key") or key)
        return warnings

    def _append_statistics_warning_logs(self, result: dict, *, prefix: str = "") -> None:
        for warning in self._statistics_warning_texts(result):
            message = f"{prefix}{warning}" if prefix else warning
            self._append_log(message)

    def generate_statistics_latex_on_demand(self) -> str | None:
        """Rebuild the statistics LaTeX tex ON DEMAND from the stashed result-data
        (rows/sigma_rows/display_batches) + LIVE format widgets — no recompute. Mirrors the
        run-time single-batch vs batches split."""
        store = getattr(self, "_last_latex_inputs", {}) or {}
        workflow_inputs = store.get("statistics_workflow")
        latex_inputs = store.get("statistics")
        if isinstance(workflow_inputs, dict):
            return self._generate_statistics_workflow_latex_on_demand(workflow_inputs)
        if not isinstance(latex_inputs, dict):
            return None
        display_batches = latex_inputs.get("display_batches")
        rows = latex_inputs.get("rows")
        sigma_rows = latex_inputs.get("sigma_rows")
        if not isinstance(display_batches, list) or not display_batches:
            return None
        output_path = self.latex_output_path_for_run(True, reuse=True)
        digits = (
            self.latex_input_precision_spin.value()
            if hasattr(self, "latex_input_precision_spin")
            else 16
        )
        group_size = (
            self.latex_group_size_spin.value()
            if hasattr(self, "latex_group_size_spin")
            else 3
        )
        use_dcolumn = (
            self.dcolumn_checkbox.isChecked() if hasattr(self, "dcolumn_checkbox") else False
        )
        # Engine-adaptive grouping: if the compile engine's siunitx honours digit-group-size
        # (local TeX) use native S-column variable-width grouping; otherwise (bundled
        # Tectonic) the writer pre-groups the cells itself.
        native = self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True
        if len(display_batches) == 1:
            entry = display_batches[0]
            generate_statistics_latex(
                str(entry["value_col"]),
                rows,
                sigma_rows,
                entry["result"],
                digits,
                output_path,
                use_dcolumn,
                uncertainty_digits=self._uncertainty_digits_value(),
                caption=self._caption_value(),
                latex_group_size=group_size,
                units=entry.get("units") if isinstance(entry.get("units"), Mapping) else None,
                native_group_width=native,
            )
        else:
            generate_statistics_latex_batches(
                str(latex_inputs.get("value_col_joined") or ""),
                display_batches,
                digits,
                output_path,
                use_dcolumn,
                caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=group_size,
                native_group_width=native,
            )
        self._load_latex_into_editor(output_path)
        return str(output_path)

    def _generate_statistics_workflow_latex_on_demand(self, workflow_inputs: dict[str, object]) -> str | None:
        workflow_mode = str(workflow_inputs.get("workflow_mode") or "")
        snapshot = workflow_inputs.get("snapshot")
        payload = workflow_inputs.get("payload")
        output_path = self.latex_output_path_for_run(True, reuse=True)
        digits = self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16
        group_size = self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3
        use_dcolumn = self.dcolumn_checkbox.isChecked() if hasattr(self, "dcolumn_checkbox") else False
        native = self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True
        units = snapshot.get("units") if isinstance(snapshot, Mapping) and isinstance(snapshot.get("units"), Mapping) else None
        if workflow_mode == GROUPED_WORKFLOW_MODE and isinstance(payload, Mapping):
            generate_statistics_grouped_latex(
                payload, output_path, caption_text=self._caption_value(), use_dcolumn=use_dcolumn,
                digits=digits, uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=group_size, native_group_width=native, units=units,
            )
        elif workflow_mode == MATRIX_WORKFLOW_MODE and isinstance(payload, Mapping):
            generate_statistics_matrix_latex(
                payload, output_path, caption_text=self._caption_value(), use_dcolumn=use_dcolumn,
                latex_group_size=group_size, native_group_width=native, units=units,
            )
        elif workflow_mode == TIME_SERIES_WORKFLOW_MODE and isinstance(snapshot, Mapping):
            generate_statistics_time_series_latex(
                snapshot, output_path, use_dcolumn, digits, caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(), latex_group_size=group_size,
                native_group_width=native,
            )
        elif workflow_mode == "hypothesis_tests" and isinstance(snapshot, Mapping):
            generate_statistics_hypothesis_latex(
                snapshot, output_path, use_dcolumn, digits, caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(), latex_group_size=group_size,
                native_group_width=native,
            )
        elif workflow_mode == "bootstrap_confidence_intervals" and isinstance(snapshot, Mapping):
            generate_statistics_bootstrap_latex(
                snapshot, output_path, use_dcolumn, digits, caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(), latex_group_size=group_size,
                native_group_width=native,
            )
        else:
            return None
        self._load_latex_into_editor(output_path)
        return str(output_path)

    def _run_statistics_mode(self, generate_latex: bool, output_path: str):
        job = self._prepare_statistics_mode(generate_latex, output_path)
        if job is not None:
            self._show_statistics_workflow_result(execute_statistics_workflow_job(job))

    def _prepare_statistics_mode(self, generate_latex: bool, output_path: str) -> StatisticsWorkflowJob | None:
        """Collect an advanced workflow's inputs into a job that run_calculation computes off-thread.

        The standard workflow is still computed and displayed in place and returns None.
        """
        precision = self._read_precision()
        with _mp_precision_guard(precision):
            self._set_fit_output_precision(precision)
            value_columns_text = self.stats_value_column_edit.text().strip()
            if not value_columns_text:
                raise ValueError(
                    _dual_msg(
                        "请在统计设置中指定数值列。",
                        "Please select the value column(s) in statistics settings.",
                    )
                )
            sigma_col = self.stats_sigma_column_edit.text().strip()
            workflow_mode = (
                str(self.stats_workflow_combo.currentData() or "standard")
                if hasattr(self, "stats_workflow_combo")
                else "standard"
            )
            if workflow_mode == TIME_SERIES_WORKFLOW_MODE:
                return self._prepare_statistics_time_series_job(
                    value_columns_text=value_columns_text,
                    precision=precision,
                    generate_latex=generate_latex,
                    output_path=output_path,
                )
            if workflow_mode == MATRIX_WORKFLOW_MODE:
                return self._prepare_statistics_matrix_job(
                    value_columns_text=value_columns_text,
                    precision=precision,
                    generate_latex=generate_latex,
                    output_path=output_path,
                )
            if workflow_mode == GROUPED_WORKFLOW_MODE:
                return self._prepare_statistics_grouped_job(
                    value_columns_text=value_columns_text,
                    precision=precision,
                    generate_latex=generate_latex,
                    output_path=output_path,
                    sigma_col=sigma_col,
                )
            headers, rows, sigma_rows = self._collect_fitting_dataset(precision_hint=precision)
            if workflow_mode == "bootstrap_confidence_intervals":
                return self._prepare_statistics_bootstrap_job(
                    headers=headers,
                    rows=rows,
                    sigma_rows=sigma_rows,
                    value_columns_text=value_columns_text,
                    precision=precision,
                    generate_latex=generate_latex,
                    output_path=output_path,
                )
            if workflow_mode == "hypothesis_tests":
                return self._prepare_statistics_hypothesis_job(
                    headers=headers,
                    rows=rows,
                    precision=precision,
                    generate_latex=generate_latex,
                    output_path=output_path,
                )
            stats_units_config = self._collect_statistics_units_config()
            column_groups = build_multi_column_statistics_requests(
                headers=headers,
                rows=rows,
                sigma_rows=sigma_rows,
                value_columns=value_columns_text,
                sigma_col=sigma_col if sigma_col else None,
                stats_mode=str(self.stats_mode_combo.currentData() or "mean"),
                use_sample=self.stats_sample_checkbox.isChecked(),
                use_weighted_variance=self.stats_weight_variance_checkbox.isChecked(),
                trim_fraction=self.stats_trim_fraction_edit.text() if hasattr(self, "stats_trim_fraction_edit") else None,
                precision_digits=precision,
                uncertainty_digits=self._uncertainty_digits_value(),
                request_id_prefix="desktop-statistics",
                units=stats_units_config,
            )
            statistics_service = create_core_session_service()
            display_batches: list[dict[str, object]] = []
            for column_group in column_groups:
                for core_batch in column_group.batches:
                    envelope = statistics_service.submit(core_batch.request)
                    if envelope.status is not ResultStatus.SUCCEEDED:
                        payload = envelope.payload if isinstance(envelope.payload, Mapping) else {}
                        raise ValueError(str(payload.get("message") or "Statistics failed."))
                    result = statistics_payload_to_compute_result(envelope.payload, envelope.warnings)
                    request_sigmas = [
                        None if sigma is None else mp.mpf(str(sigma))
                        for sigma in core_batch.request.inputs["sigmas"]
                    ]
                    value_index = headers.index(column_group.value_col)
                    request_values = _statistics_values_from_source_rows(
                        rows,
                        value_index=value_index,
                        source_row_ids=core_batch.source_row_ids,
                    )
                    if len(column_group.batches) == 1:
                        batch_index = 1
                    else:
                        batch_index = core_batch.index
                    display_batches.append(
                        {
                            "index": len(display_batches) + 1,
                            "column_index": column_group.column_index,
                            "batch_index": batch_index,
                            "headers": headers,
                            "value_col": column_group.value_col,
                            "rows": rows,
                            "sigma_rows": sigma_rows,
                            "values": request_values,
                            "sigmas": request_sigmas,
                            "result": result,
                            "row_count": core_batch.row_count,
                            "source_row_ids": core_batch.source_row_ids,
                            "units": envelope.payload.get("units") if isinstance(envelope.payload, Mapping) else None,
                        }
                    )

        if not display_batches:
            raise ValueError(_dual_msg("统计列中没有数据。", "No data in the statistics column."))

        if len(display_batches) == 1:
            entry = display_batches[0]
            render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
            self._display_statistics_result(
                entry["result"],
                str(entry["value_col"]),
                int(entry["row_count"]),
                values=entry["values"],
                sigmas=entry["sigmas"],
                render_plots=render_plots,
                units=entry.get("units"),
            )
        else:
            value_columns = [group.value_col for group in column_groups]
            render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
            self._display_statistics_batches(display_batches, ", ".join(value_columns), render_plots=render_plots)

        self._append_log(self._tr("统计平均计算完成。", "Statistics completed."))
        # Stash tex-rebuild DATA (rows/sigma_rows/display_batches) so 生成 TeX rebuilds on
        # demand from live format widgets — the plain-stats display payload never carries
        # rows/sigma_rows, so they must be retained here.
        self.remember_latex_inputs(
            "statistics",
            {
                "rows": rows,
                "sigma_rows": sigma_rows,
                "display_batches": display_batches,
                "value_col_joined": ", ".join(group.value_col for group in column_groups),
            },
        )
        if generate_latex and output_path:
            digits = self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16
            if len(display_batches) == 1:
                entry = display_batches[0]
                generate_statistics_latex(
                    str(entry["value_col"]),
                    rows,
                    sigma_rows,
                    entry["result"],
                    digits,
                    output_path,
                    self.dcolumn_checkbox.isChecked(),
                    uncertainty_digits=self._uncertainty_digits_value(),
                    caption=self._caption_value(),
                    latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                    native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
                    units=entry.get("units") if isinstance(entry.get("units"), Mapping) else None,
                )
            else:
                generate_statistics_latex_batches(
                    ", ".join(group.value_col for group in column_groups),
                    display_batches,
                    digits,
                    output_path,
                    self.dcolumn_checkbox.isChecked(),
                    caption=self._caption_value(),
                    uncertainty_digits=self._uncertainty_digits_value(),
                    latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                    native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
                )
            self._append_log(f"统计平均 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)
        return None

    def _show_statistics_workflow_result(self, result: CalcResult) -> None:
        job: StatisticsWorkflowJob = result.payload["job"]
        show = {
            TIME_SERIES_WORKFLOW_MODE: self._show_statistics_time_series_result,
            MATRIX_WORKFLOW_MODE: self._show_statistics_matrix_result,
            GROUPED_WORKFLOW_MODE: self._show_statistics_grouped_result,
            "bootstrap_confidence_intervals": self._show_statistics_bootstrap_result,
            "hypothesis_tests": self._show_statistics_hypothesis_result,
        }[job.workflow_mode]
        with _mp_precision_guard(job.precision):
            show(job, result.payload["payloads"])
        store = getattr(self, "_last_latex_inputs", None)
        if isinstance(store, dict):
            store.pop("statistics", None)
        payloads = result.payload.get("payloads") or []
        self.remember_latex_inputs(
            "statistics_workflow",
            {
                "workflow_mode": job.workflow_mode,
                "payload": payloads[0] if payloads else None,
                "snapshot": getattr(self, "_last_result_semantic_snapshot", None),
            },
        )

    def _prepare_statistics_grouped_job(
        self,
        *,
        value_columns_text: str,
        precision: int,
        generate_latex: bool,
        output_path: str,
        sigma_col: str,
    ) -> StatisticsWorkflowJob:
        headers, raw_rows = _statistics_raw_table_preserving_cells(self._statistics_source_text())
        units = self._collect_statistics_units_config()
        options = GroupedStatisticsOptions(
            group_column=self.stats_group_column_edit.text().strip() if hasattr(self, "stats_group_column_edit") else "",
            sigma_column=sigma_col or None,
            stats_mode=str(self.stats_mode_combo.currentData() or "mean"),
            use_sample=bool(self.stats_sample_checkbox.isChecked()) if hasattr(self, "stats_sample_checkbox") else True,
            use_weighted_variance=bool(self.stats_weight_variance_checkbox.isChecked()) if hasattr(self, "stats_weight_variance_checkbox") else False,
            trim_fraction=self.stats_trim_fraction_edit.text() if hasattr(self, "stats_trim_fraction_edit") else None,
            precision_digits=precision,
            uncertainty_digits=self._uncertainty_digits_value(),
            parallel=self._parallel_options_mapping(),
        )
        plan = build_grouped_statistics_request(
            headers=headers, rows=raw_rows, value_columns=value_columns_text, options=options,
            precision_digits=precision, uncertainty_digits=self._uncertainty_digits_value(), units=units,
            request_id="desktop-statistics-grouped",
        )
        return StatisticsWorkflowJob(plan.workflow_mode, plan.requests, "Grouped statistics failed.", precision, generate_latex, output_path)

    def _show_statistics_grouped_result(self, job: StatisticsWorkflowJob, payloads: list[dict[str, object]]) -> None:
        payload = payloads[0]
        precision, generate_latex, output_path = job.precision, job.generate_latex, job.output_path
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
        if render_plots:
            figure_paths, figure_metadata = self._render_statistics_grouped_plots(payload)
        snapshot = build_statistics_result_snapshot(
            GROUPED_RESULT_CACHE_KIND,
            payload,
            plot_metadata=figure_metadata,
            precision={"compute_digits": precision, "uncertainty_digits": self._uncertainty_digits_value()},
        )
        if snapshot is None:
            raise ValueError(_dual_msg("无法生成分组统计快照。", "Could not build grouped statistics snapshot."))
        rendered = render_statistics_snapshot_outputs(snapshot)
        if rendered is None:
            raise ValueError(_dual_msg("无法渲染分组统计结果。", "Could not render grouped statistics result."))
        text, csv_rows, csv_headers = rendered
        self._set_result_text(text, final_result=True)
        self._set_csv_data(csv_rows, csv_headers, suggestion="statistics_grouped_results.csv")
        self._remember_last_result(GROUPED_RESULT_CACHE_KIND, payload)
        self._last_result_semantic_snapshot = snapshot
        self._last_result_semantic_snapshot_kind = GROUPED_RESULT_CACHE_KIND
        self._image_mode = "stats"
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
        else:
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
        self._append_log(self._tr("分组统计计算完成。", "Grouped statistics completed."))
        if generate_latex and output_path:
            generate_statistics_grouped_latex(
                payload,
                output_path,
                caption_text=self._caption_value(),
                use_dcolumn=self.dcolumn_checkbox.isChecked(),
                digits=self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16,
                uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
                units=snapshot.get("units") if isinstance(snapshot.get("units"), Mapping) else None,
            )
            self._append_log(f"分组统计 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)

    def _prepare_statistics_matrix_job(
        self,
        *,
        value_columns_text: str,
        precision: int,
        generate_latex: bool,
        output_path: str,
    ) -> StatisticsWorkflowJob:
        headers, raw_rows = _statistics_raw_table_preserving_cells(self._statistics_source_text())
        options = MatrixStatisticsOptions(
            missing_policy=str(self.stats_matrix_missing_policy_combo.currentData() or "listwise") if hasattr(self, "stats_matrix_missing_policy_combo") else "listwise",
            use_sample=bool(self.stats_sample_checkbox.isChecked()) if hasattr(self, "stats_sample_checkbox") else True,
            precision_digits=precision,
            uncertainty_digits=self._uncertainty_digits_value(),
            parallel=self._parallel_options_mapping(),
        )
        plan = build_matrix_statistics_request(
            headers=headers, rows=raw_rows, value_columns=value_columns_text, options=options,
            precision_digits=precision, uncertainty_digits=self._uncertainty_digits_value(), units=self._collect_statistics_units_config(),
            request_id="desktop-statistics-matrix",
        )
        return StatisticsWorkflowJob(plan.workflow_mode, plan.requests, "Covariance/correlation matrix failed.", precision, generate_latex, output_path)

    def _show_statistics_matrix_result(self, job: StatisticsWorkflowJob, payloads: list[dict[str, object]]) -> None:
        payload = payloads[0]
        precision, generate_latex, output_path = job.precision, job.generate_latex, job.output_path
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
        if render_plots:
            figure_paths, figure_metadata = self._render_statistics_matrix_plots(payload)
        snapshot = build_statistics_result_snapshot(
            MATRIX_RESULT_CACHE_KIND,
            payload,
            plot_metadata=figure_metadata,
            precision={"compute_digits": precision, "uncertainty_digits": self._uncertainty_digits_value()},
        )
        if snapshot is None:
            raise ValueError(_dual_msg("无法生成矩阵统计快照。", "Could not build matrix statistics snapshot."))
        rendered = render_statistics_snapshot_outputs(snapshot)
        if rendered is None:
            raise ValueError(_dual_msg("无法渲染矩阵统计结果。", "Could not render matrix statistics result."))
        text, csv_rows, csv_headers = rendered
        self._set_result_text(text, final_result=True)
        self._set_csv_data(csv_rows, csv_headers, suggestion="statistics_matrix_results.csv")
        self._remember_last_result(MATRIX_RESULT_CACHE_KIND, payload)
        self._last_result_semantic_snapshot = snapshot
        self._last_result_semantic_snapshot_kind = MATRIX_RESULT_CACHE_KIND
        self._image_mode = "stats"
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
        else:
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
        self._append_log(self._tr("协方差/相关矩阵计算完成。", "Covariance/correlation matrix completed."))
        if generate_latex and output_path:
            generate_statistics_matrix_latex(
                payload,
                output_path,
                caption_text=self._caption_value(),
                use_dcolumn=self.dcolumn_checkbox.isChecked(),
                latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
                units=snapshot.get("units") if isinstance(snapshot.get("units"), Mapping) else None,
            )
            self._append_log(f"协方差/相关矩阵 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)

    def _render_statistics_grouped_plots(
        self,
        payload: Mapping[str, object],
    ) -> tuple[list[Path], list[dict[str, object]]]:
        try:
            from datalab_core.statistics_grouped import statistics_grouped_mean_overview_spec_from_payload
            from shared.plotting import render_statistics_grouped_mean_overview_from_spec
        except Exception as exc:  # noqa: BLE001
            self._append_log(self._tr(f"分组统计图不可用: {exc}", f"Grouped statistics plot unavailable: {exc}"))
            return [], []
        spec = statistics_grouped_mean_overview_spec_from_payload(payload)
        if spec is None:
            self._append_log(
                self._tr(
                    "分组统计缺少可绘制的均值，已跳过概览图。",
                    "Grouped statistics has no plottable means; overview plot skipped.",
                )
            )
            return [], []
        plot_bytes = render_statistics_grouped_mean_overview_from_spec(spec)
        if plot_bytes is None:
            return [], []
        img_path = self._save_batch_figure(plot_bytes, "", 1, prefix="stats_grouped_mean")
        if img_path is None:
            return [], []
        metadata = [
            {
                "role": "statistics_grouped",
                "batch": 1,
                "plot_index": 1,
                "plot_key": spec.plot_key,
                "title": spec.plot_labels.title,
            }
        ]
        return [img_path], metadata

    def _render_statistics_matrix_plots(
        self,
        payload: Mapping[str, object],
    ) -> tuple[list[Path], list[dict[str, object]]]:
        try:
            from shared.plotting import (
                render_correlation_heatmap_from_spec,
                statistics_matrix_correlation_heatmap_spec_from_payload,
            )
        except Exception as exc:  # noqa: BLE001
            self._append_log(self._tr(f"矩阵统计图不可用: {exc}", f"Matrix statistics plot unavailable: {exc}"))
            return [], []
        spec = statistics_matrix_correlation_heatmap_spec_from_payload(
            payload,
            title=self._tr("相关矩阵", "Correlation Matrix"),
        )
        if spec is None:
            self._append_log(
                self._tr(
                    "相关矩阵包含空值或无效值，已跳过热图。",
                    "Correlation matrix has null or invalid cells; heatmap skipped.",
                )
            )
            return [], []
        plot_bytes = render_correlation_heatmap_from_spec(spec)
        if plot_bytes is None:
            return [], []
        img_path = self._save_batch_figure(plot_bytes, "", 1, prefix="stats_matrix_correlation")
        if img_path is None:
            return [], []
        metadata = [
            {
                "role": "statistics",
                "columns": list(spec.names),
                "batch": 1,
                "plot_index": 1,
                "plot_key": spec.plot_key,
                "title": spec.title,
            }
        ]
        return [img_path], metadata

    def _prepare_statistics_time_series_job(
        self,
        *,
        value_columns_text: str,
        precision: int,
        generate_latex: bool,
        output_path: str,
    ) -> StatisticsWorkflowJob:
        headers, raw_rows = _statistics_raw_table_preserving_cells(self._statistics_source_text())
        value_columns = _statistics_column_names(value_columns_text)
        method = str(self.stats_time_series_method_combo.currentData() or stats_specs.TIME_SERIES_METHOD_DEFAULT) if hasattr(self, "stats_time_series_method_combo") else stats_specs.TIME_SERIES_METHOD_DEFAULT
        sigma_columns = self._statistics_time_series_sigma_columns(value_columns) if method == "rolling_mean" else {}
        window_size = int(self.stats_time_series_window_size_spin.value()) if hasattr(self, "stats_time_series_window_size_spin") else stats_specs.TIME_SERIES_WINDOW_DEFAULT
        ewma_parameter = str(self.stats_time_series_ewma_parameter_combo.currentData() or stats_specs.TIME_SERIES_EWMA_PARAMETER_DEFAULT) if hasattr(self, "stats_time_series_ewma_parameter_combo") else stats_specs.TIME_SERIES_EWMA_PARAMETER_DEFAULT
        options = TimeSeriesStatisticsOptions(
            series_method=method,
            time_column=self.stats_time_series_time_column_edit.text().strip() if hasattr(self, "stats_time_series_time_column_edit") else "",
            sigma_columns=tuple(sigma_columns.get(column, "") for column in value_columns),
            window_size=window_size,
            min_periods=int(self.stats_time_series_min_periods_spin.value()) if hasattr(self, "stats_time_series_min_periods_spin") else window_size,
            alignment=str(self.stats_time_series_alignment_combo.currentData() or stats_specs.TIME_SERIES_ALIGNMENT_DEFAULT) if hasattr(self, "stats_time_series_alignment_combo") else stats_specs.TIME_SERIES_ALIGNMENT_DEFAULT,
            denominator=str(self.stats_time_series_denominator_combo.currentData() or stats_specs.TIME_SERIES_DENOMINATOR_DEFAULT) if hasattr(self, "stats_time_series_denominator_combo") else stats_specs.TIME_SERIES_DENOMINATOR_DEFAULT,
            ewma_parameter=ewma_parameter,
            ewma_value=(self.stats_time_series_ewma_value_edit.text().strip() if hasattr(self, "stats_time_series_ewma_value_edit") else "") or stats_specs.time_series_ewma_value_default(ewma_parameter),
            adjust=bool(self.stats_time_series_ewma_adjust_checkbox.isChecked()) if hasattr(self, "stats_time_series_ewma_adjust_checkbox") else stats_specs.TIME_SERIES_EWMA_ADJUST_DEFAULT,
            precision_digits=precision,
            uncertainty_digits=self._uncertainty_digits_value(),
            parallel=self._parallel_options_mapping(),
        )
        plan = build_time_series_statistics_requests(
            headers=headers, rows=raw_rows, value_columns=value_columns, options=options,
            precision_digits=precision, uncertainty_digits=self._uncertainty_digits_value(), units=self._collect_statistics_units_config(),
            lang="en" if self._is_en() else "zh",
            request_id_prefix="desktop-statistics-time-series",
        )
        return StatisticsWorkflowJob(plan.workflow_mode, plan.requests, "Time-series statistics failed.", precision, generate_latex, output_path)

    def _show_statistics_time_series_result(self, job: StatisticsWorkflowJob, payloads: list[dict[str, object]]) -> None:
        precision, generate_latex, output_path = job.precision, job.generate_latex, job.output_path
        combined_payload = merge_statistics_workflow_payloads(TIME_SERIES_WORKFLOW_MODE, payloads)
        validate_statistics_time_series_payload(combined_payload)
        snapshot = build_statistics_result_snapshot(
            TIME_SERIES_RESULT_CACHE_KIND,
            combined_payload,
            precision={"compute_digits": precision, "uncertainty_digits": self._uncertainty_digits_value()},
        )
        if snapshot is None:
            raise ValueError(_dual_msg("无法生成时间序列统计快照。", "Could not build time-series statistics snapshot."))
        rendered = render_statistics_snapshot_outputs(snapshot)
        if rendered is None:
            raise ValueError(_dual_msg("无法渲染时间序列统计结果。", "Could not render time-series statistics result."))
        text, csv_rows, csv_headers = rendered
        self._set_result_text(text, final_result=True)
        self._set_csv_data(csv_rows, csv_headers, suggestion="statistics_time_series_results.csv")
        self._remember_last_result(TIME_SERIES_RESULT_CACHE_KIND, combined_payload)
        self._last_result_semantic_snapshot = snapshot
        self._last_result_semantic_snapshot_kind = TIME_SERIES_RESULT_CACHE_KIND
        render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        if render_plots:
            figure_paths, figure_metadata = self._render_statistics_time_series_plots(snapshot)
        self._image_mode = "stats"
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
        else:
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
        self._append_log(self._tr("时间序列统计计算完成。", "Time-series statistics completed."))
        if generate_latex and output_path:
            digits = self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16
            generate_statistics_time_series_latex(
                snapshot,
                output_path,
                self.dcolumn_checkbox.isChecked(),
                digits,
                caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
            )
            self._append_log(f"时间序列统计 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)

    def _render_statistics_time_series_plots(
        self,
        snapshot: Mapping[str, object],
    ) -> tuple[list[Path], list[dict[str, object]]]:
        try:
            from shared.plotting import (
                plot_label_with_unit,
                render_statistics_time_series_plot_from_spec,
                statistics_time_series_plot_specs_from_payload,
                StatisticsTimeSeriesPlotLabels,
            )
        except Exception as exc:  # noqa: BLE001
            self._append_log(self._tr(f"时间序列统计图不可用: {exc}", f"Time-series statistics plot unavailable: {exc}"))
            return [], []
        try:
            payload = time_series_payload_from_snapshot(snapshot)
        except Exception as exc:  # noqa: BLE001
            self._append_log(self._tr(f"时间序列统计图载荷无效: {exc}", f"Invalid time-series plot payload: {exc}"))
            return [], []
        specs = statistics_time_series_plot_specs_from_payload(
            payload,
            StatisticsTimeSeriesPlotLabels(
                observed=self._tr("观测值", "Observed"),
                result=self._tr("滚动/平滑结果", "Rolling / smoothed"),
                uncertainty_band=self._tr("不确定度带", "Uncertainty band"),
                x_axis=self._tr("时间/索引", "Time / index"),
                y_axis=self._tr("数值", "Value"),
                title=self._tr("时间序列统计", "Time-series statistics"),
            ),
        )
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        for plot_index, spec in enumerate(specs, 1):
            value_unit = _statistics_output_unit_from_snapshot(
                snapshot,
                spec.column,
                "series",
                "smoothed",
                "result",
            )
            if value_unit:
                spec = replace(
                    spec,
                    labels=replace(
                        spec.labels,
                        y_axis=plot_label_with_unit(spec.labels.y_axis, value_unit),
                    ),
                )
            plot_bytes = render_statistics_time_series_plot_from_spec(spec)
            img_path = self._save_batch_figure(plot_bytes, "", plot_index, prefix="stats_time_series")
            if img_path is None:
                continue
            figure_paths.append(img_path)
            figure_metadata.append(
                {
                    "role": "statistics_time_series",
                    "column": spec.column,
                    "batch": plot_index,
                    "plot_index": plot_index,
                    "plot_key": spec.plot_key,
                    "title": f"{spec.column} time-series statistics",
                }
            )
        return figure_paths, figure_metadata

    def _statistics_time_series_source_text(self) -> str:
        return self._statistics_source_text()

    def _statistics_source_text(self) -> str:
        data_path, manual_content = self._active_data_source()
        if data_path:
            if not data_path.exists():
                raise ValueError(_dual_msg("请选择有效的数据文件路径。", "Please select a valid data file path."))
            return _safe_read_text(data_path)
        if manual_content:
            return manual_content
        raise ValueError(_dual_msg("没有可用于统计的数据。", "No data available for statistics."))

    def _statistics_time_series_sigma_columns(self, value_columns: Sequence[str]) -> dict[str, str]:
        sigma_text = self.stats_sigma_column_edit.text().strip() if hasattr(self, "stats_sigma_column_edit") else ""
        sigma_columns = _statistics_column_names(sigma_text)
        if not sigma_columns:
            return {}
        if len(sigma_columns) != len(value_columns):
            raise ValueError(
                _dual_msg(
                    "时间序列多列计算需要为每个数值列填写一个对应的不确定度列。",
                    "Time-series multi-column runs require one sigma column for each value column.",
                )
            )
        return dict(zip(value_columns, sigma_columns, strict=True))

    def _prepare_statistics_hypothesis_job(
        self,
        *,
        headers: Sequence[str],
        rows: Sequence[Sequence[object]],
        precision: int,
        generate_latex: bool,
        output_path: str,
    ) -> StatisticsWorkflowJob:
        value_column = _statistics_first_column_name(self.stats_value_column_edit.text() if hasattr(self, "stats_value_column_edit") else "", default="A")
        test_kind = str(self.stats_hypothesis_test_combo.currentData() or "one_sample_t") if hasattr(self, "stats_hypothesis_test_combo") else "one_sample_t"
        second_column = _statistics_first_column_name(self.stats_hypothesis_b_column_edit.text() if hasattr(self, "stats_hypothesis_b_column_edit") else "", default="B")
        options = HypothesisStatisticsOptions(
            value_column=value_column,
            test_kind=test_kind,
            second_column=second_column,
            null_parameter=(self.stats_hypothesis_null_edit.text().strip() if hasattr(self, "stats_hypothesis_null_edit") else "") or stats_specs.HYPOTHESIS_NULL_DEFAULT,
            alternative=str(self.stats_hypothesis_alternative_combo.currentData() or "two_sided") if hasattr(self, "stats_hypothesis_alternative_combo") else "two_sided",
            alpha=(self.stats_hypothesis_alpha_edit.text().strip() if hasattr(self, "stats_hypothesis_alpha_edit") else "") or stats_specs.HYPOTHESIS_ALPHA_DEFAULT,
            expected_source=str(self.stats_hypothesis_expected_source_combo.currentData() or "counts") if hasattr(self, "stats_hypothesis_expected_source_combo") else "counts",
            fitted_parameter_count=int(self.stats_hypothesis_fitted_parameters_spin.value()) if hasattr(self, "stats_hypothesis_fitted_parameters_spin") else stats_specs.HYPOTHESIS_FITTED_PARAMETER_DEFAULT,
            precision_digits=precision,
            uncertainty_digits=self._uncertainty_digits_value(),
            parallel=self._parallel_options_mapping(),
        )
        plan = build_hypothesis_statistics_request(
            headers=headers, rows=rows, options=options,
            precision_digits=precision, uncertainty_digits=self._uncertainty_digits_value(), units=self._collect_statistics_units_config(),
            request_id="desktop-statistics-hypothesis",
        )
        return StatisticsWorkflowJob(plan.workflow_mode, plan.requests, "Hypothesis test failed.", precision, generate_latex, output_path)

    def _show_statistics_hypothesis_result(self, job: StatisticsWorkflowJob, payloads: list[dict[str, object]]) -> None:
        payload = payloads[0]
        precision, generate_latex, output_path = job.precision, job.generate_latex, job.output_path
        snapshot = build_statistics_result_snapshot(
            "statistics_hypothesis_test",
            payload,
            precision={"compute_digits": precision, "uncertainty_digits": self._uncertainty_digits_value()},
        )
        if snapshot is None:
            raise ValueError(_dual_msg("无法生成假设检验快照。", "Could not build hypothesis-test snapshot."))
        rendered = render_statistics_snapshot_outputs(snapshot)
        if rendered is None:
            raise ValueError(_dual_msg("无法渲染假设检验结果。", "Could not render hypothesis-test result."))
        text, csv_rows, csv_headers = rendered
        self._set_result_text(text, final_result=True)
        self._set_csv_data(csv_rows, csv_headers, suggestion="statistics_hypothesis_results.csv")
        self._remember_last_result("statistics_hypothesis_test", payload)
        self._last_result_semantic_snapshot = snapshot
        self._last_result_semantic_snapshot_kind = "statistics_hypothesis_test"
        self._image_mode = "stats"
        self._result_plot_base_pixmap = None
        self.result_plot_bytes = None
        self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
        self.current_stats_figures = []
        self.current_stats_index = 0
        self._current_stats_plot_metadata = []
        self._update_image_status()
        self._append_log(self._tr("假设检验完成。", "Hypothesis test completed."))
        if generate_latex and output_path:
            digits = self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16
            generate_statistics_hypothesis_latex(
                snapshot,
                output_path,
                self.dcolumn_checkbox.isChecked(),
                digits,
                caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
            )
            self._append_log(f"假设检验 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)

    def _prepare_statistics_bootstrap_job(
        self,
        *,
        headers: Sequence[str],
        rows: Sequence[Sequence[object]],
        sigma_rows: Sequence[Sequence[object | None]] | None,
        value_columns_text: str,
        precision: int,
        generate_latex: bool,
        output_path: str,
    ) -> StatisticsWorkflowJob:
        target = str(self.stats_bootstrap_target_combo.currentData() or "mean") if hasattr(self, "stats_bootstrap_target_combo") else "mean"
        seed_text = self.stats_bootstrap_seed_edit.text().strip() if hasattr(self, "stats_bootstrap_seed_edit") else ""
        options = BootstrapStatisticsOptions(
            target_statistic=target,
            confidence_level=stats_specs.BOOTSTRAP_CONFIDENCE_DEFAULT,
            resample_count=int(self.stats_bootstrap_resamples_spin.value()) if hasattr(self, "stats_bootstrap_resamples_spin") else stats_specs.BOOTSTRAP_RESAMPLE_DEFAULT,
            seed=int(seed_text) if seed_text else None,
            sample_mode="sample" if self.stats_sample_checkbox.isChecked() else "population",
            trim_fraction=self.stats_trim_fraction_edit.text().strip() if hasattr(self, "stats_trim_fraction_edit") else None,
            precision_digits=precision,
            uncertainty_digits=self._uncertainty_digits_value(),
            parallel=self._parallel_options_mapping(),
        )
        plan = build_bootstrap_statistics_requests(
            headers=headers, rows=rows, sigma_rows=sigma_rows, value_columns=value_columns_text, options=options,
            precision_digits=precision, uncertainty_digits=self._uncertainty_digits_value(), units=self._collect_statistics_units_config(),
            request_id_prefix="desktop-statistics-bootstrap",
        )
        return StatisticsWorkflowJob(plan.workflow_mode, plan.requests, "Bootstrap statistics failed.", precision, generate_latex, output_path)

    def _show_statistics_bootstrap_result(self, job: StatisticsWorkflowJob, payloads: list[dict[str, object]]) -> None:
        precision, generate_latex, output_path = job.precision, job.generate_latex, job.output_path
        combined_payload = merge_statistics_workflow_payloads("bootstrap_confidence_intervals", payloads)
        snapshot = build_statistics_result_snapshot(
            "statistics_bootstrap",
            combined_payload,
            precision={"compute_digits": precision, "uncertainty_digits": self._uncertainty_digits_value()},
        )
        if snapshot is None:
            raise ValueError(_dual_msg("无法生成 Bootstrap 统计快照。", "Could not build bootstrap statistics snapshot."))
        rendered = render_statistics_snapshot_outputs(snapshot)
        if rendered is None:
            raise ValueError(_dual_msg("无法渲染 Bootstrap 统计结果。", "Could not render bootstrap statistics result."))
        text, csv_rows, csv_headers = rendered
        self._set_result_text(text, final_result=True)
        self._set_csv_data(csv_rows, csv_headers, suggestion="statistics_bootstrap_results.csv")
        self._remember_last_result("statistics_bootstrap", combined_payload)
        self._last_result_semantic_snapshot = snapshot
        self._last_result_semantic_snapshot_kind = "statistics_bootstrap"
        render_plots = bool(getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked())
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        if render_plots:
            figure_paths, figure_metadata = self._render_statistics_bootstrap_distribution_plots(snapshot)
        self._image_mode = "stats"
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
        else:
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
        self._append_log(self._tr("Bootstrap 统计计算完成。", "Bootstrap statistics completed."))
        if generate_latex and output_path:
            digits = self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16
            generate_statistics_bootstrap_latex(
                snapshot,
                output_path,
                self.dcolumn_checkbox.isChecked(),
                digits,
                caption=self._caption_value(),
                uncertainty_digits=self._uncertainty_digits_value(),
                latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
                native_group_width=self._engine_supports_group_width() if hasattr(self, "_engine_supports_group_width") else True,
            )
            self._append_log(f"Bootstrap 统计 LaTeX 已写入: {output_path}")
            self._load_latex_into_editor(output_path)

    def _render_statistics_bootstrap_distribution_plots(
        self,
        snapshot: Mapping[str, object],
    ) -> tuple[list[Path], list[dict[str, object]]]:
        try:
            from shared.plotting import (
                MonteCarloDistributionPlotLabels,
                monte_carlo_distribution_plot_spec_from_summary,
                plot_label_with_unit,
                render_monte_carlo_distribution_plot_from_spec,
            )
        except Exception as exc:  # noqa: BLE001
            self._append_log(self._tr(f"Bootstrap 分布图不可用: {exc}", f"Bootstrap distribution plot unavailable: {exc}"))
            return [], []

        bootstrap = snapshot.get("bootstrap") if isinstance(snapshot.get("bootstrap"), Mapping) else {}
        columns = bootstrap.get("columns") if isinstance(bootstrap, Mapping) else ()
        if not isinstance(columns, Sequence) or isinstance(columns, (str, bytes, bytearray)):
            return [], []
        target_statistic = str(bootstrap.get("target_statistic") or "") if isinstance(bootstrap, Mapping) else ""
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        for index, column in enumerate(columns, 1):
            if not isinstance(column, Mapping):
                continue
            distribution = column.get("distribution")
            if not isinstance(distribution, Mapping):
                continue
            value_col = str(column.get("value_column") or f"Column {index}")
            value_unit = _statistics_output_unit_from_snapshot(
                snapshot,
                str(column.get("value_column") or ""),
                target_statistic,
                "result",
            )
            labels = MonteCarloDistributionPlotLabels(
                title=self._tr("Bootstrap 分布", "Bootstrap distribution"),
                x_axis=plot_label_with_unit(self._tr("统计量值", "Statistic value"), value_unit),
                y_axis=self._tr("重采样次数", "Resample count"),
            )
            spec = monte_carlo_distribution_plot_spec_from_summary(
                distribution,
                labels,
                title_suffix=value_col,
            )
            if spec is None:
                continue
            plot_bytes = render_monte_carlo_distribution_plot_from_spec(spec)
            img_path = self._save_batch_figure(plot_bytes, "", index, prefix="stats_bootstrap_distribution")
            if img_path is None:
                continue
            figure_paths.append(img_path)
            figure_metadata.append(
                {
                    "role": "statistics_bootstrap",
                    "column": value_col,
                    "batch": index,
                    "plot_index": 1,
                    "plot_key": "statistics.bootstrap_distribution",
                    "title": f"{value_col} bootstrap distribution",
                }
            )
        return figure_paths, figure_metadata

    def _build_stats_csv_rows(
        self,
        result: dict,
        batch_idx: int | None = None,
        row_count: int | None = None,
        units: Mapping[str, object] | None = None,
    ) -> list[dict[str, object]]:
        return statistics_csv_rows_from_result(
            result,
            row_count=row_count,
            batch=batch_idx if batch_idx is not None else 1,
            include_batch=True,
            units=units,
        )

    def _render_statistics_text(
        self,
        result: dict,
        value_col: str,
        n: int,
        units: Mapping[str, object] | None = None,
    ) -> str:
        mean = result.get("mean", mp.nan)
        std_mean = result.get("std_mean", mp.nan)
        std = result.get("std", mp.nan)
        v_min = result.get("v_min", mp.nan)
        v_max = result.get("v_max", mp.nan)
        method_label = result.get("method_label", "")
        eff_n = result.get("effective_n", None)
        show_eff_n = eff_n is not None and "Weighted" in str(method_label)

        def _fmt_plain(val: mp.mpf) -> str:
            return self._format_display_value(val)

        mean_str = f"{self._format_display_value(mean)} ± {self._format_display_value(std_mean)}"
        unit_text = _statistics_value_unit_for_label(units, value_col)
        lines = [
            self._tr("=== 统计平均结果 ===", "=== Statistics ==="),
            self._tr(f"模式: {method_label}", f"Mode: {method_label}"),
            self._tr(f"数据点数 n = {n}", f"Data points n = {n}"),
            self._tr(f"列名: {value_col}", f"Column: {value_col}"),
        ]
        if unit_text:
            lines.append(self._tr(f"单位: {unit_text}", f"Unit: {unit_text}"))
        lines.extend(
            [
                "",
                self._tr(f"平均值 (带标准误差): {mean_str}", f"Mean (with SE): {mean_str}"),
                self._tr(f"平均值 = { _fmt_plain(mean)}", f"Mean = { _fmt_plain(mean)}"),
            ]
        )
        lines.append(
            self._tr(
                f"标准误差 σ_mean = { _fmt_plain(std_mean)}",
                f"Std. error σ_mean = { _fmt_plain(std_mean)}",
            )
        )
        for key, zh_label, en_label in (
            ("mean_ci_lower", "均值 95% CI 下限", "Mean 95% CI lower"),
            ("mean_ci_upper", "均值 95% CI 上限", "Mean 95% CI upper"),
            ("mean_ci_margin", "均值 95% CI 半宽", "Mean 95% CI margin"),
            ("mean_sample_se_for_ci", "CI 样本标准误差", "CI sample SE"),
            ("weighted_se_known_sigma", "已知 σ 加权 CI 标准误差", "Known-sigma weighted CI SE"),
            ("mean_ci_dof", "CI 自由度", "CI dof"),
            ("mean_ci_critical_value", "CI 临界值", "CI critical value"),
        ):
            value = result.get(key)
            if value is None:
                continue
            lines.append(self._tr(f"{zh_label} = { _fmt_plain(value)}", f"{en_label} = { _fmt_plain(value)}"))
        ci_method = str(result.get("mean_ci_method_label") or "").strip()
        if ci_method:
            lines.append(self._tr(f"CI 方法 = {ci_method}", f"CI method = {ci_method}"))
        if show_eff_n:
            lines.append(
                self._tr(
                    f"加权有效点数 n_eff = { _fmt_plain(eff_n)}",
                    f"Weighted effective n_eff = { _fmt_plain(eff_n)}",
                )
            )
        for key, zh_label, en_label in (
            ("weighted_chi_square", "加权均值 χ²", "Weighted mean chi-square"),
            ("weighted_consistency_dof", "加权一致性自由度", "Weighted consistency dof"),
            ("weighted_reduced_chi_square", "加权约化 χ²", "Weighted reduced chi-square"),
            ("birge_ratio", "Birge 比率", "Birge ratio"),
        ):
            value = result.get(key)
            if value is None:
                continue
            try:
                numeric = mp.mpf(value)
                if mp.isnan(numeric) or mp.isinf(numeric):
                    continue
            except Exception:
                pass
            lines.append(self._tr(f"{zh_label} = { _fmt_plain(value)}", f"{en_label} = { _fmt_plain(value)}"))
        if not mp.isnan(std):
            lines.append(
                self._tr(
                    f"标准差 σ = { _fmt_plain(std)}",
                    f"Std. dev. σ = { _fmt_plain(std)}",
                )
            )
        for key, zh_label, en_label in (
            ("trimmed_mean", "修剪均值", "Trimmed mean"),
            ("variance", "方差", "Variance"),
            ("median", "中位数", "Median"),
            ("q1", "第一四分位数 Q1", "Q1"),
            ("q3", "第三四分位数 Q3", "Q3"),
            ("iqr", "四分位距 IQR", "IQR"),
            ("mad", "中位数绝对偏差 MAD", "MAD"),
            ("skewness", "偏度", "Skewness"),
            ("excess_kurtosis", "超额峰度", "Excess kurtosis"),
        ):
            value = result.get(key)
            if value is None:
                continue
            try:
                if mp.isnan(mp.mpf(value)) or mp.isinf(mp.mpf(value)):
                    continue
            except Exception:
                pass
            lines.append(self._tr(f"{zh_label} = { _fmt_plain(value)}", f"{en_label} = { _fmt_plain(value)}"))
        lines.extend(
            [
                "",
                self._tr(
                    f"最小值 min = { _fmt_plain(v_min)}",
                    f"Min = { _fmt_plain(v_min)}",
                ),
                self._tr(
                    f"最大值 max = { _fmt_plain(v_max)}",
                    f"Max = { _fmt_plain(v_max)}",
                ),
            ]
        )
        dropped = result.get("dropped", 0)
        if dropped:
            lines.append(
                self._tr(
                    f"提示: 有 {dropped} 行因缺失或非正 σ 被忽略。",
                    f"Notice: {dropped} rows skipped due to missing or non-positive sigma.",
                )
            )
        warning_texts = self._statistics_warning_texts(result)
        if warning_texts:
            lines.append("")
            lines.append(self._tr("警告:", "Warnings:"))
            for warning in warning_texts:
                lines.append(f"- {warning}")
        outlier_texts = statistics_outlier_flag_display_texts(result)
        if outlier_texts:
            lines.append("")
            lines.append(self._tr("异常值标记:", "Outlier flags:"))
            lines.extend(f"- {text}" for text in outlier_texts)
        return "\n".join(lines)

    def _format_statistics_display(
        self,
        result: dict,
        value_col: str,
        n: int,
        units: Mapping[str, object] | None = None,
    ) -> tuple[str, list[dict[str, object]]]:
        """Return formatted statistics text/CSV rows (numbers only; LaTeX unchanged elsewhere)."""
        text = self._render_statistics_text(result, value_col, n, units=units)
        csv_rows = self._build_stats_csv_rows(result, batch_idx=1, row_count=n, units=units)
        return text, csv_rows

    def _format_statistics_batches_display(self, batches: list[dict], value_col: str) -> tuple[str, list[dict[str, object]]]:
        block_texts: list[str] = []
        csv_rows: list[dict[str, object]] = []
        value_columns = _statistics_batch_value_columns(batches)
        multi_column = len(value_columns) > 1
        for entry in batches:
            idx = entry.get("index") or (len(block_texts) + 1)
            batch_idx = entry.get("batch_index") or idx
            val_col = str(entry.get("value_col") or value_col)
            row_count = entry.get("row_count") or len(entry.get("rows", []) or [])
            body = self._render_statistics_text(
                entry.get("result", {}),
                val_col,
                row_count,
                units=entry.get("units") if isinstance(entry.get("units"), Mapping) else None,
            )
            body_lines = body.splitlines()
            if body_lines and body_lines[0].startswith("==="):
                body_lines = body_lines[1:]
            if multi_column:
                if batch_idx != 1:
                    header = self._tr(
                        f"=== 统计结果：列 {val_col}，批次 {batch_idx} ===",
                        f"=== Statistics: Column {val_col}, Batch {batch_idx} ===",
                    )
                else:
                    header = self._tr(
                        f"=== 统计结果：列 {val_col} ===",
                        f"=== Statistics: Column {val_col} ===",
                    )
            else:
                header = self._tr(f"=== 统计结果：批次 {idx} ===", f"=== Statistics: Batch {idx} ===")
            block_texts.append("\n".join([header, *body_lines]))
            entry_units = entry.get("units") if isinstance(entry.get("units"), Mapping) else None
            entry_rows = self._build_stats_csv_rows(
                entry.get("result", {}),
                batch_idx=batch_idx,
                row_count=row_count,
                units=entry_units,
            )
            if multi_column:
                entry_rows = [{"column": val_col, **row} for row in entry_rows]
            csv_rows.extend(entry_rows)
        return "\n\n".join(block_texts), csv_rows

    def _display_statistics_result(
        self,
        result: dict,
        value_col: str,
        n: int,
        values: list[mp.mpf] | None = None,
        sigmas: list[mp.mpf | None] | None = None,
        render_plots: bool = True,
        units: Mapping[str, object] | None = None,
    ):
        text, csv_rows = self._format_statistics_display(result=result, value_col=value_col, n=n, units=units)
        if result.get("dropped", 0):
            self._append_log(
                self._tr(
                    f"提示: 有 {result['dropped']} 行因缺失或非正 σ 被忽略。",
                    f"Notice: {result['dropped']} rows skipped due to missing or non-positive sigma.",
                )
            )
        self._append_statistics_warning_logs(result)
        self._set_result_text(text, final_result=True)
        if csv_rows:
            headers = result_csv_headers("statistics")
            if any("value_unit" in row or "uncertainty_unit" in row for row in csv_rows):
                headers.extend(["value_unit", "uncertainty_unit"])
            self._set_csv_data(csv_rows, headers, suggestion=result_csv_filename("statistics"))
        else:
            self._reset_csv_data()
        remembered: dict[str, object] = {"result": result, "value_col": value_col, "n": n}
        if units is not None:
            remembered["units"] = units
        self._remember_last_result("statistics_single", remembered)
        plot_bytes_list: list[bytes] = []
        if render_plots and values:
            value_unit = _statistics_value_unit_for_label(units, value_col)
            plot_bytes_list = self._render_statistics_plots(
                values,
                sigmas,
                result,
                batch_idx=None,
                value_unit=value_unit,
            )
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        for plot_index, plot_bytes in enumerate(plot_bytes_list, 1):
            img_path = self._save_batch_figure(plot_bytes, "", 1, prefix=f"stats{plot_index}")
            if img_path:
                figure_paths.append(img_path)
                figure_metadata.append(
                    {
                        "role": "statistics",
                        "column": value_col,
                        "batch": 1,
                        "plot_index": plot_index,
                        "title": f"{value_col} statistics plot {plot_index}",
                    }
                )
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
            self._image_mode = "stats"
            return
        self._image_mode = "stats"
        self._result_plot_base_pixmap = None
        self.result_plot_bytes = None
        self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
        self.current_stats_figures = []
        self.current_stats_index = 0
        self._current_stats_plot_metadata = []
        self._update_image_status()

    def _display_error_contributions(self, breakdown: list[dict[str, object]], plot_bytes: bytes | None):
        if breakdown:
            lines = [self._tr("=== 不确定度贡献分解 ===", "=== Uncertainty breakdown ===")]
            for entry in breakdown:
                name = entry.get("name", "")
                percent = entry.get("percent", 0.0)
                sigma = entry.get("sigma", mp.mpf("0"))
                try:
                    sigma_val = sigma if isinstance(sigma, mp.mpf) else mp.mpf(sigma)
                except Exception:
                    sigma_val = mp.mpf("0")
                lines.append(f"{name}: {percent:.2f}% (σ={mp.nstr(sigma_val, 8)})")
            self._append_log("\n".join(lines))
        if plot_bytes:
            self._image_mode = "error"
            self._update_result_plot(plot_bytes, final_result=True)

    def _display_statistics_batches(self, batches: list[dict], value_col: str, render_plots: bool = True):
        if not batches:
            self._set_result_text("", final_result=True)
            self._image_mode = "stats"
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
            self._reset_csv_data()
            return
        figure_paths: list[Path] = []
        figure_metadata: list[dict[str, object]] = []
        block_texts: list[str] = []
        csv_rows: list[dict[str, object]] = []
        value_columns = _statistics_batch_value_columns(batches)
        multi_column = len(value_columns) > 1
        for entry in batches:
            idx = entry.get("index") or (len(block_texts) + 1)
            batch_idx = entry.get("batch_index") or idx
            row_count = entry.get("row_count") or len(entry.get("rows", []) or [])
            val_col = str(entry.get("value_col") or value_col)
            entry_units = entry.get("units") if isinstance(entry.get("units"), Mapping) else None
            body = self._render_statistics_text(entry.get("result", {}), val_col, row_count, units=entry_units)
            body_lines = body.splitlines()
            if body_lines and body_lines[0].startswith("==="):
                body_lines = body_lines[1:]
            if multi_column:
                if batch_idx != 1:
                    header = self._tr(
                        f"=== 统计结果：列 {val_col}，批次 {batch_idx} ===",
                        f"=== Statistics: Column {val_col}, Batch {batch_idx} ===",
                    )
                else:
                    header = self._tr(
                        f"=== 统计结果：列 {val_col} ===",
                        f"=== Statistics: Column {val_col} ===",
                    )
            else:
                header = self._tr(f"=== 统计结果：批次 {idx} ===", f"=== Statistics: Batch {idx} ===")
            block_texts.append("\n".join([header, *body_lines]))
            dropped = entry.get("result", {}).get("dropped", 0)
            if dropped:
                self._append_log(
                    self._tr(
                        f"提示: 批次 {idx} 有 {dropped} 行因缺失或非正 σ 被忽略。",
                        f"Notice: batch {idx} skipped {dropped} rows due to missing or non-positive sigma.",
                    )
                )
            self._append_statistics_warning_logs(
                entry.get("result", {}),
                prefix=self._tr(f"批次 {idx}: ", f"Batch {idx}: "),
            )
            headers = entry.get("headers") or []
            rows = entry.get("rows") or []
            sigma_rows = entry.get("sigma_rows") or []
            val_col = entry.get("value_col") or value_col
            values = entry.get("values")
            sigmas = entry.get("sigmas")
            if (not values) and headers and rows and val_col in headers:
                val_idx = headers.index(val_col)
                values = [row[val_idx] for row in rows]
                sigmas = []
                for sigma_row in sigma_rows:
                    if val_idx < len(sigma_row):
                        entry_sigma = sigma_row[val_idx]
                        if hasattr(entry_sigma, "uncertainty"):
                            entry_sigma = getattr(entry_sigma, "uncertainty", None)
                        try:
                            sigmas.append(mp.mpf(entry_sigma) if entry_sigma is not None else None)
                        except Exception:
                            sigmas.append(None)
                    else:
                        sigmas.append(None)
            if render_plots and values:
                value_unit = _statistics_value_unit_for_label(entry.get("units"), val_col)
                plot_bytes_list = self._render_statistics_plots(
                    values,
                    sigmas,
                    entry.get("result", {}),
                    batch_idx=idx,
                    value_unit=value_unit,
                )
                for plot_index, plot_bytes in enumerate(plot_bytes_list, 1):
                    img_path = self._save_batch_figure(plot_bytes, "", idx, prefix=f"stats{plot_index}")
                    if img_path:
                        figure_paths.append(img_path)
                        figure_metadata.append(
                            {
                                "role": "statistics",
                                "column": val_col,
                                "batch": batch_idx,
                                "plot_index": plot_index,
                                "title": f"{val_col} statistics plot {plot_index}",
                            }
                        )
            entry_rows = self._build_stats_csv_rows(
                entry.get("result", {}),
                batch_idx=batch_idx,
                row_count=row_count,
                units=entry_units,
            )
            if multi_column:
                entry_rows = [{"column": val_col, **row} for row in entry_rows]
            csv_rows.extend(entry_rows)
        self._set_result_text("\n\n".join(block_texts), final_result=True)
        if csv_rows:
            headers = ["column", "batch", "metric", "value", "uncertainty"] if multi_column else ["batch", "metric", "value", "uncertainty"]
            if any("value_unit" in row or "uncertainty_unit" in row for row in csv_rows):
                headers.extend(["value_unit", "uncertainty_unit"])
            self._set_csv_data(csv_rows, headers, suggestion="statistics_results.csv")
        else:
            self._reset_csv_data()
        self._image_mode = "stats"
        if figure_paths:
            self._current_stats_plot_metadata = figure_metadata
            self._set_image_list("stats", figure_paths)
        else:
            self._result_plot_base_pixmap = None
            self.result_plot_bytes = None
            self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self.current_stats_figures = []
            self.current_stats_index = 0
            self._current_stats_plot_metadata = []
            self._update_image_status()
        payload: dict[str, object] = {"batches": batches, "value_col": value_col}
        if multi_column:
            payload["value_columns"] = value_columns
        self._remember_last_result("statistics_batches", payload)

    def _render_statistics_plot(
        self,
        values: list[mp.mpf],
        sigmas: list[mp.mpf | None] | None,
        stats_result: dict[str, object],
        batch_idx: int | None = None,
        value_unit: str | None = None,
    ) -> bytes | None:
        try:
            from shared.plotting import (
                render_statistics_plot_from_spec,
                statistics_plot_labels_with_unit,
                statistics_plot_spec_from_result,
                StatisticsPlotLabels,
            )
        except Exception:
            return None
        labels = StatisticsPlotLabels(
            data=self._tr("数据", "Data"),
            mean=self._tr("平均值", "Mean"),
            mean_band=self._tr("平均值±标准误差", "Mean ± SE"),
            x_axis=self._tr("点序号", "Point index"),
            y_axis=self._tr("数值", "Value"),
            title=self._tr("统计平均", "Statistics"),
        )
        spec = statistics_plot_spec_from_result(
            values,
            sigmas,
            stats_result,
            statistics_plot_labels_with_unit(labels, value_unit),
            batch_suffix=f" #{batch_idx}" if batch_idx is not None else "",
        )
        if spec is None:
            return None
        return render_statistics_plot_from_spec(spec)

    def _render_statistics_plots(
        self,
        values: list[mp.mpf],
        sigmas: list[mp.mpf | None] | None,
        stats_result: dict[str, object],
        batch_idx: int | None = None,
        value_unit: str | None = None,
    ) -> list[bytes]:
        try:
            from shared.plotting import (
                render_statistics_plots_from_specs,
                statistics_plot_labels_with_unit,
                statistics_plot_specs_from_result,
                StatisticsPlotLabels,
            )
        except Exception:
            return []
        labels = StatisticsPlotLabels(
            data=self._tr("数据", "Data"),
            mean=self._tr("平均值", "Mean"),
            mean_band=self._tr("平均值±标准误差", "Mean ± SE"),
            x_axis=self._tr("点序号", "Point index"),
            y_axis=self._tr("数值", "Value"),
            title=self._tr("统计平均", "Statistics"),
            median=self._tr("中位数", "Median"),
            histogram_title=self._tr("直方图", "Histogram"),
            box_title=self._tr("箱线图", "Box plot"),
            qq_title=self._tr("正态 QQ 图", "Normal QQ plot"),
            weighted_residual_title=self._tr("加权残差", "Weighted residuals"),
            frequency_axis=self._tr("频数", "Frequency"),
            theoretical_quantile_axis=self._tr("理论正态分位数", "Theoretical normal quantile"),
            sample_quantile_axis=self._tr("样本标准化分位数", "Sample standardized quantile"),
            residual_axis=self._tr("标准化残差", "Standardized residual"),
        )
        specs = statistics_plot_specs_from_result(
            values,
            sigmas,
            stats_result,
            statistics_plot_labels_with_unit(labels, value_unit),
            batch_suffix=f" #{batch_idx}" if batch_idx is not None else "",
        )
        return render_statistics_plots_from_specs(specs)
