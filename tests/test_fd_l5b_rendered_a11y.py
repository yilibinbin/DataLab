"""L5b — rendered-page accessibility contracts for the Flask web UI.

Each page is rendered through the Flask test client (GET form pages plus POST
result pages with the compute layer faked out) and parsed with ``html.parser``
into a tiny DOM so label/id relationships can be resolved the way assistive
technology resolves them.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("flask")

from app_web.blueprints import pages
from app_web.security import generate_csrf_token
from app_web.server import create_app

ROOT = Path(__file__).resolve().parents[1]
I18N_JS = ROOT / "app_web" / "static" / "js" / "i18n.js"
FORM_PAGES = ("/", "/error", "/fit", "/stats", "/roots")
# Minimal valid PDF header, base64 — enough for the template to render the
# preview iframe; the browser-side embed code is not exercised here.
_FAKE_PDF_B64 = "JVBERi0xLjQK"


# --------------------------------------------------------------------------
# Tiny DOM
# --------------------------------------------------------------------------


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str | None], parent: "_Node | None") -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[_Node | str] = []

    def get(self, name: str) -> str:
        value = self.attrs.get(name)
        return "" if value is None else value

    def iter(self):
        yield self
        for child in self.children:
            if isinstance(child, _Node):
                yield from child.iter()

    def text(self) -> str:
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in ("script", "style"):
                parts.append(child.text())
        return " ".join(" ".join(parts).split())


class _DomBuilder(HTMLParser):
    _VOID = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("#document", {}, None)
        self._stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, dict(attrs), self._stack[-1])
        self._stack[-1].children.append(node)
        if tag not in self._VOID:
            self._stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._stack[-1].children.append(_Node(tag, dict(attrs), self._stack[-1]))

    def handle_endtag(self, tag):
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        self._stack[-1].children.append(data)


def _parse(html: str) -> _Node:
    builder = _DomBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def _accessible_name(control: _Node, root: _Node) -> str:
    """Name from aria-labelledby, aria-label, label[for] or a wrapping label."""
    by_id = {node.get("id"): node for node in root.iter() if node.get("id")}
    labelledby = control.get("aria-labelledby").split()
    if labelledby:
        return " ".join(by_id[ref].text() for ref in labelledby if ref in by_id).strip()
    if control.get("aria-label").strip():
        return control.get("aria-label").strip()
    control_id = control.get("id")
    if control_id:
        labels = [n for n in root.iter() if n.tag == "label" and n.get("for") == control_id]
        text = " ".join(label.text() for label in labels).strip()
        if text:
            return text
    ancestor = control.parent
    while ancestor is not None:
        if ancestor.tag == "label":
            return ancestor.text()
        ancestor = ancestor.parent
    return ""


def _i18n_languages() -> dict[str, str]:
    """Source text of the zh and en dictionaries in i18n.js."""
    text = I18N_JS.read_text(encoding="utf-8")
    zh_start = text.index("    zh: {")
    en_start = text.index("    en: {")
    end = text.index("  };", en_start)
    return {"zh": text[zh_start:en_start], "en": text[en_start:end]}


def _assert_i18n_keys_defined(*keys: str) -> None:
    languages = _i18n_languages()
    missing = [
        f"{lang}:{key}"
        for key in keys
        for lang, block in languages.items()
        if f"'{key}':" not in block
    ]
    assert missing == [], f"i18n keys missing a translation: {missing}"


def _describe(control: _Node) -> str:
    keys = ("id", "name", "type", "class")
    return "<" + control.tag + " " + " ".join(
        f'{k}="{control.get(k)}"' for k in keys if control.get(k)
    ) + ">"


# --------------------------------------------------------------------------
# Rendering helpers
# --------------------------------------------------------------------------


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _post(client, path: str, data: dict[str, str]):
    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    payload = {"csrf_token": token}
    payload.update(data)
    return client.post(path, data=payload)


def _fake_results(monkeypatch) -> None:
    """Replace the compute layer so result pages render instantly."""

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
            pdf_b64=_FAKE_PDF_B64,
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
            pdf_b64=_FAKE_PDF_B64,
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
            pdf_b64=_FAKE_PDF_B64,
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
            pdf_b64=_FAKE_PDF_B64,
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


def _render_get(client, path: str) -> str:
    response = client.get(path)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _render_result(client, monkeypatch, path: str) -> str:
    _fake_results(monkeypatch)
    response = _post(client, path, _RESULT_POSTS[path])
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<section class="results">' in html
    return html


# --------------------------------------------------------------------------
# L5b-4 · A11Y-WEB-001 — every form control has an accessible name
# --------------------------------------------------------------------------


def _unnamed_controls(html: str) -> list[str]:
    root = _parse(html)
    missing = []
    for node in root.iter():
        if node.tag not in ("input", "select", "textarea"):
            continue
        if node.tag == "input" and node.get("type").lower() == "hidden":
            continue
        if not _accessible_name(node, root):
            missing.append(_describe(node))
    return missing


@pytest.mark.parametrize("path", FORM_PAGES)
def test_every_form_control_has_an_accessible_name(client, path):
    assert _unnamed_controls(_render_get(client, path)) == []


@pytest.mark.parametrize("path", FORM_PAGES)
def test_every_result_page_control_has_an_accessible_name(client, monkeypatch, path):
    assert _unnamed_controls(_render_result(client, monkeypatch, path)) == []


@pytest.mark.parametrize("path", ("/", "/error", "/fit", "/stats"))
def test_group_size_uses_a_real_label_element(client, path):
    root = _parse(_render_get(client, path))
    group_inputs = [n for n in root.iter() if n.tag == "input" and n.get("id").endswith("latex_group_size")]
    assert len(group_inputs) == 1
    control = group_inputs[0]
    labels = [n for n in root.iter() if n.tag == "label" and n.get("for") == control.get("id")]
    assert labels, "分组位数 must be a <label for=...> so clicking it focuses the input"
    assert labels[0].get("data-i18n") == "extrap.groupSizeLabel"


@pytest.mark.parametrize("path", ("/", "/error", "/fit", "/stats"))
def test_caption_input_has_its_own_translatable_label(client, path):
    root = _parse(_render_get(client, path))
    captions = [n for n in root.iter() if n.tag == "input" and "data-caption-input" in n.attrs]
    assert len(captions) == 1
    caption = captions[0]
    labels = [n for n in root.iter() if n.tag == "label" and n.get("for") == caption.get("id")]
    assert labels, "the caption text box needs its own label, not just the adjacent checkbox text"
    assert labels[0].get("data-i18n"), "caption label must be translatable"
    # The 'use caption' checkbox keeps its own, different name.
    checkbox = next(n for n in root.iter() if "data-caption-checkbox" in n.attrs)
    assert _accessible_name(checkbox, root) != _accessible_name(caption, root)
    _assert_i18n_keys_defined(labels[0].get("data-i18n"))


# --------------------------------------------------------------------------
# L5b-6 · A11Y-WEB-STATUS — announced status, visible failures, iframe titles
# --------------------------------------------------------------------------


def _flash_nodes(html: str) -> list[_Node]:
    return [n for n in _parse(html).iter() if "flash" in n.get("class").split()]


def test_error_flash_is_announced_as_an_alert(client):
    response = _post(client, "/roots", {"root_equations": "", "root_unknowns": "x = 1"})
    flashes = _flash_nodes(response.get_data(as_text=True))
    assert flashes, "expected the missing-equations flash message"
    for node in flashes:
        assert node.get("role") == "alert", _describe(node)


def test_non_error_flash_is_announced_as_a_status(client):
    # /docs-site flashes an "info" message and redirects to the docs index.
    response = client.get("/docs-site", follow_redirects=True)
    flashes = _flash_nodes(response.get_data(as_text=True))
    assert flashes, "expected the docs-site info flash message"
    for node in flashes:
        assert node.get("role") == "status", _describe(node)


def test_root_solving_failure_message_is_announced(client, monkeypatch):
    monkeypatch.setattr(
        pages,
        "_run_root_solving",
        lambda form, *, lang: SimpleNamespace(
            mode="scalar",
            mp_precision=30,
            backend="mpmath",
            failure="未收敛 / Did not converge",
            roots=[],
            warnings=[],
            latex_text="",
        ),
    )
    response = _post(client, "/roots", _RESULT_POSTS["/roots"])
    flashes = _flash_nodes(response.get_data(as_text=True))
    assert flashes
    for node in flashes:
        assert node.get("role") == "alert", _describe(node)


@pytest.mark.parametrize("path", ("/", "/error", "/fit", "/stats"))
def test_pdf_preview_iframe_has_a_translatable_title(client, monkeypatch, path):
    frames = [n for n in _parse(_render_result(client, monkeypatch, path)).iter() if n.tag == "iframe"]
    assert frames, "a result with a PDF must render the preview iframe"
    for frame in frames:
        assert frame.get("title").strip(), _describe(frame)
        key = frame.get("data-i18n-title")
        assert key, "the iframe title must follow the UI language"
        _assert_i18n_keys_defined(key)


def test_every_template_iframe_declares_a_title():
    for template in sorted((ROOT / "app_web" / "templates").glob("*.html")):
        for frame in (n for n in _parse(template.read_text(encoding="utf-8")).iter() if n.tag == "iframe"):
            assert frame.get("title").strip() and frame.get("data-i18n-title"), (
                f"{template.name}: {_describe(frame)}"
            )


@pytest.mark.parametrize("path", FORM_PAGES)
def test_copy_buttons_route_failures_to_the_visible_notice(client, monkeypatch, path):
    root = _parse(_render_result(client, monkeypatch, path))
    buttons = [n for n in root.iter() if n.tag == "button" and "copy-btn" in n.get("class").split()]
    assert buttons
    for button in buttons:
        assert "DataLabFeedback.copyCode(this)" in button.get("onclick"), button.get("onclick")
    sources = [n.get("src") for n in root.iter() if n.tag == "script"]
    assert any(src.endswith("/js/feedback.js") for src in sources), "feedback.js must be loaded"


@pytest.mark.parametrize("path", ("/", "/error", "/fit", "/stats"))
def test_pdf_embed_failure_branch_shows_a_visible_notice(client, monkeypatch, path):
    html = _render_result(client, monkeypatch, path)
    catches = [body for body in re.findall(r"catch \(e\) \{([^}]*)\}", html) if "PDF" in body]
    assert catches, "expected the PDF embed error handler"
    for body in catches:
        assert "DataLabFeedback.pdfPreviewFailed(container" in body, body


def test_feedback_messages_are_translated():
    _assert_i18n_keys_defined("feedback.copyFailed", "feedback.pdfPreviewFailed", "btn.copied")


def test_light_theme_flash_text_is_readable():
    css = (ROOT / "app_web" / "static" / "style.css").read_text(encoding="utf-8")
    match = re.search(r"\.theme-light \.flash\s*\{[^}]*color:\s*(#[0-9a-fA-F]{6})", css)
    assert match, "light theme must override the pale #ffb6b6 flash text"
    assert _contrast(match.group(1), "#ffffff") >= 4.5


def _relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)
