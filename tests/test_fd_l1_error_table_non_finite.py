"""L1-7 (S13): the error-propagation LaTeX table must survive inf / NaN cells.

Non-finite values used to reach ``_split_mantissa_exponent`` →
``int(mp.floor(...))`` and abort the whole export with
``ValueError: cannot convert inf or nan to int``.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from mpmath import mp

from shared.uncertainty import UncertainValue

_INF = r"\multicolumn{1}{c}{$\infty$}"
_NEG_INF = r"\multicolumn{1}{c}{$-\infty$}"
_NAN = r"\multicolumn{1}{c}{NaN}"


def _generate(tmp_path: Path, *, use_dcolumn: bool) -> str:
    from datalab_latex.latex_tables_error_propagation import generate_error_propagation_table

    headers = ["x", "y"]
    parsed_data = [
        [UncertainValue(mp.inf, "0"), UncertainValue("1.5", "0.1")],
        [UncertainValue("2", "0.1"), UncertainValue(mp.nan, "0")],
        [UncertainValue(-mp.inf, "0"), UncertainValue("3", "0.2")],
        [UncertainValue("4", "0.1"), UncertainValue("5", "0.3")],
        [UncertainValue("6", "0.1"), UncertainValue("7", "0.3")],
    ]
    results = [
        UncertainValue(mp.inf, "0.1"),
        UncertainValue(-mp.inf, "0"),
        UncertainValue(mp.nan, "0"),
        UncertainValue("20", mp.inf),
        UncertainValue("42", mp.nan),
    ]
    out = tmp_path / ("dcolumn.tex" if use_dcolumn else "siunitx.tex")
    generate_error_propagation_table(
        headers,
        parsed_data,
        results,
        {},
        "x*y",
        str(out),
        use_dcolumn=use_dcolumn,
        precision=6,
    )
    return out.read_text(encoding="utf-8")


def _data_rows(tex: str) -> list[list[str]]:
    rows = []
    for line in tex.splitlines():
        stripped = line.strip()
        if stripped.endswith("\\\\") and re.match(r"^\d+ &", stripped):
            rows.append([cell.strip() for cell in stripped[:-2].split(" & ")])
    return rows


@pytest.mark.parametrize("use_dcolumn", [False, True], ids=["siunitx", "dcolumn"])
def test_non_finite_inputs_and_results_render_as_placeholder_cells(tmp_path: Path, use_dcolumn: bool) -> None:
    from datalab_latex.latex_formatting import format_value_for_latex_file

    rows = _data_rows(_generate(tmp_path, use_dcolumn=use_dcolumn))

    assert len(rows) == 5
    assert rows[0][1] == _INF and rows[0][3] == _INF
    assert rows[1][2] == _NAN and rows[1][3] == _NEG_INF
    assert rows[2][1] == _NEG_INF and rows[2][3] == _NAN

    def _bare(value: str) -> str:
        return format_value_for_latex_file(
            mp.mpf(value), None, use_dcolumn=use_dcolumn, latex_input_decimals=6, is_input=False
        )

    if use_dcolumn:
        assert r"\times 10^{1} \pm \infty$}" in rows[3][3]
    else:
        assert rows[3][3] == rf"\multicolumn{{1}}{{c}}{{${_bare('20')} \pm \infty$}}"
    if use_dcolumn:
        assert r"\times 10^{1} \pm \text{NaN}$}" in rows[4][3]
    else:
        assert rows[4][3] == rf"\multicolumn{{1}}{{c}}{{${_bare('42')} \pm \text{{NaN}}$}}"
    for finite_cell in (rows[3][1], rows[3][2], rows[4][1], rows[4][2], rows[0][2]):
        assert not finite_cell.startswith(r"\multicolumn"), finite_cell


def test_placeholders_do_not_inflate_the_dcolumn_width(tmp_path: Path) -> None:
    tex = _generate(tmp_path, use_dcolumn=True)

    integer_widths = [int(width) for width in re.findall(r"d\{(\d+)\.\d+\}", tex)]
    assert integer_widths and max(integer_widths) <= 4, integer_widths


def _tex_engine() -> str | None:
    for engine in ("pdflatex", "xelatex", "lualatex"):
        if shutil.which(engine):
            return engine
    return None


@pytest.mark.parametrize("use_dcolumn", [False, True], ids=["siunitx", "dcolumn"])
def test_non_finite_table_compiles(tmp_path: Path, use_dcolumn: bool) -> None:
    engine = _tex_engine()
    if engine is None:
        pytest.skip("No TeX engine found (pdflatex/xelatex/lualatex).")
    from app_web.latex_security import compile_latex_safe

    warnings: list[str] = []
    pdf = compile_latex_safe(_generate(tmp_path, use_dcolumn=use_dcolumn), engine, warnings, "non-finite")

    assert pdf is not None and pdf.startswith(b"%PDF"), warnings
