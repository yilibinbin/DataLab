"""git_index_python_sources must not deadlock on large bidirectional pipes (macOS)."""

from __future__ import annotations

import threading

from tools.release_import_hygiene import ROOT, git_index_python_sources


def test_git_index_python_sources_completes_promptly() -> None:
    result: dict[str, object] = {}

    def run() -> None:
        result["value"] = git_index_python_sources(ROOT)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(30)
    assert not worker.is_alive(), "git cat-file --batch pipe deadlocked"
    tracked, sources = result["value"]  # type: ignore[misc]
    assert tracked and set(sources) == set(tracked)
