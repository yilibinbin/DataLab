from __future__ import annotations

from shared.compute_budget import ComputeBudgetError
from shared.bilingual import _dual_msg

from flask import Blueprint, flash, render_template, request

from shared.ui_specs import power_law_default_x_values
from shared.statistics_workflow_specs import (
    BOOTSTRAP_CONFIDENCE_DEFAULT, BOOTSTRAP_RESAMPLE_DEFAULT, BOOTSTRAP_RESAMPLE_MAX,
    BOOTSTRAP_RESAMPLE_MIN, BOOTSTRAP_TARGET_CHOICES, HYPOTHESIS_ALPHA_DEFAULT,
    HYPOTHESIS_ALTERNATIVE_CHOICES, HYPOTHESIS_EXPECTED_SOURCE_CHOICES,
    HYPOTHESIS_FITTED_PARAMETER_DEFAULT, HYPOTHESIS_FITTED_PARAMETER_MAX,
    HYPOTHESIS_FITTED_PARAMETER_MIN, HYPOTHESIS_TEST_CHOICES, MATRIX_MISSING_POLICY_CHOICES,
    STATISTICS_MODE_CHOICES, STATISTICS_WORKFLOW_CHOICES, TIME_SERIES_ALIGNMENT_CHOICES,
    TIME_SERIES_DENOMINATOR_CHOICES, TIME_SERIES_EWMA_PARAMETER_CHOICES,
    TIME_SERIES_EWMA_VALUE_DEFAULT, TIME_SERIES_METHOD_CHOICES, TIME_SERIES_MIN_PERIODS_DEFAULT,
    TIME_SERIES_WINDOW_DEFAULT, TIME_SERIES_WINDOW_MAX, TIME_SERIES_WINDOW_MIN,
)

from .._security_shim import csrf_protect
from ..logic.common import (
    _extract_data_text,
    _extract_named_text,
    _is_checked,
    is_monte_carlo_method,
    validate_web_form_limits,
    web_limits,
    _parse_int,
)
from .utils import get_lang


bp = Blueprint("pages", __name__)


SAMPLE_DATA = """A B C
-0.750000   -0.702321   -0.680145
-0.500000   -0.476901   -0.461822
-0.250000   -0.235440   -0.228512
0.000000    -0.010130   -0.006572
"""

SAMPLE_UNCERT_DATA = """E1 E2 E3
1.0000(5)   0.8000(4)   0.7000(2)
1.2000(5)   0.9500(4)   0.8200(3)
"""

SAMPLE_CONSTANTS = """ALPHA 7.2973525693(11)[-3]
BETA 1.0000(5)
"""

SAMPLE_FIT_DATA = """x y
1.0  2.1(5)
2.0  4.2(5)
3.0  6.0(5)
4.0  7.8(6)
5.0  10.1(8)
"""

SAMPLE_STATS_DATA = """A
1152842742.723(12)
1152842742.740(18)
1152842742.727(14)
1152842742.721(9)
"""

SAMPLE_ROOT_EQUATIONS = "x**2 - 2"

SAMPLE_ROOT_UNKNOWNS = "x = 1"


def _error_key_for_exception(exc: Exception) -> str:
    msg = str(exc) or ""
    msg_lower = msg.lower()
    if "utf-8" in msg_lower or "decode" in msg_lower:
        return "errors.file_parse_failed"
    if (
        "formula" in msg_lower
        or "parse" in msg_lower
        or "解析" in msg
        or "valid json" in msg_lower
        or "candidates" in msg_lower
    ):
        return "errors.formula_parse_failed"
    if "unit_evaluation_unsupported_on_web" in msg_lower:
        return "errors.units_unsupported_on_web"
    if (
        "requires all x > 0" in msg_lower
        or "requires all y > 0" in msg_lower
        or "x > 0" in msg_lower
        or "y > 0" in msg_lower
    ):
        return "errors.non_positive_log_axis"
    return "errors.compute_failed"


def _run_extrapolation(raw_text, form, *, lang: str):
    from ..logic.extrapolation import _run_extrapolation as run

    return run(raw_text, form, lang=lang)


def _run_error_propagation(data_text, const_text, form, *, lang: str):
    from ..logic.error_propagation import _run_error_propagation as run

    return run(data_text, const_text, form, lang=lang)


def _run_fit(data_text, form):
    from ..logic.fitting import _run_fit as run

    return run(data_text, form)


def _run_statistics(data_text, form, *, lang: str):
    workflow = (form.get("stats_workflow") or "standard").strip()
    if workflow != "standard":
        from ..logic.statistics_advanced import _run_advanced_statistics as run
        return run(data_text, form, lang=lang)
    from ..logic.statistics import _run_statistics as run
    return run(data_text, form, lang=lang)


def _validate_statistics_advanced_limits(data_text: str, form) -> None:
    workflow = (form.get("stats_workflow") or "standard").strip()
    if workflow != "bootstrap_confidence_intervals":
        return
    from datalab_core.statistics_table_input import parse_statistics_table
    _max_dps, max_samples, max_work = web_limits()
    resamples = _parse_int(form.get("stats_bootstrap_resamples"))
    if resamples is None:
        resamples = BOOTSTRAP_RESAMPLE_DEFAULT
    if resamples > max_samples:
        raise ComputeBudgetError(_dual_msg(
            f"Bootstrap 重采样次数不能超过 {max_samples}（实际 {resamples}）。",
            f"Bootstrap resample count must not exceed {max_samples} (got {resamples}).",
        ))
    headers, rows = parse_statistics_table(data_text)
    value_text = (form.get("stats_value_columns") or "A").strip()
    columns = [item.strip() for item in value_text.split(",") if item.strip()]
    work = len(rows) * len(columns) * resamples
    if work > max_work:
        raise ComputeBudgetError(_dual_msg(
            f"Bootstrap 工作量超过上限（{work} > {max_work}）。",
            f"Bootstrap work exceeds the limit ({work} > {max_work}).",
        ))


def _run_root_solving(form, *, lang: str):
    from ..logic.root_solving import _run_root_solving as run

    return run(form, lang=lang)


@bp.route("/", methods=["GET", "POST"])
@csrf_protect
def index():
    selected_method = request.form.get("method", "power_law")
    use_file_checked = _is_checked(request.form, "use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "extrapolation",
        "use_dcolumn_checked": _is_checked(request.form, "use_dcolumn", True),
        "use_caption_checked": _is_checked(request.form, "use_caption", False),
        "compile_pdf_checked": _is_checked(request.form, "compile_pdf", False),
        "generate_plots_checked": _is_checked(request.form, "generate_plots", False),
        "latex_engine_value": request.form.get("latex_engine", ""),
        "use_file_checked": use_file_checked,
        "selected_method": selected_method,
        "power_law_defaults": dict(zip(("x1", "x2", "x3"), power_law_default_x_values())),
    }
    if request.method == "POST":
        form = request.form
        try:
            raw_text = _extract_data_text(form, request.files, allow_file=use_file_checked)
        except ValueError:
            flash("i18n:errors.file_parse_failed", "error")
            return render_template("index.html", **context)
        if not raw_text:
            flash("i18n:errors.missing_data", "error")
            return render_template("index.html", **context)
        try:
            validate_web_form_limits(form, precision_field="mp_precision")
            lang = get_lang()
            result = _run_extrapolation(raw_text, form, lang=lang)
            context.update(result=result, warnings=result.warnings)
        except Exception as exc:  # pragma: no cover - defensive path for UI
            if isinstance(exc, ComputeBudgetError):
                flash(str(exc), "error")
            else:
                flash(f"i18n:{_error_key_for_exception(exc)}", "error")
    return render_template("index.html", **context)


@bp.route("/error", methods=["GET", "POST"])
@csrf_protect
def error():
    use_file_checked = _is_checked(request.form, "error_use_file", False)
    constants_enabled = _is_checked(request.form, "error_constants_enabled", False)
    constants_use_file = _is_checked(request.form, "constants_use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_UNCERT_DATA.strip(),
        "sample_constants": SAMPLE_CONSTANTS.strip(),
        "result": None,
        "warnings": [],
        "active_page": "error",
        "use_dcolumn_checked": _is_checked(request.form, "error_use_dcolumn", True),
        "use_caption_checked": _is_checked(request.form, "error_use_caption", False),
        "compile_pdf_checked": _is_checked(request.form, "error_compile_pdf", False),
        "generate_plots_checked": _is_checked(request.form, "error_generate_plots", False),
        "latex_engine_value": request.form.get("error_latex_engine", ""),
        "use_file_checked": use_file_checked,
        "constants_enabled_checked": constants_enabled,
        "constants_use_file_checked": constants_use_file,
    }
    if request.method == "POST":
        form = request.form
        try:
            data_text = _extract_named_text(
                "uncert_data_text",
                "uncert_data_file",
                form,
                request.files,
                allow_file=use_file_checked,
            )
            const_text = _extract_named_text(
                "constants_text",
                "constants_file",
                form,
                request.files,
                allow_file=constants_enabled and constants_use_file,
            )
        except ValueError:
            flash("i18n:errors.file_parse_failed", "error")
            return render_template("error.html", **context)
        if not data_text:
            flash("i18n:errors.missing_uncertainty_data", "error")
            return render_template("error.html", **context)
        if not (form.get("error_formula") or "").strip():
            flash("i18n:errors.missing_formula", "error")
            return render_template("error.html", **context)
        try:
            validate_web_form_limits(
                form,
                precision_field="error_mp_precision",
                mc_field="error_mc_samples",
                mc_data_text=data_text,
                mc_constants_text=const_text if constants_enabled else "",
                mc_formula=form.get("error_formula") or "",
                mc_default_samples=5000,
                mc_work_enabled=is_monte_carlo_method(form.get("error_propagation_method")),
            )
            lang = get_lang()
            result = _run_error_propagation(data_text, const_text, form, lang=lang)
            context.update(result=result, warnings=result.warnings)
        except Exception as exc:  # pragma: no cover - defensive path for UI
            if isinstance(exc, ComputeBudgetError):
                flash(str(exc), "error")
            else:
                flash(f"i18n:{_error_key_for_exception(exc)}", "error")
    return render_template("error.html", **context)


@bp.route("/fit", methods=["GET", "POST"])
@csrf_protect
def fit():
    use_file_checked = _is_checked(request.form, "fit_use_file", False)
    fit_mode = request.form.get("fit_mode", "polynomial")
    weighted_checked = _is_checked(request.form, "fit_weighted", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_FIT_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "fit",
        "use_file_checked": use_file_checked,
        "fit_mode": fit_mode,
        "fit_weighted": weighted_checked,
        "fit_mcmc_refine": _is_checked(request.form, "fit_mcmc_refine", False),
        "use_dcolumn_checked": _is_checked(request.form, "fit_use_dcolumn", True),
        "use_caption_checked": _is_checked(request.form, "fit_use_caption", False),
        "compile_pdf_checked": _is_checked(request.form, "fit_compile_pdf", False),
        "latex_engine_value": request.form.get("fit_latex_engine", ""),
        "fit_generate_plots_checked": _is_checked(request.form, "fit_generate_plots", False),
    }
    if request.method == "POST":
        form = request.form
        try:
            data_text = _extract_named_text(
                "fit_data_text",
                "fit_data_file",
                form,
                request.files,
                allow_file=use_file_checked,
            )
        except ValueError:
            flash("i18n:errors.file_parse_failed", "error")
            return render_template("fit.html", **context)
        if not data_text:
            flash("i18n:errors.missing_fit_data", "error")
            return render_template("fit.html", **context)
        try:
            validate_web_form_limits(form, precision_field="fit_mp_precision")
            result = _run_fit(data_text, form)
            context.update(result=result, warnings=result.warnings)
        except Exception as exc:  # pragma: no cover
            if isinstance(exc, ComputeBudgetError):
                flash(str(exc), "error")
            else:
                flash(f"i18n:{_error_key_for_exception(exc)}", "error")
    return render_template("fit.html", **context)


@bp.route("/stats", methods=["GET", "POST"])
@csrf_protect
def stats():
    use_file_checked = _is_checked(request.form, "stats_use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_STATS_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "stats",
        "use_dcolumn_checked": _is_checked(request.form, "stats_use_dcolumn", True),
        "use_caption_checked": _is_checked(request.form, "stats_use_caption", False),
        "compile_pdf_checked": _is_checked(request.form, "stats_compile_pdf", False),
        "generate_plots_checked": _is_checked(request.form, "stats_generate_plots", False),
        "latex_engine_value": request.form.get("stats_latex_engine", ""),
        "use_file_checked": use_file_checked,
        "stats_use_sample": _is_checked(request.form, "stats_use_sample", False),
        "stats_use_weighted_variance": _is_checked(request.form, "stats_use_weighted_variance", False),
        "stats_workflow_choices": STATISTICS_WORKFLOW_CHOICES,
        "stats_mode_choices": STATISTICS_MODE_CHOICES,
        "stats_bootstrap_target_choices": BOOTSTRAP_TARGET_CHOICES,
        "stats_hypothesis_test_choices": HYPOTHESIS_TEST_CHOICES,
        "stats_hypothesis_alternative_choices": HYPOTHESIS_ALTERNATIVE_CHOICES,
        "stats_hypothesis_expected_source_choices": HYPOTHESIS_EXPECTED_SOURCE_CHOICES,
        "stats_time_series_method_choices": TIME_SERIES_METHOD_CHOICES,
        "stats_time_series_alignment_choices": TIME_SERIES_ALIGNMENT_CHOICES,
        "stats_time_series_denominator_choices": TIME_SERIES_DENOMINATOR_CHOICES,
        "stats_time_series_ewma_parameter_choices": TIME_SERIES_EWMA_PARAMETER_CHOICES,
        "stats_matrix_missing_policy_choices": MATRIX_MISSING_POLICY_CHOICES,
        "stats_bootstrap_resample_min": BOOTSTRAP_RESAMPLE_MIN,
        "stats_bootstrap_resample_max": BOOTSTRAP_RESAMPLE_MAX,
        "stats_bootstrap_resample_default": BOOTSTRAP_RESAMPLE_DEFAULT,
        "stats_bootstrap_confidence_default": BOOTSTRAP_CONFIDENCE_DEFAULT,
        "stats_hypothesis_alpha_default": HYPOTHESIS_ALPHA_DEFAULT,
        "stats_hypothesis_fitted_min": HYPOTHESIS_FITTED_PARAMETER_MIN,
        "stats_hypothesis_fitted_max": HYPOTHESIS_FITTED_PARAMETER_MAX,
        "stats_hypothesis_fitted_default": HYPOTHESIS_FITTED_PARAMETER_DEFAULT,
        "stats_time_series_window_min": TIME_SERIES_WINDOW_MIN,
        "stats_time_series_window_max": TIME_SERIES_WINDOW_MAX,
        "stats_time_series_window_default": TIME_SERIES_WINDOW_DEFAULT,
        "stats_time_series_min_periods_default": TIME_SERIES_MIN_PERIODS_DEFAULT,
        "stats_time_series_ewma_value_default": TIME_SERIES_EWMA_VALUE_DEFAULT,
    }
    if request.method == "POST":
        form = request.form
        try:
            data_text = _extract_named_text(
                "stats_data_text",
                "stats_data_file",
                form,
                request.files,
                allow_file=use_file_checked,
            )
        except ValueError:
            flash("i18n:errors.file_parse_failed", "error")
            return render_template("stats.html", **context)
        if not data_text:
            flash("i18n:errors.missing_data", "error")
            return render_template("stats.html", **context)
        try:
            validate_web_form_limits(form, precision_field="stats_mp_precision")
            _validate_statistics_advanced_limits(data_text, form)
            lang = get_lang()
            result = _run_statistics(data_text, form, lang=lang)
            context.update(result=result, warnings=result.warnings)
        except Exception as exc:  # pragma: no cover
            if isinstance(exc, ComputeBudgetError) or (form.get("stats_workflow") or "standard").strip() != "standard":
                flash(str(exc), "error")
            else:
                flash(f"i18n:{_error_key_for_exception(exc)}", "error")
    return render_template("stats.html", **context)


@bp.route("/roots", methods=["GET", "POST"])
@csrf_protect
def root_solving():
    context: dict[str, object] = {
        "sample_equations": SAMPLE_ROOT_EQUATIONS,
        "sample_unknowns": SAMPLE_ROOT_UNKNOWNS,
        "result": None,
        "warnings": [],
        "active_page": "root_solving",
        "root_mode": request.form.get("root_mode", "scalar"),
        "root_uncertainty_method": request.form.get("root_uncertainty_method", "off"),
    }
    if request.method == "POST":
        form = request.form
        if not (form.get("root_equations") or "").strip():
            flash("i18n:errors.missing_equations", "error")
            return render_template("roots.html", **context)
        if not (form.get("root_unknowns") or "").strip():
            flash("i18n:errors.missing_unknowns", "error")
            return render_template("roots.html", **context)
        try:
            validate_web_form_limits(form, precision_field="root_mp_precision")
            lang = get_lang()
            result = _run_root_solving(form, lang=lang)
            context.update(result=result, warnings=result.warnings)
        except Exception as exc:  # pragma: no cover
            if isinstance(exc, ComputeBudgetError):
                flash(str(exc), "error")
            else:
                flash(f"i18n:{_error_key_for_exception(exc)}", "error")
    return render_template("roots.html", **context)
