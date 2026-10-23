"""Migration contracts against executable, frozen dccdf44 desktop builders."""
from __future__ import annotations

from dataclasses import asdict
from itertools import product

import mpmath as mp
import pytest

from datalab_core.statistics_table_input import parse_statistics_table
from datalab_core.statistics_workflow_requests import (
    BootstrapStatisticsOptions, GroupedStatisticsOptions, HypothesisStatisticsOptions,
    MatrixStatisticsOptions, TimeSeriesStatisticsOptions,
    build_bootstrap_statistics_requests, build_grouped_statistics_request,
    build_hypothesis_statistics_request, build_matrix_statistics_request,
    build_time_series_statistics_requests,
)
from shared.precision import precision_guard
from tests import frozen_l8a_statistics_requests as frozen

PRECISION = 60
PARALLEL = {"mode": "serial"}
UNITS = {"enabled": False}
NUMERIC = "t,A,B,SA,SB,Group,Note\nday 1,1.12345678901234567890123456789,2,0.1,0.25,X,\nday 2,3,4,0.2,0.5,Y,ignored text\nday 3,5,6,0.3,0.75,X,tail\n"
MISSING = "Group,A,B,SA,Note\nX,1,2,0.1,\nY,,4,0.2,text\nX,5,,0.3,other\n"


def _assert_requests(actual, expected):
    """Dataclass equality checks every field of every column, including IDs."""
    assert len(actual) == len(expected)
    for request, legacy in zip(actual, expected, strict=True):
        assert request.mode == legacy.mode
        assert dict(request.inputs) == dict(legacy.inputs)
        assert request.options == legacy.options
        assert request.request_id == legacy.request_id
        assert request == legacy


def _arguments(text=NUMERIC):
    headers, rows = parse_statistics_table(text)
    legacy_headers, legacy_rows = frozen._statistics_raw_table_preserving_cells(text)
    assert (headers, rows) == (legacy_headers, legacy_rows)
    return {"headers": headers, "rows": rows, "precision_digits": PRECISION,
            "uncertainty_digits": 2, "units": UNITS}


def _legacy_arguments(text=NUMERIC):
    headers, rows = frozen._statistics_raw_table_preserving_cells(text)
    return {"source_text": text, "headers": headers, "rows": rows,
            "value_columns_text": "B,A", "precision": PRECISION,
            "uncertainty_digits": 2, "parallel": PARALLEL, "units": UNITS}


@pytest.mark.parametrize("delimiter", [",", ";", "\t", " "])
def test_frozen_table_parser_equivalence(delimiter):
    text = delimiter.join(("Group", "A", "Note")) + "\n" + delimiter.join(("X", "1", "text"))
    assert parse_statistics_table(text) == frozen._statistics_raw_table_preserving_cells(text)


@pytest.mark.parametrize("target,sample_mode,seed", product(
    ["mean", "median", "trimmed_mean", "std", "variance"], ["population", "sample"], [None, 0, 17]))
def test_bootstrap_matches_frozen_desktop_all_columns(target, sample_mode, seed):
    options = BootstrapStatisticsOptions(target_statistic=target, sample_mode=sample_mode,
        seed=seed, resample_count=101, trim_fraction="0.2", parallel=PARALLEL)
    old = asdict(options) | {"use_sample": sample_mode == "sample", "seed_text": "" if seed is None else str(seed)}
    arguments = _arguments()
    sigmas = [[None] * len(arguments["headers"]) for _ in arguments["rows"]]
    with precision_guard(PRECISION):
        expected = frozen.legacy_bootstrap_requests(**_legacy_arguments(), sigma_rows=sigmas, options=old)
        actual = build_bootstrap_statistics_requests(**arguments, sigma_rows=sigmas,
            value_columns="B,A", options=options, request_id_prefix="desktop-statistics-bootstrap")
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("policy,sample,text", product(["listwise", "pairwise"], [False, True], [NUMERIC, MISSING]))
def test_matrix_matches_frozen_desktop_preserving_cells(policy, sample, text):
    options = MatrixStatisticsOptions(missing_policy=policy, use_sample=sample, parallel=PARALLEL)
    expected = frozen.legacy_matrix_requests(**_legacy_arguments(text), options=asdict(options))
    actual = build_matrix_statistics_request(**_arguments(text), value_columns="B,A", options=options,
        request_id="desktop-statistics-matrix")
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("mode,sample,weighted,text", product(
    ["mean", "descriptive", "weighted_sigma"], [False, True], [False, True], [NUMERIC, MISSING]))
def test_grouped_matches_frozen_desktop_all_options(mode, sample, weighted, text):
    options = GroupedStatisticsOptions(group_column="Group", sigma_column="SA",
        stats_mode=mode, use_sample=sample, use_weighted_variance=weighted,
        trim_fraction="0.1", parallel=PARALLEL)
    expected = frozen.legacy_grouped_requests(**_legacy_arguments(text), options=asdict(options))
    actual = build_grouped_statistics_request(**_arguments(text), value_columns=("B", "A"), options=options,
        request_id="desktop-statistics-grouped")
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("kind,alternative", product(
    ["one_sample_t", "paired_t", "welch_t", "sign_test"], ["two_sided", "less", "greater"]))
def test_hypothesis_matches_frozen_desktop_test_branches(kind, alternative):
    options = HypothesisStatisticsOptions(test_kind=kind, value_column="B", second_column="A",
        null_parameter="1.25", alternative=alternative, alpha="0.1", parallel=PARALLEL)
    expected = frozen.legacy_hypothesis_requests(**_legacy_arguments(), options=asdict(options))
    actual = build_hypothesis_statistics_request(**_arguments(), options=options,
        request_id="desktop-statistics-hypothesis")
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("source,fitted", product(["counts", "probabilities"], [0, 2]))
def test_chi_square_matches_frozen_desktop_expected_source(source, fitted):
    text = "A,B,Note\n10,0.25,first\n30,0.75,\n" if source == "probabilities" else "A,B,Note\n10,12,first\n30,28,\n"
    options = HypothesisStatisticsOptions(test_kind="chi_square_gof", expected_source=source,
        fitted_parameter_count=fitted, parallel=PARALLEL)
    expected = frozen.legacy_hypothesis_requests(**_legacy_arguments(text), options=asdict(options))
    actual = build_hypothesis_statistics_request(**_arguments(text), options=options,
        request_id="desktop-statistics-hypothesis")
    _assert_requests(actual.requests, expected)


TIME_OPTIONS = [TimeSeriesStatisticsOptions(series_method=method, time_column=time,
    sigma_columns=("SB", "SA") if method == "rolling_mean" else (),
    window_size=3, min_periods=2, alignment=alignment, denominator=denominator,
    parallel=PARALLEL) for method, time, alignment, denominator in product(
        ["rolling_mean", "rolling_median", "rolling_std"], ["", "t"],
        ["right", "center"], ["sample", "population"])]
TIME_OPTIONS += [TimeSeriesStatisticsOptions(series_method="ewma", time_column="t",
    ewma_parameter=parameter, ewma_value="0.25" if parameter == "alpha" else "3",
    adjust=adjust, parallel=PARALLEL) for parameter, adjust in product(["alpha", "span"], [False, True])]


@pytest.mark.parametrize("options", TIME_OPTIONS)
def test_time_series_matches_frozen_desktop_all_columns(options):
    # The old desktop entry point established this precision before preparation.
    with precision_guard(PRECISION):
        expected = frozen.legacy_time_series_requests(**_legacy_arguments(), options=asdict(options))
        actual = build_time_series_statistics_requests(**_arguments(), value_columns="B,A", options=options,
            request_id_prefix="desktop-statistics-time-series")
    _assert_requests(actual.requests, expected)


def test_time_series_sigma_request_precision_independent_of_ambient():
    options = TimeSeriesStatisticsOptions(time_column="t", sigma_columns=("SB", "SA"), parallel=PARALLEL)
    with precision_guard(PRECISION):
        expected = frozen.legacy_time_series_requests(**_legacy_arguments(), options=asdict(options))
    with precision_guard(15):
        actual = build_time_series_statistics_requests(**_arguments(), value_columns="B,A", options=options,
            request_id_prefix="desktop-statistics-time-series")
        assert mp.mp.dps == 15
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("workflow", ["matrix", "grouped"])
def test_frozen_missing_sample_widget_defaults_to_sample(workflow):
    # dccdf44 has `else True` for both optional sample checkboxes.
    options = {"group_column": "Group"}
    request = getattr(frozen, f"legacy_{workflow}_requests")(
        **_legacy_arguments(), options=options)[0]
    assert request.inputs["use_sample"] is True
    if workflow == "grouped":
        assert request.inputs["trim_fraction"] is None


def test_frozen_missing_min_periods_widget_defaults_to_selected_window():
    requests = frozen.legacy_time_series_requests(
        **_legacy_arguments(), options={"window_size": 2})
    assert all(request.inputs["min_periods"] == 2 for request in requests)


@pytest.mark.parametrize("parameter,default", [("alpha", "0.5"), ("span", "3")])
def test_frozen_missing_ewma_value_widget_uses_parameter_default(parameter, default):
    requests = frozen.legacy_time_series_requests(**_legacy_arguments(), options={
        "series_method": "ewma", "ewma_parameter": parameter})
    assert all(request.inputs[parameter] == default for request in requests)


class _Widget:
    """Only the Qt read methods used by the real desktop request adapters."""

    def __init__(self, value):
        self._value = value

    def text(self):
        return str(self._value)

    def currentData(self):
        return self._value

    def value(self):
        return self._value

    def isChecked(self):
        return bool(self._value)


@pytest.fixture(params=[False, True], ids=["units-disabled", "units-enabled"])
def oracle_units(request):
    return {"enabled": request.param, "mode": "display_only",
            "outputs": {"mean": {"unit": "m"}}} if request.param else UNITS


_WIDGET_NAMES = {
    "use_sample": "stats_sample_checkbox",
    "stats_mode": "stats_mode_combo",
    "group_column": "stats_group_column_edit",
    "trim_fraction": "stats_trim_fraction_edit",
    "window_size": "stats_time_series_window_size_spin",
    "min_periods": "stats_time_series_min_periods_spin",
    "series_method": "stats_time_series_method_combo",
    "ewma_parameter": "stats_time_series_ewma_parameter_combo",
    "ewma_value": "stats_time_series_ewma_value_edit",
    "resample_count": "stats_bootstrap_resamples_spin",
    "seed_text": "stats_bootstrap_seed_edit",
    "value_column": "stats_value_column_edit",
}


def _desktop_job(workflow, options, units):
    from app_desktop.window_statistics_mixin import WindowStatisticsMixin

    class Desktop(WindowStatisticsMixin):
        def _statistics_source_text(self):
            return NUMERIC

        def _uncertainty_digits_value(self):
            return 2

        def _parallel_options_mapping(self):
            return PARALLEL

        def _collect_statistics_units_config(self):
            return units

        def _is_en(self):
            return True

    desktop = Desktop()
    for name, value in options.items():
        setattr(desktop, _WIDGET_NAMES[name], _Widget(value))
    arguments = {"precision": PRECISION, "generate_latex": False, "output_path": ""}
    if workflow in {"bootstrap", "hypothesis"}:
        headers, rows = parse_statistics_table(NUMERIC)
        arguments.update(headers=headers, rows=rows)
    if workflow != "hypothesis":
        arguments["value_columns_text"] = "B,A"
    if workflow == "bootstrap":
        arguments["sigma_rows"] = None
    if workflow == "grouped":
        arguments["sigma_col"] = ""
    return getattr(desktop, f"_prepare_statistics_{workflow}_job")(**arguments)


_DESKTOP_CASES = [
    ("bootstrap", {"use_sample": True, "resample_count": 101, "seed_text": "17"}),
    ("matrix", {}),
    ("grouped", {"group_column": "Group", "stats_mode": "mean"}),
    ("hypothesis", {"value_column": "B"}),
    ("time_series", {}),
    ("time_series", {"window_size": 2}),
]
_DESKTOP_CASES += [
    ("time_series", {"series_method": "ewma", "ewma_parameter": parameter, **value})
    for parameter, value in product(["alpha", "span"], [{}, {"ewma_value": ""}])
]


@pytest.mark.parametrize("workflow,options", _DESKTOP_CASES)
def test_desktop_mixin_requests_match_frozen_including_ids_and_fallbacks(workflow, options, oracle_units):
    # This crosses the real mixin -> shared builder boundary, unlike builder-only tests.
    with precision_guard(PRECISION):
        expected = getattr(frozen, f"legacy_{workflow}_requests")(
            **(_legacy_arguments() | {"units": oracle_units}), options=options)
        actual = _desktop_job(workflow, options, oracle_units)
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("parameter,default", [("alpha", "0.5"), ("span", "3")])
def test_desktop_blank_ewma_matches_legacy_and_computes(parameter, default):
    from datalab_core.service_factory import create_core_session_service
    from datalab_core.results import ResultStatus

    options = {"series_method": "ewma", "ewma_parameter": parameter, "ewma_value": ""}
    with precision_guard(PRECISION):
        expected = frozen.legacy_time_series_requests(**_legacy_arguments(), options=options)
        actual = _desktop_job("time_series", options, UNITS)
        _assert_requests(actual.requests, expected)
        service = create_core_session_service()
        for request, legacy in zip(actual.requests, expected, strict=True):
            assert request.inputs[parameter] == default
            result, old_result = service.submit(request), service.submit(legacy)
            assert result.status is ResultStatus.SUCCEEDED
            assert old_result.status is ResultStatus.SUCCEEDED
            assert result.payload == old_result.payload


@pytest.mark.parametrize("parameter", ["alpha", "span"])
def test_time_series_builder_blank_ewma_matches_frozen(parameter):
    options = TimeSeriesStatisticsOptions(series_method="ewma", ewma_parameter=parameter,
        ewma_value="", parallel=PARALLEL)
    with precision_guard(PRECISION):
        expected = frozen.legacy_time_series_requests(**_legacy_arguments(), options=asdict(options))
        actual = build_time_series_statistics_requests(**_arguments(), value_columns="B,A", options=options,
            request_id_prefix="desktop-statistics-time-series")
    _assert_requests(actual.requests, expected)


@pytest.mark.parametrize("parameter", ["alpha", "span"])
def test_time_series_builder_missing_ewma_value_matches_frozen(parameter):
    options = TimeSeriesStatisticsOptions(series_method="ewma", ewma_parameter=parameter,
        parallel=PARALLEL)
    with precision_guard(PRECISION):
        expected = frozen.legacy_time_series_requests(**_legacy_arguments(), options={
            "series_method": "ewma", "ewma_parameter": parameter})
        actual = build_time_series_statistics_requests(**_arguments(), value_columns="B,A", options=options,
            request_id_prefix="desktop-statistics-time-series")
    _assert_requests(actual.requests, expected)
