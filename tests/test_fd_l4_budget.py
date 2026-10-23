from __future__ import annotations

import time

import pytest
from mpmath import mp

from datalab_core.jobs import JobOptions
from datalab_core.recipes import RecipeValidationError, normalize_recipe
from datalab_core.uncertainty import normalize_uncertainty_propagation_config
from shared.error_propagation_engine import apply_formula_to_data
from shared.precision import MAX_MC_SAMPLES, MAX_MC_WORK, MAX_MPMATH_DPS
from shared.uncertainty import UncertainValue


def test_core_precision_above_hard_limit_is_rejected_bilingually() -> None:
    with pytest.raises(ValueError, match="Precision must not exceed") as exc_info:
        JobOptions(precision_digits=MAX_MPMATH_DPS + 1)
    assert "精度不能超过" in str(exc_info.value)


def test_core_monte_carlo_sample_limit_is_rejected() -> None:
    with pytest.raises(ValueError, match="sample count must not exceed"):
        normalize_uncertainty_propagation_config(
            method="monte_carlo", order=1, mc_samples=MAX_MC_SAMPLES + 1, mc_seed=None
        )


def test_core_monte_carlo_work_limit_is_rejected_before_sampling() -> None:
    rows = [[UncertainValue("1", "0"), UncertainValue("2", "0")] for _ in range(51)]
    with pytest.raises(ValueError, match="work exceeds the limit"):
        apply_formula_to_data(
            ["x", "y"], rows, {}, "x + y", propagation_method="monte_carlo",
            mc_samples=MAX_MC_SAMPLES,
        )
    assert MAX_MC_WORK == 100_000_000


def test_zero_sigma_max_samples_does_not_materialize_sample_list() -> None:
    import tracemalloc

    tracemalloc.start()
    with mp.workdps(30):
        result = apply_formula_to_data(
            ["x"], [[UncertainValue("2", "0")]], {}, "x",
            propagation_method="monte_carlo", mc_samples=MAX_MC_SAMPLES,
            collect_monte_carlo_distribution=True,
        )
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert result[0].value == 2
    assert result[0].uncertainty == 0
    assert peak < 2_000_000


def test_recipe_rejects_monte_carlo_sample_limit() -> None:
    recipe = {
        "schema": "datalab.recipe.v1", "schema_version": 1, "id": "bounded",
        "title": {"en": "Bounded"}, "family": "error", "workflow_mode": "error.standard",
        "inputs": {"data": {"required_columns": [{"id": "x", "role": "value", "type": "number"}]}},
        "configuration": {"error": {"formula": "x", "method": "monte_carlo", "mc_samples": MAX_MC_SAMPLES + 1}},
    }
    with pytest.raises(RecipeValidationError, match="must not exceed"):
        normalize_recipe(recipe)


def test_web_limits_are_configurable_and_clamped(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_web.logic.common import web_limits

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", "123")
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_SAMPLES", "456")
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "789")
    assert web_limits() == (123, 456, 789)
    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", str(MAX_MPMATH_DPS + 1))
    assert web_limits()[0] == MAX_MPMATH_DPS


def test_web_limit_validation_does_not_wait_for_mpmath_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_web.logic.common import validate_web_form_limits
    from app_web.security import _mpmath_lock

    form = {"precision": str(2001)}
    monkeypatch.delenv("DATALAB_WEB_MAX_DPS", raising=False)
    acquired = _mpmath_lock.acquire(timeout=1)
    assert acquired
    try:
        start = time.monotonic()
        with pytest.raises(ValueError, match="Precision must not exceed"):
            validate_web_form_limits(form, precision_field="precision")
        assert time.monotonic() - start < 0.2
    finally:
        _mpmath_lock.release()


def test_web_mc_work_limit_uses_effective_default_sample_count(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_web.logic.common import validate_web_form_limits

    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "10000")
    form = {"method": "monte_carlo"}
    data = "x y\n1 2\n3 4\n5 6"
    with pytest.raises(ValueError, match="work exceeds the limit"):
        validate_web_form_limits(
            form,
            precision_field="precision",
            mc_field="samples",
            mc_data_text=data,
            mc_default_samples=5000,
            mc_work_enabled=True,
        )


def test_web_mc_work_limit_recognizes_core_method_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    from app_web.logic.common import is_monte_carlo_method, validate_web_form_limits

    monkeypatch.delenv("DATALAB_WEB_MAX_MC_WORK", raising=False)
    form = {"method": "mc", "samples": "200000"}
    data = "x\n" + "\n".join(f"{index}(1)" for index in range(101))
    assert is_monte_carlo_method(form["method"])
    with pytest.raises(ValueError, match="work exceeds the limit"):
        validate_web_form_limits(
            form,
            precision_field="precision",
            mc_field="samples",
            mc_data_text=data,
            mc_default_samples=5000,
            mc_work_enabled=is_monte_carlo_method(form["method"]),
        )


@pytest.mark.parametrize(
    ("path", "form", "expected"),
    [
        ("/", {"data_text": "A B C\n1 2 3", "mp_precision": "2001"}, "Precision must not exceed 2000"),
        ("/error", {"uncert_data_text": "A B\n1 2\n3 4", "error_formula": "A+B", "error_mp_precision": "2001"}, "Precision must not exceed 2000"),
        ("/fit", {"fit_data_text": "x y\n1 2\n2 4", "fit_mp_precision": "2001"}, "Precision must not exceed 2000"),
        ("/stats", {"stats_data_text": "A\n1\n2", "stats_mp_precision": "2001"}, "Precision must not exceed 2000"),
        ("/roots", {"root_equations": "x**2-2", "root_unknowns": "x=1", "root_mp_precision": "2001"}, "Precision must not exceed 2000"),
        ("/error", {"uncert_data_text": "A\n1(1)\n2(1)", "error_formula": "A", "error_propagation_method": "monte_carlo", "error_mp_precision": "50", "error_mc_samples": "200001"}, "sample count must not exceed 200000"),
    ],
)
def test_web_forms_render_bilingual_limit_errors_before_compute(
    monkeypatch: pytest.MonkeyPatch, path: str, form: dict[str, str], expected: str
) -> None:
    from app_web.server import create_app
    from app_web.security import generate_csrf_token

    monkeypatch.delenv("DATALAB_WEB_MAX_DPS", raising=False)
    monkeypatch.delenv("DATALAB_WEB_MAX_MC_SAMPLES", raising=False)
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    response = client.post(path, data={**form, "csrf_token": token})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert expected in body
    assert ("不能超过" in body) or ("must not exceed" in body)
