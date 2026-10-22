"""``node --check`` for the browser scripts lane L5a touches (and its fake DOM)."""

from __future__ import annotations

import pytest

from fd_l5a_support import FAKE_DOM_JS, STATIC_ROOT, node_check

JS_FILES = [
    STATIC_ROOT / "ui_specs.js",
    STATIC_ROOT / "js" / "i18n.js",
    FAKE_DOM_JS,
]


@pytest.mark.parametrize("path", JS_FILES, ids=lambda path: path.name)
def test_javascript_parses(path):
    assert path.is_file(), path
    node_check(path)
