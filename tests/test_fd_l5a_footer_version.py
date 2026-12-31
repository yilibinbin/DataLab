"""L5a-6 (UX-WEB-VERSION-001): the web footer shows the real DataLab version.

The footer and both i18n dictionaries hardcoded "1.0" while the package is
2.x. The version must come from ``shared.update_checker.current_version()``
(the desktop updater's source) through a Flask context processor; i18n only
translates the prefix text."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, parse_page, run_node
from shared.update_checker import current_version

ROOT = Path(__file__).resolve().parents[1]


class _FooterText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "footer" or self.depth:
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.depth:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)


def _footer_text(html: str) -> str:
    parser = _FooterText()
    parser.feed(html)
    return " ".join("".join(parser.parts).split())


@pytest.mark.parametrize("path", ["/", "/roots", "/stats"])
def test_footer_shows_current_version(path):
    html = make_client().get(path).get_data(as_text=True)
    assert current_version() in _footer_text(html)


def test_footer_version_comes_from_the_shared_version_source(monkeypatch):
    monkeypatch.setattr("shared.update_checker.current_version", lambda: "9.8.7-test")
    html = make_client().get("/").get_data(as_text=True)
    assert "9.8.7-test" in _footer_text(html)


def test_no_hardcoded_footer_version_in_i18n_or_templates():
    i18n = (ROOT / "app_web" / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
    footer_values = re.findall(r"'footer\.version'\s*:\s*'([^']*)'", i18n)
    assert len(footer_values) == 2
    assert not any(re.search(r"\d", value) for value in footer_values), footer_values
    base = (ROOT / "app_web" / "templates" / "base.html").read_text(encoding="utf-8")
    assert not re.search(r"(版本|v)\s*1\.0", base)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_version_survives_footer_translation(lang):
    page = parse_page(make_client().get("/roots").get_data(as_text=True))
    result = run_node(
        """
const h = H.createHarness({ body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  localStorage: { datalab_lang: PAYLOAD.lang } });
await h.runPageScripts(PAYLOAD.page.scripts, ['js/i18n.js']);
await h.domContentLoaded();
H.emit({ footer: h.$('footer').textContent.replace(/\\s+/g, ' ').trim(),
  prefix: h.window.i18nModule.t('footer.version'), errors: h.pageErrors });
""",
        {"page": page, "lang": lang},
    )
    assert result["errors"] == []
    assert result["prefix"] in result["footer"]
    assert current_version() in result["footer"]
