"""DataLab CLI main entry point.

Exposes ``datalab batch config.yml`` (installed console script) and
``python -m cli batch config.yml`` (module-run form for packaging
that skips console-script installation).

Pattern: argparse dispatch to sub-command handlers. Each handler
returns a non-zero exit code on failure so scripts can cascade.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import traceback
import uuid
from pathlib import Path
from typing import Optional, Sequence

from cli.batch_config import BatchJob
from shared.bilingual import _dual_msg

__all__ = ["main", "run_batch_file"]

_logger = logging.getLogger(__name__)


_REMOVED_FIT_MODELS = frozenset({"auto", "auto_fit", "log_poly", "exp_combo"})
_CLI_MODEL_ALIASES = {
    "poly": "polynomial",
    "polynomial": "polynomial",
    "linear": "polynomial",
    "quadratic": "polynomial",
    "cubic": "polynomial",
    "inverse": "inverse_power",
    "inverse_power": "inverse_power",
}
_POLYNOMIAL_DEGREES = {
    "linear": 1,
    "poly": 1,
    "quadratic": 2,
    "cubic": 3,
}
_SUPPORTED_CLI_MODEL_INPUTS = frozenset(
    {"linear", "poly", "quadratic", "cubic", "inverse", "inverse_power"}
)


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


_PLAIN_DECIMAL_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_EXPONENT_SUFFIX_RE = re.compile(r"[eE][+-]?\d+$")
_DOT_GROUPED_INTEGER_RE = re.compile(r"[+-]?\d{1,3}(?:\.\d{3})+")


def _decimal_text(raw: str, parsed: Optional[float]) -> Optional[str]:
    """Exact decimal spelling of one CSV cell, or ``None`` if it is not a finite number.

    ``parse_clipboard_tabular`` decides how a cell reads (US vs EU separators)
    but hands back a binary64 ``float``; only the text carries the digits beyond
    ~17 significant figures. Cells whose separators are locale-ambiguous keep the
    plain spelling that agrees with the shared parser's reading.
    """
    exponent_match = _EXPONENT_SUFFIX_RE.search(raw)
    exponent = exponent_match.group() if exponent_match else ""
    mantissa = raw[: len(raw) - len(exponent)]
    if "," not in mantissa and not _DOT_GROUPED_INTEGER_RE.fullmatch(mantissa):
        candidates = [raw]
    elif parsed is None:
        return None
    else:
        candidates = [
            mantissa.replace(",", "") + exponent,
            mantissa.replace(".", "").replace(",", ".") + exponent,
        ]
    for candidate in candidates:
        if not _PLAIN_DECIMAL_RE.fullmatch(candidate):
            continue
        # A plain literal is finite in mpmath even past the binary64 range,
        # where the shared parser reports ``None`` (``1e400``).
        if parsed is None or float(candidate) == parsed:
            return candidate
    return None


def _read_xy_csv(path: Path) -> tuple[list[str], list[str]]:
    """Minimal CSV reader for the CLI: expects an ``x,y`` header and
    2 numeric columns. Uses ``shared.parsing.parse_clipboard_tabular``
    so the CSV parsing is shared with the desktop's paste flow — one
    parser to maintain.

    Values come back as plain decimal text: callers build ``mp.mpf`` inside
    the job's ``precision_guard`` so no digit is lost to binary64.
    """
    text = path.read_text(encoding="utf-8")
    from shared.parsing import parse_clipboard_tabular

    result = parse_clipboard_tabular(text)
    if len(result.rows) == 0:
        raise ValueError(
            _dual_msg(f"{path} 中没有数据行。", f"No data rows found in {path}")
        )
    # Accept first two numeric columns; ignore extras.
    xs: list[str] = []
    ys: list[str] = []
    for row_number, (raw_row, parsed_row) in enumerate(
        zip(result.raw_rows, result.rows), 1
    ):
        raw_pair = (list(raw_row) + ["", ""])[:2]
        if not raw_pair[0] and not raw_pair[1]:
            continue  # blank filler row (spreadsheet exports end with ",,")
        parsed_pair = (list(parsed_row) + [None, None])[:2]
        values: list[str] = []
        for column, raw, parsed in zip(("x", "y"), raw_pair, parsed_pair):
            value = _decimal_text(raw, parsed)
            if value is None:
                raise ValueError(
                    _dual_msg(
                        f"{path}：第 {row_number} 个数据行的 {column} 值 {raw!r} 不是有限数值。",
                        f"{path}: data row {row_number} has a non-finite or "
                        f"non-numeric {column} value {raw!r}.",
                    )
                )
            values.append(value)
        xs.append(values[0])
        ys.append(values[1])
    if len(xs) < 2:
        raise ValueError(
            _dual_msg(
                f"{path}：至少需要 2 个同时含 x 和 y 数值的数据行。",
                f"{path}: need at least 2 data rows with both x and y numeric",
            )
        )
    return xs, ys


def _serialize_mpf(value: object, precision: int) -> object:
    from mpmath import mp

    # str(mpf) emits only ambient-mp.dps digits, silently truncating a
    # high-precision result; nstr at the requested precision preserves it.
    return mp.nstr(value, precision) if hasattr(value, "_mpf_") else value


def _run_fit(job: BatchJob) -> dict[str, object]:
    """Execute a single explicit CLI fit."""
    from mpmath import mp

    from fitting import build_inverse_series_definition, build_polynomial_definition
    from fitting.auto_models import (
        fit_linear_model,
    )
    from shared.precision import precision_guard

    raw_model = job.model.strip()
    model_key = raw_model.lower()
    if model_key in _REMOVED_FIT_MODELS:
        raise ValueError(
            f"Job {job.name!r}: model {raw_model!r} has been removed. "
            "Choose a CLI-supported explicit model: linear, poly, quadratic, "
            "cubic, inverse, or inverse_power."
        )

    canonical_model = _CLI_MODEL_ALIASES.get(model_key, model_key)
    if model_key not in _SUPPORTED_CLI_MODEL_INPUTS:
        available = ", ".join(sorted(_SUPPORTED_CLI_MODEL_INPUTS))
        raise ValueError(
            f"Job {job.name!r}: unknown model {job.model!r}. "
            f"Supported CLI batch models: {available}. "
            "Use the desktop or web UI for other explicit DataLab models."
        )
    if canonical_model == "polynomial":
        degree = _POLYNOMIAL_DEGREES.get(model_key)
        if degree is None:
            raise ValueError(
                f"Job {job.name!r}: model {raw_model!r} is ambiguous in CLI batch mode. "
                "Use 'linear', 'quadratic', or 'cubic'."
            )
        definition = build_polynomial_definition(degree)
    elif canonical_model == "inverse_power":
        definition = build_inverse_series_definition(1, 3)
    else:
        raise ValueError(
            f"Job {job.name!r}: model {canonical_model!r} is an explicit "
            "DataLab model, but this CLI batch runner currently supports "
            "only polynomial and inverse_power fits. Use the desktop or web "
            "UI for this model."
        )

    x_text, y_text = _read_xy_csv(job.data_path)
    with precision_guard(job.precision):
        xs = [mp.mpf(value) for value in x_text]
        ys = [mp.mpf(value) for value in y_text]
        fit_result = fit_linear_model(
            definition, xs, ys, precision=job.precision
        )
        params, errors_stat, errors_sys = (
            {k: _serialize_mpf(v, job.precision) for k, v in (values or {}).items()}
            for values in (
                fit_result.params,
                fit_result.param_errors_stat,
                fit_result.param_errors_sys,
            )
        )
    return {
        "job_name": job.name,
        "operation": "fit",
        "model": canonical_model,
        "model_label": definition.label,
        "data_path": str(job.data_path),
        "n_points": len(xs),
        "precision": job.precision,
        "params": params,
        "param_errors_stat": errors_stat,
        "param_errors_sys": errors_sys,
    }


def _run_calc(job: BatchJob) -> dict[str, object]:
    """Execute a sequence-extrapolation calc via the Wynn-ε accelerator.

    For the CLI we keep this minimal — richer options (Richardson,
    Levin, power-law) are available through the desktop GUI. The
    method hard-defaults to ``wynn_epsilon``; future iterations can
    expose ``method`` via the YAML schema.
    """
    from mpmath import mp

    from extrapolation_methods.accelerators import (
        SequenceAcceleratorConfig,
        apply_sequence_accelerator,
    )
    from shared.precision import precision_guard

    _, y_text = _read_xy_csv(job.data_path)
    if len(y_text) < 3:
        raise ValueError(
            f"Job {job.name!r}: calc needs at least 3 points, got {len(y_text)}"
        )

    # Wrap parsing, compute AND serialization in the precision guard so the
    # CSV digits are kept, the accelerator runs at, and the limit/metadata are
    # rendered at, the requested precision regardless of the ambient mp.dps
    # the CLI process happens to be at.
    with precision_guard(job.precision):
        ys = [mp.mpf(value) for value in y_text]
        config = SequenceAcceleratorConfig(precision=job.precision)
        result = apply_sequence_accelerator("wynn_epsilon", ys, config)
        limit_text = _serialize_mpf(result.value, job.precision)
        metadata = {
            k: _serialize_mpf(v, job.precision) for k, v in (result.metadata or {}).items()
        }

    return {
        "job_name": job.name,
        "operation": "calc",
        "method": "wynn_epsilon",
        "data_path": str(job.data_path),
        "precision": job.precision,
        "limit": limit_text,
        "metadata": metadata,
    }


def _dispatch(job: BatchJob) -> dict[str, object]:
    """Route to the operation-specific runner."""
    if job.operation == "fit":
        return _run_fit(job)
    if job.operation == "calc":
        return _run_calc(job)
    # load_batch_config already rejects unknown operations, but
    # defense-in-depth:
    raise ValueError(f"Unhandled operation: {job.operation!r}")


def run_batch_file(config_path: Path) -> int:
    """Execute all jobs in a batch YAML. Returns 0 on success,
    non-zero on any job failure (first failure stops the batch)."""
    from cli.batch_config import load_batch_config

    try:
        config = load_batch_config(Path(config_path))
    except (FileNotFoundError, ValueError, ImportError) as exc:
        _logger.error("Failed to load batch config: %s", exc)
        return 2

    failures = 0
    for job in config.jobs:
        _logger.info("Running job %r (%s)", job.name, job.operation)
        try:
            result = _dispatch(job)
        except Exception as exc:  # noqa: BLE001
            _logger.error("Job %r failed: %s", job.name, exc)
            _logger.debug("Traceback:\n%s", traceback.format_exc())
            failures += 1
            continue

        out_path = job.output_dir / f"{job.name}.json"
        try:
            job.output_dir.mkdir(parents=True, exist_ok=True)
            _write_text_atomic(out_path, json.dumps(result, indent=2))
        except OSError as exc:
            _logger.error(
                "%s",
                _dual_msg(
                    f"作业 {job.name!r} 写入 {out_path} 失败：{exc}",
                    f"Job {job.name!r} failed to write {out_path}: {exc}",
                ),
            )
            failures += 1
            continue
        _logger.info("  → wrote %s", out_path)

    return 0 if failures == 0 else 1


def _write_text_atomic(path: Path, text: str) -> None:
    """Replace ``path`` with ``text`` without ever exposing a partial file.

    The temp file sits next to the target so ``os.replace`` is an atomic
    rename; exclusive-create ``open`` keeps the umask-derived permissions of
    ``Path.write_text``. On any failure the previous file is left untouched.
    """
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    handle = open(tmp_path, "x", encoding="utf-8")
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datalab",
        description=(
            "DataLab command-line interface — headless batch mode for "
            "the GUI's computation flows. See docs/web/deploy.md for "
            "usage examples."
        ),
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Enable DEBUG-level logging",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    batch_p = subparsers.add_parser(
        "batch",
        help="Run all jobs in a YAML config non-interactively",
    )
    batch_p.add_argument(
        "config", type=Path,
        help="Path to batch YAML config file",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point. Returns the exit code; ``cli.__main__`` calls
    ``sys.exit(main())``."""
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse exits directly on --help
        return int(exc.code or 0)

    _configure_logging(args.verbose)

    if args.command == "batch":
        return run_batch_file(args.config)

    parser.print_help()
    return 2
