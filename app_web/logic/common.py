from __future__ import annotations

import base64
from collections.abc import Mapping as MappingABC
from collections.abc import Sequence as SequenceABC
from decimal import Decimal, InvalidOperation
import io
import logging
import os
import re
from typing import TYPE_CHECKING, Iterable

from .._security_shim import validate_text_size

from shared.compute_budget import ComputeBudgetError
from shared.bilingual import _dual_msg, split_dual

_logger = logging.getLogger(__name__)
WEB_DEFAULT_MAX_DPS = 2000
WEB_DEFAULT_MAX_MC_SAMPLES = 200_000
WEB_DEFAULT_MAX_MC_WORK = 20_000_000
_MONTE_CARLO_METHODS = frozenset({"mc", "montecarlo", "monte_carlo", "monte-carlo"})
_WEB_DIGIT_FIELDS = frozenset({
    "latex_precision", "result_digits", "error_latex_precision", "error_result_digits",
    "fit_latex_precision", "fit_result_digits", "stats_digits", "stats_uncertainty_digits",
    "root_display_digits", "root_uncertainty_digits",
})
_WEB_LATEX_GROUP_FIELDS = frozenset({
    "latex_group_size", "error_latex_group_size", "fit_latex_group_size",
    "stats_latex_group_size",
})
# Same range as the form inputs (max="12") and the desktop spin boxes.
WEB_LATEX_GROUP_SIZE_MAX = 12
_WEB_LIMIT_FIELD_LABELS = {
    "latex_precision": ("LaTeX 输入小数位数", "LaTeX input decimals"),
    "error_latex_precision": ("LaTeX 输入小数位数", "LaTeX input decimals"),
    "fit_latex_precision": ("LaTeX 输入小数位数", "LaTeX input decimals"),
    "stats_digits": ("LaTeX 显示位数", "LaTeX display digits"),
    "result_digits": ("不确定度有效位数", "Uncertainty significant digits"),
    "error_result_digits": ("不确定度有效位数", "Uncertainty significant digits"),
    "fit_result_digits": ("不确定度有效位数", "Uncertainty significant digits"),
    "stats_uncertainty_digits": ("不确定度有效位数", "Uncertainty significant digits"),
    "root_uncertainty_digits": ("不确定度有效位数", "Uncertainty significant digits"),
    "root_display_digits": ("显示位数", "Display digits"),
    "latex_group_size": ("LaTeX 数字分组大小", "LaTeX digit group size"),
    "error_latex_group_size": ("LaTeX 数字分组大小", "LaTeX digit group size"),
    "fit_latex_group_size": ("LaTeX 数字分组大小", "LaTeX digit group size"),
    "stats_latex_group_size": ("LaTeX 数字分组大小", "LaTeX digit group size"),
}


def is_user_facing_value_error(exc: Exception) -> bool:
    """Allow only ValueErrors shaped like _dual_msg(Chinese, English)."""
    if not isinstance(exc, ValueError):
        return False
    left, separator, right = str(exc).partition(" / ")
    return bool(separator and left.strip() and right.strip()
                and re.search(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]", left))


def _input_error_with_context(exc: ValueError, zh: str, en: str) -> ValueError:
    """Attach input context without turning internal text into a user message."""
    if is_user_facing_value_error(exc):
        inner_zh, inner_en = split_dual(str(exc))
        zh, en = f"{zh}: {inner_zh}", f"{en}: {inner_en}"
    return ValueError(_dual_msg(zh, en))


def is_monte_carlo_method(method: str | None) -> bool:
    return (method or "taylor").strip().lower() in _MONTE_CARLO_METHODS


def _web_limit_from_env(name: str, default: int, hard_max: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        _logger.warning("Invalid %s=%r; using default %d", name, raw, default)
        return default
    if value < 1 and minimum == 1:
        _logger.warning("Invalid %s=%r; using default %d", name, raw, default)
        return default
    if value < minimum:
        _logger.warning("%s=%d is below minimum %d; clamping", name, value, minimum)
        return minimum
    if value > hard_max:
        _logger.warning("%s=%d exceeds core limit %d; clamping", name, value, hard_max)
        return hard_max
    return value


def web_limits() -> tuple[int, int, int]:
    """Return the Web precision, MC sample, and MC work limits."""
    from shared.precision import MAX_MC_SAMPLES, MAX_MC_WORK, MAX_MPMATH_DPS, MIN_MPMATH_DPS

    return (
        _web_limit_from_env("DATALAB_WEB_MAX_DPS", WEB_DEFAULT_MAX_DPS, MAX_MPMATH_DPS, MIN_MPMATH_DPS),
        _web_limit_from_env("DATALAB_WEB_MAX_MC_SAMPLES", WEB_DEFAULT_MAX_MC_SAMPLES, MAX_MC_SAMPLES),
        _web_limit_from_env("DATALAB_WEB_MAX_MC_WORK", WEB_DEFAULT_MAX_MC_WORK, MAX_MC_WORK),
    )


def _echo(value: object) -> str:
    """Bound user input echoed in errors so the bilingual message survives display truncation."""
    shown = str(value).strip()
    return shown if len(shown) <= 32 else shown[:32] + "…"


def parse_web_precision(raw: str | None, default: int = 16, *, ceiling: int | None = None) -> int:
    """Resolve defaults and reject explicit over-budget precision before locking."""
    from shared.precision import MIN_MPMATH_DPS

    max_dps = web_limits()[0]
    if ceiling is not None:
        max_dps = min(max_dps, ceiling)
    if raw is not None and raw.strip():
        try:
            decimal_value = Decimal(raw.strip())
        except InvalidOperation:
            decimal_value = None
        if decimal_value is not None and decimal_value.is_finite() and decimal_value == decimal_value.to_integral_value():
            if decimal_value > max_dps:
                shown = _echo(decimal_value)
                raise ComputeBudgetError(_dual_msg(
                    f"精度不能超过 {max_dps} 位（实际 {shown}）。",
                    f"Precision must not exceed {max_dps} digits (got {shown}).",
                ))
            if decimal_value < MIN_MPMATH_DPS:
                return MIN_MPMATH_DPS
    value = _parse_int(raw)
    if value is None:
        return max(MIN_MPMATH_DPS, min(default, max_dps))
    if value > max_dps:
        shown = _echo(value if value.bit_length() < 64 else raw)
        raise ComputeBudgetError(_dual_msg(
            f"精度不能超过 {max_dps} 位（实际 {shown}）。",
            f"Precision must not exceed {max_dps} digits (got {shown}).",
        ))
    return max(MIN_MPMATH_DPS, value)


def validate_web_form_limits(
    form,
    *,
    precision_field: str,
    mc_field: str | None = None,
    mc_data_text: str | None = None,
    mc_constants_text: str = "",
    mc_formula: str | None = None,
    mc_default_samples: int | None = None,
    mc_sample_limit: int | None = None,
    mc_work_enabled: bool = False,
    mc_work_multiplier: int | None = None,
    mc_work_limit: int | None = None,
) -> None:
    """Validate user-controlled resource fields before any mpmath lock."""
    _max_dps, max_samples, max_work = web_limits()
    parse_web_precision(form.get(precision_field))
    for name in _WEB_DIGIT_FIELDS & form.keys():
        # 0 keeps its existing meaning (the page default) for these fields.
        _validate_display_limit(form.get(name), name, _max_dps, minimum=0)
    for name in _WEB_LATEX_GROUP_FIELDS & form.keys():
        _validate_display_limit(form.get(name), name, WEB_LATEX_GROUP_SIZE_MAX, minimum=0)
    if mc_field is not None:
        sample_limit = min(max_samples, mc_sample_limit) if mc_sample_limit is not None else max_samples
        raw_samples = form.get(mc_field)
        if raw_samples is not None and str(raw_samples).strip():
            try:
                decimal_samples = Decimal(str(raw_samples).strip())
            except InvalidOperation:
                decimal_samples = None
            if (
                decimal_samples is not None
                and decimal_samples.is_finite()
                and decimal_samples == decimal_samples.to_integral_value()
                and decimal_samples > sample_limit
            ):
                shown = _echo(decimal_samples)
                raise ComputeBudgetError(_dual_msg(
                    f"Monte Carlo 样本数不能超过 {sample_limit}（实际 {shown}）。",
                    f"Monte Carlo sample count must not exceed {sample_limit} (got {shown}).",
                ))
        samples = _parse_int(raw_samples)
        if samples is None:
            samples = mc_default_samples
        if samples is not None and samples > sample_limit:
            raise ComputeBudgetError(
                _dual_msg(
                    f"Monte Carlo 样本数不能超过 {sample_limit}（实际 {samples}）。",
                    f"Monte Carlo sample count must not exceed {sample_limit} (got {samples}).",
                )
            )
        if mc_work_enabled and samples is not None and mc_work_multiplier is not None:
            work = samples * mc_work_multiplier
            work_limit = min(max_work, mc_work_limit) if mc_work_limit is not None else max_work
            if work > work_limit:
                raise ComputeBudgetError(_dual_msg(
                    f"Monte Carlo 工作量超过上限（{work} > {work_limit}）。",
                    f"Monte Carlo work exceeds the limit ({work} > {work_limit}).",
                ))
        elif mc_work_enabled and samples is not None and mc_data_text:
            from shared.error_propagation_engine import detect_used_error_propagation_inputs
            from shared.parsing import parse_name_value_pairs

            lines = [line for line in mc_data_text.splitlines() if line.strip()]
            if len(lines) > 1:
                # Dependency analysis only needs names; defer numeric parsing
                # until the guarded computation, including constant values.
                constants = dict.fromkeys(name for name, _value in parse_name_value_pairs(mc_constants_text))
                headers = lines[0].split()
                if mc_formula is None:
                    used_headers, used_constants = headers, list(constants)
                else:
                    used_headers, used_constants = detect_used_error_propagation_inputs(
                        headers, constants, mc_formula,
                    )
                variable_count = len(used_headers) + len(used_constants)
                row_count = len(lines) - 1
                work = row_count * variable_count * samples
                if work > max_work:
                    raise ComputeBudgetError(
                        _dual_msg(
                            f"Monte Carlo 工作量超过上限（{work} > {max_work}）。",
                            f"Monte Carlo work exceeds the limit ({work} > {max_work}).",
                        )
                    )


def _validate_display_limit(raw: object, field: str, maximum: int, *, minimum: int = 1) -> None:
    if raw is None or not str(raw).strip():
        return
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        return
    if not value.is_finite() or value != value.to_integral_value():
        return
    if value < minimum or value > maximum:
        shown = _echo(value)
        label_zh, label_en = _WEB_LIMIT_FIELD_LABELS.get(field, ("显示位数", "Display digits"))
        raise ComputeBudgetError(_dual_msg(
            f"{label_zh}必须在 {minimum} 到 {maximum} 之间（实际 {shown}）。",
            f"{label_en} must be between {minimum} and {maximum} (got {shown}).",
        ))

if TYPE_CHECKING:
    import mpmath as mp
    from collections.abc import Mapping, Sequence


def _mp_math():
    import mpmath as mp

    return mp


def _extract_data_text(form, files, allow_file: bool = True) -> str:
    """Prefer uploaded file content only when allowed; otherwise use textarea text."""
    if allow_file and "data_file" in files and files["data_file"]:
        file = files["data_file"]
        if getattr(file, "filename", ""):
            try:
                content = file.read().decode("utf-8")
                return validate_text_size(content, "上传文件")
            except OSError as exc:
                _logger.warning("Uploaded file could not be read", exc_info=True)
                raise ValueError(_dual_msg(
                    f"上传文件无法读取: {file.filename}",
                    f"Uploaded file could not be read: {file.filename}",
                )) from exc
            except ValueError as exc:
                raise _input_error_with_context(
                    exc,
                    f"上传文件无法读取为 UTF-8 文本: {file.filename}",
                    f"Uploaded file could not be decoded as UTF-8 text: {file.filename}",
                ) from exc
    text = (form.get("data_text") or "").strip()
    return validate_text_size(text, "数据文本")


def _extract_named_text(text_field: str, file_field: str, form, files, allow_file: bool = True) -> str:
    """Generic extractor for either textarea or file upload field."""
    if allow_file and file_field in files and files[file_field]:
        file = files[file_field]
        if getattr(file, "filename", ""):
            try:
                content = file.read().decode("utf-8")
                return validate_text_size(content, f"上传文件 ({file_field})")
            except OSError as exc:
                _logger.warning("Uploaded file could not be read", exc_info=True)
                raise ValueError(_dual_msg(
                    f"上传文件无法读取: {file.filename}",
                    f"Uploaded file could not be read: {file.filename}",
                )) from exc
            except ValueError as exc:
                raise _input_error_with_context(
                    exc,
                    f"上传文件无法读取为 UTF-8 文本: {file.filename}",
                    f"Uploaded file could not be decoded as UTF-8 text: {file.filename}",
                ) from exc
    text = (form.get(text_field) or "").strip()
    return validate_text_size(text, text_field)


def _parse_int(text: str | None) -> int | None:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    digits = text.lstrip("+-").replace("_", "").lstrip("0")
    if digits.isdigit() and len(digits) >= 19:
        raise ValueError(
            _dual_msg(
                f"无法解析整数: {_echo(text)}",
                f"Failed to parse integer: {_echo(text)}",
            )
        )
    try:
        return int(text)
    except Exception as exc:
        # Be tolerant to inputs like "80.0" or "1e2" coming from browsers.
        try:
            as_decimal = Decimal(text)
            if as_decimal.is_finite() and as_decimal != 0 and as_decimal.adjusted() >= 18:
                raise ValueError
            if as_decimal.is_finite() and as_decimal == as_decimal.to_integral_value():
                return int(as_decimal)
        except (InvalidOperation, ValueError):
            pass
        raise ValueError(_dual_msg(
            f"无法解析整数: {_echo(text)}",
            f"Failed to parse integer: {_echo(text)}",
        )) from exc


def _parse_bootstrap_seed(text: str | None) -> int | None:
    if text is None or not text.strip():
        return None
    value = text.strip()
    digits = value[1:] if value[:1] in {"+", "-"} else value
    if not digits or not digits.isdecimal():
        raise ValueError(_dual_msg(
            "Bootstrap 种子必须是整数。",
            "Bootstrap seed must be an integer.",
        ))
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(_dual_msg(
            "Bootstrap 种子必须是整数。",
            "Bootstrap seed must be an integer.",
        )) from exc


def _parse_precision(text: str | None, default: int | None = None) -> int | None:
    """Parse an mpmath-precision (dps) field from a request and CLAMP it to the app's bounded
    envelope [MIN_MPMATH_DPS, MAX_MPMATH_DPS].

    ``mp.dps`` is process-global and every compute route holds a serial lock while it runs, so an
    unbounded user value (e.g. 100_000_000) would set an absurd precision and stall the whole
    worker — a trivial DoS. Clamping at parse time (mirroring the SSE path's precision bounds)
    ensures the guard downstream can never receive a pathological value. Returns ``default`` when
    the field is absent/empty.
    """
    from shared.precision import MAX_MPMATH_DPS, MIN_MPMATH_DPS

    value = _parse_int(text)
    if value is None:
        return default
    return max(MIN_MPMATH_DPS, min(MAX_MPMATH_DPS, value))


def _parse_float(text: str | None) -> float | None:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception as exc:
        raise ValueError(
            _dual_msg(
                f"无法解析浮点数: {text}",
                f"Failed to parse float: {text}",
            )
        ) from exc


def _norm_token(token: str) -> str:
    return (
        token.replace("−", "-")
        .replace("—", "-")
        .replace("–", "-")
        .replace("＋", "+")
    )


def _is_checked(form, name: str, default: bool = False) -> bool:
    """
    Normalize checkbox state:

    - If the checkbox key is present, treat it as checked (unless explicitly false-ish).
    - If the key is absent in a non-empty submitted form, treat it as unchecked.
    - If the form is empty (e.g. initial GET render), fall back to default.
    """
    if form is None:
        return default
    if name in form:
        value = form.get(name)
        if value is None:
            return True
        normalized = str(value).strip().lower()
        if normalized in {"0", "false", "off", "no"}:
            return False
        return True

    # On a real submission, an unchecked checkbox is omitted from the POST body.
    # Honor that instead of "default", otherwise users cannot turn off default-on options.
    try:
        if len(form) > 0:
            return False
    except Exception:
        if bool(form):
            return False
    return default


def _format_number(value, digits: int = 10) -> str:
    try:
        return _mp_math().nstr(value, digits)
    except Exception:
        return str(value)


def _serialize_number(value, mp_precision: int | None = None) -> str:
    """Serialize raw/export values at computation precision, without a display cap."""
    try:
        mp = _mp_math()
        return mp.nstr(value, mp.mp.dps if mp_precision is None else int(mp_precision))
    except Exception:
        return str(value)


def _format_with_precision(value, mp_precision: int | None = None) -> str:
    """Compatibility entry point; display formatting uses ``_format_number``."""
    return _serialize_number(value, mp_precision)


def _generate_csv_from_rows(formatted_rows: list[dict[str, object]], headers: list[str] | None = None) -> str:
    """
    Generate CSV content from formatted result rows.

    Args:
        formatted_rows: List of dicts with keys like 'index', 'value', 'uncertainty', 'latex'
        headers: Optional custom headers. If None, uses keys from first row.

    Returns:
        CSV formatted string
    """
    if not formatted_rows:
        return ""

    import csv

    output = io.StringIO()

    # Determine headers
    if headers is None:
        # Use keys from first row (maintaining order: index, value, uncertainty, latex)
        first_row = formatted_rows[0]
        if "index" in first_row and "value" in first_row and "uncertainty" in first_row and "latex" in first_row:
            headers = ["index", "value", "uncertainty", "latex"]
        else:
            headers = list(first_row.keys())

    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    writer.writerows(formatted_rows)

    return output.getvalue()


def _latex_to_plain(text: str) -> str:
    text = text.replace(r"\,", "")
    text = re.sub(r"\\text\{([^}]*)\}", r"\1", text)
    return text.replace("\\", "")


def _split_result(result) -> tuple[mp.mpf, mp.mpf]:
    """Normalize result objects/tuples to (value, sigma)."""
    mp = _mp_math()
    if hasattr(result, "value") and hasattr(result, "uncertainty"):
        return mp.mpf(result.value), mp.mpf(result.uncertainty)
    if isinstance(result, (tuple, list)) and len(result) >= 2:
        return mp.mpf(result[0]), mp.mpf(result[1])
    return mp.mpf(result), mp.mpf("0")


def _format_rows(
    headers: list[str],  # noqa: ARG001 - kept for backward compatibility
    rows: Iterable[tuple[mp.mpf, ...]],
    results: Iterable,
    digits: int = 10,  # noqa: ARG001 - kept for backward compatibility
    uncertainty_digits: int | None = None,
    mp_precision: int | None = None,
) -> list[dict[str, object]]:
    """
    Format extrapolation results as 3-column format.

    Returns list of dicts with keys:
    - index: row number
    - value: numerical value (limited by mp_precision)
    - uncertainty: numerical uncertainty (limited by mp_precision)
    - latex: LaTeX formatted display with uncertainty
    """
    from datalab_latex.latex_formatting import format_result_with_uncertainty_latex

    formatted: list[dict[str, object]] = []
    for idx, (_row, result) in enumerate(zip(rows, results), 1):
        value, sigma = _split_result(result)
        latex = format_result_with_uncertainty_latex(value, sigma, uncertainty_digits)
        formatted.append(
            {
                "index": idx,
                "value": _serialize_number(value, mp_precision),
                "uncertainty": _serialize_number(sigma, mp_precision),
                "latex": _latex_to_plain(latex),
            }
        )
    return formatted


def _encode_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _core_payload_mapping(payload: object) -> Mapping[str, object]:
    """Return core envelope payload when it is mapping-like, otherwise empty."""
    if isinstance(payload, MappingABC):
        return payload
    return {}


def _core_failure_message(payload: object, default: str) -> str:
    """Extract a user-facing core failure message; internal handler errors fall back to ``default``."""
    mapping = _core_payload_mapping(payload)
    message = str(mapping.get("message") or default)
    if mapping.get("error_code") == "handler_exception" and mapping.get("error_category") != "user_input":
        _logger.error("Core handler failed (%s): %s", mapping.get("error_type", "unknown"), message)
        return default
    return message


def _merged_core_warnings(
    payload: object,
    result_warnings: Sequence[str] | None,
) -> list[str]:
    """Merge payload and envelope warnings without dropping either source."""
    merged: list[str] = []
    payload_warnings = _core_payload_mapping(payload).get("warnings")
    if isinstance(payload_warnings, str):
        merged.append(payload_warnings)
    elif isinstance(payload_warnings, SequenceABC):
        merged.extend(str(item) for item in payload_warnings)
    merged.extend(str(item) for item in (result_warnings or ()))
    deduped: list[str] = []
    seen: set[str] = set()
    for warning in merged:
        if not warning or warning in seen:
            continue
        seen.add(warning)
        deduped.append(warning)
    return deduped
