"""L1-2 (P1-13): CLI batch outputs must not collide or be left half-written.

Two jobs that resolve to the same ``<output_dir>/<name>.json`` used to
overwrite each other silently, and results were written with a plain
``write_text`` that truncates the previous file before the new bytes land.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _data_csv(tmp_path: Path, name: str = "data.csv") -> Path:
    path = tmp_path / name
    path.write_text("x,y\n1,2\n2,4.5\n3,6\n4,8.25\n", encoding="utf-8")
    return path


def _job_yaml(name: str, data_path: Path, output_dir: str) -> str:
    return f"""
  - name: {name}
    operation: fit
    data_path: {data_path}
    model: linear
    output_dir: {output_dir}
"""


def _write_config(tmp_path: Path, *jobs: str) -> Path:
    config = tmp_path / "batch.yml"
    config.write_text("jobs:" + "".join(jobs), encoding="utf-8")
    return config


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("result", "out"), ("result", "out/../out")),
        (("result", "out"), ("Result", "out")),
    ],
    ids=["same-resolved-dir", "case-variant-name"],
)
def test_load_batch_config_rejects_jobs_sharing_an_output_file(
    tmp_path: Path, first: tuple[str, str], second: tuple[str, str]
) -> None:
    from cli.batch_config import load_batch_config

    data = _data_csv(tmp_path)
    config = _write_config(
        tmp_path,
        _job_yaml(first[0], data, str(tmp_path / first[1])),
        _job_yaml("unrelated", data, str(tmp_path / "other")),
        _job_yaml(second[0], data, str(tmp_path / second[1])),
    )

    with pytest.raises(ValueError) as excinfo:
        load_batch_config(config)

    message = str(excinfo.value)
    assert " / " in message, f"expected bilingual _dual_msg text, got {message!r}"
    assert "#0" in message and "#2" in message, message
    assert "unrelated" not in message, message


def test_run_batch_with_conflicting_outputs_writes_nothing(tmp_path: Path) -> None:
    from cli.main import run_batch_file

    data = _data_csv(tmp_path)
    out_dir = tmp_path / "out"
    config = _write_config(
        tmp_path,
        _job_yaml("result", data, str(out_dir)),
        _job_yaml("result", data, str(out_dir)),
    )

    assert run_batch_file(config) == 2
    assert not out_dir.exists() or not any(out_dir.iterdir())


def test_distinct_outputs_in_one_directory_are_all_written(tmp_path: Path) -> None:
    from cli.main import run_batch_file

    data = _data_csv(tmp_path)
    out_dir = tmp_path / "out"
    config = _write_config(
        tmp_path,
        _job_yaml("first", data, str(out_dir)),
        _job_yaml("second", data, str(out_dir)),
    )

    assert run_batch_file(config) == 0
    assert sorted(path.name for path in out_dir.iterdir()) == ["first.json", "second.json"]


def test_failed_rename_keeps_previous_output_and_leaves_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cli.main import run_batch_file

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    previous = out_dir / "result.json"
    previous.write_text('{"previous": true}\n', encoding="utf-8")
    config = _write_config(tmp_path, _job_yaml("result", _data_csv(tmp_path), str(out_dir)))

    def _failing_replace(src: object, dst: object) -> None:
        raise OSError("simulated rename failure")

    monkeypatch.setattr(os, "replace", _failing_replace)

    assert run_batch_file(config) == 1
    assert previous.read_text(encoding="utf-8") == '{"previous": true}\n'
    assert sorted(path.name for path in out_dir.iterdir()) == ["result.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_FSIZE is POSIX-only")
def test_disk_full_mid_write_keeps_previous_output_and_leaves_no_temp_file(tmp_path: Path) -> None:
    """Cap the file size below the result JSON so the write fails part-way,
    like a full disk or exhausted quota."""
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    previous = out_dir / "result.json"
    previous.write_text('{"previous": true}\n', encoding="utf-8")
    config = _write_config(tmp_path, _job_yaml("result", _data_csv(tmp_path), str(out_dir)))
    script = textwrap.dedent(
        """
        import resource
        import sys
        from pathlib import Path

        from cli.main import run_batch_file

        _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (128, hard))
        sys.exit(run_batch_file(Path(sys.argv[1])))
        """
    )

    proc = subprocess.run(
        [sys.executable, "-c", script, str(config)],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert proc.returncode == 1, proc.stderr
    assert "Traceback" not in proc.stderr, proc.stderr
    assert previous.read_text(encoding="utf-8") == '{"previous": true}\n'
    assert sorted(path.name for path in out_dir.iterdir()) == ["result.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_result_file_permissions_follow_umask_like_write_text(tmp_path: Path) -> None:
    """Characterisation guard: the atomic writer must not tighten the result
    file to 0600 (``tempfile.mkstemp``'s default)."""
    from cli.main import run_batch_file

    out_dir = tmp_path / "out"
    config = _write_config(tmp_path, _job_yaml("result", _data_csv(tmp_path), str(out_dir)))
    umask = os.umask(0)
    os.umask(umask)

    assert run_batch_file(config) == 0

    assert (out_dir / "result.json").stat().st_mode & 0o777 == 0o666 & ~umask
