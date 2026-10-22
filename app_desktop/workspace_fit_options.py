"""Restore fitting options shared by workspace and recipe application."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def restore_fitting_option_checkboxes(window: Any, fitting: Mapping[str, Any]) -> None:
    # Missing keys in older workspaces/recipes restore the defaults.
    for attr, key in (
        ("fit_weighted_checkbox", "weighted"),
        ("fit_mcmc_refine", "mcmc_refine"),
        ("fit_scale_errors_checkbox", "scale_errors_by_reduced_chi2"),
    ):
        widget = getattr(window, attr, None)
        if widget is not None and hasattr(widget, "setChecked"):
            widget.setChecked(bool(fitting.get(key, False)))
