from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, parse_page, run_node

ROOT = Path(__file__).resolve().parents[1]


def test_number_format_exports_raw_and_displayed_csv() -> None:
    result = run_node(
        """
const h = H.createHarness({ body: {tag: 'body', attrs: [], children: []}, staticRoot: STATIC_ROOT });
await h.runPageScripts([{src: '/static/js/number_format.js'}], ['js/number_format.js']);
const cells = [
  { textContent: '1.2345678901', className: 'fmt-number', dataset: { raw: '1.2345678901234567890123456789012345678901234567890123456789' } },
  { textContent: 'x', className: '', dataset: {} },
];
const table = { querySelectorAll(selector) {
  if (selector === 'thead th') return [{textContent: 'value'}];
  if (selector === 'tbody tr') return [{ querySelectorAll() { return cells.map((cell) => ({
    textContent: cell.textContent, dataset: cell.dataset,
    classList: { contains: (name) => name === cell.className },
  })); } }];
  return [];
}};
H.emit({ raw: h.window.DLNumberFormat.tableToCsv(table, false, 10, false), displayed: h.window.DLNumberFormat.tableToCsv(table, false, 10, true) });
""",
        {},
    )
    assert "1.2345678901234567890123456789012345678901234567890123456789" in result["raw"]
    assert "1.2345678901" in result["displayed"]
    assert result["raw"] != result["displayed"]


def _template_with_includes(name: str) -> str:
    templates = ROOT / "app_web/templates"
    html = (templates / name).read_text(encoding="utf-8")
    for included in re.findall(r"{%\s*include\s+['\"]([^'\"]+)['\"]", html):
        html += (templates / included).read_text(encoding="utf-8")
    return html


def test_csv_pages_expose_raw_and_displayed_export_buttons() -> None:
    for template in ("index.html", "error.html", "stats.html"):
        html = _template_with_includes(template)
        assert ("download-displayed-btn" in html) or ("result-csv-displayed-btn" in html), template
        assert "btn.downloadCSVDisplayed" in html


def test_help_endpoint_uses_shared_formula_help_placeholder_substitution(monkeypatch) -> None:
    import formula_help

    called = []
    original = formula_help.substitute_help_placeholders

    def wrapped(value):
        called.append(True)
        return original(value)

    monkeypatch.setattr(formula_help, "substitute_help_placeholders", wrapped)
    payload = make_client().get("/api/help_specs?lang=en").get_json()
    assert called
    assert "{{" not in json.dumps(payload, ensure_ascii=False)


def test_help_modal_has_dialog_focus_and_escape_contract() -> None:
    result = run_node(
        """
const h = H.createHarness({ staticRoot: STATIC_ROOT,
  fetchRoutes: { '/api/help_specs': { json: PAYLOAD } },
});
// Browser NodeLists are iterable/indexed, with forEach, but have no filter/map.
const nodeList = nodes => Object.assign({
  length: nodes.length, item: i => nodes[i] || null,
  forEach: callback => nodes.forEach(callback),
  [Symbol.iterator]: () => nodes[Symbol.iterator](),
}, Object.fromEntries(nodes.map((node, i) => [i, node])));
for (const proto of [H.FakeDocument.prototype, H.FakeElement.prototype]) {
  const query = proto.querySelectorAll;
  proto.querySelectorAll = function(selector) { return nodeList(query.call(this, selector)); };
}
const trigger = h.document.createElement('button');
h.document.body.appendChild(trigger);
trigger.focus();
h.loadStatic('js/i18n.js');
h.loadStatic('ui_specs.js');
await h.window.uiSpecsModule.showFunctionHelp();
const modal = h.$('#help-modal');
const close = modal.querySelector('.modal-close');
const title = h.document.getElementById(modal.getAttribute('aria-labelledby'));
const entered = h.document.activeElement === close;
const soloTab = await h.key(close, 'Tab');
const soloLoop = soloTab.defaultPrevented && h.document.activeElement === close;
// Exercise a trap with another enabled control, plus controls to skip.
const extra = h.document.createElement('button');
modal.querySelector('.modal-content').appendChild(extra);
const disabled = h.document.createElement('button'); disabled.disabled = true;
modal.querySelector('.modal-content').appendChild(disabled);
const skipped = h.document.createElement('button'); skipped.tabIndex = -1;
modal.querySelector('.modal-content').appendChild(skipped);
const back = await h.key(close, 'Tab', {shiftKey: true});
const backwardLoop = back.defaultPrevented && h.document.activeElement === extra;
extra.focus();
const forward = await h.key(extra, 'Tab');
const forwardLoop = forward.defaultPrevented && h.document.activeElement === close;
const escape = await h.key(close, 'Escape');
const hidden = modal.style.display === 'none';
const restored = h.document.activeElement === trigger;
// Reopening must capture the current trigger, rather than the first one forever.
const second = h.document.createElement('button'); h.document.body.appendChild(second); second.focus();
await h.window.uiSpecsModule.showFunctionHelp();
close.click();
H.emit({ entered, soloLoop, backwardLoop, forwardLoop, hidden, restored,
  escapePrevented: escape.defaultPrevented, secondRestored: h.document.activeElement === second,
  role: modal.getAttribute('role'), ariaModal: modal.getAttribute('aria-modal'),
  title: title && title.textContent.trim(), titleInside: modal.contains(title),
  nodeListHasFilter: typeof modal.querySelectorAll('button').filter, errors: h.pageErrors,
});
""",
        make_client().get("/api/help_specs?lang=zh").get_json(),
    )
    assert result["errors"] == []
    assert result["nodeListHasFilter"] == "undefined"
    assert result["role"] == "dialog"
    assert result["ariaModal"] == "true"
    assert result["title"] and result["titleInside"]
    for behavior in ("entered", "soloLoop", "backwardLoop", "forwardLoop", "escapePrevented", "hidden", "restored", "secondRestored"):
        assert result[behavior], behavior


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_help_modal_close_label_translates_on_open_and_language_switch(lang):
    client = make_client()
    result = run_node(
        """
const h = H.createHarness({
  body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  localStorage: { datalab_lang: PAYLOAD.lang },
  fetchRoutes: { '/api/help_specs': { json: PAYLOAD.help } },
  globals: { DataLabSpreadsheet: class { constructor() {} } },
});
await h.runPageScripts(PAYLOAD.page.scripts, ['js/i18n.js', 'js/number_format.js', 'ui_specs.js']);
await h.domContentLoaded();
await h.window.uiSpecsModule.showFunctionHelp();
const close = h.$('#help-modal .modal-close');
const opened = close.getAttribute('aria-label');
await h.select('#lang-toggle', PAYLOAD.lang === 'zh' ? 'en' : 'zh');
const switched = close.getAttribute('aria-label');
close.click();
await h.window.uiSpecsModule.showFunctionHelp();
H.emit({ opened, switched, reopened: close.getAttribute('aria-label'), errors: h.pageErrors });
""",
        {"page": parse_page(client.get("/error").get_data(as_text=True)),
         "help": client.get(f"/api/help_specs?lang={lang}").get_json(), "lang": lang},
    )
    assert result["errors"] == []
    assert result["opened"] == ("关闭" if lang == "zh" else "Close")
    assert result["switched"] == result["reopened"] == ("Close" if lang == "zh" else "关闭")
