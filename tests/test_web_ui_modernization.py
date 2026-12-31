"""Regression tests for Track 3 web UI modernization."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("flask")

from app_web.blueprints import pages
from app_web.security import generate_csrf_token
from app_web.server import create_app

ROOT = Path(__file__).resolve().parents[1]
STYLE_CSS = ROOT / "app_web" / "static" / "style.css"
I18N_JS = ROOT / "app_web" / "static" / "js" / "i18n.js"
FORM_PAGES = ("/", "/fit", "/error", "/roots", "/stats")


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _post(client, path: str, data: dict[str, str]):
    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    payload = {"csrf_token": token, **data}
    return client.post(path, data=payload)


def _fake_results(monkeypatch) -> None:
    monkeypatch.setattr(
        pages,
        "_run_extrapolation",
        lambda data_text, form, *, lang: SimpleNamespace(
            method="richardson",
            mp_precision=30,
            formatted_rows=[{"index": 1, "value": "1.0", "uncertainty": "0.1", "latex": "1.0(1)"}],
            warnings=[],
            csv_data="a,b\n1,2\n",
            plot_b64_list=None,
            latex_text="EXTRAPOLATION_LATEX",
            pdf_b64=None,
        ),
    )
    monkeypatch.setattr(
        pages,
        "_run_error_propagation",
        lambda data_text, constants_text, form, *, lang: SimpleNamespace(
            mp_precision=30,
            formatted_rows=[{"index": 1, "value": "2.0", "uncertainty": "0.1", "latex": "2.0(1)"}],
            warnings=[],
            csv_data="a,b\n1,2\n",
            plot_b64=None,
            latex_text="ERROR_LATEX",
            pdf_b64=None,
        ),
    )
    monkeypatch.setattr(
        pages,
        "_run_fit",
        lambda data_text, form: SimpleNamespace(
            best_label="Linear / Linear",
            mp_precision=30,
            x=[1, 2],
            params=[{"name": "a", "value": "2.0", "uncertainty": "0.1", "latex": "2.0(1)"}],
            metrics={"chi2": "0", "reduced_chi2": "0", "aic": "0", "bic": "0", "r2": "1", "rmse": "0"},
            warnings=[],
            csv_data="a,b\n1,2\n",
            plot_b64=None,
            summary_text="FIT_SUMMARY",
            latex_text="FIT_LATEX",
            pdf_b64=None,
        ),
    )
    monkeypatch.setattr(
        pages,
        "_run_statistics",
        lambda data_text, form, *, lang: SimpleNamespace(
            mp_precision=30,
            rows=[("1",), ("2",)],
            result={
                "method_label": "Mean",
                "mean": "1.5",
                "std_mean": "0.1",
                "std": "0.2",
                "v_min": "1",
                "v_max": "2",
                "effective_n": None,
                "dropped": 0,
                "mean_latex": "1.5(1)",
            },
            warnings=[],
            csv_data="a,b\n1,2\n",
            raw_csv_data="a\n1\n",
            plot_b64=None,
            latex_text="STATS_LATEX",
            pdf_b64=None,
        ),
    )
    monkeypatch.setattr(
        pages,
        "_run_root_solving",
        lambda form, *, lang: SimpleNamespace(
            mode="scalar",
            mp_precision=30,
            backend="mpmath",
            failure=None,
            roots=[{"name": "x", "value": "1.41421356", "uncertainty": "0"}],
            warnings=[],
            latex_text="ROOTS_LATEX",
        ),
    )


_RESULT_POSTS = {
    "/": {"data_text": pages.SAMPLE_DATA.strip(), "method": "richardson"},
    "/error": {"uncert_data_text": pages.SAMPLE_UNCERT_DATA.strip(), "error_formula": "E1 + E2"},
    "/fit": {"fit_data_text": pages.SAMPLE_FIT_DATA.strip(), "fit_mode": "polynomial"},
    "/stats": {"stats_data_text": pages.SAMPLE_STATS_DATA.strip()},
    "/roots": {"root_equations": "x**2 - 2", "root_unknowns": "x = 1"},
}


@pytest.mark.parametrize("path", FORM_PAGES)
def test_compute_pages_render_two_pane_workbench_empty_state(client, path):
    response = client.get(path)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'class="workbench-shell"' in html
    assert 'class="workbench-config"' in html
    assert 'class="workbench-output"' in html
    assert 'class="results-empty"' in html
    assert 'data-i18n-aria="workbench.emptyAria"' in html
    assert 'class="stream-dot"' in html


@pytest.mark.parametrize("path", FORM_PAGES)
def test_compute_pages_swap_empty_state_for_results_on_post(client, monkeypatch, path):
    _fake_results(monkeypatch)
    response = _post(client, path, _RESULT_POSTS[path])
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "workbench-shell has-results" in html
    assert '<section class="results">' in html
    assert 'class="results-empty"' not in html


def test_style_css_uses_unified_slate_blue_tokens_and_responsive_grid():
    css = STYLE_CSS.read_text(encoding="utf-8")
    for token in ("#2563eb", "#3b82f6", "#f3f5f7", "#14171c"):
        assert token in css, f"missing design token {token}"
    for selector in (
        "@media (min-width: 1140px)",
        ".workbench-shell",
        ".results-empty",
        ".collab-dialog-header",
        ".collab-link-row",
        ".stream-dot",
        "@media (prefers-reduced-motion: reduce)",
        ".page:has(.stream-progress:not([hidden])) .workbench-output",
        ".theme-light .collab-btn-danger",
    ):
        assert selector in css, f"missing rule {selector}"
    assert "color: #b42318;" in css
    assert "color: #fca5a5;" in css
    for legacy in ("#0d1b2a", "#45d3ff"):
        assert legacy not in css.lower(), f"legacy color {legacy} should be removed"


def test_workbench_empty_i18n_keys_present_in_both_languages():
    text = I18N_JS.read_text(encoding="utf-8")
    zh_start = text.index("    zh: {")
    en_start = text.index("    en: {")
    end = text.index("  };", en_start)
    zh_block, en_block = text[zh_start:en_start], text[en_start:end]
    for key in (
        "workbench.emptyAria",
        "workbench.emptyTitle",
        "workbench.emptyHint",
        "workbench.emptyStep1",
        "workbench.emptyStep2",
        "workbench.emptyStep3",
    ):
        assert f"'{key}':" in zh_block, f"missing zh key {key}"
        assert f"'{key}':" in en_block, f"missing en key {key}"


def test_collab_enabled_renders_modern_dialog_header_and_trigger(monkeypatch):
    from app_web.server import create_app_with_socketio

    monkeypatch.setenv("DATALAB_WEB_SECRET", "track3-secret")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    app, _ = create_app_with_socketio()
    response = app.test_client().get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'class="collab-trigger"' in html
    assert 'class="collab-dialog-header"' in html
    assert 'class="collab-link-row"' in html
    assert "Content-Security-Policy" in response.headers
