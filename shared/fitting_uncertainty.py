from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import mpmath as mp

from shared.bilingual import _dual_msg

# Parameter-error conventions recorded in ``FitResult.details["error_scaling"]``.
# absolute_sigma: weights are 1/sigma^2 of known measurement errors, cov = (J^T W J)^-1.
# reduced_chi2:   weighted, but cov = (J^T W J)^-1 * chi^2/dof (relative weights).
# unweighted:     no weights, cov = (J^T J)^-1 * chi^2/dof (noise from residuals).
ERROR_SCALING_ABSOLUTE_SIGMA = "absolute_sigma"
ERROR_SCALING_REDUCED_CHI2 = "reduced_chi2"
ERROR_SCALING_UNWEIGHTED = "unweighted"


def error_scaling_mode(*, weighted: bool, scale_errors_by_reduced_chi2: bool = False) -> str:
    """Single policy for the parameter-covariance convention of every fit path."""
    if not weighted:
        return ERROR_SCALING_UNWEIGHTED
    if scale_errors_by_reduced_chi2:
        return ERROR_SCALING_REDUCED_CHI2
    return ERROR_SCALING_ABSOLUTE_SIGMA


def covariance_scale_factor(mode: str, chi2: mp.mpf, dof: int) -> mp.mpf:
    """Factor multiplying (J^T W J)^-1 to obtain the parameter covariance."""
    if mode == ERROR_SCALING_ABSOLUTE_SIGMA:
        return mp.mpf("1")
    return chi2 / dof if dof > 0 else mp.nan


def uses_known_sigma(mode: str) -> bool:
    """AIC/BIC use the known-sigma (chi^2) likelihood exactly when errors are absolute."""
    return mode == ERROR_SCALING_ABSOLUTE_SIGMA


ERROR_SCALING_NOTE_ZH = "参数误差已按 √χ²_red 缩放"
ERROR_SCALING_NOTE_EN = "Parameter errors scaled by √χ²_red"
ERROR_SCALING_NOTE_LATEX = r"Parameter errors scaled by $\sqrt{\chi^2_{\mathrm{red}}}$."


def errors_scaled_by_reduced_chi2(details: object) -> bool:
    """True when a fit result's details record the sqrt(chi^2_red) rescaling."""
    return isinstance(details, Mapping) and details.get("error_scaling") == ERROR_SCALING_REDUCED_CHI2


@dataclass(frozen=True)
class FitUncertaintyState:
    data_sigmas: tuple[mp.mpf | None, ...]
    weights: tuple[mp.mpf, ...] | None
    weighted: bool


def fit_uncertainty_policy(
    sigma_values: Sequence[mp.mpf | None],
    *,
    weighted: bool,
) -> FitUncertaintyState:
    data_sigmas = [None if sigma is None else mp.mpf(sigma) for sigma in sigma_values]
    for idx, sigma in enumerate(data_sigmas, 1):
        if sigma is None:
            continue
        if not mp.isfinite(sigma) or sigma <= 0:
            raise ValueError(
                _dual_msg(
                    f"第 {idx} 行的不确定度必须为有限正数。",
                    f"Uncertainty on row {idx} must be a finite positive number.",
                )
            )
    if not weighted:
        return FitUncertaintyState(data_sigmas=tuple(data_sigmas), weights=None, weighted=False)
    if not data_sigmas:
        raise ValueError(
            _dual_msg(
                "未提供不确定度数据，无法执行加权拟合。",
                "No uncertainty data provided; cannot perform weighted fitting.",
            )
        )
    weights: list[mp.mpf] = []
    for idx, sigma in enumerate(data_sigmas, 1):
        if sigma is None:
            raise ValueError(
                _dual_msg(
                    f"第 {idx} 行缺少不确定度，无法执行加权拟合；请在数据中提供带不确定度的数值或包含 sigma/err 列。",
                    f"Row {idx} is missing uncertainty; cannot perform weighted fitting. Provide uncertainties or a sigma/err column.",
                )
            )
        weights.append(mp.mpf("1") / (sigma * sigma))
    return FitUncertaintyState(data_sigmas=tuple(data_sigmas), weights=tuple(weights), weighted=True)
