from __future__ import annotations

from flask import Blueprint, abort, request

from shared.ui_specs import power_law_default_x_values
from shared.statistics_workflow_specs import (
    BOOTSTRAP_CONFIDENCE_DEFAULT, BOOTSTRAP_RESAMPLE_DEFAULT, BOOTSTRAP_RESAMPLE_MAX,
    BOOTSTRAP_RESAMPLE_MIN, BOOTSTRAP_TARGET_CHOICES, HYPOTHESIS_ALPHA_DEFAULT,
    HYPOTHESIS_ALTERNATIVE_CHOICES, HYPOTHESIS_EXPECTED_SOURCE_CHOICES, HYPOTHESIS_NULL_DEFAULT,
    HYPOTHESIS_FITTED_PARAMETER_DEFAULT, HYPOTHESIS_FITTED_PARAMETER_MAX,
    HYPOTHESIS_FITTED_PARAMETER_MIN, HYPOTHESIS_TEST_CHOICES, MATRIX_MISSING_POLICY_CHOICES,
    STATISTICS_MODE_CHOICES, STATISTICS_WORKFLOW_CHOICES, TIME_SERIES_ALIGNMENT_CHOICES,
    TIME_SERIES_DENOMINATOR_CHOICES, TIME_SERIES_EWMA_PARAMETER_CHOICES,
    time_series_ewma_value_default, TIME_SERIES_EWMA_PARAMETER_DEFAULT, TIME_SERIES_METHOD_CHOICES, TIME_SERIES_MIN_PERIODS_DEFAULT,
    TIME_SERIES_WINDOW_DEFAULT, TIME_SERIES_WINDOW_MAX, TIME_SERIES_WINDOW_MIN,
    TIME_SERIES_METHOD_DEFAULT, TIME_SERIES_ALIGNMENT_DEFAULT, TIME_SERIES_DENOMINATOR_DEFAULT,
)

from .._security_shim import csrf_protect
from ..logic.common import _is_checked
from .page_execution import serve_page


bp = Blueprint("pages", __name__)


@bp.before_request
def _rate_limit_compute_posts() -> None:
    """Per-IP rate limit for the heavy compute POST routes (audit A2).

    Each compute route runs an mpmath computation while holding a process-global serial lock, so an
    attacker hammering them can starve legitimate users. GET (form render) is cheap and untouched;
    only POST is throttled, reusing the SSE blueprint's battle-tested sliding-window limiter (which
    also honours the TESTING / DATALAB_SSE_DISABLE_RATE_LIMIT bypasses). Over budget → 429.
    """
    if request.method != "POST":
        return
    from .sse import _check_rate_limit, _client_ip

    if not _check_rate_limit(_client_ip()):
        abort(429)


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

MISSING_INPUT_MESSAGES = {
    "data": "i18n:errors.missing_data",
    "error_data": "i18n:errors.missing_uncertainty_data",
    "fit_data": "i18n:errors.missing_fit_data",
    "formula": "i18n:errors.missing_formula",
    "equations": "i18n:errors.missing_equations",
    "unknowns": "i18n:errors.missing_unknowns",
}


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


def _validate_statistics_advanced_limits(data_text: str, form):
    from ..logic.statistics_advanced_limits import prepare_advanced_statistics_form

    return prepare_advanced_statistics_form(data_text, form)


def _run_root_solving(form, *, lang: str):
    from ..logic.root_solving import _run_root_solving as run

    return run(form, lang=lang)


def index_context(form):
    selected_method = form.get("method", "power_law")
    use_file_checked = _is_checked(form, "use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "extrapolation",
        "use_dcolumn_checked": _is_checked(form, "use_dcolumn", True),
        "use_caption_checked": _is_checked(form, "use_caption", False),
        "compile_pdf_checked": _is_checked(form, "compile_pdf", False),
        "generate_plots_checked": _is_checked(form, "generate_plots", False),
        "latex_engine_value": form.get("latex_engine", ""),
        "use_file_checked": use_file_checked,
        "selected_method": selected_method,
        "power_law_defaults": dict(zip(("x1", "x2", "x3"), power_law_default_x_values())),
    }
    return context


@bp.route("/", methods=["GET", "POST"])
@csrf_protect
def index():
    return serve_page("extrapolation")


def error_context(form):
    use_file_checked = _is_checked(form, "error_use_file", False)
    constants_enabled = _is_checked(form, "error_constants_enabled", False)
    constants_use_file = _is_checked(form, "constants_use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_UNCERT_DATA.strip(),
        "sample_constants": SAMPLE_CONSTANTS.strip(),
        "result": None,
        "warnings": [],
        "active_page": "error",
        "use_dcolumn_checked": _is_checked(form, "error_use_dcolumn", True),
        "use_caption_checked": _is_checked(form, "error_use_caption", False),
        "compile_pdf_checked": _is_checked(form, "error_compile_pdf", False),
        "generate_plots_checked": _is_checked(form, "error_generate_plots", False),
        "latex_engine_value": form.get("error_latex_engine", ""),
        "use_file_checked": use_file_checked,
        "constants_enabled_checked": constants_enabled,
        "constants_use_file_checked": constants_use_file,
    }
    return context


@bp.route("/error", methods=["GET", "POST"])
@csrf_protect
def error():
    return serve_page("error")


def fit_context(form):
    use_file_checked = _is_checked(form, "fit_use_file", False)
    fit_mode = form.get("fit_mode", "polynomial")
    weighted_checked = _is_checked(form, "fit_weighted", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_FIT_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "fit",
        "use_file_checked": use_file_checked,
        "fit_mode": fit_mode,
        "fit_weighted": weighted_checked,
        "fit_mcmc_refine": _is_checked(form, "fit_mcmc_refine", False),
        "use_dcolumn_checked": _is_checked(form, "fit_use_dcolumn", True),
        "use_caption_checked": _is_checked(form, "fit_use_caption", False),
        "compile_pdf_checked": _is_checked(form, "fit_compile_pdf", False),
        "latex_engine_value": form.get("fit_latex_engine", ""),
        "fit_generate_plots_checked": _is_checked(form, "fit_generate_plots", False),
    }
    return context


@bp.route("/fit", methods=["GET", "POST"])
@csrf_protect
def fit():
    return serve_page("fit")


def stats_context(form):
    use_file_checked = _is_checked(form, "stats_use_file", False)
    context: dict[str, object] = {
        "sample_data": SAMPLE_STATS_DATA.strip(),
        "result": None,
        "warnings": [],
        "active_page": "stats",
        "use_dcolumn_checked": _is_checked(form, "stats_use_dcolumn", True),
        "use_caption_checked": _is_checked(form, "stats_use_caption", False),
        "compile_pdf_checked": _is_checked(form, "stats_compile_pdf", False),
        "generate_plots_checked": _is_checked(form, "stats_generate_plots", False),
        "latex_engine_value": form.get("stats_latex_engine", ""),
        "use_file_checked": use_file_checked,
        "stats_use_sample": _is_checked(form, "stats_use_sample", False),
        "stats_use_weighted_variance": _is_checked(form, "stats_use_weighted_variance", False),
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
        "stats_hypothesis_null_default": HYPOTHESIS_NULL_DEFAULT,
        "stats_hypothesis_fitted_min": HYPOTHESIS_FITTED_PARAMETER_MIN,
        "stats_hypothesis_fitted_max": HYPOTHESIS_FITTED_PARAMETER_MAX,
        "stats_hypothesis_fitted_default": HYPOTHESIS_FITTED_PARAMETER_DEFAULT,
        "stats_time_series_method_default": TIME_SERIES_METHOD_DEFAULT,
        "stats_time_series_alignment_default": TIME_SERIES_ALIGNMENT_DEFAULT,
        "stats_time_series_denominator_default": TIME_SERIES_DENOMINATOR_DEFAULT,
        "stats_time_series_window_min": TIME_SERIES_WINDOW_MIN,
        "stats_time_series_window_max": TIME_SERIES_WINDOW_MAX,
        "stats_time_series_window_default": TIME_SERIES_WINDOW_DEFAULT,
        "stats_time_series_min_periods_default": TIME_SERIES_MIN_PERIODS_DEFAULT,
        "stats_time_series_ewma_parameter_default": TIME_SERIES_EWMA_PARAMETER_DEFAULT,
        "stats_time_series_ewma_value_default": time_series_ewma_value_default(form.get("stats_time_series_ewma_parameter") or TIME_SERIES_EWMA_PARAMETER_DEFAULT),
        "stats_time_series_ewma_defaults": {value: time_series_ewma_value_default(value) for _, _, value in TIME_SERIES_EWMA_PARAMETER_CHOICES},
    }
    return context


@bp.route("/stats", methods=["GET", "POST"])
@csrf_protect
def stats():
    return serve_page("stats")


def root_solving_context(form):
    context: dict[str, object] = {
        "sample_equations": SAMPLE_ROOT_EQUATIONS,
        "sample_unknowns": SAMPLE_ROOT_UNKNOWNS,
        "result": None,
        "warnings": [],
        "active_page": "root_solving",
        "root_mode": form.get("root_mode", "scalar"),
        "root_uncertainty_method": form.get("root_uncertainty_method", "off"),
    }
    return context


@bp.route("/roots", methods=["GET", "POST"])
@csrf_protect
def root_solving():
    return serve_page("roots")
