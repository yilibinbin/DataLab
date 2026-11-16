from __future__ import annotations

from pathlib import Path

import pytest
from mpmath import mp


def test_cli_csv_uses_locale_normalized_decimal_text(tmp_path: Path) -> None:
    from cli.main import _read_xy_csv

    path = tmp_path / "eu.csv"
    path.write_text("x;y\n1;1,000e-400\n2;2,5\n", encoding="utf-8")

    xs, ys = _read_xy_csv(path)

    assert xs == ["1", "2"]
    assert ys == ["1.000e-400", "2.5"]


def test_cli_csv_preserves_eu_thousands_separator_and_binary64_overflow(tmp_path: Path) -> None:
    from cli.main import _read_xy_csv

    path = tmp_path / "eu-large.csv"
    path.write_text("x;y\n1;1.234,5\n2;1e400\n", encoding="utf-8")

    _, ys = _read_xy_csv(path)

    assert ys == ["1234.5", "1e400"]


@pytest.mark.parametrize("token", ["inf", "nan", "not-a-number"])
def test_cli_csv_rejects_non_finite_and_non_numeric_cells(tmp_path: Path, token: str) -> None:
    from cli.main import _read_xy_csv

    path = tmp_path / "invalid.csv"
    path.write_text(f"x;y\n1;{token}\n2;3\n", encoding="utf-8")

    with pytest.raises(ValueError) as exc_info:
        _read_xy_csv(path)

    assert "不是有限数值" in str(exc_info.value)
    assert "non-finite or non-numeric" in str(exc_info.value)


@pytest.mark.parametrize(
    ("table", "delimiter"),
    [("value value\n1 2\n", "whitespace"), ("value,value\n1,2\n", "csv")],
)
def test_selected_duplicate_value_header_is_rejected(table: str, delimiter: str) -> None:
    from datalab_core.statistics_table_input import parse_statistics_table, statistics_column_values

    headers, rows = parse_statistics_table(table)
    assert delimiter in {"whitespace", "csv"}

    with pytest.raises(ValueError) as exc_info:
        statistics_column_values(headers, rows, "value")

    assert "重复" in str(exc_info.value)
    assert "more than once" in str(exc_info.value).lower()


def test_unselected_duplicate_header_does_not_block_statistics_selection() -> None:
    from datalab_core.statistics_table_input import validate_statistics_columns

    assert validate_statistics_columns(("value",), ("value", "unused", "unused")) == ("value",)


@pytest.mark.parametrize("selected", ["group", "sigma"])
def test_grouped_statistics_rejects_selected_duplicate_group_or_sigma(selected: str) -> None:
    from datalab_core.statistics_workflow_requests import GroupedStatisticsOptions, build_grouped_statistics_request

    headers = ("value", selected, selected)
    options = GroupedStatisticsOptions(
        group_column="group" if selected == "group" else "unused",
        sigma_column="sigma" if selected == "sigma" else None,
    )

    with pytest.raises(ValueError, match="重复"):
        build_grouped_statistics_request(headers=headers, rows=(("1", "a", "b"),), value_columns=("value",), options=options)


@pytest.mark.parametrize("selected", ["time", "sigma"])
def test_time_series_rejects_selected_duplicate_time_or_sigma(selected: str) -> None:
    from datalab_core.statistics_workflow_requests import TimeSeriesStatisticsOptions, build_time_series_statistics_requests

    headers = ("value", selected, selected)
    options = TimeSeriesStatisticsOptions(
        time_column="time" if selected == "time" else "",
        sigma_columns=("sigma",) if selected == "sigma" else (),
    )

    with pytest.raises(ValueError, match="重复"):
        build_time_series_statistics_requests(headers=headers, rows=(("1", "2", "3"),), value_columns=("value",), options=options)


def test_hypothesis_statistics_rejects_selected_duplicate_expected_column() -> None:
    from datalab_core.statistics_workflow_requests import HypothesisStatisticsOptions, build_hypothesis_statistics_request

    options = HypothesisStatisticsOptions(value_column="value", test_kind="chi_square_gof", second_column="expected")

    with pytest.raises(ValueError, match="重复"):
        build_hypothesis_statistics_request(
            headers=("value", "expected", "expected"),
            rows=(("2", "1", "1"),),
            options=options,
        )


@pytest.mark.parametrize(
    ("headers", "value_col", "sigma_col"),
    [
        (("value", "value"), "value", None),
        (("value", "sigma", "sigma"), "value", "sigma"),
    ],
)
def test_standard_statistics_reject_selected_duplicate_headers(headers, value_col, sigma_col) -> None:
    from datalab_core.statistics import build_statistics_requests

    with pytest.raises(ValueError, match="重复"):
        build_statistics_requests(
            headers=headers,
            rows=(("1", "2", "3"),),
            value_col=value_col,
            sigma_col=sigma_col,
        )


def test_power_law_domain_error_skips_only_its_row(monkeypatch: pytest.MonkeyPatch) -> None:
    import shared.extrapolation_engine as engine
    from extrapolation_methods.power_law import PowerLawConfig, PowerLawDomainError
    from shared.extrapolation_engine import ExtrapolationOptions, process_extrapolation_rows

    actual = engine.extrapolate_power_law

    def one_bad_row(config, energies):
        if energies[0] == 1:
            raise PowerLawDomainError("幂律定义域错误 / power-law domain error")
        return actual(config, energies)

    monkeypatch.setattr(engine, "extrapolate_power_law", one_bad_row)
    warnings: list[str] = []
    options = ExtrapolationOptions(
        method="power_law",
        power_law_config=PowerLawConfig(x_values=("1", "2", "3"), precision=30, exponent_override=2),
        mp_precision=30,
        warnings=warnings,
    )

    rows, results = process_extrapolation_rows(
        ("E1", "E2", "E3"), ((1, 0, -1), (2, 1, 0)), options=options
    )

    assert rows == [(mp.mpf(2), mp.mpf(1), mp.mpf(0))]
    assert len(results) == 1
    assert len(warnings) == 1 and " / " in warnings[0] and "skipped" in warnings[0]


def test_nested_power_law_precision_above_core_max_is_rejected_bilingually() -> None:
    from datalab_core.extrapolation import _power_law_config_from_payload
    from shared.precision import MAX_MPMATH_DPS

    with pytest.raises(ValueError) as exc_info:
        _power_law_config_from_payload(
            {"x_values": ("1", "2", "3"), "precision": MAX_MPMATH_DPS + 1},
            30,
        )

    assert "精度" in str(exc_info.value)
    assert "precision" in str(exc_info.value).lower()


def test_narrow_root_bounds_reject_materially_outside_candidate() -> None:
    from root_solving.bounds import validate_candidate_bounds
    from root_solving.models import RootUnknown

    with pytest.raises(ValueError) as exc_info:
        validate_candidate_bounds(
            (RootUnknown("x", lower="0", upper="1e-20"),),
            (mp.mpf("-1e-15"),),
            "scalar",
            16,
        )

    assert " / " in str(exc_info.value)


def test_narrow_root_bounds_allow_roundoff_scale_outside_candidate() -> None:
    from root_solving.bounds import validate_candidate_bounds
    from root_solving.models import RootUnknown

    validate_candidate_bounds(
        (RootUnknown("x", lower="0", upper="1e-20"),),
        (mp.mpf("-1e-34"),),
        "scalar",
        16,
    )


def test_anderson_scalar_solver_rejects_scale_induced_false_convergence() -> None:
    from root_solving.models import RootProblem, RootUnknown
    from root_solving.solver import solve_root_problem

    result = solve_root_problem(
        RootProblem(
            equations=("1e-100*(x^2-2)",),
            unknowns=(RootUnknown("x", lower="1", upper="2"),),
            mode="scalar",
            precision=80,
        )
    )

    with mp.workdps(80):
        assert abs(result.roots[0].value - mp.sqrt(2)) < mp.mpf("1e-70")


def test_anderson_scan_does_not_accept_scale_induced_false_root() -> None:
    from root_solving.models import RootProblem, RootScanConfig, RootUnknown
    from root_solving.solver import solve_root_problem

    result = solve_root_problem(
        RootProblem(
            equations=("1e-100*(x^2-2)",),
            unknowns=(RootUnknown("x", lower="1", upper="2"),),
            mode="scan_multiple",
            precision=80,
            scan_config=RootScanConfig(sample_count=2),
        )
    )

    with mp.workdps(80):
        assert result.roots
        assert all(abs(root.value - mp.sqrt(2)) < mp.mpf("1e-70") for root in result.roots)


@pytest.mark.parametrize("mode", ["scalar", "scan_multiple"])
def test_anderson_solver_handles_large_function_scale(mode: str) -> None:
    from root_solving.models import RootProblem, RootScanConfig, RootUnknown
    from root_solving.solver import solve_root_problem

    result = solve_root_problem(
        RootProblem(
            equations=("1e100*(x^2-4)",),
            unknowns=(RootUnknown("x", lower="1", upper="3"),),
            mode=mode,
            precision=80,
            scan_config=RootScanConfig(sample_count=3),
        )
    )

    with mp.workdps(80):
        assert result.roots
        assert all(abs(root.value - 2) < mp.mpf("1e-70") for root in result.roots)


def test_weighted_sample_variance_is_stable_for_extreme_weight_ratio() -> None:
    from datalab_core.statistics_compute import compute_statistics

    with mp.workdps(15):
        actual = compute_statistics(
            (mp.mpf(0), mp.mpf(1)),
            (mp.power(2, -64), mp.mpf(1)),
            "weighted",
            use_sample=True,
            use_weighted_variance=True,
        )["std"]

    with mp.workdps(100):
        w0 = mp.power(2, 128)
        w1 = mp.mpf(1)
        total = mp.fsum((w0, w1))
        mean = w1 / total
        numerator = mp.fsum((w0 * mean**2, w1 * (1 - mean) ** 2))
        dof = mp.fsum((w0 * (w1 / total), w1 * (w0 / total)))
        reference = mp.sqrt(numerator / dof)
        assert mp.almosteq(actual, reference, rel_eps=mp.mpf("1e-14"), abs_eps=mp.mpf("1e-14"))


def test_dcolumn_cell_with_nonfinite_uncertainty_uses_math_exponent_for_large_value() -> None:
    from datalab_latex.latex_tables_error_propagation import _uncertain_value_cell

    cell = _uncertain_value_cell(
        mp.mpf("1e100"),
        mp.inf,
        use_dcolumn=True,
        latex_input_decimals=None,
        is_input=False,
        latex_group_size=3,
        uncertainty_digits=None,
    )

    assert r"\times 10^{100}" in cell
    assert r"[\text{+100}]" not in cell
