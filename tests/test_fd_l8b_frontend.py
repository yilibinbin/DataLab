"""L8b streaming UI contracts, rendered HTML and real JS in a DOM harness."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess

import pytest

from app_web.server import create_app

ROOT = Path(__file__).resolve().parents[1]


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


@pytest.mark.parametrize("path,page", [("/", "extrapolation"), ("/error", "error"),
                                         ("/fit", "fit"), ("/stats", "stats"),
                                         ("/roots", "roots")])
def test_forms_stream_and_progress_is_accessible(monkeypatch, path, page):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    with app.test_client() as client:
        response = client.get(path)
    assert response.status_code == 200
    dom = Tags()
    dom.feed(response.get_data(as_text=True))
    assert any(tag == "form" and attrs.get("data-stream-endpoint") == f"/api/run/{page}"
               for tag, attrs in dom.tags)
    status = next(attrs for _, attrs in dom.tags if attrs.get("id") == "stream-progress")
    assert status["role"] == "status" and status["aria-live"] == "polite"
    cancel = next(attrs for _, attrs in dom.tags if attrs.get("id") == "stream-cancel")
    assert cancel["type"] == "button"
    assert cancel["data-i18n"] == "stream.cancel"


@pytest.mark.parametrize("case", ["parser", "success", "duplicate", "cancel", "stale",
                                     "network", "status", "error", "unsupported", "eof",
                                     "bfcache", "submit_fallback", "language", "spreadsheet", "initial_pageshow", "normal_bfcache"])
def test_stream_javascript_behavior(case):
    node = shutil.which("node") or "/opt/homebrew/bin/node"
    result = subprocess.run([node, str(ROOT / "tests/fd_l8b_frontend.cjs"), case],
                            cwd=ROOT, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
