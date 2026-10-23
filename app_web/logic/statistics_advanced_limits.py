"""Text-only advanced statistics validation, before any mpmath lock."""
from decimal import Decimal, InvalidOperation

from shared.bilingual import _dual_msg
from shared.compute_budget import ComputeBudgetError
from shared import statistics_workflow_specs as specs
from .common import _parse_int, web_limits


def _bounded_int(form, name, default, lower, upper):
    value = _parse_int(form.get(name))
    value = default if value is None else value
    if not lower <= value <= upper:
        raise ValueError(_dual_msg(
            f"{name} 必须在 {lower} 到 {upper} 之间。",
            f"{name} must be between {lower} and {upper}.",
        ))
    form[name] = str(value)
    return value


def prepare_advanced_statistics_form(data_text, form):
    """Return canonical values used by both budget checks and request construction."""
    normalized = dict(form)
    workflow = (form.get('stats_workflow') or 'standard').strip()
    if workflow == 'bootstrap_confidence_intervals':
        from datalab_core.statistics_table_input import parse_statistics_table, validate_statistics_columns
        _, max_samples, max_work = web_limits()
        count = specs.parse_bootstrap_resample_count(form.get('stats_bootstrap_resamples'), maximum=max_samples)
        normalized['stats_bootstrap_resamples'] = str(count)
        headers, rows = parse_statistics_table(data_text)
        columns = validate_statistics_columns(form.get('stats_value_columns') or 'A', headers)
        work = len(rows) * len(columns) * count
        if work > max_work:
            raise ComputeBudgetError(_dual_msg(
                f"Bootstrap 工作量超过上限（{work} > {max_work}）。",
                f"Bootstrap work exceeds the limit ({work} > {max_work}).",
            ))
        confidence = form.get('stats_bootstrap_confidence') or specs.BOOTSTRAP_CONFIDENCE_DEFAULT
        try:
            valid = Decimal(confidence) == Decimal(specs.BOOTSTRAP_CONFIDENCE_DEFAULT)
        except InvalidOperation:
            valid = False
        if not valid:
            raise ValueError(_dual_msg(
                f"Bootstrap 置信水平固定为 {specs.BOOTSTRAP_CONFIDENCE_DEFAULT}。",
                f"Bootstrap confidence level is fixed to {specs.BOOTSTRAP_CONFIDENCE_DEFAULT}.",
            ))
    elif workflow == 'hypothesis_tests':
        alpha = form.get('stats_hypothesis_alpha') or specs.HYPOTHESIS_ALPHA_DEFAULT
        try:
            number = Decimal(alpha)
            valid = number.is_finite() and Decimal(specs.HYPOTHESIS_ALPHA_MIN) < number < Decimal(specs.HYPOTHESIS_ALPHA_MAX)
        except InvalidOperation:
            valid = False
        if not valid:
            raise ValueError(_dual_msg("显著性水平 α 必须在 0 和 1 之间。", "Significance alpha must be between 0 and 1."))
        if form.get('stats_hypothesis_test') == 'chi_square_gof':
            _bounded_int(normalized, 'stats_hypothesis_fitted_parameters', specs.HYPOTHESIS_FITTED_PARAMETER_DEFAULT, specs.HYPOTHESIS_FITTED_PARAMETER_MIN, specs.HYPOTHESIS_FITTED_PARAMETER_MAX)
    elif workflow == 'time_series_rolling' and form.get('stats_time_series_method') != 'ewma':
        window = _bounded_int(normalized, 'stats_time_series_window_size', specs.TIME_SERIES_WINDOW_DEFAULT, specs.TIME_SERIES_WINDOW_MIN, specs.TIME_SERIES_WINDOW_MAX)
        periods = _bounded_int(normalized, 'stats_time_series_min_periods', specs.TIME_SERIES_MIN_PERIODS_DEFAULT, specs.TIME_SERIES_WINDOW_MIN, specs.TIME_SERIES_WINDOW_MAX)
        if periods > window:
            raise ValueError(_dual_msg("min_periods 必须小于或等于 window_size。", "min_periods must be less than or equal to window_size."))
    return normalized
