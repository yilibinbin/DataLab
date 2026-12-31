"""L5a-7 (S31): the web bilingual splitter matches ``shared.bilingual.split_dual``.

``base.html`` split ``"中文 / English"`` strings on every ``" / "``, so an English
half that itself contains ``" / "`` was truncated ("比率 / ratio a / ratio b"
showed only "ratio a"). It must split on the first separator only."""

from __future__ import annotations

import pytest

pytest.importorskip("flask")

from fd_l5a_support import make_client, parse_page, run_node
from shared.bilingual import split_dual

SAMPLES = [
    "比率 / ratio a / ratio b",
    "单位 / m / s",
    "无分隔符",
    "plain/English",
    "前后空格  /  spaced out ",
]


@pytest.fixture(scope="module")
def page():
    return parse_page(make_client().get("/roots").get_data(as_text=True))


def _run(page, lang: str) -> dict:
    return run_node(
        """
const h = H.createHarness({ body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  localStorage: { datalab_lang: PAYLOAD.lang } });
await h.runPageScripts(PAYLOAD.page.scripts, ['js/i18n.js']);
await h.domContentLoaded();
const host = h.document.createElement('div');
h.document.body.appendChild(host);
const items = PAYLOAD.samples.map((text) => {
  const li = h.document.createElement('li');
  li.setAttribute('data-dual-text', text);
  li.textContent = text;
  host.appendChild(li);
  return li;
});
h.window.applyDualText(host);
const split = h.window.splitDualText;
H.emit({
  split: typeof split === 'function' ? PAYLOAD.samples.map((text) => split(text)) : null,
  shown: items.map((li) => li.textContent),
  errors: h.pageErrors,
});
""",
        {"page": page, "lang": lang, "samples": SAMPLES},
    )


def test_split_matches_the_shared_python_rule(page):
    result = _run(page, "en")
    assert result["errors"] == []
    assert result["split"] is not None, "window.splitDualText is not exposed"
    assert [tuple(pair) for pair in result["split"]] == [split_dual(text) for text in SAMPLES]


def test_english_keeps_everything_after_the_first_separator(page):
    result = _run(page, "en")
    assert result["shown"][0] == "ratio a / ratio b"
    assert result["shown"][1] == "m / s"
    assert result["shown"][2:] == ["无分隔符", "plain/English", "spaced out"]


def test_chinese_shows_the_part_before_the_first_separator(page):
    result = _run(page, "zh")
    assert result["shown"] == ["比率", "单位", "无分隔符", "plain/English", "前后空格"]
