"""L5a-5 (UX-WEB-I18N-001): i18n key closure for the web UI.

Every key referenced by a template attribute, a browser script or a server-side
``flash("i18n:...")`` must exist in BOTH the zh and en dictionaries of
``app_web/static/js/i18n.js``, and the two dictionaries must define the same
key set, so the English UI never renders a raw key."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from fd_l5a_support import make_client, parse_page, post_form, run_node

ROOT = Path(__file__).resolve().parents[1]
I18N_JS = ROOT / "app_web" / "static" / "js" / "i18n.js"
TEMPLATES = ROOT / "app_web" / "templates"
STATIC = ROOT / "app_web" / "static"

# key -> reason. Keys deliberately defined (or referenced) in one language only.
ALLOWED_ONE_LANGUAGE_KEYS: dict[str, str] = {}

_ATTR_RE = re.compile(r'data-i18n(?:-placeholder|-title|-aria|-alt|-value)?\s*=\s*"([^"]*)"')
_SCRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)
_FLASH_RE = re.compile(r"""["']i18n:([A-Za-z0-9_.]+)["']""")


def _object_body(source: str, label: str) -> str:
    """Body of ``label: { ... }`` with string- and comment-aware brace matching."""

    match = re.search(rf"\b{label}\s*:\s*\{{", source)
    assert match, f"{label} dictionary not found in i18n.js"
    start = match.end() - 1
    depth = 0
    quote: str | None = None
    index = start
    while index < len(source):
        char = source[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in "'\"`":
            quote = char
        elif source.startswith("//", index):
            index = source.index("\n", index)
            continue
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start + 1 : index]
        index += 1
    raise AssertionError(f"unterminated {label} dictionary")


def dictionary_keys(lang: str) -> list[str]:
    body = _object_body(I18N_JS.read_text(encoding="utf-8"), lang)
    return re.findall(r"^\s*'([^'\\]+)'\s*:", body, re.M)


def referenced_keys() -> dict[str, set[str]]:
    zh = set(dictionary_keys("zh"))
    en = set(dictionary_keys("en"))
    namespaces = sorted({key.split(".", 1)[0] for key in zh | en})
    literal_re = re.compile(
        r"""(['"`])((?:%s)\.[A-Za-z][A-Za-z0-9_]*)\1""" % "|".join(map(re.escape, namespaces))
    )
    refs: dict[str, set[str]] = {}

    def add(key: str, where: str) -> None:
        refs.setdefault(key, set()).add(where)

    for path in sorted(TEMPLATES.glob("*.html")):
        source = path.read_text(encoding="utf-8")
        for key in _ATTR_RE.findall(source):
            if "{{" not in key and "{%" not in key:
                add(key, path.name)
        for block in _SCRIPT_RE.findall(source):
            for match in literal_re.finditer(block):
                add(match.group(2), f"{path.name} <script>")
    for path in sorted(STATIC.rglob("*.js")):
        if path == I18N_JS:
            continue
        for match in literal_re.finditer(path.read_text(encoding="utf-8")):
            add(match.group(2), path.relative_to(STATIC).as_posix())
    for path in sorted((ROOT / "app_web").rglob("*.py")):
        for key in _FLASH_RE.findall(path.read_text(encoding="utf-8")):
            add(key, path.relative_to(ROOT).as_posix())
    return refs


def test_scanner_sees_every_reference_source():
    refs = referenced_keys()
    assert "index.html" in refs.get("extrap.tableHeaderIndex", set())
    assert "js/spreadsheet.js" in refs.get("spreadsheet.addCol", set())
    assert "index.html <script>" in refs.get("extrap.formatSignificantDigitsLabel", set())
    assert "app_web/blueprints/pages.py" in refs.get("errors.missing_data", set())
    assert "ui_specs.js" in refs.get("errors.help_load_failed", set())


def test_every_referenced_key_exists_in_both_languages():
    zh = set(dictionary_keys("zh"))
    en = set(dictionary_keys("en"))
    missing = {
        key: {"zh": key in zh, "en": key in en, "used_in": sorted(where)}
        for key, where in referenced_keys().items()
        if (key not in zh or key not in en) and key not in ALLOWED_ONE_LANGUAGE_KEYS
    }
    assert not missing, f"i18n keys missing a translation: {missing}"


def test_zh_and_en_define_the_same_keys():
    zh = set(dictionary_keys("zh"))
    en = set(dictionary_keys("en"))
    only_zh = sorted(zh - en - set(ALLOWED_ONE_LANGUAGE_KEYS))
    only_en = sorted(en - zh - set(ALLOWED_ONE_LANGUAGE_KEYS))
    assert not only_zh and not only_en, f"zh-only keys: {only_zh}; en-only keys: {only_en}"


def test_english_extrapolation_results_table_headers_are_translated(monkeypatch):
    pytest.importorskip("flask")
    from app_web.blueprints import pages

    def fake_run(data_text, form, *, lang):
        return SimpleNamespace(
            method="richardson",
            mp_precision=30,
            formatted_rows=[{"index": 1, "value": "1.5", "uncertainty": "0.25", "latex": "1.5(3)"}],
            warnings=[],
            csv_data="index,value\n1,1.5\n",
            plot_b64_list=None,
            latex_text="L",
            pdf_b64=None,
        )

    monkeypatch.setattr(pages, "_run_extrapolation", fake_run)
    client = make_client()
    html = post_form(client, "/", {"data_text": pages.SAMPLE_DATA.strip(), "method": "richardson"}).get_data(as_text=True)
    result = run_node(
        """
const h = H.createHarness({
  body: PAYLOAD.body, staticRoot: STATIC_ROOT, localStorage: { datalab_lang: 'en' },
  globals: { DataLabSpreadsheet: class { constructor() {} } },
});
await h.runPageScripts(PAYLOAD.scripts, ['js/i18n.js', 'js/number_format.js']);
await h.domContentLoaded();
H.emit({ headers: h.$$('.results table thead th').map((th) => th.textContent), errors: h.pageErrors });
""",
        parse_page(html),
    )
    assert result["errors"] == []
    assert result["headers"] == ["#", "Extrapolated Value", "Uncertainty", "LaTeX Format"]
