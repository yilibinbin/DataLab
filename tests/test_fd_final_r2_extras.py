"""Final review round 2: findings from the stand-in re-review of the round-1 web limits."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("flask")

ROOT = Path(__file__).resolve().parents[1]
GROUP_FIELDS = ("latex_group_size", "error_latex_group_size", "fit_latex_group_size", "stats_latex_group_size")


@pytest.mark.parametrize("field", GROUP_FIELDS)
def test_latex_group_size_accepts_the_ui_range(field: str) -> None:
    from app_web.logic.common import validate_web_form_limits
    from shared.compute_budget import ComputeBudgetError

    for value in ("0", "7", "12"):
        validate_web_form_limits({field: value}, precision_field="mp_precision")
    with pytest.raises(ComputeBudgetError):
        validate_web_form_limits({field: "13"}, precision_field="mp_precision")


def test_template_group_size_maximum_matches_the_validator() -> None:
    from app_web.logic.common import WEB_LATEX_GROUP_SIZE_MAX

    maxima = set()
    for template in ("index.html", "error.html", "fit.html", "stats.html"):
        html = (ROOT / "app_web/templates" / template).read_text(encoding="utf-8")
        for tag in re.findall(r"<input[^>]*name=\"[a-z_]*latex_group_size\"[^>]*>", html):
            maxima.add(int(re.search(r'max="(\d+)"', tag).group(1)))
    assert maxima == {WEB_LATEX_GROUP_SIZE_MAX}


@pytest.mark.parametrize("field", ["fit_latex_precision", "stats_digits", "root_display_digits", "result_digits"])
def test_zero_display_digits_keep_their_default_meaning(field: str) -> None:
    from app_web.logic.common import validate_web_form_limits

    validate_web_form_limits({field: "0"}, precision_field="mp_precision")


def test_limit_error_names_the_field_for_people() -> None:
    from app_web.logic.common import validate_web_form_limits
    from shared.compute_budget import ComputeBudgetError

    with pytest.raises(ComputeBudgetError) as exc_info:
        validate_web_form_limits({"fit_latex_group_size": "13"}, precision_field="fit_mp_precision")
    message = str(exc_info.value)
    assert "fit_latex_group_size" not in message
    assert "LaTeX" in message and " / " in message


def test_root_monte_carlo_work_counts_unknowns_like_the_core() -> None:
    from app_web.blueprints.page_execution import prepare_page
    from app_web.server import create_app
    from shared.compute_budget import ComputeBudgetError

    app = create_app()
    app.config["TESTING"] = True
    overdetermined = {
        "root_equations": "x-1\ny-1\nx-y",
        "root_unknowns": "x=1\ny=1",
        "root_mode": "system",
        "root_uncertainty_method": "monte_carlo",
    }
    with app.test_request_context("/roots", method="POST", data={**overdetermined, "root_mc_samples": "20000"}):
        assert prepare_page("roots").error is None  # core work: 20000 samples x 2 roots
    with app.test_request_context("/roots", method="POST", data={**overdetermined, "root_mc_samples": "25001"}):
        assert isinstance(prepare_page("roots").error, ComputeBudgetError)


def test_resubmit_does_not_use_a_shadowable_form_submit() -> None:
    source = (ROOT / "app_web/static/js/stream-submit.js").read_text(encoding="utf-8")
    assert re.search(r"\bform\.submit\(\)", source) is None


def test_manifest_hashing_uses_a_provisioned_python_on_every_runner() -> None:
    import yaml

    workflow = yaml.safe_load((ROOT / ".github/workflows/update-manifest.yml").read_text(encoding="utf-8"))
    verify = next(job for name, job in workflow["jobs"].items() if name != "generate")
    names = [step.get("name", "") for step in verify["steps"]]
    setup = next(i for i, step in enumerate(verify["steps"]) if "setup-python" in str(step.get("uses", "")))
    record = names.index("Record verified SHA-256")
    assert setup < record
    assert "python3" not in verify["steps"][record]["run"]
