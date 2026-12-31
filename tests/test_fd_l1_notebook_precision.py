"""L1-3 (P1-14): Jupyter notebook export must not round data or parameters.

``build_notebook`` used to coerce xs/ys to ``float``, print parameters with
``.12g`` / ``.6g`` and replay the fit under a hard-coded ``precision_guard(50)``.
"""

from __future__ import annotations

from typing import Any

import pytest
from mpmath import mp

from shared.precision import precision_guard

_XS = ["1", "2", "3", "4", "5"]
_YS = [
    "3.14159265358979323846264338327950288419716939937510582097494459230781",
    "5.00000000000000000000000000000000000000000000000000000000000000000017",
    "7.27182818284590452353602874713526624977572470936999595749669676277240",
    "9.14142135623730950488016887242096980785696718753769480731766797379907",
    "10.99999999999999999999999999999999999999999999999999999999999999999993",
]
_PRECISION = 80


def _code_sources(notebook: dict[str, Any]) -> list[str]:
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


def _markdown_source(notebook: dict[str, Any]) -> str:
    return "".join("".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "markdown")


def _reference_fit() -> Any:
    from fitting.auto_models import AUTO_MODEL_MAP, fit_linear_model

    with precision_guard(_PRECISION):
        return fit_linear_model(
            AUTO_MODEL_MAP["M1"],
            [mp.mpf(value) for value in _XS],
            [mp.mpf(value) for value in _YS],
            precision=_PRECISION,
        )


def test_notebook_keeps_high_precision_literals_and_replays_the_fit() -> None:
    from datalab_latex.notebook_export import build_notebook

    reference = _reference_fit()
    notebook = build_notebook(
        title="High-precision fit",
        xs=_XS,
        ys=_YS,
        model_label="linear",
        params=reference.params,
        include_plot=True,
        precision=_PRECISION,
    )
    fit_source, plot_source = _code_sources(notebook)

    for literal in [*_XS, *_YS]:
        assert f'mp.mpf("{literal}")' in fit_source
        assert repr(literal) in plot_source
    expected_param_text = {name: mp.nstr(value, _PRECISION) for name, value in reference.params.items()}
    for text in expected_param_text.values():
        assert len(text.replace("-", "").replace(".", "").split("e")[0].lstrip("0")) >= 60, text
        assert f'mp.mpf("{text}")' in fit_source
        assert text in _markdown_source(notebook)
    assert f"PRECISION = {_PRECISION}" in fit_source
    assert "precision_guard(50)" not in fit_source

    namespace: dict[str, Any] = {}
    exec(compile(fit_source, "<notebook>", "exec"), namespace)

    with precision_guard(_PRECISION):
        tolerance = mp.mpf(10) ** (5 - _PRECISION)
        for name, value in reference.params.items():
            assert mp.almosteq(namespace["expected_params"][name], value, rel_eps=tolerance), name
            assert mp.almosteq(namespace["result"].params[name], value, rel_eps=tolerance), name

    try:
        import nbformat
    except ImportError:
        nbformat = None
    if nbformat is not None:
        nbformat.validate(notebook)


def test_notebook_defaults_to_the_export_time_working_precision() -> None:
    from datalab_latex.notebook_export import build_notebook

    with precision_guard(70):
        notebook = build_notebook(
            title="Ambient precision",
            xs=_XS,
            ys=_YS,
            model_label="linear",
            params={"b0": mp.mpf(1) / 3, "b1": mp.mpf(2)},
        )
    (fit_source,) = _code_sources(notebook)

    assert "PRECISION = 70" in fit_source
    with precision_guard(70):
        assert f'mp.mpf("{mp.nstr(mp.mpf(1) / 3, 70)}")' in fit_source


@pytest.mark.parametrize(
    "bad_value",
    ['1") or __import__("os").system("echo pwned") or ("', "1,5", "abc", True],
    ids=["code-injection", "locale-comma", "non-numeric", "bool"],
)
def test_notebook_rejects_values_that_are_not_numeric_literals(bad_value: object) -> None:
    from datalab_latex.notebook_export import build_notebook

    with pytest.raises(ValueError):
        build_notebook(
            title="Bad",
            xs=["1", "2"],
            ys=["1", bad_value],
            model_label="linear",
            params={"b0": "0", "b1": "1"},
        )
