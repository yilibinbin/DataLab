"""L1-1 (P0-2): the CLI batch runner must not round data or results to binary64.

``datalab batch`` used to ``float()`` every CSV cell before entering the job's
``precision_guard`` and ``float()`` every fitted parameter/error on the way out,
so two inputs differing at the 19th significant digit produced byte-identical
results.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from mpmath import mp

from cli.batch_config import BatchJob
from shared.precision import precision_guard

_Y_A = [
    "1.0000000000000000001",
    "2.0000000000000000003",
    "3.0000000000000000001",
    "4.0000000000000000007",
]
# Identical to ``_Y_A`` except for the 19th significant digit of the first value.
_Y_B = ["1.0000000000000000002", *_Y_A[1:]]


def _write_xy_csv(path: Path, ys: list[str], xs: list[str] | None = None) -> Path:
    xs = xs or [str(index) for index in range(1, len(ys) + 1)]
    rows = ["x,y", *(f"{x},{y}" for x, y in zip(xs, ys))]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _fit_job(data_path: Path, out_dir: Path, *, name: str = "hp-fit", precision: int = 80) -> BatchJob:
    return BatchJob(
        name=name,
        operation="fit",
        data_path=data_path,
        output_dir=out_dir,
        model="linear",
        precision=precision,
    )


def test_read_xy_csv_keeps_digits_beyond_binary64(tmp_path: Path) -> None:
    from cli.main import _read_xy_csv

    _, ys_a = _read_xy_csv(_write_xy_csv(tmp_path / "a.csv", _Y_A))
    _, ys_b = _read_xy_csv(_write_xy_csv(tmp_path / "b.csv", _Y_B))

    with precision_guard(80):
        assert mp.mpf(ys_a[0]) == mp.mpf("1.0000000000000000001")
        assert mp.mpf(ys_b[0]) == mp.mpf("1.0000000000000000002")
        assert mp.mpf(ys_a[0]) != mp.mpf(ys_b[0])


def test_fit_results_differ_when_inputs_differ_at_19th_digit(tmp_path: Path) -> None:
    from cli.main import _run_fit

    result_a = _run_fit(_fit_job(_write_xy_csv(tmp_path / "a.csv", _Y_A), tmp_path))
    result_b = _run_fit(_fit_job(_write_xy_csv(tmp_path / "b.csv", _Y_B), tmp_path))

    assert result_a["params"] != result_b["params"]


def test_fit_json_writes_params_and_errors_as_full_precision_decimal_strings(tmp_path: Path) -> None:
    from cli.main import run_batch_file
    from fitting import build_polynomial_definition
    from fitting.auto_models import fit_linear_model

    data = _write_xy_csv(tmp_path / "noisy.csv", _Y_A)
    out_dir = tmp_path / "out"
    config = tmp_path / "batch.yml"
    config.write_text(
        f"""
jobs:
  - name: hp-fit
    operation: fit
    data_path: {data}
    model: linear
    precision: 80
    output_dir: {out_dir}
""",
        encoding="utf-8",
    )

    assert run_batch_file(config) == 0
    payload = json.loads((out_dir / "hp-fit.json").read_text(encoding="utf-8"))

    for key in ("params", "param_errors_stat", "param_errors_sys"):
        assert payload[key], f"{key} missing from CLI fit output"
        for name, value in payload[key].items():
            assert isinstance(value, str), f"{key}[{name}] serialised as {type(value).__name__}: {value!r}"

    with precision_guard(80):
        reference = fit_linear_model(
            build_polynomial_definition(1),
            [mp.mpf(index) for index in range(1, 5)],
            [mp.mpf(value) for value in _Y_A],
            precision=80,
        )
        for name, expected in reference.params.items():
            assert mp.almosteq(mp.mpf(payload["params"][name]), expected, rel_eps=mp.mpf("1e-70")), name
        for name, expected in reference.param_errors_stat.items():
            assert mp.almosteq(
                mp.mpf(payload["param_errors_stat"][name]), expected, rel_eps=mp.mpf("1e-70")
            ), name


def test_calc_limit_reflects_input_digits_beyond_binary64(tmp_path: Path) -> None:
    """Wynn-epsilon is exact on a geometric sequence, so the limit of
    S_n = L + 2**-n must reproduce all of L's digits — binary64 input would
    cap the agreement near 1e-16."""
    from cli.main import _run_calc

    limit_text = "1.234567890123456789012345678901234567890123456789012345678901"
    with precision_guard(80):
        terms = [mp.nstr(mp.mpf(limit_text) + mp.mpf(2) ** -n, 80) for n in range(1, 4)]
    data = _write_xy_csv(tmp_path / "geometric.csv", terms)

    job = BatchJob(name="hp-calc", operation="calc", data_path=data, output_dir=tmp_path, model="", precision=50)
    result = _run_calc(job)

    with precision_guard(80):
        error = mp.fabs(mp.mpf(str(result["limit"])) - mp.mpf(limit_text))
        assert error < mp.mpf("1e-45"), f"limit lost input digits: {result['limit']!r} (|error| = {mp.nstr(error, 5)})"


@pytest.mark.parametrize("bad_cell", ["abc", "inf", "-inf", "nan", "1.2.3"])
def test_read_xy_csv_rejects_non_numeric_or_non_finite_cells_with_bilingual_error(
    tmp_path: Path, bad_cell: str
) -> None:
    from cli.main import _read_xy_csv

    data = tmp_path / "bad.csv"
    data.write_text(f"x,y\n1,1\n2,{bad_cell}\n3,3\n", encoding="utf-8")

    with pytest.raises(ValueError) as excinfo:
        _read_xy_csv(data)

    message = str(excinfo.value)
    assert " / " in message, f"expected bilingual _dual_msg text, got {message!r}"
    assert bad_cell in message


def test_read_xy_csv_accepts_values_outside_binary64_range(tmp_path: Path) -> None:
    from cli.main import _read_xy_csv

    data = tmp_path / "huge.csv"
    data.write_text("x,y\n1,1e400\n2,-2.5e-400\n3,3\n", encoding="utf-8")

    _, ys = _read_xy_csv(data)

    with precision_guard(50):
        assert mp.mpf(ys[0]) == mp.mpf("1e400")
        assert mp.mpf(ys[1]) == mp.mpf("-2.5e-400")


def test_read_xy_csv_skips_blank_spreadsheet_filler_rows(tmp_path: Path) -> None:
    from cli.main import _read_xy_csv

    data = tmp_path / "filler.csv"
    data.write_text("x,y\n1,1.5\n2,2.5\n,\n,\n", encoding="utf-8")

    xs, ys = _read_xy_csv(data)

    assert xs == ["1", "2"]
    assert ys == ["1.5", "2.5"]


def test_read_xy_csv_follows_shared_parser_locale_reading(tmp_path: Path) -> None:
    """Separator interpretation stays with ``shared.parsing``; the CLI only
    keeps the digits. EU decimal commas and US thousands separators both
    normalise to a plain decimal literal."""
    from cli.main import _read_xy_csv

    eu = tmp_path / "eu.csv"
    eu.write_text("x;y\n1;1,0000000000000000001\n2;2,5\n", encoding="utf-8")
    us = tmp_path / "us.tsv"
    us.write_text("x\ty\n1\t1,234.0000000000000000001\n2\t2.5\n", encoding="utf-8")

    assert _read_xy_csv(eu)[1] == ["1.0000000000000000001", "2.5"]
    assert _read_xy_csv(us)[1] == ["1234.0000000000000000001", "2.5"]
