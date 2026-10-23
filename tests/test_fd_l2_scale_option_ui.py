"""L2-1: the "Scale parameter errors by sqrt(chi^2_red)" option in both frontends.

Covers the shared spec/help sources, the web form + help endpoint, the desktop
checkbox (enabled only for weighted fits), job/workspace/recipe persistence and
the report notes that state when errors were rescaled.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import mpmath as mp  # noqa: E402
import pytest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OPTION_KEY = "scale_errors_by_reduced_chi2"
LABEL_ZH = "按 √χ²_red 缩放参数误差"
LABEL_EN = "Scale parameter errors by √χ²_red"
NOISY_DATA = "x y\n0 1.1(1)\n1 2.9(1)\n2 5.2(1)\n3 6.8(1)\n"


def _help_entry(lang: str) -> dict[str, str]:
    specs = json.loads((ROOT / "shared" / "help_specs.json").read_text(encoding="utf-8"))
    return specs["fitting_options"][OPTION_KEY][lang]


# --------------------------------------------------------------- shared sources


def test_scale_option_field_is_declared_in_shared_ui_specs() -> None:
    from shared.ui_specs import DESKTOP_FORM_SECTIONS, FITTING_SCALE_ERRORS_FIELD

    field = FITTING_SCALE_ERRORS_FIELD
    assert field.key == f"fitting.{OPTION_KEY}"
    assert field.widget_kind == "checkbox"
    assert field.default_value is False
    assert field.label.zh == LABEL_ZH
    assert field.label.en == LABEL_EN
    assert "χ²" in field.tooltip.zh and "χ²" in field.tooltip.en
    assert field in DESKTOP_FORM_SECTIONS["fitting"].fields


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_scale_option_help_lives_in_help_specs(lang: str) -> None:
    from shared.ui_specs import get_fitting_option_help

    entry = _help_entry(lang)
    assert entry["title"].strip()
    content = entry["content"]
    # Both conventions and when to use them must be explained.
    assert "(JᵀWJ)⁻¹" in content
    assert "χ²/dof" in content
    assert "σ" in content
    assert get_fitting_option_help(OPTION_KEY, lang) == {"title": entry["title"], "content": entry["content"]}


def test_unknown_fitting_option_help_is_empty() -> None:
    from shared.ui_specs import get_fitting_option_help

    assert get_fitting_option_help("no_such_option", "en") == {"title": "", "content": ""}


# --------------------------------------------------------------------------- web


@pytest.fixture
def client():
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_web_help_api_serves_scale_option_help_from_help_specs(client, lang: str) -> None:
    response = client.get(f"/api/help_specs?lang={lang}")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["fitting_options"][OPTION_KEY] == _help_entry(lang)


class _FormCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, str | None]] = []
        self.i18n_text: dict[str, str] = {}
        self.buttons: list[dict[str, str | None]] = []
        self.scripts: list[str] = []
        self._capture_key: str | None = None
        self._in_inline_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "input":
            self.inputs.append(attributes)
        if tag == "button":
            self.buttons.append(attributes)
        if tag == "script" and "src" not in attributes:
            self._in_inline_script = True
            self.scripts.append("")
        key = attributes.get("data-i18n")
        if key:
            self._capture_key = key
            self.i18n_text.setdefault(key, "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_inline_script = False
        self._capture_key = None

    def handle_data(self, data: str) -> None:
        if self._in_inline_script:
            self.scripts[-1] += data
        if self._capture_key:
            self.i18n_text[self._capture_key] += data


def _render_fit_page(client, form: dict[str, str] | None = None) -> _FormCollector:
    if form is None:
        html = client.get("/fit").get_data(as_text=True)
    else:
        from app_web.security import generate_csrf_token

        token = generate_csrf_token()
        with client.session_transaction() as session:
            session["csrf_token"] = token
        html = client.post("/fit", data={"csrf_token": token, **form}).get_data(as_text=True)
    collector = _FormCollector()
    collector.feed(html)
    return collector


def test_web_fit_form_renders_scale_option_checkbox_and_help_button(client) -> None:
    page = _render_fit_page(client)
    checkbox = [item for item in page.inputs if item.get("name") == "fit_scale_errors"]
    assert len(checkbox) == 1
    assert checkbox[0].get("type") == "checkbox"
    assert checkbox[0].get("checked") is None
    assert page.i18n_text["fit.scaleErrorsCheckbox"].strip() == LABEL_ZH
    help_buttons = [item for item in page.buttons if item.get("data-help-key") == OPTION_KEY]
    assert len(help_buttons) == 1
    assert help_buttons[0].get("data-help-section") == "fitting_options"


def test_web_fit_form_keeps_scale_option_checked_after_submit(client) -> None:
    page = _render_fit_page(
        client,
        {
            "fit_data_text": NOISY_DATA,
            "fit_mode": "polynomial",
            "fit_poly_degree": "1",
            "fit_weighted": "1",
            "fit_scale_errors": "1",
            "fit_mp_precision": "30",
        },
    )
    checkbox = [item for item in page.inputs if item.get("name") == "fit_scale_errors"]
    assert checkbox and "checked" in checkbox[0]


def test_web_fit_page_inline_scripts_are_valid_javascript(client, tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available")
    page = _render_fit_page(client)
    scripts = [script for script in page.scripts if "fit_scale_errors" in script]
    assert scripts, "expected the scale-option enable/help logic in the fit page script"
    for index, script in enumerate(scripts):
        path = tmp_path / f"inline_{index}.js"
        path.write_text(script, encoding="utf-8")
        completed = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert completed.returncode == 0, completed.stderr


def test_web_i18n_labels_match_shared_spec() -> None:
    from shared.ui_specs import FITTING_SCALE_ERRORS_FIELD

    text = (ROOT / "app_web" / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
    labels = re.findall(r"'fit\.scaleErrorsCheckbox'\s*:\s*'([^']*)'", text)
    tooltips = re.findall(r"'fit\.scaleErrorsTooltip'\s*:\s*'([^']*)'", text)
    assert labels == [FITTING_SCALE_ERRORS_FIELD.label.zh, FITTING_SCALE_ERRORS_FIELD.label.en]
    assert tooltips == [FITTING_SCALE_ERRORS_FIELD.tooltip.zh, FITTING_SCALE_ERRORS_FIELD.tooltip.en]


def _web_fit(form_overrides: dict[str, str]):
    from app_web.logic.fitting import _run_fit

    form = {
        "fit_mode": "polynomial",
        "fit_poly_degree": "1",
        "fit_x_column": "x",
        "fit_target_column": "y",
        "fit_mp_precision": "40",
        "fit_weighted": "1",
    }
    form.update(form_overrides)
    return _run_fit(NOISY_DATA, form)


def _param_uncertainty(bundle, name: str) -> mp.mpf:
    entry = next(param for param in bundle.params if param["name"] == name)
    return mp.mpf(entry["uncertainty_raw"])


def test_web_fit_uses_absolute_sigma_unless_scale_option_checked() -> None:
    with mp.workdps(40):
        absolute = _web_fit({})
        scaled = _web_fit({"fit_scale_errors": "1"})
        assert mp.almosteq(_param_uncertainty(absolute, "b0"), mp.sqrt(mp.mpf("0.007")), rel_eps=mp.mpf("1e-20"))
        assert mp.almosteq(_param_uncertainty(scaled, "b0"), mp.sqrt(mp.mpf("0.0287")), rel_eps=mp.mpf("1e-20"))
    assert "√χ²_red" not in absolute.summary_text
    assert "Parameter errors scaled by √χ²_red" in scaled.summary_text
    assert r"Parameter errors scaled by $\sqrt{\chi^2_{\mathrm{red}}}$" in scaled.latex_text
    assert r"\sqrt{\chi^2_{\mathrm{red}}}" not in absolute.latex_text


def test_web_comparison_forwards_scale_option(monkeypatch: pytest.MonkeyPatch) -> None:
    import app_web.logic.fitting as fit_logic
    from datalab_core.fitting_comparison import build_fitting_comparison_request as real_builder

    captured: dict[str, object] = {}

    def spy(**kwargs: object):
        captured.update(kwargs)
        return real_builder(**kwargs)

    monkeypatch.setattr(fit_logic, "build_fitting_comparison_request", spy)
    candidates = json.dumps(
        [{"candidate_id": "linear", "label": "Linear", "model_type": "polynomial", "poly_degree": 1}]
    )
    _web_fit({"fit_mode": "comparison", "fit_comparison_candidates": candidates, "fit_scale_errors": "1"})
    assert captured["scale_errors_by_reduced_chi2"] is True


# ----------------------------------------------------------------------- desktop


@pytest.fixture
def window(qtbot):
    from PySide6.QtWidgets import QApplication

    from app_desktop.window import ExtrapolationWindow

    QApplication.instance() or QApplication([])
    win = ExtrapolationWindow()
    qtbot.addWidget(win)
    return win


def _weighted_dataset():
    headers = ["A", "B"]
    rows = [(mp.mpf(x), mp.mpf(y)) for x, y in (("0", "1.1"), ("1", "2.9"), ("2", "5.2"), ("3", "6.8"))]
    sigma_rows = [(None, mp.mpf("0.1")) for _ in rows]
    return headers, rows, sigma_rows


def test_desktop_scale_checkbox_is_schema_bound_and_requires_weighting(window) -> None:
    from PySide6.QtWidgets import QCheckBox

    checkbox = window.fit_scale_errors_checkbox
    assert isinstance(checkbox, QCheckBox)
    assert checkbox.property("datalab_schema_key") == f"fitting.{OPTION_KEY}"
    assert checkbox.text() in {LABEL_ZH, LABEL_EN}
    assert checkbox.isChecked() is False
    window.fit_weighted_checkbox.setChecked(False)
    assert checkbox.isEnabled() is False
    window.fit_weighted_checkbox.setChecked(True)
    assert checkbox.isEnabled() is True
    assert window.fit_scale_errors_help_btn.property("datalab_schema_key") == f"fitting.{OPTION_KEY}"


def test_desktop_help_button_shows_shared_help(window, monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "information", lambda _parent, title, text: shown.append((title, text)))
    window.fit_scale_errors_help_btn.click()
    lang = "en" if window._is_en() else "zh"
    assert shown == [(_help_entry(lang)["title"], _help_entry(lang)["content"])]


@pytest.mark.parametrize("model_type", ["polynomial", "custom", "comparison"])
def test_desktop_jobs_carry_scale_option(window, model_type: str) -> None:
    window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData(model_type))
    window.fit_target_edit.setText("B")
    window.fit_weighted_checkbox.setChecked(True)
    window.fit_scale_errors_checkbox.setChecked(True)
    if model_type == "custom":
        window.fit_expr_edit.setPlainText("a + b*x")
        window.custom_params_table.set_rows(
            [{"name": "a", "initial": "1"}, {"name": "b", "initial": "1"}]
        )
    if model_type == "comparison":
        window.fit_comparison_candidates_edit.setPlainText(
            '[{"candidate_id":"linear","label":"Linear","model_type":"polynomial","poly_degree":1}]'
        )
        job = window._prepare_fitting_comparison_job(_weighted_dataset(), False, "", False)
        assert job.core_request.inputs[OPTION_KEY] is True
        return
    job = window._prepare_fit_job(_weighted_dataset(), generate_latex=False, output_path="", verbose=False)
    assert job.scale_errors_by_reduced_chi2 is True
    assert job.core_request.inputs[OPTION_KEY] is True

    window.fit_scale_errors_checkbox.setChecked(False)
    job_off = window._prepare_fit_job(_weighted_dataset(), generate_latex=False, output_path="", verbose=False)
    assert job_off.scale_errors_by_reduced_chi2 is False
    assert job_off.core_request.inputs[OPTION_KEY] is False


def test_desktop_fit_job_executes_with_scale_option(window) -> None:
    from app_desktop.workers_core import _execute_fit_job_payload

    window.fit_model_combo.setCurrentIndex(window.fit_model_combo.findData("polynomial"))
    window.poly_degree_spin.setValue(1)
    window.fit_target_edit.setText("B")
    window.fit_weighted_checkbox.setChecked(True)
    window.fit_scale_errors_checkbox.setChecked(True)
    job = window._prepare_fit_job(_weighted_dataset(), generate_latex=False, output_path="", verbose=False)
    payload = _execute_fit_job_payload(job)
    with mp.workdps(40):
        assert payload.fit_result.details["error_scaling"] == "reduced_chi2"
        assert mp.almosteq(payload.fit_result.param_errors_stat["b0"], mp.sqrt(mp.mpf("0.0287")), rel_eps=mp.mpf("1e-15"))


def test_fit_job_serialization_keeps_scale_option() -> None:
    from app_desktop.workers_core import FitJob, _deserialize_fit_job, _serialize_fit_job

    job = FitJob(
        model_type="polynomial",
        headers=["x", "y"],
        data_rows=[(mp.mpf("0"), mp.mpf("1"))],
        sigma_rows=[(None, None)],
        x_series=[mp.mpf("0")],
        y_series=[mp.mpf("1")],
        sigma_series=[None],
        weights=None,
        variable_map={"x": "x"},
        variable_data={"x": [mp.mpf("0")]},
        target_series=[mp.mpf("1")],
        target_column="y",
        model_expr="",
        parameter_config={},
        parameter_names=[],
        scale_errors_by_reduced_chi2=True,
    )
    payload = _serialize_fit_job(job)
    assert payload[OPTION_KEY] is True
    assert _deserialize_fit_job(payload).scale_errors_by_reduced_chi2 is True
    payload.pop(OPTION_KEY)
    assert _deserialize_fit_job(payload).scale_errors_by_reduced_chi2 is False


def test_direct_fit_input_from_job_carries_scale_option() -> None:
    from app_desktop.workers_core import FitJob, _direct_fit_input_from_job

    job = FitJob(
        model_type="polynomial",
        headers=["x", "y"],
        data_rows=[],
        sigma_rows=[],
        x_series=[],
        y_series=[],
        sigma_series=[],
        weights=None,
        variable_map={"x": "x"},
        variable_data={"x": []},
        target_series=[],
        target_column="y",
        model_expr="",
        parameter_config={},
        parameter_names=[],
        scale_errors_by_reduced_chi2=True,
    )
    assert _direct_fit_input_from_job(job).scale_errors_by_reduced_chi2 is True


def test_desktop_result_markdown_notes_scaled_errors(window) -> None:
    from fitting.auto_models import build_polynomial_definition, fit_linear_model

    with mp.workdps(40):
        xs = [mp.mpf(v) for v in ("0", "1", "2", "3")]
        ys = [mp.mpf(v) for v in ("1.1", "2.9", "5.2", "6.8")]
        weights = [mp.mpf(100)] * 4
        scaled = fit_linear_model(build_polynomial_definition(1), xs, ys, weights=weights, scale_errors_by_reduced_chi2=True)
        absolute = fit_linear_model(build_polynomial_definition(1), xs, ys, weights=weights)
    scaled_text = window._format_fit_result_text(scaled, "b0 + b1*x", None)
    absolute_text = window._format_fit_result_text(absolute, "b0 + b1*x", None)
    assert "√χ²_red" in scaled_text
    assert "√χ²_red" not in absolute_text


# ------------------------------------------------------------- workspace/recipe


def test_workspace_round_trip_keeps_weighting_and_scale_option(qtbot) -> None:
    from app_desktop.window import ExtrapolationWindow
    from app_desktop.workspace_controller import capture_workspace, restore_workspace

    source = ExtrapolationWindow()
    qtbot.addWidget(source)
    source.fit_weighted_checkbox.setChecked(True)
    source.fit_scale_errors_checkbox.setChecked(True)
    bundle = capture_workspace(source, title="scaled")
    fitting = bundle.manifest["workspace"]["config"]["fitting"]
    assert fitting["weighted"] is True
    assert fitting[OPTION_KEY] is True

    target = ExtrapolationWindow()
    qtbot.addWidget(target)
    restore_workspace(target, bundle.manifest, bundle.attachments)
    assert target.fit_weighted_checkbox.isChecked() is True
    assert target.fit_scale_errors_checkbox.isChecked() is True
    assert target.fit_scale_errors_checkbox.isEnabled() is True

    fitting.pop(OPTION_KEY)
    restore_workspace(target, bundle.manifest, bundle.attachments)
    assert target.fit_scale_errors_checkbox.isChecked() is False


def _scale_recipe(**fitting_overrides: object) -> dict[str, object]:
    fitting: dict[str, object] = {
        "model": "custom",
        "expression": "a*x + b",
        "variables": [{"name": "x", "column": "${inputs.data.x_data}"}],
        "target_column": "${inputs.data.y_data}",
        "weighted": True,
        "constraints_enabled": False,
        "parameter_rows": [{"name": "a", "initial": "1"}, {"name": "b", "initial": "0"}],
    }
    fitting.update(fitting_overrides)
    return {
        "schema": "datalab.recipe.v1",
        "id": "scaled_linear_fit",
        "title": {"en": "Scaled linear fit", "zh": "缩放线性拟合"},
        "family": "fitting",
        "workflow_mode": "fitting.custom",
        "inputs": {
            "data": {
                "required_columns": [
                    {"id": "x_data", "suggested_name": "Time", "role": "x", "type": "number"},
                    {"id": "y_data", "suggested_name": "Signal", "role": "y", "type": "number_with_uncertainty"},
                ]
            },
            "constants": [],
        },
        "configuration": {"fitting": fitting},
        "exports": {"latex": True, "plots": True, "report_bundle": False},
    }


def test_recipe_round_trip_keeps_scale_option() -> None:
    from datalab_core.recipes import (
        RecipeValidationError,
        build_recipe_fitting_request,
        build_recipe_workspace_patch,
        normalize_recipe,
        resolve_recipe_bindings,
    )

    headers = ("Time", "Signal")
    rows = (("1.0", "2.0"), ("2.0", "4.1"), ("3.0", "5.9"))
    recipe = normalize_recipe(_scale_recipe(**{OPTION_KEY: True}))
    assert recipe["configuration"]["fitting"][OPTION_KEY] is True
    apply_request = resolve_recipe_bindings(recipe, data_columns=headers).apply_request
    patch = build_recipe_workspace_patch(recipe, apply_request, headers=headers, rows=rows)
    assert patch["config"]["fitting"][OPTION_KEY] is True
    request = build_recipe_fitting_request(recipe, apply_request, headers=headers, rows=rows)
    assert request.inputs[OPTION_KEY] is True

    legacy = normalize_recipe(_scale_recipe())
    legacy_request = build_recipe_fitting_request(
        legacy,
        resolve_recipe_bindings(legacy, data_columns=headers).apply_request,
        headers=headers,
        rows=rows,
    )
    assert legacy_request.inputs[OPTION_KEY] is False

    with pytest.raises(RecipeValidationError, match=OPTION_KEY):
        normalize_recipe(_scale_recipe(**{OPTION_KEY: "yes"}))


def test_recipe_patch_applies_scale_option_to_window(window) -> None:
    from app_desktop.workspace_controller import apply_fitting_config_to_window

    apply_fitting_config_to_window(window, {"model": "custom", "weighted": True, OPTION_KEY: True})
    assert window.fit_scale_errors_checkbox.isChecked() is True
    apply_fitting_config_to_window(window, {"model": "custom", "weighted": True})
    assert window.fit_scale_errors_checkbox.isChecked() is False


# ------------------------------------------------------------------------ reports


def _scaled_and_absolute_results():
    from fitting.auto_models import build_polynomial_definition, fit_linear_model

    with mp.workdps(40):
        xs = [mp.mpf(v) for v in ("0", "1", "2", "3")]
        ys = [mp.mpf(v) for v in ("1.1", "2.9", "5.2", "6.8")]
        weights = [mp.mpf(100)] * 4
        scaled = fit_linear_model(build_polynomial_definition(1), xs, ys, weights=weights, scale_errors_by_reduced_chi2=True)
        absolute = fit_linear_model(build_polynomial_definition(1), xs, ys, weights=weights)
    return scaled, absolute


def test_text_summary_notes_scaled_errors() -> None:
    from fitting.report import summarize_fit_result

    scaled, absolute = _scaled_and_absolute_results()
    assert "参数误差已按 √χ²_red 缩放 / Parameter errors scaled by √χ²_red" in summarize_fit_result(scaled)
    assert "√χ²_red" not in summarize_fit_result(absolute)


def test_desktop_latex_block_notes_scaled_errors() -> None:
    from app_desktop.fitting_latex_writer import build_fit_latex_block

    scaled, absolute = _scaled_and_absolute_results()

    def _block(result) -> str:
        return "\n".join(
            build_fit_latex_block(
                headers=["x", "y"],
                rows=[(mp.mpf("0"), mp.mpf("1.1"))],
                sigma_rows=[(None, None)],
                fit_result=result,
                expression="b0 + b1*x",
                substituted="",
                image_path=None,
                use_dcolumn=False,
                digits=8,
                target_column="y",
            )
        )

    assert r"Parameter errors scaled by $\sqrt{\chi^2_{\mathrm{red}}}$" in _block(scaled)
    assert r"\sqrt{\chi^2_{\mathrm{red}}}" not in _block(absolute)
