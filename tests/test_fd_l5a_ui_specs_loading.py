"""L5a-1 (P1-4): every web page that relies on ``window.uiSpecsModule`` must load
``ui_specs.js``, and the loaded script must drive method switching, the shared
Levin variant field and a visible (not silent) failure notice."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, parse_page, run_node, script_srcs

PAGE_SCRIPTS = ["js/i18n.js", "js/number_format.js", "ui_specs.js"]
SPREADSHEET_STUB = "class { constructor() {} }"


@pytest.fixture()
def client():
    return make_client()


def _ui_specs_payload(client, lang: str = "zh") -> dict:
    return json.loads(client.get(f"/api/ui-specs?lang={lang}").get_data(as_text=True))


@pytest.mark.parametrize("path", ["/", "/error", "/fit", "/stats", "/roots"])
def test_pages_using_ui_specs_module_load_the_script_in_order(client, path):
    html = client.get(path).get_data(as_text=True)
    if "uiSpecsModule" not in html and 'id="method"' not in html:
        pytest.skip(f"{path} does not use the shared UI-spec module")
    scripts = script_srcs(html)
    srcs = [script["src"] for script in scripts]
    assert "/static/ui_specs.js" in srcs, f"{path} never loads ui_specs.js: {srcs}"
    ui_specs = scripts[srcs.index("/static/ui_specs.js")]
    # async could run after DOMContentLoaded and miss initialization.
    assert not ui_specs["async"]
    # ui_specs.js reads the language from window.i18nModule.
    assert srcs.index("/static/js/i18n.js") < srcs.index("/static/ui_specs.js")
    assert srcs.count("/static/ui_specs.js") == 1


def test_extrapolation_page_method_switching_and_levin_variant(client):
    page = parse_page(client.get("/").get_data(as_text=True))
    result = run_node(
        """
const h = H.createHarness({
  body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  fetchRoutes: { '/api/ui-specs': { json: PAYLOAD.specs } },
  globals: { DataLabSpreadsheet: class { constructor() {} } },
});
await h.runPageScripts(PAYLOAD.page.scripts, PAYLOAD.allow);
await h.domContentLoaded();
const display = (methods) => h.$(`.method-block[data-methods="${methods}"]`).style.display;
const dynamicFields = () => h.$$('#dynamic-params-container [data-param-name]').map((el) => el.dataset.paramName);
const states = {};
for (const method of ['custom', 'levin_u', 'richardson', 'power_law']) {
  await h.select('#method', method);
  states[method] = { custom: display('custom'), power: display('power_law'), fields: dynamicFields() };
}
await h.select('#method', 'levin_u');
const variant = h.$('#input-levin_u-variant');
H.emit({
  hasModule: typeof h.window.uiSpecsModule,
  states,
  variantTag: variant && variant.tagName,
  variantName: variant && variant.name,
  variantOptions: variant ? variant.options.map((o) => o.value) : null,
  errors: h.pageErrors,
});
""",
        {"page": page, "specs": _ui_specs_payload(client), "allow": PAGE_SCRIPTS},
    )
    assert result["errors"] == []
    assert result["hasModule"] == "object"
    states = result["states"]
    assert states["custom"] == {"custom": "block", "power": "none", "fields": []}
    assert states["power_law"] == {"custom": "none", "power": "block", "fields": []}
    assert states["levin_u"] == {"custom": "none", "power": "none", "fields": ["variant"]}
    assert states["richardson"] == {"custom": "none", "power": "none", "fields": []}
    assert result["variantTag"] == "SELECT"
    # The backend reads form field "variant" for the Levin transform type.
    assert result["variantName"] == "variant"
    assert result["variantOptions"] == ["u", "t", "v"]


@pytest.mark.parametrize(
    ("lang", "expected_key"),
    [("zh", "errors.ui_specs_load_failed"), ("en", "errors.ui_specs_load_failed")],
)
def test_ui_specs_failure_is_reported_visibly(client, lang, expected_key):
    page = parse_page(client.get("/").get_data(as_text=True))
    result = run_node(
        """
const h = H.createHarness({
  body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  localStorage: { datalab_lang: PAYLOAD.lang },
  fetchRoutes: { '/api/ui-specs': { status: 500, json: { error: 'boom' } } },
  globals: { DataLabSpreadsheet: class { constructor() {} } },
});
await h.runPageScripts(PAYLOAD.page.scripts, PAYLOAD.allow);
await h.domContentLoaded();
const notice = h.$('[role="alert"]');
await h.select('#method', 'custom');
H.emit({
  noticeKey: notice && notice.getAttribute('data-i18n'),
  noticeText: notice && notice.textContent,
  noticeInMethodCard: Boolean(notice && h.$('#method').closest('.card').contains(notice)),
  expectedText: h.window.i18nModule.t(PAYLOAD.key),
  consoleErrors: h.consoleCalls.error,
  customAfterFailure: h.$('.method-block[data-methods="custom"]').style.display,
  errors: h.pageErrors,
});
""",
        {"page": page, "allow": PAGE_SCRIPTS, "lang": lang, "key": expected_key},
    )
    assert result["errors"] == []
    assert result["noticeKey"] == expected_key
    assert result["noticeText"] == result["expectedText"]
    assert result["expectedText"] != expected_key, "notice text must be translated, not the raw key"
    assert result["noticeInMethodCard"] is True
    assert any("[UI Specs]" in line for line in result["consoleErrors"])
    # Legacy template blocks keep working even when the spec fetch fails.
    assert result["customAfterFailure"] == "block"


def test_method_visibility_helpers_are_pure_functions(client):
    result = run_node(
        """
const h = H.createHarness({ staticRoot: STATIC_ROOT });
h.loadStatic('ui_specs.js');
const w = h.window;
const names = (method) => w.dynamicParamSpecs(PAYLOAD.specs, method).map((p) => p.name);
H.emit({
  block: [
    w.blockShowsForMethod('custom', 'custom'),
    w.blockShowsForMethod('power_law, custom', 'custom'),
    w.blockShowsForMethod('power_law', 'custom'),
    w.blockShowsForMethod('custom_x', 'custom'),
    w.blockShowsForMethod('', 'custom'),
  ],
  levin: names('levin_u'),
  power: names('power_law'),
  custom: names('custom'),
  richardson: names('richardson'),
  unknown: names('quadratic'),
  noSpecs: w.dynamicParamSpecs(null, 'levin_u'),
  errors: h.pageErrors,
});
""",
        {"specs": _ui_specs_payload(client, "en")},
    )
    assert result["errors"] == []
    assert result["block"] == [True, True, False, False, False]
    assert result["levin"] == ["variant"]
    assert result["power"] == []
    assert result["custom"] == []
    assert result["richardson"] == []
    assert result["unknown"] == []
    assert result["noSpecs"] == []
