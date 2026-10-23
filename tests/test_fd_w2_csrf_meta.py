"""Wave 2 prerequisite: every page exposes the CSRF token for fetch/XHR clients."""

from __future__ import annotations

from html.parser import HTMLParser

import pytest


class _MetaCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metas: dict[str, str] = {}
        self.hidden_tokens: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "meta" and "name" in values:
            self.metas[values["name"]] = values.get("content", "")
        if tag == "input" and values.get("name") == "csrf_token":
            self.hidden_tokens.append(values.get("value", ""))


@pytest.fixture
def client():
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


@pytest.mark.parametrize("path", ["/", "/error", "/fit", "/stats", "/roots"])
def test_pages_expose_csrf_meta_matching_the_form_token(client, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    parser = _MetaCollector()
    parser.feed(response.get_data(as_text=True))
    token = parser.metas.get("csrf-token")
    assert token
    assert parser.hidden_tokens and all(value == token for value in parser.hidden_tokens)
