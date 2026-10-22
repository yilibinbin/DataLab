"""Shared helpers for lane-L5a web tests (Flask client + node script runner).

There is no browser automation and no npm dependency: rendered pages are parsed
with :mod:`html.parser`, rebuilt inside ``tests/fixtures/fd_l5a/fake_dom.js`` and
the page's own scripts run there. Node-based tests skip when ``node`` is absent.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
FAKE_DOM_JS = ROOT / "tests" / "fixtures" / "fd_l5a" / "fake_dom.js"
STATIC_ROOT = ROOT / "app_web" / "static"


def make_client() -> Any:
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def post_form(client: Any, path: str, data: dict[str, str]) -> Any:
    from app_web.security import generate_csrf_token

    token = generate_csrf_token()
    with client.session_transaction() as session:
        session["csrf_token"] = token
    payload = {"csrf_token": token}
    payload.update(data)
    return client.post(path, data=payload)

_VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr",
}


class _PageParser(HTMLParser):
    """Build a JSON element tree of ``<body>`` plus the ordered script list."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.body: dict[str, Any] | None = None
        self.scripts: list[dict[str, Any]] = []
        self._stack: list[dict[str, Any]] = []
        self._script: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            attr_map = dict(attrs)
            self._script = {
                "src": attr_map.get("src"),
                "async": "async" in attr_map,
                "defer": "defer" in attr_map,
                "inline": None if attr_map.get("src") else "",
            }
            return
        if tag == "style" or self._script is not None:
            return
        node: dict[str, Any] = {"tag": tag, "attrs": [[k, v] for k, v in attrs], "children": []}
        if tag == "body":
            self.body = node
            self._stack = [node]
            return
        if not self._stack:
            return
        self._stack[-1]["children"].append(node)
        if tag not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)
            return
        if self._stack and self._script is None:
            self._stack[-1]["children"].append({"tag": tag, "attrs": [[k, v] for k, v in attrs], "children": []})

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            if self._script is not None:
                self.scripts.append(self._script)
            self._script = None
            return
        if tag in _VOID_TAGS or not self._stack:
            return
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index]["tag"] == tag:
                del self._stack[index:]
                break

    def handle_data(self, data: str) -> None:
        if self._script is not None:
            if self._script["inline"] is not None:
                self._script["inline"] += data
            return
        if self._stack:
            self._stack[-1]["children"].append({"text": data})


def parse_page(html: str) -> dict[str, Any]:
    """Return ``{"body": tree, "scripts": [...]}`` for a rendered HTML page."""

    parser = _PageParser()
    parser.feed(html)
    parser.close()
    assert parser.body is not None, "rendered page has no <body>"
    return {"body": parser.body, "scripts": parser.scripts}


def script_srcs(html: str) -> list[dict[str, Any]]:
    """Ordered external ``<script src>`` tags (head and body) of a rendered page."""

    return [script for script in parse_page(html)["scripts"] if script["src"]]


def node_or_skip() -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not available")
    return node


def run_node(script: str, payload: Any = None, *, timeout: float = 120.0) -> Any:
    """Run an async JS snippet with the fake-DOM harness and return its emitted JSON.

    Inside the snippet: ``H`` is the harness module, ``STATIC_ROOT`` the static
    folder, ``PAYLOAD`` the JSON payload; call ``H.emit(value)`` once.
    """

    node = node_or_skip()
    program = (
        f"const H = require({json.dumps(str(FAKE_DOM_JS))});\n"
        f"const STATIC_ROOT = {json.dumps(str(STATIC_ROOT))};\n"
        "const PAYLOAD = H.readPayload();\n"
        "(async () => {\n"
        f"{script}\n"
        "})().catch((err) => { console.error(err && err.stack ? err.stack : err); process.exitCode = 1; });\n"
    )
    completed = subprocess.run(
        [node, "-e", program],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=ROOT,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"node exited with {completed.returncode}\nSTDERR:\n{completed.stderr}\nSTDOUT:\n{completed.stdout}"
        )
    results = [line for line in completed.stdout.splitlines() if line.startswith("@@RESULT ")]
    assert results, f"node emitted no result\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
    return json.loads(results[-1][len("@@RESULT "):])


def node_check(path: Path) -> None:
    """Assert ``node --check`` accepts a JS file."""

    node = node_or_skip()
    completed = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
