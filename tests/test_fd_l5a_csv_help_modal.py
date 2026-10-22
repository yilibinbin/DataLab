from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, node_check, run_node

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


def test_csv_pages_expose_raw_and_displayed_export_buttons() -> None:
    for template in ("index.html", "error.html", "stats.html"):
        html = (ROOT / "app_web/templates" / template).read_text(encoding="utf-8")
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
    source = (ROOT / "app_web/static/ui_specs.js").read_text(encoding="utf-8")
    assert "setAttribute('role', 'dialog')" in source
    assert "aria-modal" in source
    assert "keydown" in source and "Escape" in source
    assert "previousActiveElement" in source
    node_check(ROOT / "app_web/static/ui_specs.js")
