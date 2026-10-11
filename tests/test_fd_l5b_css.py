"""L5b — CSS contracts for the web UI (focus visibility, narrow-screen navigation).

``style.css`` is parsed into (media, selector, declarations) rules; custom
properties are resolved per theme (``:root`` + ``.theme-dark`` /
``.theme-light``) and contrast uses the WCAG 2.x relative-luminance formula.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STYLE_CSS = ROOT / "app_web" / "static" / "style.css"
THEMES = ("dark", "light")
SURFACES = ("--bg", "--bg-alt", "--card")
INDICATOR_PROPERTIES = ("outline", "outline-color", "border-color", "box-shadow")
_FOCUS = re.compile(r":focus(?:-visible)?\b")


# --------------------------------------------------------------------------
# Mini CSS parser
# --------------------------------------------------------------------------


def _parse_rules(css: str, media: str | None = None) -> list[tuple[str | None, str, dict[str, str]]]:
    rules: list[tuple[str | None, str, dict[str, str]]] = []
    index = 0
    while True:
        open_brace = css.find("{", index)
        if open_brace < 0:
            return rules
        prelude = css[index:open_brace].strip()
        depth, close_brace = 0, open_brace
        for close_brace in range(open_brace, len(css)):
            if css[close_brace] == "{":
                depth += 1
            elif css[close_brace] == "}":
                depth -= 1
                if depth == 0:
                    break
        body = css[open_brace + 1 : close_brace]
        if prelude.startswith("@media"):
            rules.extend(_parse_rules(body, prelude))
        elif not prelude.startswith("@"):
            declarations = {}
            for part in body.split(";"):
                if ":" in part:
                    name, value = part.split(":", 1)
                    declarations[name.strip()] = value.strip()
            rules.append((media, " ".join(prelude.split()), declarations))
        index = close_brace + 1


def _rules() -> list[tuple[str | None, str, dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", STYLE_CSS.read_text(encoding="utf-8"), flags=re.S)
    return _parse_rules(css)


def _selectors(selector_list: str) -> list[str]:
    return [part.strip() for part in selector_list.split(",") if part.strip()]


def _theme_variables(rules) -> dict[str, dict[str, str]]:
    root = {}
    for media, selector, declarations in rules:
        if media is None and selector == ":root":
            root.update({k: v for k, v in declarations.items() if k.startswith("--")})
    themes = {}
    for theme in THEMES:
        variables = dict(root)
        for media, selector, declarations in rules:
            if media is None and selector == f".theme-{theme}":
                variables.update({k: v for k, v in declarations.items() if k.startswith("--")})
        themes[theme] = variables
    return themes


def _resolve_colors(value: str, variables: dict[str, str]) -> list[str]:
    """Hex colours in a declaration value, with var(--x) resolved; other colour
    syntaxes (rgba(), named colours) are returned verbatim so they fail."""
    for _ in range(5):
        value = re.sub(r"var\((--[\w-]+)\)", lambda m: variables.get(m.group(1), f"<undefined {m.group(1)}>"), value)
    found = re.findall(r"#[0-9a-fA-F]{6}\b|rgba?\([^)]*\)|hsla?\([^)]*\)|<undefined [^>]+>", value)
    named = [w for w in re.findall(r"\b[a-z]+\b", value) if w in {"transparent", "currentcolor", "white", "black"}]
    return found + named


def _relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# --------------------------------------------------------------------------
# L5b-7 · A11Y-FOCUS — focus indicators ≥ 3:1 in both themes
# --------------------------------------------------------------------------


def test_focus_ring_token_is_defined_per_theme_with_3_to_1_contrast():
    themes = _theme_variables(_rules())
    for theme in THEMES:
        variables = themes[theme]
        ring = variables.get("--focus-ring", "")
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", ring), f".theme-{theme} must define --focus-ring as hex"
        for surface in SURFACES:
            ratio = _contrast(ring, variables[surface])
            assert ratio >= 3.0, f"{theme}: --focus-ring {ring} on {surface} {variables[surface]} is {ratio:.2f}:1"


def test_every_focus_indicator_colour_meets_3_to_1_in_both_themes():
    rules = _rules()
    themes = _theme_variables(rules)
    failures = []
    for media, selector_list, declarations in rules:
        selectors = [s for s in _selectors(selector_list) if _FOCUS.search(s)]
        if not selectors:
            continue
        scoped = {t for t in THEMES if all(s.startswith(f".theme-{t} ") for s in selectors)}
        for prop in INDICATOR_PROPERTIES:
            value = declarations.get(prop, "")
            if not value or value in ("none", "0"):
                continue
            for theme in scoped or THEMES:
                variables = themes[theme]
                for color in _resolve_colors(value, variables):
                    if not color.startswith("#"):
                        failures.append(f"{theme}: {selector_list} {{{prop}: {value}}} uses non-opaque {color}")
                        continue
                    for surface in SURFACES:
                        ratio = _contrast(color, variables[surface])
                        if ratio < 3.0:
                            failures.append(
                                f"{theme}: {selector_list} {{{prop}: {value}}} {color} on "
                                f"{surface} {variables[surface]} = {ratio:.2f}:1"
                            )
    assert failures == []


def test_focus_styles_use_focus_visible():
    bare_focus = [
        selector
        for _media, selector_list, _declarations in _rules()
        for selector in _selectors(selector_list)
        if re.search(r":focus(?![-\w])", selector)
    ]
    assert bare_focus == []


@pytest.mark.parametrize(
    "target",
    ["a", "button", "input", "select", "textarea", "summary", "[tabindex]", '[contenteditable="true"]'],
)
def test_every_focusable_kind_has_a_focus_visible_rule(target):
    covered = [
        selector
        for media, selector_list, declarations in _rules()
        if media is None and "--focus-ring" in " ".join(declarations.values())
        for selector in _selectors(selector_list)
        if selector.endswith(f"{target}:focus-visible")
    ]
    assert covered, f"no :focus-visible rule using --focus-ring targets {target}"
