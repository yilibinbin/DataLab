"""The capability matrix and the collaboration guide are published in both docs entry points."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("flask")

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client() -> Any:
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("slug", ["capabilities", "collaboration"])
def test_new_docs_pages_are_registered_with_both_languages(slug: str) -> None:
    from app_web.blueprints.docs import DOCS_PAGES

    entry = next(page for page in DOCS_PAGES if page["slug"] == slug)
    assert set(entry["title"]) == {"zh", "en"}
    for name in (f"{slug}.md", f"{slug}.zh.md", f"{slug}.en.md"):
        assert (ROOT / "docs/web" / name).is_file(), name
    assert f"{slug}.md" in (ROOT / "mkdocs.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "slug,lang,expected",
    [
        ("capabilities", "zh", "能力矩阵"),
        ("capabilities", "en", "Capability matrix"),
        ("collaboration", "en", "DATALAB_ENABLE_COLLAB"),
    ],
)
def test_new_docs_pages_render(client: Any, slug: str, lang: str, expected: str) -> None:
    response = client.get(f"/docs/{slug}?lang={lang}")
    assert response.status_code == 200
    assert expected in response.get_data(as_text=True)


def test_capability_matrix_covers_every_web_page_and_desktop_only_feature() -> None:
    for lang in ("zh", "en"):
        text = (ROOT / f"docs/web/capabilities.{lang}.md").read_text(encoding="utf-8")
        for token in ("DATALAB_WEB_MAX_DPS", "DATALAB_WEB_MAX_MC_SAMPLES", "DATALAB_ENABLE_COLLAB", "wynn_epsilon"):
            assert token in text, (lang, token)
