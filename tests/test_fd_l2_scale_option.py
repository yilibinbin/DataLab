"""L2-1: the "scale parameter errors by sqrt(chi^2_red)" option flows through every layer.

Request model -> core run_fitting / comparison -> fit result metadata, plus the
recipe and workspace persistence of the option. Uses the noisy line
y = (1.1, 2.9, 5.2, 6.8) at x = 0..3 with sigma = 0.1 (chi^2 = 8.2, dof = 2):
absolute errors are sqrt(0.007) / sqrt(0.002), scaled ones sqrt(0.0287) / sqrt(0.0082).
"""

from __future__ import annotations

import mpmath as mp
import pytest

from shared.precision import precision_guard

HEADERS = ("x", "y")
ROWS = (("0", "1.1"), ("1", "2.9"), ("2", "5.2"), ("3", "6.8"))
SIGMA_ROWS = tuple((None, "0.1") for _ in ROWS)
WEIGHTS = ("100", "100", "100", "100")
REL = mp.mpf("1e-25")


def _close(actual: object, expected: object) -> bool:
    return bool(mp.almosteq(mp.mpf(actual), mp.mpf(expected), rel_eps=REL, abs_eps=REL))


def _request(model_type: str = "polynomial", **kwargs: object):
    from datalab_core.fitting import build_fitting_request

    base: dict[str, object] = {
        "model_type": model_type,
        "headers": HEADERS,
        "data_rows": ROWS,
        "sigma_rows": SIGMA_ROWS,
        "variable_map": {"x": "x"},
        "target_column": "y",
        "poly_degree": 1,
        "weighted": True,
        "weights": WEIGHTS,
        "precision_digits": 50,
    }
    if model_type == "custom":
        base.update(
            model_expr="b0 + b1*x",
            parameter_config={"b0": {"initial": "0.5"}, "b1": {"initial": "1.5"}},
            parameter_names=("b0", "b1"),
        )
    base.update(kwargs)
    return build_fitting_request(**base)


def _run(request):
    from datalab_core.fitting import fitting_payload_to_fit_result, run_fitting
    from datalab_core.results import ResultStatus

    envelope = run_fitting(request)
    assert envelope.status is ResultStatus.SUCCEEDED
    return fitting_payload_to_fit_result(envelope.payload["fit_result"])


def test_request_builder_records_scale_option_with_safe_default() -> None:
    assert _request().inputs["scale_errors_by_reduced_chi2"] is False
    assert _request(scale_errors_by_reduced_chi2=True).inputs["scale_errors_by_reduced_chi2"] is True
    with pytest.raises(TypeError, match="scale_errors_by_reduced_chi2"):
        _request(scale_errors_by_reduced_chi2="yes")


@pytest.mark.parametrize("model_type", ["polynomial", "custom"])
def test_core_run_fitting_honours_scale_option(model_type: str) -> None:
    with precision_guard(50):
        absolute = _run(_request(model_type))
        scaled = _run(_request(model_type, scale_errors_by_reduced_chi2=True))

        assert absolute.details["error_scaling"] == "absolute_sigma"
        assert _close(absolute.param_errors_stat["b0"], mp.sqrt(mp.mpf("0.007")))
        assert _close(absolute.param_errors_stat["b1"], mp.sqrt(mp.mpf("0.002")))
        assert scaled.details["error_scaling"] == "reduced_chi2"
        assert _close(scaled.param_errors_stat["b0"], mp.sqrt(mp.mpf("0.0287")))
        assert _close(scaled.param_errors_stat["b1"], mp.sqrt(mp.mpf("0.0082")))


def test_legacy_request_without_scale_field_defaults_to_absolute_sigma() -> None:
    from datalab_core.jobs import ComputeJobRequest

    request = _request(scale_errors_by_reduced_chi2=True)
    legacy_inputs = dict(request.inputs)
    legacy_inputs.pop("scale_errors_by_reduced_chi2")
    legacy = ComputeJobRequest(
        mode=request.mode,
        inputs=legacy_inputs,
        options=request.options,
        request_id=request.request_id,
    )
    with precision_guard(50):
        result = _run(legacy)
    assert result.details["error_scaling"] == "absolute_sigma"


@pytest.mark.parametrize("scale", [False, True])
def test_core_fitting_comparison_uses_one_convention_for_all_candidates(scale: bool) -> None:
    from datalab_core.fitting_comparison import (
        build_fitting_comparison_request,
        fitting_comparison_payload_to_fit_results,
        run_fitting_comparison,
    )

    request = build_fitting_comparison_request(
        headers=HEADERS,
        data_rows=ROWS,
        sigma_rows=SIGMA_ROWS,
        variable_map={"x": "x"},
        target_column="y",
        candidates=(
            {"candidate_id": "linear", "label": "Linear", "model_type": "polynomial", "poly_degree": 1},
            {"candidate_id": "quadratic", "label": "Quadratic", "model_type": "polynomial", "poly_degree": 2},
        ),
        weighted=True,
        weights=WEIGHTS,
        precision_digits=50,
        scale_errors_by_reduced_chi2=scale,
    )
    assert request.inputs["scale_errors_by_reduced_chi2"] is scale
    with precision_guard(50):
        envelope = run_fitting_comparison(request)
        results = fitting_comparison_payload_to_fit_results(envelope.payload)

        expected = "reduced_chi2" if scale else "absolute_sigma"
        assert {result.details["error_scaling"] for result in results.values()} == {expected}
        linear = results["linear"]
        if scale:
            assert _close(linear.aic, 4 + 4 * mp.log(linear.chi2 / 4))
            assert _close(linear.param_errors_stat["b0"], mp.sqrt(mp.mpf("0.0287")))
        else:
            assert _close(linear.aic, linear.chi2 + 4)
            assert _close(linear.param_errors_stat["b0"], mp.sqrt(mp.mpf("0.007")))
