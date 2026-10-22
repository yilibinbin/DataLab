"""Public MC calls must obey the same hard budgets as batch entry points."""
import pytest
from mpmath import mp

from shared.error_propagation_engine import error_propagation
from shared.precision import MAX_MC_SAMPLES, MAX_MC_WORK


@pytest.mark.parametrize("sigma", ["0", "1"])
def test_public_mc_rejects_sample_limit_before_evaluation(monkeypatch, sigma):
    from shared import error_propagation_engine as engine

    def unexpected(*args, **kwargs):
        pytest.fail("over-budget public MC reached formula evaluation")

    monkeypatch.setattr(engine, "_evaluate_formula", unexpected)
    with pytest.raises(ValueError, match="sample count must not exceed") as caught:
        error_propagation("x", ["x"], [mp.mpf(1)], [mp.mpf(sigma)], method="mc", mc_samples=MAX_MC_SAMPLES + 1)
    assert "样本数不能超过" in str(caught.value)


def test_public_mc_rejects_single_row_work_limit_before_evaluation(monkeypatch):
    from shared import error_propagation_engine as engine

    def unexpected(*args, **kwargs):
        pytest.fail("over-budget public MC reached formula evaluation")

    monkeypatch.setattr(engine, "_evaluate_formula", unexpected)
    count = MAX_MC_WORK // MAX_MC_SAMPLES + 1
    names = [f"x{i}" for i in range(count)]
    with pytest.raises(ValueError, match="work exceeds the limit"):
        error_propagation("+".join(names), names, [mp.mpf(1)] * count, [mp.mpf(0)] * count,
                          method="mc", mc_samples=MAX_MC_SAMPLES)


@pytest.mark.parametrize("entry", ["uncertainty", "error_recipe", "root_recipe"])
def test_budget_messages_chinese_slot_is_chinese(entry):
    from datalab_core.recipes import normalize_recipe, _normalize_root_uncertainty_options
    from datalab_core.uncertainty import normalize_uncertainty_propagation_config
    from shared.bilingual import split_dual
    from shared.compute_budget import ComputeBudgetError

    with pytest.raises(ComputeBudgetError) as caught:
        if entry == "uncertainty":
            normalize_uncertainty_propagation_config(method="mc", order=1, mc_samples=MAX_MC_SAMPLES + 1, mc_seed=None)
        elif entry == "error_recipe":
            normalize_recipe({
                "schema": "datalab.recipe.v1", "schema_version": 1, "id": "bounded",
                "title": {"en": "Bounded"}, "family": "error", "workflow_mode": "error.standard",
                "inputs": {"data": {"required_columns": [{"id": "x", "role": "value", "type": "number"}]}},
                "configuration": {"error": {"formula": "x", "method": "monte_carlo", "mc_samples": MAX_MC_SAMPLES + 1}},
            })
        else:
            _normalize_root_uncertainty_options({"monte_carlo_samples": MAX_MC_SAMPLES + 1})
    zh, en = split_dual(str(caught.value))
    assert "不能超过" in zh
    assert "must not exceed" in en
    assert str(MAX_MC_SAMPLES + 1) in zh and str(MAX_MC_SAMPLES + 1) in en
