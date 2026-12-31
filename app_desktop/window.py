#!/usr/bin/env python3
"""
Modern PySide6 GUI for the extrapolation & error propagation utilities.

The interface mirrors the previous Tk layout but adopts Qt widgets, GPU-backed
rendering, and higher-DPI PDF previews.
"""
# ruff: noqa: F401, E402

from __future__ import annotations

import csv
import io
import json
import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout, redirect_stderr, nullcontext, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, Any
from types import SimpleNamespace
import re

import mpmath as mp
from desktop_doc_loader import load_desktop_doc, load_desktop_manifest
from examples.catalog import EXAMPLE_NAMES as CATALOG_EXAMPLE_NAMES
from examples.catalog import example_index_payload
from app_desktop.fitting_input_normalization import normalize_fitting_input_from_widgets
from app_desktop.update_controller import UpdateController
from datalab_core.root_solving import build_root_solving_request
from datalab_core.fitting_comparison import (
    build_fitting_comparison_result_snapshot,
    render_fitting_comparison_snapshot_outputs,
)
from datalab_core.statistics import (
    build_statistics_result_snapshot,
    render_statistics_snapshot_outputs,
)
from shared.computation_inputs import extract_expression_symbols
from shared.update_checker import REPOSITORY_URL

from PySide6.QtCore import Qt, QSize, QTimer, QLocale, Signal, QObject, QThread, QUrl, QEvent
from PySide6.QtGui import (
    QPixmap,
    QImage,
    QAction,
    QTextCursor,
    QPalette,
    QIcon,
    QColor,
    QDesktopServices,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QFileDialog,
    QInputDialog,
    QWidget,
    QVBoxLayout,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QSpinBox,
    QSizePolicy,
    QStyle,
    QTextBrowser,
    QListWidget,
    QListWidgetItem,
    QTableWidget,
    QTableWidgetItem,
)

try:
    from PIL import Image, ImageOps

    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from data_extrapolation_latex_latest import (
    _dual_msg,
    apply_formula_to_data,
    calculate_dcolumn_format_for_column,
    detect_used_error_propagation_inputs,
    generate_error_propagation_table,
    generate_latex_table,
    format_value_for_latex_file,
    format_result_with_uncertainty_latex,
    format_uncertainty_display_latex,
    format_uncertainty_notation_for_dcolumn,
    add_spacing_to_number,
    siunitx_column_spec,
    DEFAULT_THREE_POINT_FORMULA,
    process_constants_file,
    process_constants_string,
    process_data_file,
    process_data_string,
    process_uncertainty_data_file,
    process_uncertainty_string,
    ExtrapolationOptions,
    ExtrapolationResult,
    UncertainValue,
    parse_uncertainty_format,
)
from fitting import (
    build_model_specification,
    build_parameter_state,
    fit_custom_model,
    infer_parameter_names,
    ModelSpecification,
    ParameterState,
    render_fitting_overview,
    sample_mp_function,
)
from fitting.auto_models import (
    AUTO_MODELS,
    AutoModelDefinition,
    build_inverse_series_definition,
    build_polynomial_definition,
    fit_linear_model,
)
from fitting.hp_fitter import FitResult
from extrapolation_methods import PowerLawConfig
from statistics_utils import compute_statistics, generate_statistics_latex, generate_statistics_latex_batches
from formula_help import (
    get_function_help,
    get_function_tooltip,
    get_method_description,
    get_method_name,
    get_method_parameters,
    EXTRAPOLATION_METHODS,
)
from shared.ui_specs import (
    EXTRAPOLATION_METHOD_SPECS,
    get_method_options,
    POWER_LAW_PARAMS,
    RICHARDSON_PARAMS,
    LEVIN_U_PARAMS,
    CUSTOM_FORMULA_PARAMS,
    METHOD_HELP_BUTTON,
    get_parameter_visibility_rules,
)
from shared.ui_keyguards import ArrowKeyGuard

_LANG_ZH = "zh"
_LANG_EN = "en"
_LANG_AUTO = "auto"

_REFCOL_AUTO_MAX_DIFF_KEY = "auto_max_diff"
_REFCOL_AUTO_MAX_DIFF_ZH = "最大差异列"
_REFCOL_AUTO_MAX_DIFF_EN = "Max-diff column"


from .about_dialog import show_about_dialog
from .docs_dialog import DocsDialog
from .result_csv_spec import result_csv_filename, result_csv_headers
from .resources import (
    _apply_system_theme,
    _compute_default_pdf_dpi,
    _detect_system_light_mode,
    _detect_windows_light_mode,
    _ensure_default_path_augmented,
    _locate_icon_file,
    _pil_to_qpixmap,
    resolve_resource_path,
)
from .workers_core import (
    CalcJob,
    CalcResult,
    FitBatchResultEntry,
    FitBatchTask,
    FitJob,
    FitResultPayload,
    RootSolvingJob,
    _mp_precision_guard,
    _render_extrapolation_plot_bytes,
    _safe_read_text,
    _safe_resolve_path,
    split_extrapolation_result,
)
from .workers_qt import CalcWorker, FitBatchWorker, FitWorker, RootSolvingWorker

from .window_latex_pdf_mixin import WindowLatexPdfMixin
from .window_i18n_mixin import WindowI18nMixin
from .window_images_mixin import WindowImagesMixin
from .window_statistics_mixin import WindowStatisticsMixin
from .window_data_mixin import WindowDataMixin
from .window_fitting_mixin import WindowFittingMixin
from .window_extrapolation_mixin import WindowExtrapolationMixin

EXAMPLE_WORKSPACE_NAMES = CATALOG_EXAMPLE_NAMES


@dataclass(frozen=True)
class ExampleMenuEntry:
    filename: str
    category: str
    title_zh: str
    title_en: str

    def label(self, *, lang: str) -> str:
        title = self.title_en if lang == _LANG_EN else self.title_zh
        return f"{title} ({self.filename})"


# Per-mode example placeholder text. Maps the mode key from
# ``self.mode_combo.currentData()`` to a ``(zh, en)`` example pair.
# Adding a new mode requires editing only this table — pre-fix the
# zh and en branches drifted (extrapolation had different newline
# counts in the two languages, etc.) because they were two parallel
# if/elif ladders. The fallback key ``"extrapolation"`` is the
# default for any unknown mode value.
_MANUAL_EXAMPLES: dict[str, tuple[str, str]] = {
    "error": (
        "误差示例：\nx1 x2\n1.23(4)[-5] 9.9(1)",
        "Error example:\nx1 x2\n1.23(4)[-5] 9.9(1)",
    ),
    "fitting": (
        "拟合示例：\nx y\n1.0 2.34(5)\n2.0 1.98(3)\n3.0 1.56(4)",
        "Fitting example:\nx y\n1.0 2.34(5)\n2.0 1.98(3)\n3.0 1.56(4)",
    ),
    "statistics": (
        "统计平均示例：\nValue\n1.234(5)\n1.111(8)\n0.998(6)",
        "Statistics example:\nValue\n1.234(5)\n1.111(8)\n0.998(6)",
    ),
    "extrapolation": (
        "外推示例：\nA B C\n1.0 1.1 1.2",
        "Extrapolation example:\nA B C\n1.0 1.1 1.2",
    ),
}


def _qt_object_alive(obj) -> bool:
    """Return False when the Qt C++ object behind ``obj`` has been
    deleted out from under its Python wrapper.

    Qt deletes child widgets when their parent is destroyed; the
    Python wrapper outlives the C++ object briefly, and any method
    call on it segfaults. ``shiboken6.isValid`` is the documented
    health check; a try/except on a cheap call is the
    portable fallback when the shiboken module isn't importable
    (e.g. a future Qt binding swap).
    """
    try:
        from shiboken6 import isValid  # type: ignore[import-not-found]
        return bool(isValid(obj))
    except Exception:
        try:
            obj.objectName()  # cheap, raises if dead
            return True
        except Exception:
            return False


def _error_output_unit_from_payload(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    units = payload.get("units")
    if not isinstance(units, dict):
        return ""
    outputs = units.get("outputs")
    if not isinstance(outputs, dict):
        return ""
    result_unit = outputs.get("result")
    if isinstance(result_unit, dict):
        result_unit = result_unit.get("unit")
    return str(result_unit or "").strip()


def _error_csv_headers_from_payload(payload: object) -> list[str]:
    headers = ["index", "value", "uncertainty", "latex"]
    if _error_output_unit_from_payload(payload):
        headers.append("output_unit")
    return headers


def _example_workspace_candidates(name: str) -> list[Path]:
    rel = Path("examples") / "workspaces" / name
    candidates: list[Path] = []
    resolved = resolve_resource_path(rel)
    if resolved is not None:
        candidates.append(resolved)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / rel)
        candidates.append(Path(meipass) / "_internal" / rel)
    module_root = Path(__file__).resolve().parent
    candidates.extend(
        [
            module_root.parent / rel,
            Path.cwd() / rel,
        ]
    )
    seen: set[Path] = set()
    unique: list[Path] = []
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except Exception:
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        unique.append(candidate)
    return unique


def _example_catalog_candidates() -> list[Path]:
    rel = Path("examples") / "workspaces" / "example_catalog.json"
    candidates: list[Path] = []
    resolved = resolve_resource_path(rel)
    if resolved is not None:
        candidates.append(resolved)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / rel)
        candidates.append(Path(meipass) / "_internal" / rel)
    module_root = Path(__file__).resolve().parent
    candidates.extend([module_root.parent / rel, Path.cwd() / rel])
    seen: set[Path] = set()
    unique: list[Path] = []
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except Exception:
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        unique.append(candidate)
    return unique


def _load_example_catalog_payload() -> dict[str, object]:
    for candidate in _example_catalog_candidates():
        try:
            if candidate.is_file():
                loaded = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("examples"), list):
                    return loaded
        except Exception:
            continue
    return example_index_payload()


def list_example_menu_entries() -> list[ExampleMenuEntry]:
    entries: list[ExampleMenuEntry] = []
    for item in _load_example_catalog_payload().get("examples", []):
        if not isinstance(item, dict):
            continue
        filename = Path(str(item.get("filename") or "")).name
        if filename not in EXAMPLE_WORKSPACE_NAMES:
            continue
        entries.append(
            ExampleMenuEntry(
                filename=filename,
                category=str(item.get("category") or ""),
                title_zh=str(item.get("title_zh") or filename),
                title_en=str(item.get("title_en") or filename),
            )
        )
    if entries:
        ordered = {entry.filename: entry for entry in entries}
        return [ordered[name] for name in EXAMPLE_WORKSPACE_NAMES if name in ordered]
    return []


def list_example_workspaces() -> list[Path]:
    examples: list[Path] = []
    for name in EXAMPLE_WORKSPACE_NAMES:
        for candidate in _example_workspace_candidates(name):
            if candidate.is_file():
                examples.append(candidate)
                break
    return examples


def copy_example_workspace(name: str, destination_dir: Path | None = None) -> Path:
    clean_name = Path(name).name
    if clean_name not in EXAMPLE_WORKSPACE_NAMES:
        raise ValueError(f"unknown example workspace: {name}")
    source = next((path for path in list_example_workspaces() if path.name == clean_name), None)
    if source is None:
        raise FileNotFoundError(f"example workspace not found: {clean_name}")
    if destination_dir is None:
        destination_dir = Path(tempfile.mkdtemp(prefix="datalab-example-"))
    else:
        destination_dir.mkdir(parents=True, exist_ok=True)
    target = destination_dir / clean_name
    shutil.copy2(source, target)
    return target


def _same_filesystem_path(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except (OSError, RuntimeError):
        return left.absolute() == right.absolute()


def _is_example_workspace_path(path: Path) -> bool:
    return any(_same_filesystem_path(path, example) for example in list_example_workspaces())


class _CornerExampleClickFilter(QObject):
    """Event filter that fires a callback on a mouse press.

    Used to attach the "click the (1,1) corner cell to see the
    example" handler to QTableWidget's corner button without
    touching its internal ``clicked(QModelIndex)`` signal —
    that signal's argument shape mismatches our zero-arg slot
    and produces ``Failed to disconnect`` warnings on every
    mode switch.
    """

    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def eventFilter(self, obj, event) -> bool:
        # Click semantics: fire only when the user *releases* a left
        # click that *began* on this widget. Without the button +
        # in-rect checks, a right-click context menu (release fires
        # on any button) or a press-elsewhere-and-drag-into-corner
        # gesture would also trigger the example dialog — neither is
        # what "click the corner" means to a user. ``rect().contains``
        # uses local coordinates, so a press that started inside the
        # widget but the user dragged out before release also no
        # longer triggers — matching the behaviour of a real
        # ``QAbstractButton.clicked`` signal.
        if event.type() == event.Type.MouseButtonRelease:
            from PySide6.QtCore import Qt
            try:
                inside = obj.rect().contains(event.position().toPoint())
            except Exception:
                inside = True
            if event.button() == Qt.LeftButton and inside:
                try:
                    self._callback()
                except Exception:
                    # Surface but don't propagate — a Qt event filter
                    # that raises corrupts the event-loop dispatch on
                    # some platforms.
                    import logging
                    logging.getLogger(__name__).warning(
                        "corner-click handler failed", exc_info=True
                    )
        return False  # don't consume; let Qt do its own processing


class ExtrapolationWindow(
    QMainWindow,
    WindowLatexPdfMixin,
    WindowI18nMixin,
    WindowImagesMixin,
    WindowStatisticsMixin,
    WindowDataMixin,
    WindowFittingMixin,
    WindowExtrapolationMixin,
):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DataLab")
        # Open wider so the left config/data pane (min ~528px) + the result pane form a
        # result-heavy ~1:3 split without cramping either (see build_workbench_main_splitter).
        self.resize(1680, 900)
        self._window_icon = None
        self._apply_window_icon()
        # OS light/dark preference, detected cross-platform (Qt colorScheme on
        # macOS/Linux/Windows, registry fallback). Kept under the historical
        # _windows_light_pref name to avoid churning every reader.
        self._windows_light_pref = _detect_system_light_mode()
        self._theme_timer: QTimer | None = None
        # Prefer the event-driven colorSchemeChanged signal (Qt 6.5+, all
        # platforms). Only fall back to Windows registry polling when the signal
        # is unavailable, so macOS/Linux dark-mode switches are picked up live.
        app = QApplication.instance()
        hints = app.styleHints() if app is not None else None
        signal = getattr(hints, "colorSchemeChanged", None) if hints is not None else None
        if signal is not None:
            signal.connect(self._maybe_refresh_system_theme)
        elif os.name == "nt":
            self._theme_timer = QTimer(self)
            self._theme_timer.setInterval(5000)
            self._theme_timer.timeout.connect(self._maybe_refresh_system_theme)
            self._theme_timer.start()
        # Theme mode: "auto" follows the OS (default), "light"/"dark" pin it.
        self._theme_mode = "auto"

        self.current_latex_path: Path | None = None
        self.last_pdf_path: Path | None = None
        self.pdf_preview_tool: tuple[str, str] | None = None
        self.pdf_base_images: list[Image.Image] = []
        self.pdf_zoom = 1.0
        self._pdf_default_zoom = 1.0
        self.pdf_dark_mode = False

        self._latex_engine_paths: dict[str, str] = {}
        self._pdf_base_dpi = _compute_default_pdf_dpi()
        self.sequence_accelerators = {"richardson", "shanks", "levin_u"}
        # Use shared specs to determine mpmath methods
        from shared.ui_specs import METHOD_DISPLAY_ORDER
        self.mpmath_methods = {key for key in METHOD_DISPLAY_ORDER if key not in {"custom"}}
        self._fit_output_digits = 12
        self._auto_model_map = {definition.identifier: definition for definition in AUTO_MODELS}
        self._baseline_poly_degree = 0
        for definition in AUTO_MODELS:
            if "多项式" in definition.label or definition.label == "线性":
                self._baseline_poly_degree = max(self._baseline_poly_degree, len(definition.parameter_names) - 1)
        if self._baseline_poly_degree <= 0:
            self._baseline_poly_degree = 3
        self._result_plot_base_pixmap: QPixmap | None = None
        self.result_plot_bytes: bytes | None = None
        self.result_plot_zoom = 1.0
        self._result_plot_default_zoom = 1.0
        self._zoom_spin_syncing = False
        self._user_zoom_override = False
        self._workspace_path: Path | None = None
        self._workspace_template_source: Path | None = None
        self._workspace_dirty = False
        self._workspace_degraded = False
        self._workspace_snapshot_only = False
        self._workspace_snapshot_stale = False
        self._workspace_restoring = False
        self._workspace_provenance: dict[str, object] = {}
        self._suppress_recipe_provenance_modified = False
        self._workspace_migration_warnings: list[str] = []

        self.current_fit_figures: list[Path] = []
        self.current_stats_figures: list[Path] = []
        self.current_error_figures: list[Path] = []
        self.current_fit_index = 0
        self.current_stats_index = 0
        self.current_error_index = 0
        self._image_mode: str | None = None
        self._fit_batch_context: dict[str, object] | None = None
        self._temp_batch_images: list[Path] = []
        self.current_extrap_figures: list[Path] = []
        self.current_extrap_index: int = 0

        self._current_precision = mp.mp.dps
        self._fit_worker: FitWorker | None = None
        self._calc_worker: CalcWorker | None = None
        self._root_worker: RootSolvingWorker | None = None
        self._translations: list[tuple[object, str, str, str]] = []  # (widget, attr, zh, en)
        self._combo_translations: list[tuple[QComboBox, list[tuple[str, str, object]]]] = []
        self._lang_mode = _LANG_AUTO
        self._system_lang = self._detect_system_language()
        self._update_controller = UpdateController(self)
        self._build_menu()
        self._build_ui()
        self._initialize_workspace_tracking()
        self._init_theme_tracking()
        self._update_method_state()
        self._apply_language(self._system_lang if self._lang_mode == _LANG_AUTO else self._lang_mode)
        self._update_workspace_window_title()
        QTimer.singleShot(500, self._update_controller.maybe_show_startup_update_notice)
        QTimer.singleShot(1500, self._update_controller.maybe_auto_check)
        app = QApplication.instance()
        if app:
            app.aboutToQuit.connect(self._cleanup_workers)
            from shared.parallel_backend import shutdown_global_backend

            app.aboutToQuit.connect(shutdown_global_backend)

    def _build_menu(self):
        from . import panels as _panels
        _panels.build_menu(self)

    def _build_ui(self):
        from . import panels as _panels
        _panels.build_ui(self)

    def _build_left_panel(self):
        from . import panels as _panels
        _panels.build_left_panel(self)

    def _refresh_main_splitter_left_min_width(self) -> None:
        from . import panels as _panels
        _panels._refresh_main_splitter_left_min_width(self)

    def showEvent(self, event):  # type: ignore[no-untyped-def]
        super().showEvent(event)
        # Apply the default result-heavy ~1:3 pane ratio ONCE, at the real shown width (build-time
        # width is stale). The left pane is clamped to its content minimum, so on narrow windows
        # the ratio widens toward the left; on wide windows it approaches 1:3.
        if getattr(self, "_pane_ratio_applied", False):
            self._refresh_main_splitter_left_min_width()
            return
        splitter = getattr(self, "_main_splitter", None)
        if splitter is None or splitter.count() < 2:
            return
        self._pane_ratio_applied = True
        total = max(1, splitter.width())
        left_min = splitter.widget(0).minimumWidth()
        left = max(left_min, total // 4)
        splitter.setSizes([left, total - left])

    def _toggle_input_area_expanded(self) -> None:
        """Expand the input area rightward to show many data columns, or collapse it back — with a
        smooth width animation on the main splitter. Toggling always returns to the previous
        (collapsed) width, so it never "expands and stays expanded"."""
        from PySide6.QtCore import QEasingCurve, QVariantAnimation

        splitter = getattr(self, "_main_splitter", None)
        button = getattr(self, "input_expand_button", None)
        if splitter is None or splitter.count() < 2:
            return
        total = max(1, sum(splitter.sizes()[:2]))
        expanding = button.isChecked() if button is not None else True
        if expanding:
            # Remember the current (collapsed) left width to restore on collapse.
            self._input_collapsed_left = splitter.sizes()[0]
            left_min = splitter.widget(0).minimumWidth()
            # Expand to ~72% of the width (leave the result pane usable), never below the min.
            target_left = max(left_min, int(total * 0.72))
        else:
            # Collapse only ever runs after an expand recorded the pre-expand width; if it somehow
            # runs first, fall back to the current width (a no-op) rather than re-deriving a ratio.
            target_left = getattr(self, "_input_collapsed_left", None)
            if target_left is None:
                target_left = splitter.sizes()[0]
        target_left = min(target_left, total - splitter.widget(1).minimumWidth())
        if button is not None:
            button.setText("⤡" if expanding else "⤢")

        # Stop any in-flight animation first — otherwise a rapid re-click leaves the previous
        # animation running and BOTH drive the splitter, so they fight (visible stutter).
        previous = getattr(self, "_input_expand_anim", None)
        if previous is not None:
            previous.stop()
        start_left = splitter.sizes()[0]
        anim = QVariantAnimation(self)
        anim.setDuration(220)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim.setStartValue(int(start_left))
        anim.setEndValue(int(target_left))
        anim.valueChanged.connect(lambda v: splitter.setSizes([int(v), total - int(v)]))
        # Keep a reference so the animation isn't garbage-collected mid-flight.
        self._input_expand_anim = anim
        anim.start()

    def _bind_workbench_spec_schema_keys(self) -> None:
        from . import panels as _panels
        _panels._bind_workbench_spec_schema_keys(self)

    def _bind_workbench_state_roles(self) -> None:
        from . import panels as _panels
        _panels._bind_workbench_state_roles(self)

    def refresh_workbench_formula_panel(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_formula_panel(self)

    def refresh_workbench_variable_panel(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_variable_panel(self)

    def refresh_workbench_config_cards(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_config_cards(self)

    def refresh_workbench_section_cards(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_section_cards(self)

    def refresh_workbench_data_card(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_data_card(self)

    def refresh_workbench_data_summary(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_data_summary(self)

    def refresh_workbench_result_overview_card(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_result_overview_card(self)

    def refresh_workbench_result_details_card(self) -> None:
        from . import panels as _panels

        _panels.refresh_workbench_result_details_card(self)

    def _refresh_workbench_status(self) -> None:
        from .shell_layout import update_workbench_status

        update_workbench_status(self)

    def _apply_language(self, lang: str):
        WindowI18nMixin._apply_language(self, lang)
        # Retranslation replays the registered setText on the run button, which
        # both (a) clears its explicit shortcut in PySide6 and (b) relabels it to
        # the default "Run" text even mid-run. Re-run the state-specific setter so
        # a running (Stop) button keeps its Stop label and state in the new
        # language, and the shortcut is restored either way.
        # The bottom 开始执行 toggle was removed (4·4c); run-state now lives on the
        # _datalab_run_state attribute, reflected by the toolbar 运行/停止 pair. Replay
        # the state-specific setter so a running (stop) toolbar state survives a language
        # switch, and re-install the Ctrl+Return shortcut on the toolbar run button.
        run_state = getattr(self, "_datalab_run_state", "run")
        if run_state == "stop" and hasattr(self, "_set_button_to_stop_mode"):
            self._set_button_to_stop_mode()
        elif hasattr(self, "_set_button_to_run_mode"):
            self._set_button_to_run_mode()
        if hasattr(self, "_reapply_run_button_shortcut"):
            self._reapply_run_button_shortcut()
        if hasattr(self, "_update_constants_visibility"):
            self._update_constants_visibility()
        if hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()
        try:
            self._refresh_workbench_status()
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "Failed to refresh workbench status i18n"
            )

    def _set_button_to_stop_mode(self):
        WindowExtrapolationMixin._set_button_to_stop_mode(self)
        from .shell_layout import set_workbench_job_status

        set_workbench_job_status(self, running=True)

    def _set_button_to_run_mode(self):
        WindowExtrapolationMixin._set_button_to_run_mode(self)
        self._refresh_workbench_status()

    def _workspace_title(self) -> str:
        if self._workspace_path is None:
            if self._workspace_template_source is not None:
                return self._workspace_template_source.name
            return "Untitled"
        return self._workspace_path.name

    def _update_workspace_window_title(self) -> None:
        suffix = " *" if self._workspace_dirty else ""
        self.setWindowTitle(f"DataLab - {self._workspace_title()}{suffix}")
        try:
            self._refresh_workbench_status()
        except Exception:
            import logging

            logging.getLogger(__name__).debug(
                "Workbench status refresh skipped", exc_info=True
            )

    def _mark_workspace_dirty(self, *_args) -> None:
        if getattr(self, "_workspace_restoring", False):
            return
        if not getattr(self, "_suppress_recipe_provenance_modified", False):
            provenance = getattr(self, "_workspace_provenance", None)
            if provenance:
                from datalab_core.recipe_provenance import mark_recipe_provenance_modified

                self._workspace_provenance = mark_recipe_provenance_modified(provenance)
        self._workspace_dirty = True
        if self._workspace_snapshot_only and not self._workspace_snapshot_stale:
            self._workspace_snapshot_stale = True
            warning = self._tr(
                "结果为保存的快照，当前输入或配置已更改，请重新计算。",
                "This is a saved result snapshot. Inputs or settings have changed; rerun to update.",
            )
            if hasattr(self, "result_edit") and warning not in self.result_edit.toPlainText():
                current = self.result_edit.toPlainText()
                self.result_edit.setPlainText(f"{warning}\n\n{current}" if current else warning)
        self._update_workspace_window_title()

    def _set_snapshot_controls_enabled(self, enabled: bool) -> None:
        for widget_name in ("scientific_checkbox", "display_digits_spin"):
            widget = getattr(self, widget_name, None)
            if widget is not None:
                widget.setEnabled(enabled)

    def _initialize_workspace_tracking(self) -> None:
        widgets = [
            getattr(self, "data_file_edit", None),
            getattr(self, "manual_data_edit", None),
            getattr(self, "constants_file_edit", None),
            getattr(self, "custom_formula_edit", None),
            getattr(self, "formula_edit", None),
            getattr(self, "fit_expr_edit", None),
            getattr(self, "fit_comparison_candidates_edit", None),
            getattr(self, "fit_target_edit", None),
            getattr(self, "root_equations_edit", None),
            getattr(self, "root_monte_carlo_seed_edit", None),
            getattr(self, "implicit_variable_edit", None),
            getattr(self, "implicit_equation_edit", None),
            getattr(self, "implicit_output_edit", None),
            getattr(self, "implicit_initial_edit", None),
            getattr(self, "implicit_tolerance_edit", None),
            getattr(self, "stats_value_column_edit", None),
            getattr(self, "stats_sigma_column_edit", None),
            getattr(self, "stats_trim_fraction_edit", None),
            getattr(self, "stats_bootstrap_seed_edit", None),
            getattr(self, "stats_hypothesis_b_column_edit", None),
            getattr(self, "stats_hypothesis_null_edit", None),
            getattr(self, "stats_hypothesis_alpha_edit", None),
            getattr(self, "stats_time_series_time_column_edit", None),
            getattr(self, "stats_time_series_ewma_value_edit", None),
            getattr(self, "output_file_edit", None),
            getattr(self, "caption_edit", None),
            getattr(self, "latex_edit", None),
        ]
        for widget in widgets:
            if widget is None:
                continue
            signal = getattr(widget, "textChanged", None)
            if signal is not None:
                signal.connect(self._mark_workspace_dirty)
        for table_name in ("manual_table",):
            table = getattr(self, table_name, None)
            if table is not None:
                table.itemChanged.connect(self._mark_workspace_dirty)
        for parameter_table_name in ("custom_params_table", "implicit_params_table", "root_unknowns_table"):
            table = getattr(self, parameter_table_name, None)
            signal = getattr(table, "changed", None)
            if signal is not None:
                signal.connect(self._mark_workspace_dirty)
        connected_constant_editors: set[int] = set()
        for editor_name in (
            "input_constants_editor",
            "error_constants_editor",
            "custom_constants_editor",
            "implicit_constants_editor",
            "root_constants_editor",
        ):
            editor = getattr(self, editor_name, None)
            if editor is None or id(editor) in connected_constant_editors:
                continue
            signal = getattr(editor, "changed", None)
            if signal is not None:
                signal.connect(self._mark_workspace_dirty)
                connected_constant_editors.add(id(editor))
        for combo_name in (
            "mode_combo",
            "method_combo",
            "levin_variant_combo",
            "error_method_combo",
            "stats_workflow_combo",
            "stats_mode_combo",
            "stats_bootstrap_target_combo",
            "stats_hypothesis_test_combo",
            "stats_hypothesis_alternative_combo",
            "stats_hypothesis_expected_source_combo",
            "stats_time_series_method_combo",
            "stats_time_series_alignment_combo",
            "stats_time_series_denominator_combo",
            "stats_time_series_ewma_parameter_combo",
            "stats_matrix_missing_policy_combo",
            "fit_model_combo",
            "implicit_method_combo",
            "root_mode_combo",
            "root_uncertainty_method_combo",
            "latex_engine_combo",
        ):
            combo = getattr(self, combo_name, None)
            if combo is not None:
                combo.currentIndexChanged.connect(self._mark_workspace_dirty)
        for check_name in (
            "use_file_checkbox",
            "use_constants_file_checkbox",
            "generate_plots_checkbox",
            "verbose_checkbox",
            "scientific_checkbox",
            "dcolumn_checkbox",
            "caption_checkbox",
            "fit_weighted_checkbox",
            "fit_mcmc_refine",
            "fit_scale_errors_checkbox",
            "custom_constraints_checkbox",
            "implicit_constraints_checkbox",
            "stats_sample_checkbox",
            "stats_weight_variance_checkbox",
            "stats_time_series_ewma_adjust_checkbox",
            "log_x_checkbox",
            "log_y_checkbox",
        ):
            checkbox = getattr(self, check_name, None)
            if checkbox is not None:
                checkbox.toggled.connect(self._mark_workspace_dirty)
        for spin_name in (
            "mpmath_precision_spin",
            "uncertainty_digits_spin",
            "display_digits_spin",
            "latex_input_precision_spin",
            "latex_group_size_spin",
            "error_order_spin",
            "error_mc_samples_spin",
            "inverse_min_spin",
            "inverse_max_spin",
            "pade_m_spin",
            "pade_n_spin",
            "poly_degree_spin",
            "implicit_max_iterations_spin",
            "implicit_timeout_spin",
            "root_uncertainty_order_spin",
            "root_monte_carlo_samples_spin",
            "stats_bootstrap_resamples_spin",
            "stats_hypothesis_fitted_parameters_spin",
            "stats_time_series_window_size_spin",
            "stats_time_series_min_periods_spin",
        ):
            spin = getattr(self, spin_name, None)
            if spin is not None:
                spin.valueChanged.connect(self._mark_workspace_dirty)

        # File-precedence feedback (Codex/Claude review): entering a data/constants file path makes
        # the manual editor below inactive at run time, so reflect that live — grey the data card and
        # refresh constants visibility whenever the file path changes.
        data_file_edit = getattr(self, "data_file_edit", None)
        if data_file_edit is not None:
            data_file_edit.textChanged.connect(lambda *_a: self._update_data_source_visibility())
            self._update_data_source_visibility()
        constants_file_edit = getattr(self, "constants_file_edit", None)
        if constants_file_edit is not None and hasattr(self, "_update_constants_visibility"):
            self._constants_file_was_empty = not constants_file_edit.text().strip()
            constants_file_edit.textChanged.connect(self._on_constants_file_path_changed)

    def _on_constants_file_path_changed(self, *_args) -> None:
        # _update_constants_visibility is a full-panel refresh (QSS reparse, column re-stretch, i18n
        # labels) — only the manual-inputs enabled state depends on the path here, and that only
        # changes when the path flips between empty and non-empty. Gate to that transition so typing
        # a path doesn't re-run the whole refresh per keystroke (efficiency review).
        edit = getattr(self, "constants_file_edit", None)
        if edit is None:
            return
        is_empty = not edit.text().strip()
        if is_empty == getattr(self, "_constants_file_was_empty", True):
            return
        self._constants_file_was_empty = is_empty
        self._update_constants_visibility()

    def _workspace_guard_running(self) -> bool:
        if self._has_running_worker():
            QMessageBox.information(
                self,
                self._tr("任务正在运行", "Task running"),
                self._tr(
                    "请等待或停止当前计算后再保存或打开工作区。",
                    "Wait for or stop the current task before saving or opening a workspace.",
                ),
            )
            return False
        return True

    def _confirm_workspace_discard_or_save(self) -> bool:
        if not self._workspace_dirty:
            return True
        reply = QMessageBox.question(
            self,
            self._tr("保存工作区？", "Save workspace?"),
            self._tr(
                "当前工作区有未保存更改。是否先保存？",
                "The current workspace has unsaved changes. Save before continuing?",
            ),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return False
        if reply == QMessageBox.StandardButton.Save:
            return self.save_workspace()
        return True

    def new_workspace(self, _checked: bool = False) -> bool:
        if not self._workspace_guard_running() or not self._confirm_workspace_discard_or_save():
            return False
        self._workspace_restoring = True
        try:
            self._workspace_path = None
            self._workspace_template_source = None
            self._workspace_dirty = False
            self._workspace_degraded = False
            self._workspace_migration_warnings = []
            self._workspace_snapshot_only = False
            self._workspace_snapshot_stale = False
            self.result_edit.clear()
            self.log_edit.clear()
            self.latex_edit.clear()
            self._reset_csv_data(clear_non_tabular_result=True)
            if hasattr(self, "result_plot_label"):
                self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            self._last_result_kind = None
            self._last_result_payloads = {}
            self._last_latex_inputs = {}
        finally:
            self._workspace_restoring = False
        self._update_workspace_window_title()
        return True

    def save_workspace(self, _checked: bool = False) -> bool:
        if self._workspace_template_source is not None or self._workspace_path is None:
            return self.save_workspace_as()
        return self._save_workspace_to_path(self._workspace_path)

    def save_workspace_as(self, _checked: bool = False) -> bool:
        if not self._workspace_guard_running():
            return False
        filename, _ = QFileDialog.getSaveFileName(
            self,
            self._tr("保存工作区", "Save Workspace"),
            str(
                self._workspace_path
                or Path(self._workspace_title() if self._workspace_template_source else "analysis.datalab")
            ),
            "DataLab Workspace (*.datalab);;All Files (*)",
        )
        if not filename:
            return False
        path = Path(filename)
        if path.suffix.lower() != ".datalab":
            path = path.with_suffix(".datalab")
        return self._save_workspace_to_path(path)

    def _save_workspace_to_path(self, path: Path) -> bool:
        if not self._workspace_guard_running():
            return False
        if _is_example_workspace_path(path):
            QMessageBox.critical(
                self,
                self._tr("保存失败", "Save failed"),
                self._tr(
                    "示例工作区是只读模板。请另存为到自定义路径。",
                    "Example workspaces are read-only templates. Please save to a custom path.",
                ),
            )
            return False
        if self._workspace_degraded and self._workspace_path == path:
            reply = QMessageBox.warning(
                self,
                self._tr("降级工作区", "Degraded workspace"),
                self._tr(
                    "此工作区曾以降级模式打开。建议使用“另存为”修复副本。仍要覆盖原文件吗？",
                    "This workspace was opened in degraded mode. Save As is recommended. Overwrite anyway?",
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False
        try:
            from app_desktop.workspace_controller import capture_workspace
            from shared.workspace_io import write_workspace

            bundle = capture_workspace(self, title=path.stem)
            write_workspace(path, bundle.manifest, bundle.attachments)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, self._tr("保存失败", "Save failed"), str(exc))
            return False
        self._workspace_path = path
        self._workspace_template_source = None
        self._workspace_dirty = False
        self._workspace_degraded = False
        self._update_workspace_window_title()
        return True

    def open_workspace_path(self, path: Path, *, confirm_discard: bool = True) -> bool:
        if not self._workspace_guard_running():
            return False
        if confirm_discard and not self._confirm_workspace_discard_or_save():
            return False
        return self._open_workspace_from_path(Path(path))

    def open_workspace(self, _checked: bool = False) -> bool:
        if not self._workspace_guard_running() or not self._confirm_workspace_discard_or_save():
            return False
        filename, _ = QFileDialog.getOpenFileName(
            self,
            self._tr("打开工作区", "Open Workspace"),
            "",
            "DataLab Workspace (*.datalab);;All Files (*)",
        )
        if not filename:
            return False
        return self._open_workspace_from_path(Path(filename))

    def open_example_workspace(self, _checked: bool = False) -> bool:
        if not self._workspace_guard_running() or not self._confirm_workspace_discard_or_save():
            return False
        examples = list_example_workspaces()
        if not examples:
            QMessageBox.critical(
                self,
                self._tr("打开失败", "Open failed"),
                self._tr("未找到示例工作区。", "No example workspaces were found."),
            )
            return False
        entries = {entry.filename: entry for entry in list_example_menu_entries()}
        path_by_name = {path.name: path for path in examples}
        label_to_name: dict[str, str] = {}
        labels: list[str] = []
        lang = _LANG_EN if self._is_en() else _LANG_ZH
        for path in examples:
            entry = entries.get(path.name)
            label = entry.label(lang=lang) if entry is not None else path.name
            label_to_name[label] = path.name
            label_to_name[path.name] = path.name
            labels.append(label)
        selected, ok = QInputDialog.getItem(
            self,
            self._tr("打开示例工作区", "Open Example Workspace"),
            self._tr("选择示例工作区：", "Select an example workspace:"),
            labels,
            0,
            False,
        )
        if not ok or not selected:
            return False
        try:
            selected_name = label_to_name.get(str(selected), Path(str(selected)).name)
            source = path_by_name.get(selected_name)
            if source is None:
                raise FileNotFoundError(str(selected))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, self._tr("打开失败", "Open failed"), str(exc))
            return False
        return self._open_workspace_from_path(source, as_template=True)

    def _open_workspace_from_path(self, path: Path, *, as_template: bool = False) -> bool:
        if not self._workspace_guard_running():
            return False
        as_template = as_template or _is_example_workspace_path(path)
        try:
            from app_desktop.workspace_controller import restore_workspace
            from shared.workspace_io import read_workspace

            loaded = read_workspace(path)
            self._workspace_restoring = True
            try:
                restore_workspace(self, loaded.manifest, loaded.attachments)
            finally:
                self._workspace_restoring = False
            if as_template and getattr(self, "_workspace_snapshot_only", False):
                self._workspace_snapshot_only = False
                self._workspace_snapshot_stale = False
                self._set_snapshot_controls_enabled(True)
            if as_template:
                # Example workspaces are shipped in "file" data-source mode, whose
                # source_path is a RELATIVE path into the bundled examples/ dir. When
                # the app happens to run from the repo root that path resolves, so the
                # file-precedence rule greys out the manual table + its +列/-列/+行/-行
                # toolbar — the user opens an example and the add/remove buttons are
                # dead (user-reported). The example rows are already inlined into the
                # table/editor by the restore, so drop the bundled paths and fall back
                # to the editable manual inputs. Clearing the path edits re-enables the
                # manual data box / constants editor (via _update_data_source_visibility
                # and the constants file-path textChanged handler). Applies to BOTH the
                # data table and the constants editor (e.g. error-propagation ships its
                # constants in file mode too).
                data_file_edit = getattr(self, "data_file_edit", None)
                if data_file_edit is not None and data_file_edit.text().strip():
                    data_file_edit.clear()
                    self._update_data_source_visibility()
                constants_file_edit = getattr(self, "constants_file_edit", None)
                if constants_file_edit is not None and constants_file_edit.text().strip():
                    constants_file_edit.clear()
                    if hasattr(self, "_update_constants_visibility"):
                        self._update_constants_visibility()
        except Exception as exc:  # noqa: BLE001
            self._workspace_restoring = False
            QMessageBox.critical(self, self._tr("打开失败", "Open failed"), str(exc))
            return False
        if as_template:
            self._workspace_path = None
            self._workspace_template_source = path
        else:
            self._workspace_path = path
            self._workspace_template_source = None
        self._workspace_dirty = False
        self._workspace_snapshot_stale = False
        self._update_workspace_window_title()
        return True

    def _next_variable_name(self) -> str:
        existing = {
            edit.text().strip()
            for edit, _, _ in getattr(self, "variable_rows", [])
            if edit.text().strip()
        }
        for name in self.variable_name_pool:
            if name not in existing:
                return name
        idx = 1
        while True:
            candidate = f"x{idx}"
            if candidate not in existing:
                return candidate
            idx += 1

    def _add_variable_row(self, default_var: str | None = None, default_column: str = ""):
        if not hasattr(self, "variable_rows_layout"):
            return
        var_name = default_var or self._next_variable_name()
        row_layout = QHBoxLayout()
        var_edit = QLineEdit(var_name)
        col_edit = QLineEdit(default_column)
        lbl_var = QLabel(self._tr("变量", "Var"))
        lbl_col = QLabel(self._tr("列名", "Column"))
        variable_tooltip_zh = "表达式中的自变量名称，例如 x。"
        variable_tooltip_en = "Independent variable name used in the expression, for example x."
        column_tooltip_zh = "数据表中映射到该变量的列名，例如 A。"
        column_tooltip_en = "Data-table column mapped to this variable, for example A."
        self._register_text(lbl_var, "变量", "Var")
        self._register_text(lbl_var, variable_tooltip_zh, variable_tooltip_en, "setToolTip")
        self._register_text(var_edit, variable_tooltip_zh, variable_tooltip_en, "setToolTip")
        self._register_text(lbl_col, "列名", "Column")
        self._register_text(lbl_col, column_tooltip_zh, column_tooltip_en, "setToolTip")
        self._register_text(col_edit, column_tooltip_zh, column_tooltip_en, "setToolTip")
        row_layout.addWidget(lbl_var)
        row_layout.addWidget(var_edit)
        row_layout.addWidget(lbl_col)
        row_layout.addWidget(col_edit)
        container = QWidget()
        container.setLayout(row_layout)
        self.variable_rows_layout.addWidget(container)
        self.variable_rows.append((var_edit, col_edit, container))

    def _remove_variable_row(self):
        if not hasattr(self, "variable_rows") or not self.variable_rows:
            return
        if len(self.variable_rows) <= 1:
            return
        _, _, container = self.variable_rows.pop()
        try:
            container.setParent(None)
            container.deleteLater()
        except Exception:
            pass

    def _reset_variable_rows(self, default_var: str = "x", default_column: str = "A"):
        if not hasattr(self, "variable_rows_layout"):
            return
        for _, _, container in getattr(self, "variable_rows", []):
            try:
                container.setParent(None)
                container.deleteLater()
            except Exception:
                pass
        self.variable_rows = []
        self._add_variable_row(default_var=default_var, default_column=default_column)

    def _build_right_panel(self, layout: QVBoxLayout):
        from . import panels as _panels
        _panels.build_right_panel(self, layout)

    def _init_theme_tracking(self):
        app = QApplication.instance()
        if app and hasattr(app, "paletteChanged"):
            app.paletteChanged.connect(self._update_theme_from_palette)
        self._update_theme_from_palette()

    # ------------------------------------------------------------- Handlers --
    def browse_data_file(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            self._tr("选择数据文件", "Select Data File"),
            "",
            "Data (*.txt *.dat *.csv);;All Files (*)",
        )
        if filename:
            self.data_file_edit.setText(filename)

    def browse_output_file(self):
        filename, _ = QFileDialog.getSaveFileName(
            self,
            self._tr("保存 LaTeX", "Save LaTeX"),
            "",
            "LaTeX (*.tex);;All Files (*)",
        )
        if filename:
            self.output_file_edit.setText(filename)

    def browse_constants_file(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            self._tr("选择常数文件", "Select Constants File"),
            "",
            "Data (*.txt *.dat);;All Files (*)",
        )
        if filename:
            self.constants_file_edit.setText(filename)

    def _show_help(self):
        if self._is_en():
            title = "Help"
            message = (
                "1. Choose a data file or paste data in the manual input area (first row = headers).\n"
                "2. Select extrapolation, error propagation, fitting, or statistics on the left; set power/constant options as needed.\n"
                "3. In fitting mode, choose polynomial, Padé, 1/x^p, power-limit, custom, or self-consistent; related controls appear below for expression/model settings.\n"
                "4. In fitting, the Stat./System row controls statistical weighting: when enabled, data sigmas are used as weights (stat only); when disabled but sigmas exist, they are treated as systematic only (no double counting). Uncertainties are auto-parsed (1.23(4)[-5] or sigma-like headers), no extra sigma field needed.\n"
                "5. Enable “Generate LaTeX” to export tables/images; the Result tab contains numeric results, plots, logs, LaTeX source editing/compilation, and PDF preview views."
            )
        else:
            title = "帮助"
            message = (
                "1. 选择数据文件或在手动输入区域粘贴数据（首行为表头）。\n"
                "2. 在左侧选择外推、误差传递、拟合或统计模式，并根据需要设置幂律/常数等参数。\n"
                "3. 拟合模式使用下拉框选择多项式、Padé、1/x^p、power-limit、自定义或自洽隐式模型，相关参数控件会在下方即时显示，可写入表达式或模型设置。\n"
                "4. 拟合模块的“统计/系统”一行控制统计加权：勾选“统计误差加权”则数据 σ 作为统计权重；不勾选时若检测到 σ，则只作为系统误差来源（避免双计）。不再需要单独输入 σ 列，程序会自动解析 1.23(4)[-5] 或包含 sigma/err 的列，日志会提示 χ²、边界警告等。\n"
                "5. 勾选“生成 LaTeX 文件”即可导出表格/图像；右侧“结果”标签页内包含数值结果、图片、日志、LaTeX 源码编辑/编译和 PDF 预览视图。"
            )
        QMessageBox.information(self, title, message)

    def _show_docs(self, _checked: bool = False):
        lang = "en" if self._is_en() else "zh"
        dlg = DocsDialog(lang=lang, parent=self)
        dlg.setAttribute(Qt.WA_DeleteOnClose, True)
        dlg.show()
        if not hasattr(self, "_open_docs_dialogs"):
            self._open_docs_dialogs = []
        self._open_docs_dialogs.append(dlg)
        dlg.destroyed.connect(lambda: self._open_docs_dialogs.remove(dlg) if dlg in self._open_docs_dialogs else None)

    def _open_project_homepage(self, _checked: bool = False):
        QDesktopServices.openUrl(QUrl(REPOSITORY_URL))

    def _check_for_updates(self, _checked: bool = False):
        self._update_controller.check_now()

    def _set_auto_update_enabled(self, checked: bool) -> None:
        self._update_controller.set_auto_update_enabled(bool(checked))

    def is_english(self) -> bool:
        return self._is_en()

    def ask_update(self, title: str, message: str, *, was_skipped: bool = False) -> str:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(message)
        update_button = box.addButton("Update Now", QMessageBox.ButtonRole.AcceptRole)
        later_button = box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        skip_button = box.addButton("Skip This Version", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(update_button)
        box.exec()
        clicked = box.clickedButton()
        if clicked == update_button:
            return "update"
        if clicked == skip_button:
            return "skip"
        if clicked == later_button:
            return "later"
        return "later"

    def warning(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    def information(self, title: str, message: str) -> None:
        QMessageBox.information(self, title, message)

    def open_url(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def exit_for_update(self) -> None:
        QApplication.quit()

    def _show_about(self):
        lang = "en" if self._is_en() else "zh"
        show_about_dialog(parent=self, lang=lang)

    def _toggle_caption_input(self, checked: bool):
        if hasattr(self, "caption_edit"):
            self.caption_edit.setVisible(bool(checked))

    def _toggle_constants_options(self, checked: bool):
        self.constants_widget.setVisible(checked)

    def _on_constants_source_toggle(self, checked: bool):
        if hasattr(self, "constants_file_row"):
            self.constants_file_row.setVisible(checked)
        if hasattr(self, "constants_hint_btn"):
            hint_text = self._tr(
                "常数文件示例：ALPHA 7.2973525693(11)[-3]",
                "Constants file example: ALPHA 7.2973525693(11)[-3]",
            ) if checked else "ALPHA 7.2973525693(11)[-3]"
            self.constants_hint_btn.setToolTip(hint_text)
            self.constants_hint_btn.setVisible(checked)
        if hasattr(self, "_update_constants_visibility"):
            self._update_constants_visibility()

    def _update_error_propagation_controls(self):
        if not hasattr(self, "error_method_combo"):
            return
        method = (self.error_method_combo.currentData() or "taylor").strip().lower()
        is_mc = method in {"monte_carlo", "mc", "montecarlo", "monte-carlo"}
        if hasattr(self, "error_taylor_widget"):
            self.error_taylor_widget.setVisible(not is_mc)
        if hasattr(self, "error_mc_widget"):
            self.error_mc_widget.setVisible(is_mc)
        if hasattr(self, "error_order_spin"):
            self.error_order_spin.setEnabled(not is_mc)
        if hasattr(self, "error_mc_samples_spin"):
            self.error_mc_samples_spin.setEnabled(is_mc)
        if hasattr(self, "error_mc_seed_edit"):
            self.error_mc_seed_edit.setEnabled(is_mc)
        self._refresh_result_status_strip_safe()

    def _update_data_source_visibility(self):
        """File-precedence feedback (Codex/Claude review): when a data-file path is entered the
        manual table below is ignored at run time, so DISABLE it (grey, non-editable) rather than
        leave it looking active. Disabling — not hiding — avoids a layout jump while typing."""
        manual_box = getattr(self, "manual_box", None)
        file_edit = getattr(self, "data_file_edit", None)
        if manual_box is None or file_edit is None:
            return
        manual_box.setEnabled(not bool(file_edit.text().strip()))

    def _on_stats_mode_change(self):
        workflow = (
            self.stats_workflow_combo.currentData()
            if hasattr(self, "stats_workflow_combo")
            else "standard"
        )
        is_bootstrap = workflow == "bootstrap_confidence_intervals"
        is_hypothesis = workflow == "hypothesis_tests"
        is_time_series = workflow == "time_series_rolling"
        is_matrix = workflow == "covariance_correlation"
        is_grouped = workflow == "grouped_statistics"
        mode = self.stats_mode_combo.currentData() if hasattr(self, "stats_mode_combo") else None
        for name in ("stats_mode_combo", "stats_mode_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(not is_bootstrap and not is_hypothesis and not is_time_series and not is_matrix)
        for name in ("stats_group_column_edit", "stats_group_column_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_grouped)
        bootstrap_target = (
            self.stats_bootstrap_target_combo.currentData()
            if hasattr(self, "stats_bootstrap_target_combo")
            else None
        )
        for name in (
            "stats_bootstrap_target_combo",
            "stats_bootstrap_target_label",
            "stats_bootstrap_confidence_edit",
            "stats_bootstrap_confidence_label",
            "stats_bootstrap_resamples_spin",
            "stats_bootstrap_resamples_label",
            "stats_bootstrap_seed_edit",
            "stats_bootstrap_seed_label",
        ):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_bootstrap)
        method = (
            self.stats_time_series_method_combo.currentData()
            if hasattr(self, "stats_time_series_method_combo")
            else None
        )
        for name in ("stats_sigma_column_edit", "stats_sigma_column_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(
                    (not is_bootstrap and not is_hypothesis and not is_time_series and not is_matrix)
                    or (is_time_series and method == "rolling_mean")
                )
        if hasattr(self, "stats_weight_variance_checkbox"):
            visible = (not is_bootstrap and not is_hypothesis and not is_time_series and not is_matrix) and mode == "weighted_sigma"
            self.stats_weight_variance_checkbox.setVisible(visible)
            if hasattr(self, "stats_weight_variance_label"):
                self.stats_weight_variance_label.setVisible(visible)
        for name in ("stats_sample_checkbox", "stats_sample_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(not is_hypothesis and not is_time_series)
        trim_visible = (
            ((not is_bootstrap and mode == "descriptive") or (is_bootstrap and bootstrap_target == "trimmed_mean"))
            and not is_hypothesis
            and not is_time_series
            and not is_matrix
        )
        if hasattr(self, "stats_trim_fraction_edit"):
            self.stats_trim_fraction_edit.setVisible(trim_visible)
        if hasattr(self, "stats_trim_fraction_label"):
            self.stats_trim_fraction_label.setVisible(trim_visible)
        hypothesis_kind = (
            self.stats_hypothesis_test_combo.currentData()
            if hasattr(self, "stats_hypothesis_test_combo")
            else None
        )
        needs_second_column = hypothesis_kind in {"paired_t", "welch_t", "chi_square_gof"}
        is_chi_square = hypothesis_kind == "chi_square_gof"
        for name in ("stats_hypothesis_test_combo", "stats_hypothesis_test_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis)
        for name in ("stats_hypothesis_b_column_edit", "stats_hypothesis_b_column_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis and needs_second_column)
        for name in ("stats_hypothesis_null_edit", "stats_hypothesis_null_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis and not is_chi_square)
        for name in ("stats_hypothesis_alternative_combo", "stats_hypothesis_alternative_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis and not is_chi_square)
        for name in ("stats_hypothesis_alpha_edit", "stats_hypothesis_alpha_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis)
        for name in (
            "stats_hypothesis_expected_source_combo",
            "stats_hypothesis_expected_source_label",
            "stats_hypothesis_fitted_parameters_spin",
            "stats_hypothesis_fitted_parameters_label",
        ):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_hypothesis and is_chi_square)
        time_series_method = (
            self.stats_time_series_method_combo.currentData()
            if hasattr(self, "stats_time_series_method_combo")
            else None
        )
        is_ewma = time_series_method == "ewma"
        is_rolling_std = time_series_method == "rolling_std"
        for name in ("stats_time_series_method_combo", "stats_time_series_method_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_time_series)
        for name in ("stats_time_series_time_column_edit", "stats_time_series_time_column_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_time_series)
        for name in (
            "stats_time_series_window_size_spin",
            "stats_time_series_window_size_label",
            "stats_time_series_min_periods_spin",
            "stats_time_series_min_periods_label",
            "stats_time_series_alignment_combo",
            "stats_time_series_alignment_label",
        ):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_time_series and not is_ewma)
        for name in ("stats_time_series_denominator_combo", "stats_time_series_denominator_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_time_series and is_rolling_std)
        for name in (
            "stats_time_series_ewma_parameter_combo",
            "stats_time_series_ewma_parameter_label",
            "stats_time_series_ewma_value_edit",
            "stats_time_series_ewma_value_label",
            "stats_time_series_ewma_adjust_checkbox",
            "stats_time_series_ewma_adjust_label",
        ):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_time_series and is_ewma)
        for name in ("stats_matrix_missing_policy_combo", "stats_matrix_missing_policy_label"):
            widget = getattr(self, name, None)
            if widget is not None and hasattr(widget, "setVisible"):
                widget.setVisible(is_matrix)
        self._refresh_result_status_strip_safe()

    def _update_model_controls(self):
        if not hasattr(self, "fit_model_combo"):
            return
        mode = self.fit_model_combo.currentData()
        if hasattr(self, "poly_degree_widget"):
            self.poly_degree_widget.setVisible(mode == "polynomial")
        if hasattr(self, "inverse_power_widget"):
            self.inverse_power_widget.setVisible(mode == "inverse_power")
        if hasattr(self, "pade_widget"):
            self.pade_widget.setVisible(mode == "pade")
        if hasattr(self, "implicit_model_widget"):
            self.implicit_model_widget.setVisible(mode == "self_consistent")
        show_implicit = mode == "self_consistent"
        show_comparison = mode == "comparison"
        for name in (
            "implicit_equation_edit",
            "implicit_output_edit",
            "implicit_param_header_widget",
            "implicit_params_table",
            "implicit_constraints_checkbox",
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(show_implicit)
        for name in ("fit_comparison_candidates_title_widget", "fit_comparison_candidates_edit"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(show_comparison)
        show_expr = mode not in {"self_consistent", "comparison"}
        if hasattr(self, "fit_expr_title_widget"):
            self.fit_expr_title_widget.setVisible(show_expr)
        self.fit_expr_edit.setVisible(show_expr)
        if show_expr:
            self.fit_expr_edit.setEnabled(True)
            self.fit_expr_edit.setReadOnly(mode != "custom")
            if mode != "custom":
                self.fit_expr_edit.setPlainText(self._mode_expression_preview(mode))
        self._update_constants_visibility()
        for name in ("custom_param_header_widget", "custom_params_table", "custom_constraints_checkbox"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(mode == "custom")
        if hasattr(self, "add_variable_btn"):
            self.add_variable_btn.setVisible(mode in {"custom", "self_consistent", "comparison"})
        if hasattr(self, "remove_variable_btn"):
            self.remove_variable_btn.setVisible(mode in {"custom", "self_consistent", "comparison"})
            if mode not in {"custom", "self_consistent", "comparison"}:
                self._reset_variable_rows(default_var="x", default_column="A")

        if hasattr(self, "refresh_workbench_formula_panel"):
            self.refresh_workbench_formula_panel()
        if hasattr(self, "refresh_workbench_variable_panel"):
            self.refresh_workbench_variable_panel()

    def _refresh_mode_expression(self, mode: str | None = None):
        mode = mode or (self.fit_model_combo.currentData() if hasattr(self, "fit_model_combo") else None)
        if mode and mode != "custom" and hasattr(self, "fit_expr_edit"):
            preview = self._mode_expression_preview(mode)
            if preview:
                self.fit_expr_edit.setPlainText(preview)

    def _on_model_type_changed(self):
        self._update_model_controls()
        mode = self.fit_model_combo.currentData()
        if mode in {"power_limit", "pade"}:
            self._apply_model_template(mode)
        self._update_model_hint()
        self._refresh_result_status_strip_safe()

    def _on_model_settings_changed(self):
        if not hasattr(self, "fit_model_combo"):
            return
        mode = self.fit_model_combo.currentData()
        if mode in {"power_limit", "pade"}:
            self._apply_model_template(mode)
        elif mode in {"polynomial", "inverse_power"}:
            self._refresh_mode_expression(mode)
        self._update_model_hint()

    def _update_model_hint(self):
        if not hasattr(self, "fit_model_combo") or not hasattr(self, "fit_model_hint"):
            return
        mode = self.fit_model_combo.currentData()
        hint = ""
        if mode == "self_consistent":
            hint = self._tr(
                "通用自洽模型中的符号默认都是变量或参数；常量请在表达式中显式处理。",
                "Symbols in generic self-consistent models are variables or parameters by default; handle constants explicitly in the expression.",
            )
        elif mode == "comparison":
            hint = self._tr(
                "选定拟合比较只运行 JSON 中显式列出的候选，不会自动生成或推荐模型。",
                "Selected-fit comparison runs only the candidates explicitly listed in JSON; it does not generate or recommend models.",
            )
        self.fit_model_hint.setVisible(bool(hint))
        if hint:
            self.fit_model_hint.setText(hint)

    def _mode_expression_preview(self, mode: str) -> str:
        if mode == "power_limit":
            expr, _ = self._power_limit_template()
            return expr
        if mode == "pade":
            payload = self._pade_template(self.pade_m_spin.value(), self.pade_n_spin.value())
            if payload:
                return payload[0]
        if mode == "polynomial":
            degree = self.poly_degree_spin.value()
            terms = [f"b{i}*x^{i}" if i > 0 else "b0" for i in range(degree + 1)]
            return " + ".join(terms)
        if mode == "inverse_power":
            p_min, p_max = self._inverse_power_range()
            parts = [f"A{p}/x^{p}" for p in range(p_min, p_max + 1)]
            return " + ".join(parts) if parts else "A0"
        if mode == "self_consistent" and hasattr(self, "implicit_output_edit"):
            return self.implicit_output_edit.toPlainText().strip()
        if mode == "custom":
            return self.fit_expr_edit.toPlainText()
        return ""

    def _apply_quantum_defect_preset(self):
        if hasattr(self, "implicit_variable_edit"):
            self.implicit_variable_edit.setText("delta")
        if hasattr(self, "implicit_equation_edit"):
            self.implicit_equation_edit.setPlainText("d0 + d2/(n-delta)^2 + d4/(n-delta)^4")
        if hasattr(self, "implicit_output_edit"):
            self.implicit_output_edit.setPlainText("En - R*c/(n-delta)^2")
        if hasattr(self, "implicit_initial_edit"):
            self.implicit_initial_edit.setText("0")
        if hasattr(self, "implicit_tolerance_edit"):
            self.implicit_tolerance_edit.setText("1e-30")
        if hasattr(self, "implicit_max_iterations_spin"):
            self.implicit_max_iterations_spin.setValue(80)
        if hasattr(self, "implicit_method_combo"):
            index = self.implicit_method_combo.findData("fixed_point")
            if index >= 0:
                self.implicit_method_combo.setCurrentIndex(index)
        if hasattr(self, "_reset_variable_rows"):
            self._reset_variable_rows(default_var="n", default_column="A")
        if hasattr(self, "_reset_implicit_constants_rows"):
            self._reset_implicit_constants_rows({"R": "10973731.568160", "c": "299792458"})
        if hasattr(self, "fit_target_edit"):
            self.fit_target_edit.setText("B")

    def _implicit_builtin_constants(self, equation: str, output_expression: str) -> dict[str, str]:
        quantum_equation = "d0 + d2/(n-delta)^2 + d4/(n-delta)^4"
        if equation != quantum_equation:
            return {}
        if output_expression == "En - R*c/(n-delta)^2":
            return {"R": "10973731.568160", "c": "299792458"}
        if output_expression == "En - K/(n-delta)^2":
            return {"K": "1.0"}
        return {}

    def _reset_implicit_param_rows(self, config: dict[str, object] | list[dict[str, object]] | None = None):
        table = getattr(self, "implicit_params_table", None)
        if table is None:
            return
        table.blockSignals(True)
        try:
            table.set_rows(config or {})
        finally:
            table.blockSignals(False)

    def _reset_custom_param_rows(self, config: dict[str, object] | list[dict[str, object]] | None = None):
        table = getattr(self, "custom_params_table", None)
        if table is None:
            return
        table.blockSignals(True)
        try:
            table.set_rows(config or [])
        finally:
            table.blockSignals(False)

    def _collect_custom_parameter_config(self, allow_empty: bool = False) -> dict[str, dict[str, str]]:
        table = getattr(self, "custom_params_table", None)
        if table is None:
            if allow_empty:
                return {}
            raise ValueError(self._tr("请在参数列表中添加参数。", "Please add at least one parameter."))
        try:
            normalized = normalize_fitting_input_from_widgets(
                model_type="custom",
                expression=self.fit_expr_edit.toPlainText().strip(),
                variable_names=[
                    var_edit.text().strip()
                    for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
                    if var_edit.text().strip()
                ] or ["x"],
                parameter_table=table,
                constants_editor=self._active_constants_source(),
                validate=True,
            )
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        config = {name: dict(values) for name, values in normalized.parameter_config.items()}
        if not config and not allow_empty:
            raise ValueError(self._tr("请在参数列表中添加参数。", "Please add at least one parameter."))
        return config

    def _collect_implicit_parameter_config(self, parameter_names: Sequence[str]) -> dict[str, dict[str, str]]:
        table = getattr(self, "implicit_params_table", None)
        normalized = normalize_fitting_input_from_widgets(
            model_type="self_consistent",
            expression=self.implicit_output_edit.toPlainText().strip(),
            variable_names=[
                var_edit.text().strip()
                for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
                if var_edit.text().strip()
            ] or ["x"],
            parameter_table=table,
            required_parameter_names=parameter_names,
            validate=True,
        )
        allowed = set(parameter_names)
        return {name: dict(value) for name, value in normalized.parameter_config.items() if name in allowed}

    def _refresh_implicit_parameter_rows(self):
        x_variables = [
            var_edit.text().strip()
            for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
            if var_edit.text().strip()
        ] or ["x"]
        implicit_variable = self.implicit_variable_edit.text().strip() or "u"
        expressions = "\n".join(
            (
                self.implicit_equation_edit.toPlainText().strip(),
                self.implicit_output_edit.toPlainText().strip(),
            )
        )
        parameter_names = tuple(
            self._infer_parameter_names(
                expressions,
                x_variables + [implicit_variable],
                [],
                constants=list(
                    self._raw_constant_names_from_editor(self._active_constants_source())
                ),
            )
        )
        table = getattr(self, "implicit_params_table", None)
        before = table.rows() if table is not None else []
        if table is not None:
            table.set_detected_names(parameter_names, keep_orphans=False)
        after = table.rows() if table is not None else []
        if after != before and hasattr(self, "_mark_workspace_dirty") and not getattr(self, "_workspace_restoring", False):
            self._mark_workspace_dirty()

    def _refresh_custom_parameter_rows(self):
        model_expr = self.fit_expr_edit.toPlainText().strip()
        variable_names = [
            var_edit.text().strip()
            for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
            if var_edit.text().strip()
        ] or ["x"]
        constants = self._raw_constant_names_from_editor(self._active_constants_source())
        parameter_names = self._infer_parameter_names(
            model_expr,
            variable_names,
            [],
            constants=list(constants),
        )
        table = getattr(self, "custom_params_table", None)
        if table is not None:
            before = table.rows()
            table.set_detected_names(parameter_names, keep_orphans=False)
            if table.rows() != before and hasattr(self, "_mark_workspace_dirty") and not getattr(self, "_workspace_restoring", False):
                self._mark_workspace_dirty()

    def _raw_constant_names_from_editor(self, editor: object | None) -> tuple[str, ...]:
        # Collect declared constant *names* so parameter detection can exclude
        # them — independent of value. A constant with a blank/invalid value is
        # still a declared constant (the "bypasses invalid constant values"
        # contract), so we must not route through constants_dict(), which drops
        # empty-valued rows.
        if editor is None or not getattr(editor, "isChecked", lambda: False)():
            return ()
        names: list[str] = []
        seen: set[str] = set()
        for row in getattr(editor, "rows", lambda: [])():
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or "").strip()
            if not name or name in seen:
                continue
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
                continue
            seen.add(name)
            names.append(name)
        return tuple(names)

    def _active_root_data_headers(self) -> tuple[str, ...]:
        try:
            data_path, manual_content = self._active_data_source()
            data_headers, _data_rows = self._parse_root_data_source_for_job(
                data_path=data_path,
                manual_content=manual_content,
            )
        except Exception:
            return ()
        return data_headers

    def _refresh_root_unknown_rows(self) -> None:
        expressions = tuple(
            line.strip()
            for line in self.root_equations_edit.toPlainText().splitlines()
            if line.strip()
        )
        constants = set(self._raw_constant_names_from_editor(self._active_constants_source()))
        data_headers = set(self._active_root_data_headers())
        symbols = extract_expression_symbols(expressions)
        unknown_names = tuple(
            name
            for name in symbols
            if name not in constants and name not in data_headers
        )
        table = getattr(self, "root_unknowns_table", None)
        before = table.rows() if table is not None else []
        if table is not None:
            table.set_detected_names(unknown_names, keep_orphans=False)
        after = table.rows() if table is not None else []
        if after != before and hasattr(self, "_mark_workspace_dirty") and not getattr(self, "_workspace_restoring", False):
            self._mark_workspace_dirty()

    def _parse_root_data_source_for_job(
        self,
        *,
        data_path: Path | None = None,
        manual_content: str = "",
    ) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]:
        text = ""
        if data_path:
            text = _safe_read_text(data_path)
        elif manual_content:
            text = manual_content
        if not text.strip():
            return (), ()

        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return (), ()
        parsed = [self._split_root_data_line(line) for line in lines]
        headers = tuple(cell.strip() for cell in parsed[0])
        if any(not header for header in headers):
            raise ValueError(self._tr("求根数据列名不能为空。", "Root data column names cannot be empty."))
        if len(set(headers)) != len(headers):
            raise ValueError(self._tr("求根数据列名重复。", "Root data column names are duplicated."))

        rows: list[tuple[str, ...]] = []
        for index, row in enumerate(parsed[1:], 1):
            values = tuple(cell.strip() for cell in row)
            if not any(values):
                continue
            if len(values) != len(headers):
                raise ValueError(
                    self._tr(
                        f"求根数据第 {index} 行列数不匹配。",
                        f"Root data row {index} has the wrong number of columns.",
                    )
                )
            rows.append(values)
        if not rows:
            return headers, ()
        return headers, tuple(rows)

    @staticmethod
    def _split_root_data_line(line: str) -> tuple[str, ...]:
        if "," in line:
            return tuple(cell.strip() for cell in next(csv.reader([line])))
        return tuple(line.split())

    def _build_root_solving_job(
        self,
        *,
        data_path: Path | None = None,
        manual_content: str = "",
        generate_latex: bool = False,
        output_path: str = "",
    ) -> RootSolvingJob:
        equations = tuple(
            line.strip()
            for line in self.root_equations_edit.toPlainText().splitlines()
            if line.strip()
        )
        input_bundle = self._active_input_bundle(
            data_path=data_path,
            manual_content=manual_content,
            source_kind="file" if data_path else "manual_text",
        )
        constants_enabled = bool(input_bundle.constants_rows or input_bundle.constants_text.strip())
        constants_view = input_bundle.constants_view
        constants_rows = input_bundle.constants_rows
        constants_text = input_bundle.constants_text
        data_headers, data_rows = self._parse_root_data_source_for_job(
            data_path=input_bundle.data_path,
            manual_content=input_bundle.data_text,
        )
        precision = int(self._read_precision())
        uncertainty_digits = int(self._uncertainty_digits_value())
        uncertainty_options = {
            "method": str(
                getattr(getattr(self, "root_uncertainty_method_combo", None), "currentData", lambda: "taylor")()
                or "taylor"
            ),
            "taylor_order": int(
                getattr(getattr(self, "root_uncertainty_order_spin", None), "value", lambda: 1)()
                or 1
            ),
            "monte_carlo_samples": int(
                getattr(getattr(self, "root_monte_carlo_samples_spin", None), "value", lambda: 2000)()
                or 2000
            ),
            "monte_carlo_seed": str(
                getattr(getattr(self, "root_monte_carlo_seed_edit", None), "text", lambda: "")()
                or ""
            ),
        }
        parallel_config = self._current_parallel_config()
        mode = str(self.root_mode_combo.currentData() or "scalar")
        display_digits = int(self._display_digits_limit())
        units_config = self._collect_root_units_config()
        core_request = build_root_solving_request(
            equations=equations,
            unknown_rows=tuple(dict(row) for row in self.root_unknowns_table.rows()),
            data_headers=data_headers,
            data_rows=data_rows,
            constants_enabled=constants_enabled,
            constants_rows=constants_rows,
            constants_view=constants_view,
            constants_text=constants_text,
            mode=mode,
            scan_config={},
            uncertainty_options=uncertainty_options,
            precision_digits=precision,
            display_digits=display_digits,
            uncertainty_digits=uncertainty_digits,
            units=units_config,
            parallel={
                "mode": parallel_config.mode,
                "max_workers": parallel_config.max_workers,
                "reserve_cores": parallel_config.reserve_cores,
                "default_worker_cap": parallel_config.default_worker_cap,
                "min_process_tasks": parallel_config.min_process_tasks,
                "nested_policy": parallel_config.nested_policy,
                "process_start_method": parallel_config.process_start_method,
            },
            request_id="desktop-root-solving",
        )
        return RootSolvingJob(
            equations=equations,
            unknown_rows=tuple(dict(row) for row in self.root_unknowns_table.rows()),
            data_headers=data_headers,
            data_rows=data_rows,
            constants_enabled=constants_enabled,
            constants_rows=constants_rows,
            constants_view=constants_view,
            constants_text=constants_text,
            mode=mode,
            scan_config={},
            precision=precision,
            display_digits=display_digits,
            uncertainty_digits=uncertainty_digits,
            uncertainty_options=uncertainty_options,
            language=self._current_output_language(),
            parallel_config=parallel_config,
            generate_latex=generate_latex,
            output_path=output_path,
            latex_caption=self._caption_value(require=False) if generate_latex else "",
            latex_digits=self.latex_input_precision_spin.value() if hasattr(self, "latex_input_precision_spin") else 16,
            latex_group_size=self.latex_group_size_spin.value() if hasattr(self, "latex_group_size_spin") else 3,
            latex_include_dcolumn=self.dcolumn_checkbox.isChecked() if hasattr(self, "dcolumn_checkbox") else False,
            latex_language=self._current_output_language(),
            render_plots=bool(
                getattr(self, "generate_plots_checkbox", None)
                and self.generate_plots_checkbox.isChecked()
            ),
            core_request=core_request,
        )

    def _current_output_language(self) -> str:
        system_lang = getattr(self, "_system_lang", _LANG_ZH)
        lang_mode = getattr(self, "_lang_mode", _LANG_AUTO)
        return _LANG_EN if lang_mode == _LANG_EN or (lang_mode == _LANG_AUTO and system_lang == _LANG_EN) else _LANG_ZH

    def _reset_implicit_constants_rows(self, config: dict[str, object] | list[dict[str, object]] | None = None):
        editor = getattr(self, "implicit_constants_editor", None)
        if editor is None:
            return
        editor.set_rows(config)
        editor.setChecked(True)

    def _collect_implicit_constants(self) -> dict[str, str]:
        editor = self._active_constants_source()
        normalized = normalize_fitting_input_from_widgets(
            model_type="self_consistent",
            expression=self.implicit_output_edit.toPlainText().strip(),
            variable_names=[
                var_edit.text().strip()
                for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
                if var_edit.text().strip()
            ] or ["x"],
            constants_editor=editor,
            validate=True,
        )
        return dict(normalized.constants_dict)

    def _collect_implicit_config(self, validate_parameters: bool = True) -> dict[str, object]:
        x_variables = [
            var_edit.text().strip()
            for var_edit, _col_edit, *_ in getattr(self, "variable_rows", [])
            if var_edit.text().strip()
        ] or ["x"]
        implicit_variable = self.implicit_variable_edit.text().strip()
        equation = self.implicit_equation_edit.toPlainText().strip()
        output_expression = self.implicit_output_edit.toPlainText().strip()
        if not equation:
            raise ValueError(self._tr("隐式方程不能为空。", "Implicit equation cannot be empty."))
        if not output_expression:
            raise ValueError(self._tr("输出表达式不能为空。", "Output expression cannot be empty."))
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", implicit_variable):
            raise ValueError(self._tr("隐式变量必须是有效标识符。", "Implicit variable must be a valid identifier."))
        method = self.implicit_method_combo.currentData() or "fixed_point"
        initial = self.implicit_initial_edit.text().strip() or "0"
        tolerance = self.implicit_tolerance_edit.text().strip() or "1e-30"
        max_iterations = self.implicit_max_iterations_spin.value()
        timeout_seconds = self.implicit_timeout_spin.value()
        expressions = f"{equation}\n{output_expression}"
        editor = self._active_constants_source()
        constants_probe = normalize_fitting_input_from_widgets(
            model_type="self_consistent",
            expression=expressions,
            variable_names=x_variables + [implicit_variable],
            constants_editor=editor,
            validate=True,
        )
        constants = dict(constants_probe.constants_dict)
        constant_names = set(constants)
        parameter_names = self._infer_parameter_names(
            expressions,
            x_variables + [implicit_variable],
            [],
            constants=sorted(constant_names),
        )
        if validate_parameters:
            table = getattr(self, "implicit_params_table", None)
            normalized = normalize_fitting_input_from_widgets(
                model_type="self_consistent",
                expression=expressions,
                variable_names=x_variables + [implicit_variable],
                parameter_table=table,
                constants_editor=editor,
                required_parameter_names=parameter_names,
                validate=True,
            )
            constants = dict(normalized.constants_dict)
        return {
            "x_variables": tuple(x_variables),
            "implicit_variable": implicit_variable,
            "equation": equation,
            "output_expression": output_expression,
            "method": str(method),
            "initial": initial,
            "tolerance": tolerance,
            "max_iterations": max_iterations,
            "timeout_seconds": timeout_seconds,
            "parameter_names": tuple(parameter_names),
            "constants": constants,
        }

    def _apply_model_template(self, template: str):
        payload = None
        if template == "power_limit":
            payload = self._power_limit_template()
        elif template == "pade":
            payload = self._pade_template(self.pade_m_spin.value(), self.pade_n_spin.value())
        if not payload:
            return
        expr, params = payload
        self.fit_expr_edit.setPlainText(expr)
        if hasattr(self, "custom_params_table"):
            self.custom_params_table.set_rows(params)

    def _power_limit_template(self) -> tuple[str, dict[str, object]]:
        return (
            "A*x**(-p) + C",
            {
                "A": {"initial": 1.0},
                "p": {"initial": 1.0, "min": 0.1},
                "C": {"initial": 0.0},
            },
        )

    def _pade_template(self, m: int, n: int) -> tuple[str, dict[str, object]] | None:
        if m < 0 or n < 0:
            return None
        num_terms = []
        params: dict[str, dict[str, float]] = {}
        for power in range(m + 1):
            name = f"a{power}"
            params[name] = {"initial": 1.0 if power == 0 else 0.0}
            if power == 0:
                num_terms.append(name)
            else:
                num_terms.append(f"{name}*x**{power}")
        den_terms = ["1"]
        for power in range(1, n + 1):
            name = f"b{power}"
            params[name] = {"initial": 0.0}
            den_terms.append(f"{name}*x**{power}")
        numerator = " + ".join(num_terms) if num_terms else "a0"
        denominator = " + ".join(den_terms)
        expression = f"({numerator})/({denominator})"
        return expression, params

    def _build_spec_state(
        self, expression: str, params: dict[str, dict[str, object]]
    ) -> tuple[ModelSpecification, ParameterState]:
        parameter_names = list(params.keys())
        spec = build_model_specification(expression, ["x"], parameter_names)
        state = build_parameter_state(params, parameter_names)
        return spec, state

    def _default_auto_linear_definitions(self) -> list[AutoModelDefinition]:
        definitions: list[AutoModelDefinition] = []
        max_degree = max(1, min(6, self.poly_degree_spin.value()))
        for degree in range(1, max_degree + 1):
            definitions.append(build_polynomial_definition(degree))
        for min_power, max_power in [(1, 3), (2, 4)]:
            try:
                definitions.append(build_inverse_series_definition(min_power, max_power))
            except ValueError:
                continue
        return definitions

    def _default_auto_custom_entries(self) -> list[tuple[str, ModelSpecification, ParameterState]]:
        entries: list[tuple[str, ModelSpecification, ParameterState]] = []
        power_payload = self._power_limit_template()
        if power_payload:
            expr, params = power_payload
            spec, state = self._build_spec_state(expr, params)
            entries.append(("幂律极限模型", spec, state))
        for m, n in [(1, 1), (2, 2)]:
            payload = self._pade_template(m, n)
            if not payload:
                continue
            expr, params = payload
            spec, state = self._build_spec_state(expr, params)
            entries.append((f"Padé({m}|{n})", spec, state))
        return entries

    def changeEvent(self, event):  # noqa: N802 - Qt API
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._apply_desktop_theme()

    def _apply_desktop_theme(self) -> None:
        from app_desktop.theme import (
            is_dark_theme,
            result_style,
            table_style,
            workbench_region_style,
            workbench_toolbar_style,
        )

        new_dark = is_dark_theme()
        if new_dark != self.pdf_dark_mode:
            self.pdf_dark_mode = new_dark
            self._display_pdf_images()
        table_qss = table_style(dark=new_dark)
        for table in self.findChildren(QTableWidget):
            table.setStyleSheet(table_qss)
        if hasattr(self, "result_edit"):
            self.result_edit.setStyleSheet(result_style(dark=new_dark))
        if hasattr(self, "_latex_highlighter"):
            # Re-highlighting re-formats the document, which emits textChanged;
            # a colour refresh is not an edit and must not mark the workspace dirty.
            previous_blocked = self.latex_edit.blockSignals(True)
            try:
                self._latex_highlighter.refresh_theme()
            finally:
                self.latex_edit.blockSignals(previous_blocked)
        toolbar_qss = workbench_toolbar_style(dark=new_dark)
        region_qss = workbench_region_style(dark=new_dark)
        if hasattr(self, "workbench_root"):
            self.workbench_root.setStyleSheet(region_qss)
        if hasattr(self, "workbench_bar"):
            self.workbench_bar.setStyleSheet(toolbar_qss)
        if hasattr(self, "refresh_workbench_config_cards"):
            self.refresh_workbench_config_cards()
        if hasattr(self, "refresh_workbench_section_cards"):
            self.refresh_workbench_section_cards()
        if hasattr(self, "refresh_workbench_data_card"):
            self.refresh_workbench_data_card()
        if hasattr(self, "refresh_workbench_result_overview_card"):
            self.refresh_workbench_result_overview_card()
        if hasattr(self, "refresh_workbench_result_details_card"):
            self.refresh_workbench_result_details_card()
        if hasattr(self, "refresh_workbench_variable_panel"):
            self.refresh_workbench_variable_panel()
        # Re-apply theme-dependent styles that are otherwise set once at construction, so a live
        # light↔dark toggle updates them too (Codex review P2/P3):
        # - the formula rendered-preview surface (restyle directly if unpopulated);
        # - the input_data_tabs rounded chrome;
        # - the constants editor's button colors.
        if getattr(self, "_workbench_formula_populated", False) and hasattr(
            self, "refresh_workbench_formula_panel"
        ):
            self.refresh_workbench_formula_panel()
        else:
            preview_label = getattr(self, "workbench_formula_preview_label", None)
            if preview_label is not None:
                from app_desktop.theme import formula_inline_preview_style

                preview_label.setStyleSheet(formula_inline_preview_style(dark=new_dark))
        input_tabs = getattr(self, "input_data_tabs", None)
        if input_tabs is not None:
            from app_desktop.theme import input_data_tabs_style

            input_tabs.setStyleSheet(input_data_tabs_style(dark=new_dark))
        constants_editor = getattr(self, "input_constants_editor", None)
        if constants_editor is not None and hasattr(constants_editor, "refresh_theme_style"):
            constants_editor.refresh_theme_style()
        if hasattr(self, "_refresh_main_splitter_left_min_width"):
            self._refresh_main_splitter_left_min_width()
        strip = getattr(self, "_result_status_strip", None)
        if strip is not None:
            from app_desktop.theme_controls import status_strip_style

            strip.setStyleSheet(status_strip_style(dark=new_dark))
        from app_desktop.workbench_toolbar import refresh_workbench_toolbar_icons

        refresh_workbench_toolbar_icons(self, dark=new_dark)
        from app_desktop.icons import make_icon, toolbar_icon_colors

        from app_desktop.empty_state import refresh_empty_state_icon

        refresh_empty_state_icon(self, dark=new_dark)
        nav_fg, nav_dis = toolbar_icon_colors(dark=new_dark)["default"]
        if hasattr(self, "image_prev_btn"):
            self.image_prev_btn.setIcon(make_icon("chevron_left", color=nav_fg, disabled_color=nav_dis, size=18))
        if hasattr(self, "image_next_btn"):
            self.image_next_btn.setIcon(make_icon("chevron_right", color=nav_fg, disabled_color=nav_dis, size=18))
        for dlg_attr in ("compute_options_dialog", "latex_options_dialog"):
            dlg = getattr(self, dlg_attr, None)
            if dlg is not None and hasattr(dlg, "refresh_theme_style"):
                dlg.refresh_theme_style(dark=new_dark)
        self._refresh_result_status_strip_safe()

    def _update_theme_from_palette(self, *args):
        # This is a Qt slot wired to the app-global ``paletteChanged`` signal, so it must never let
        # an exception escape into the event loop. A palette change is purely cosmetic; a stale
        # formula-population failure cached from an earlier (unrelated) population attempt must not
        # crash a theme restyle. Log and move on — the real population error is surfaced at its own
        # call site, not here.
        try:
            self._apply_desktop_theme()
        except Exception:
            import logging

            logging.getLogger(__name__).debug(
                "Theme restyle from palette change skipped after an error", exc_info=True
            )

    def _on_mode_change(self):
        mode = self.mode_combo.currentData()
        # Note: the previous mode's result is deliberately NOT cleared here.
        # A successful run in the new mode replaces it (so stale wrong-mode
        # output is never shown/exported once you actually compute — audit F10),
        # while a failed or validation-errored run preserves the last good
        # result (release-gate contract #70). Clearing at switch time would
        # defeat that preserve-on-failure contract.
        self._sync_manual_table_columns_for_mode(mode)
        mode_indices = {
            "extrapolation": 0,
            "error": 1,
            "fitting": 2,
            "root_solving": 3,
            "statistics": 4,
        }
        mode_stack = getattr(self, "mode_stack", None)
        if mode_stack is not None:
            mode_stack.setCurrentIndex(mode_indices.get(str(mode), mode_indices["fitting"]))
        if mode == "statistics":
            self._on_stats_mode_change()
        self._update_manual_placeholder(mode)
        self._update_log_scale_visibility()
        if hasattr(self, "refresh_workbench_formula_panel"):
            self.refresh_workbench_formula_panel()
        if hasattr(self, "refresh_workbench_variable_panel"):
            self.refresh_workbench_variable_panel()
        if hasattr(self, "_refresh_main_splitter_left_min_width"):
            self._refresh_main_splitter_left_min_width()
        self._update_constants_visibility()
        self._refresh_result_status_strip_safe()

    def _set_constants_tab_visible(self, visible: bool) -> None:
        """Add or remove the 常数 sheet tab from the input-data tabs so it only appears in
        constant-using modes. The constants editor widget is reused (added/removed, not
        rebuilt), so its state + serialization are untouched."""
        tabs = getattr(self, "input_data_tabs", None)
        const_tab = getattr(self, "_constants_tab", None)
        if tabs is None or const_tab is None:
            return
        index = tabs.indexOf(const_tab)
        if visible and index == -1:
            tabs.addTab(const_tab, self._tr("常数", "Constants"))
        elif not visible and index != -1:
            tabs.removeTab(index)  # removeTab does not delete the widget; state is preserved
            data_tab = getattr(self, "_data_tab", None)
            if tabs.currentWidget() is not data_tab:
                data_index = tabs.indexOf(data_tab)
                if data_index != -1:
                    tabs.setCurrentIndex(data_index)

    def _update_constants_visibility(self):
        if not hasattr(self, "input_constants_editor") or self.input_constants_editor is None:
            return

        visible, numeric_mode = self._constants_visibility_state()
        inputs_visible = True
        mode = self.mode_combo.currentData() if hasattr(self, "mode_combo") else None
        if mode == "error" and hasattr(self, "use_constants_file_checkbox"):
            inputs_visible = not self.use_constants_file_checkbox.isChecked()
        if hasattr(self, "constants_widget"):
            self.constants_widget.setVisible(
                mode == "error"
                and hasattr(self, "use_constants_file_checkbox")
                and self.use_constants_file_checkbox.isChecked()
            )

        # Constants now live in a sheet tab (输入数据 / 常数). The TAB's presence controls
        # visibility — do NOT also call editor.setVisible(), which fought the tab hosting and
        # made the hidden editor render over the active tab (overlap regression). The 常数 tab
        # shows only in constant-using modes; other modes show just 输入数据.
        self._set_constants_tab_visible(visible)
        self.input_constants_editor.set_inputs_visible(inputs_visible)
        self.input_constants_editor.set_control_labels(
            add_row=self._tr("+ 行", "+ Row"),
            remove_row=self._tr("- 行", "- Row"),
            clear=self._tr("清除", "Clear"),
            table_view=self._tr("表格视图", "Table View"),
            text_view=self._tr("文本视图", "Text View"),
            row_unit=self._tr("行", "rows"),
        )
        if visible:
            self.input_constants_editor.set_numeric_mode(numeric_mode)
            self.input_constants_editor.setToolTip(self._constants_tooltip_text())
            schema_key = self._constants_schema_key()
            if schema_key:
                self.input_constants_editor.setProperty("datalab_schema_key", schema_key)
                self.input_constants_editor.setProperty("datalab_schema_required", False)
                if hasattr(self.input_constants_editor, "help_button"):
                    self.input_constants_editor.help_button.setProperty("datalab_schema_key", schema_key)
            from app_desktop.views import helpers as view_helpers
            view_helpers.register_constant_headers(self, self.input_constants_editor.set_table_headers)
            view_helpers.apply_equal_column_stretch(self.input_constants_editor.table_view)
            self.input_constants_editor.table_view.setStyleSheet(view_helpers.get_table_style())

    def _constants_schema_key(self) -> str:
        mode = self.mode_combo.currentData() if hasattr(self, "mode_combo") else None
        if mode == "error":
            return "error.constants"
        if mode == "root_solving":
            return "root.constants"
        if mode == "fitting" and hasattr(self, "fit_model_combo"):
            fit_mode = self.fit_model_combo.currentData()
            if fit_mode == "custom":
                return "fitting.custom.constants"
            if fit_mode == "self_consistent":
                return "fitting.implicit.constants"
        return ""

    def _constants_visibility_state(self) -> tuple[bool, str]:
        mode = self.mode_combo.currentData() if hasattr(self, "mode_combo") else None
        if mode in {"error", "root_solving"}:
            return True, "uncertainty"
        if mode == "fitting" and hasattr(self, "fit_model_combo"):
            fit_mode = self.fit_model_combo.currentData()
            if fit_mode in {"custom", "self_consistent"}:
                return True, "mpmath"
        return False, "uncertainty"

    def _constants_tooltip_text(self) -> str:
        mode = self.mode_combo.currentData() if hasattr(self, "mode_combo") else None
        if mode == "error":
            return self._tr(
                "常数设置：在左侧输入区填写误差传递公式中的固定量；非空常数会自动代入。",
                "Constants: enter fixed quantities for the uncertainty formula in the left input area; non-empty constants are substituted automatically.",
            )
        if mode == "root_solving":
            return self._tr(
                "常数设置：填写方程中的固定量，支持 1.23(4) 和 1.23(4)[-5] 这类不确定度写法；非空常数会自动代入。",
                "Constants: fixed quantities used by equations; accepts uncertainty notation such as 1.23(4) and 1.23(4)[-5]; non-empty constants are substituted automatically.",
            )
        if mode == "fitting" and hasattr(self, "fit_model_combo"):
            fit_mode = self.fit_model_combo.currentData()
            if fit_mode == "self_consistent":
                return self._tr(
                    "常数设置：在左侧输入区填写自洽隐式模型中的固定常数；非空常数会自动代入并从参数识别中排除。",
                    "Constants: enter fixed constants for the implicit model in the left input area; non-empty constants are substituted and excluded from parameter detection.",
                )
            if fit_mode == "custom":
                return self._tr(
                    "常数设置：在左侧输入区填写自定义拟合表达式中的固定常数；非空常数会自动代入并从参数识别中排除。",
                    "Constants: enter fixed constants for the custom fit expression in the left input area; non-empty constants are substituted and excluded from parameter detection.",
                )
        return self._tr(
            "常数设置：非空常数会在支持常数的计算模式中自动使用。",
            "Constants: non-empty constants are used automatically in modes that support constants.",
        )

    def _sync_manual_table_columns_for_mode(self, mode: str | None) -> None:
        table = getattr(self, "manual_table", None)
        if table is None or self._manual_table_has_content():
            return
        desired_columns = 1 if mode == "root_solving" else 3
        if table.columnCount() == desired_columns:
            return
        table.setColumnCount(desired_columns)
        table.setHorizontalHeaderLabels([chr(65 + index) for index in range(desired_columns)])
        from app_desktop.panels import _apply_equal_column_stretch

        _apply_equal_column_stretch(table)
        if hasattr(self, "refresh_workbench_data_summary"):
            self.refresh_workbench_data_summary()

    def _manual_table_has_content(self) -> bool:
        table = getattr(self, "manual_table", None)
        if table is None:
            return False
        for row in range(table.rowCount()):
            for column in range(table.columnCount()):
                item = table.item(row, column)
                if item is not None and item.text().strip():
                    return True
        return False

    def _update_method_state(self):
        method = self.method_combo.currentData()
        method_indices = {
            "power_law": 0,
            "levin_u": 1,
            "richardson": 2,
            "custom": 3,
        }
        method_stack = getattr(self, "extrap_method_stack", None)
        if method_stack is not None:
            method_stack.setCurrentIndex(method_indices.get(str(method), 0))
            method_stack.setVisible(method in method_indices)
        if hasattr(self, "custom_formula_edit"):
            self.custom_formula_edit.setVisible(method == "custom")

        if hasattr(self, "mpmath_precision_spin"):
            self.mpmath_precision_spin.setEnabled(True)
        if hasattr(self, "refresh_workbench_formula_panel"):
            self.refresh_workbench_formula_panel()
        self._refresh_result_status_strip_safe()

    def _refresh_result_status_strip_safe(self) -> None:
        if hasattr(self, "_result_status_strip_status"):
            from app_desktop.result_status_strip import refresh_result_status_strip

            refresh_result_status_strip(self)

    def _set_corner_example_hint(self, example: str) -> None:
        """Show the per-mode example as a tooltip on the table's
        corner button (row-header × column-header intersection —
        the visual "(1,1)" cell users see).

        First call walks the table's child tree to locate the corner
        button (QTableWidget doesn't expose it as a named property);
        subsequent calls reuse the cached reference and only update
        the tooltip text. The event filter is installed once and
        carries the click → ``_show_data_file_hint`` wiring; we don't
        use ``.clicked`` because QTableWidget's corner button emits
        ``clicked(QModelIndex)`` whose argument shape doesn't match a
        no-arg slot, producing PySide6 ``Failed to disconnect``
        warnings on every mode switch.
        """
        from PySide6.QtWidgets import QAbstractButton

        table = self.manual_table
        tooltip = self._tr(
            f"示例（点击此处查看）：\n{example}",
            f"Example (click here to view):\n{example}",
        )
        table.setToolTip(tooltip)

        corner_button = getattr(self, "_corner_button", None)
        # Validate the cached reference: a Qt C++ object can be
        # destroyed underneath a Python wrapper (e.g. if some future
        # code path rebuilds the table), in which case calling
        # ``setToolTip`` would segfault. ``shiboken6.isValid`` is the
        # canonical health check; falling back to a try/except on a
        # cheap method call covers shiboken6 import failures.
        if corner_button is not None and not _qt_object_alive(corner_button):
            corner_button = None
            self._corner_button = None
        if corner_button is None:
            # The corner button is the lone QAbstractButton child
            # whose parent is the table itself (header buttons live
            # under QHeaderView, not the table directly).
            corner_button = next(
                (
                    child
                    for child in table.findChildren(QAbstractButton)
                    if child.parent() is table
                ),
                None,
            )
            self._corner_button = corner_button
            if corner_button is not None:
                self._corner_filter = _CornerExampleClickFilter(
                    self._show_data_file_hint
                )
                corner_button.installEventFilter(self._corner_filter)
        if corner_button is not None:
            corner_button.setToolTip(tooltip)

    def _update_manual_placeholder(self, mode: str | None):
        system_lang = getattr(self, "_system_lang", _LANG_EN)
        is_en = self._lang_mode == _LANG_EN or (self._lang_mode == _LANG_AUTO and system_lang == _LANG_EN)
        base = (
            "Paste table data here with headers in the first row, or use [data] and [constants] sections in text/file input.\n"
            "Non-empty constants are used automatically; empty constants are ignored. Uncertainty notation such as 1.23(4)[-5] is accepted where the active mode supports it.\n\n"
            if is_en
            else "在此粘贴表格数据（首行为表头），也可在文本/文件中使用 [data] 与 [constants] 分段。\n"
            "非空常数会自动参与支持常数的计算；空常数会被忽略。当前模式支持时可使用 1.23(4)[-5] 这类不确定度写法。\n\n"
        )
        zh_example, en_example = _MANUAL_EXAMPLES.get(
            mode or "extrapolation", _MANUAL_EXAMPLES["extrapolation"]
        )
        example = en_example if is_en else zh_example
        self._current_example_text = example
        self._current_data_help_text = base.strip()
        placeholder = base + example
        self.manual_data_edit.setPlaceholderText(placeholder)
        # 根据行数动态调整高度，保证示例完整可见
        line_count = placeholder.count("\n") + 1
        target_height = max(120, int(line_count * 18 + 40))
        self.manual_data_edit.setMinimumHeight(target_height)

        # Auto-loading the example INTO the data table was confusing
        # users — pre-populated cells got mistaken for real data and
        # the example also leaked across mode switches because the
        # "table is empty" check fired only on the first switch. The
        # placeholder text + the "示例" tooltip on the corner header
        # button (set up below) are the right places for the example;
        # the data table stays clean until the user types.
        if hasattr(self, "manual_table"):
            self._set_corner_example_hint(example)

    def _show_data_file_hint(self):
        """Show the current data example (same content as the '?' tooltip)."""
        example = getattr(self, "_current_example_text", "") or (
            self.manual_data_edit.placeholderText() if hasattr(self, "manual_data_edit") else ""
        )
        example = (example or "").strip()
        if not example:
            return
        help_text = getattr(self, "_current_data_help_text", "")
        body = f"{help_text}\n\n{example}" if help_text else example
        QMessageBox.information(self, self._tr("输入数据帮助", "Data input help"), body)

    def _show_constants_file_hint(self):
        """Show the constants file example (same content as the '?' tooltip)."""
        hint = ""
        if hasattr(self, "constants_hint_btn"):
            hint = self.constants_hint_btn.toolTip() or ""
        hint = hint.strip()
        if not hint:
            hint = self._tr(
                "常数文件示例：ALPHA 7.2973525693(11)[-3]",
                "Constants file example: ALPHA 7.2973525693(11)[-3]",
            )
        QMessageBox.information(self, self._tr("常数文件示例", "Constants file example"), hint)

    def _show_error_functions(self):
        """Show function support help dialog - shared for both error propagation and custom extrapolation."""
        lang = "en" if self._is_en() else "zh"
        title = "Functions" if self._is_en() else "函数说明"
        message = get_function_help(lang)
        QMessageBox.information(self, title, message)

    def _show_method_help(self):
        """Show help dialog for the currently selected extrapolation method."""
        if not hasattr(self, "method_combo"):
            return
        method_key = self.method_combo.currentData()
        if not method_key:
            return

        lang = "en" if self._is_en() else "zh"
        msg = ""
        try:
            specs_path = resolve_resource_path(Path("shared") / "help_specs.json")
            if not specs_path:
                raise FileNotFoundError("help_specs.json not found in bundled resources")
            with open(specs_path, "r", encoding="utf-8") as fh:
                help_specs = json.load(fh)
            method_map = help_specs.get("extrapolation_methods", {}).get(method_key, {})
            block = method_map.get(lang) if isinstance(method_map, dict) else None
            if isinstance(block, dict):
                msg = str(block.get("description") or "")
            if msg:
                msg = msg.replace("{{DEFAULT_THREE_POINT_FORMULA}}", DEFAULT_THREE_POINT_FORMULA)
        except Exception:
            msg = ""
        if not msg:
            try:
                msg = str(get_method_description(str(method_key), lang) or "")
                if msg:
                    msg = msg.replace("{{DEFAULT_THREE_POINT_FORMULA}}", DEFAULT_THREE_POINT_FORMULA)
            except Exception:
                msg = ""
        if not msg:
            msg = self._tr("暂无详细说明。", "No detailed description available.")

        title = self._tr("外推方法说明", "Extrapolation Method Help")
        QMessageBox.information(self, title, msg)

    # ------------------------------------------------------------- Logging --
    def _set_result_text(self, text: str, *, final_result: bool = False):
        """Display result text and cache the rendered source for workspace snapshots."""
        if hasattr(self.result_edit, 'setMarkdown'):
            self.result_edit.setMarkdown(text)
            text_format = "markdown"
        else:
            self.result_edit.setPlainText(text)
            text_format = "plain"
        # setMarkdown/setPlainText reset the document's default font to the app default, so the
        # user's chosen font size would be lost on every new result — re-apply it.
        self._reapply_result_font_size()
        self._last_result_text = text
        self._last_result_text_format = text_format
        self._last_result_rendered_text = self.result_edit.toPlainText()
        if final_result:
            if self._last_result_rendered_text.strip():
                self._clear_workbench_result_state()
            else:
                self._mark_workbench_result_complete()
        if hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()

    def _add_font_control_row(self, parent_layout: QVBoxLayout, editor, label: str):
        control_layout = QHBoxLayout()
        lbl = QLabel(label)
        self._register_text(lbl, "字体大小：", "Font size:")
        self._register_text(
            lbl,
            "调整当前结果视图的显示字体大小。",
            "Adjust the display font size for the current result view.",
            "setToolTip",
        )
        control_layout.addWidget(lbl)
        spin = QSpinBox()
        spin.setRange(8, 32)
        default_size = editor.font().pointSize()
        spin.setValue(max(8, default_size if default_size > 0 else 12))
        spin.setToolTip(
            self._tr(
                "调整当前结果视图的显示字体大小。",
                "Adjust the display font size for the current result view.",
            )
        )
        self._register_text(
            spin,
            "调整当前结果视图的显示字体大小。",
            "Adjust the display font size for the current result view.",
            "setToolTip",
        )
        spin.valueChanged.connect(lambda value, target=editor: self._apply_editor_font_size(target, value))
        # Remember which spin drives which editor so the size can be re-applied after content
        # is re-rendered (setMarkdown resets the effective font — see _set_result_text).
        registry = getattr(self, "_editor_font_spins", None)
        if registry is None:
            registry = {}
            self._editor_font_spins = registry
        registry[id(editor)] = (editor, spin)
        control_layout.addWidget(spin)
        control_layout.addStretch()
        parent_layout.addLayout(control_layout)

    def _apply_editor_font_size(self, editor, size: int):
        font = editor.font()
        font.setPointSize(size)
        editor.setFont(font)
        # setMarkdown renders through the DOCUMENT's default font; set that too so the size
        # takes effect on already-rendered markdown content, not just future plain text.
        doc = editor.document() if hasattr(editor, "document") else None
        if doc is not None:
            doc.setDefaultFont(font)

    def _reapply_result_font_size(self):
        """Re-apply the user's chosen font size to the result editor after its content was
        re-rendered (setMarkdown resets the document's default font to the app default)."""
        registry = getattr(self, "_editor_font_spins", None)
        if not registry:
            return
        entry = registry.get(id(self.result_edit)) if hasattr(self, "result_edit") else None
        if entry is not None:
            _editor, spin = entry
            self._apply_editor_font_size(self.result_edit, spin.value())

    # Display formatting helpers (only affect presentation; core calculations remain at mpmath precision)
    def _display_digits_limit(self) -> int:
        """Return the display digits/places selected by user (0-50 in UI)."""
        return int(self.display_digits_spin.value() if hasattr(self, "display_digits_spin") else 10)

    def _update_display_digits_label(self):
        """Update the digits label to reflect current mode (decimal places vs significant digits)."""
        label = getattr(self, "display_digits_label", None)
        if not label:
            return
        sci = bool(getattr(self, "scientific_checkbox", None) and self.scientific_checkbox.isChecked())
        label.setText(self._tr("有效位数：", "Significant digits:") if sci else self._tr("小数位数：", "Decimal places:"))
        spin = getattr(self, "display_digits_spin", None)
        if not spin:
            return
        spin.blockSignals(True)
        try:
            spin.setMinimum(1 if sci else 0)
            if sci and spin.value() < 1:
                spin.setValue(1)
        finally:
            spin.blockSignals(False)

    def _format_display_value(self, value) -> str:
        """Format a numeric value according to the UI display controls (sci toggle + digits/places)."""
        if value is None or value == "":
            return "--"
        try:
            mp_val = value if isinstance(value, mp.mpf) else mp.mpf(value)
        except Exception:
            return str(value)
        if mp.isnan(mp_val):
            return "--"
        if mp.isinf(mp_val):
            return "inf" if mp_val > 0 else "-inf"
        digits_or_places = self._display_digits_limit()
        sci = bool(getattr(self, "scientific_checkbox", None) and self.scientific_checkbox.isChecked())

        try:
            # Convert to Decimal through a high-precision string snapshot (display-only).
            # NOTE: Decimal operations (quantize/rounding) must run under the same high-precision
            # context; otherwise the default Decimal precision (28) causes formatting to stop
            # working beyond ~28-30 digits.
            snapshot_digits = max(80, int(digits_or_places) + 60)
            raw = mp.nstr(mp_val, snapshot_digits, strip_zeros=False)
            with localcontext() as ctx:
                ctx.prec = max(100, snapshot_digits + 20)
                dec_val = Decimal(raw)

                if sci:
                    sig = max(1, int(digits_or_places))
                    if dec_val == 0:
                        return "0"
                    sign = "-" if dec_val.is_signed() else ""
                    abs_val = -dec_val if dec_val.is_signed() else dec_val
                    exp = abs_val.adjusted()
                    quant = Decimal(1).scaleb(exp - sig + 1)
                    rounded = abs_val.quantize(quant, rounding=ROUND_HALF_UP)
                    exp2 = rounded.adjusted()
                    mant = rounded.scaleb(-exp2)
                    mant_str = f"{mant:.{sig - 1}f}"
                    return f"{sign}{mant_str}e{exp2:+d}"

                places = max(0, int(digits_or_places))
                quant = Decimal(1).scaleb(-places)
                rounded = dec_val.quantize(quant, rounding=ROUND_HALF_UP)
                if rounded == 0:
                    return "0" if places == 0 else f"0.{('0' * places)}"
                return format(rounded, "f")
        except (InvalidOperation, ValueError):
            return str(mp_val)
        except Exception:
            return str(mp_val)

    def _format_display_uncertainty(self, sigma) -> str:
        """Format an uncertainty value without silently rounding non-zero values to 0."""
        text = self._format_display_value(sigma)
        try:
            sigma_val = sigma if isinstance(sigma, mp.mpf) else mp.mpf(sigma)
        except Exception:
            return text
        if sigma_val == 0:
            return text
        if re.fullmatch(r"-?0(?:\\.0+)?", str(text).strip()):
            sig = max(1, int(self._display_digits_limit()))
            try:
                return mp.nstr(sigma_val, sig)
            except Exception:
                return str(sigma_val)
        return text

    def _on_display_format_changed(self, *args):
        """Re-render current results using the presentation-only formatting layer."""
        self._update_display_digits_label()
        self._refresh_display_format()

    def _is_fit_mode_active(self) -> bool:
        return hasattr(self, "mode_combo") and self.mode_combo.currentData() == "fitting"

    def _current_log_scale(self) -> str | None:
        if not hasattr(self, "log_x_checkbox") or not hasattr(self, "log_y_checkbox"):
            return None
        if not self.log_x_checkbox.isVisible() and not self.log_y_checkbox.isVisible():
            return None
        flags = []
        if self.log_x_checkbox.isChecked():
            flags.append("x")
        if self.log_y_checkbox.isChecked():
            flags.append("y")
        return "".join(flags) if flags else None

    def _set_log_checkbox_checked(self, checkbox: QCheckBox | None, checked: bool):
        if not checkbox:
            return
        checkbox.blockSignals(True)
        checkbox.setChecked(checked)
        checkbox.blockSignals(False)

    def _sanitize_log_scale(self, log_scale: str | None, x_values: Sequence, y_values: Sequence) -> str | None:
        """Ensure selected log axes are valid for current data; auto-uncheck invalid axes."""
        scale = (log_scale or "").lower()
        if not scale:
            return None
        active = set(scale)

        def _has_non_positive(seq) -> bool:
            try:
                return any(mp.mpf(v) <= 0 for v in seq)
            except Exception:
                return True

        warning_parts: list[str] = []
        if "x" in active and _has_non_positive(x_values):
            active.discard("x")
            self._set_log_checkbox_checked(getattr(self, "log_x_checkbox", None), False)
            warning_parts.append(self._tr("存在非正 x 数据，无法使用 log-x。已回退为线性坐标。", "Non-positive x detected; log-x disabled."))
        if "y" in active and _has_non_positive(y_values):
            active.discard("y")
            self._set_log_checkbox_checked(getattr(self, "log_y_checkbox", None), False)
            warning_parts.append(self._tr("存在非正 y 数据，无法使用 log-y。已回退为线性坐标。", "Non-positive y detected; log-y disabled."))
        if warning_parts:
            self._append_log("\n".join(warning_parts))
        return "".join(sorted(active)) or None

    def _update_log_scale_visibility(self):
        """Show/hide log-scale controls based on mode and plot toggle."""
        enabled = self._is_fit_mode_active() and getattr(self, "generate_plots_checkbox", None) and self.generate_plots_checkbox.isChecked()
        for cb in (getattr(self, "log_x_checkbox", None), getattr(self, "log_y_checkbox", None)):
            if cb is None:
                continue
            cb.setVisible(enabled)
            cb.setEnabled(enabled)
            if not enabled and cb.isChecked():
                self._set_log_checkbox_checked(cb, False)
        if hasattr(self, "log_scale_label") and self.log_scale_label:
            self.log_scale_label.setVisible(enabled)

    def _on_log_scale_changed(self, *args):
        """Re-render the latest fit plot using the selected log-scale (display-only)."""
        self._refresh_fit_plot_log_scale()

    def _mark_workbench_result_running(self) -> None:
        self._workbench_result_state = "running"
        if hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()

    def _mark_workbench_result_failed(self) -> None:
        self._workbench_result_state = "failed"
        if hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()

    def _mark_workbench_result_complete(self) -> None:
        self._workbench_result_state = "complete"

    def _clear_workbench_result_state(self) -> None:
        self._workbench_result_state = "none"

    def _start_worker_with_workbench_result_state(self, worker) -> None:
        try:
            self._reset_csv_data(clear_non_tabular_result=True, refresh_result_rail=False)
            self._mark_workbench_result_running()
            self._set_button_to_stop_mode()
            self._install_workbench_worker_failure_guard(worker)
            worker.start()
        except Exception:
            self._mark_workbench_result_failed()
            self._set_button_to_run_mode()
            raise

    def _install_workbench_worker_failure_guard(self, worker) -> None:
        failed_signal = getattr(worker, "failed", None)
        connect = getattr(failed_signal, "connect", None)
        if not callable(connect):
            return

        def mark_failed(*_args: object) -> None:
            self._mark_workbench_result_failed()

        try:
            connect(mark_failed)
        except (RuntimeError, TypeError):
            return
        setattr(worker, "_datalab_workbench_failed_guard", mark_failed)

    def _reset_csv_data(
        self,
        *,
        preserve_workbench_running: bool = False,
        clear_non_tabular_result: bool = False,
        refresh_result_rail: bool = True,
    ):
        """Clear cached CSV rows and disable export control."""
        if preserve_workbench_running and clear_non_tabular_result:
            raise ValueError("preserve_workbench_running cannot be combined with clear_non_tabular_result")
        self._csv_rows: list[dict[str, object]] = []
        self._csv_headers: list[str] = []
        self._csv_suggest_name = "results.csv"
        if hasattr(self, "export_csv_btn"):
            self.export_csv_btn.setEnabled(False)
        if clear_non_tabular_result:
            self._last_result_text = ""
            self._last_result_text_format = "plain"
            self._last_result_rendered_text = ""
            self._last_result_kind = None
            self._last_result_payloads = {}
            self._last_latex_inputs = {}
            self._last_result_semantic_snapshot = None
            self._last_result_semantic_snapshot_kind = None
            self.result_plot_bytes = None
            self._result_plot_base_pixmap = None
            self._image_mode = None
            self.current_fit_figures = []
            self.current_stats_figures = []
            self.current_error_figures = []
            self.current_extrap_figures = []
            self.current_fit_index = 0
            self.current_stats_index = 0
            self.current_error_index = 0
            self.current_extrap_index = 0
            if hasattr(self, "result_edit"):
                self.result_edit.clear()
            if hasattr(self, "result_plot_label"):
                self.result_plot_label.clear()
                self.result_plot_label.setText(self._tr("尚无图片", "No image yet"))
            if hasattr(self, "_update_image_status"):
                self._update_image_status()
            self._clear_workbench_result_state()
        elif not preserve_workbench_running and getattr(self, "_workbench_result_state", "none") == "running":
            self._clear_workbench_result_state()
        if refresh_result_rail and hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()

    def _set_csv_data(
        self,
        rows: list[dict[str, object]] | None,
        headers: list[str] | None = None,
        suggestion: str | None = None,
        *,
        final_result: bool = True,
    ):
        """Cache the latest tabular results for CSV export."""
        self._csv_rows = rows or []
        if headers:
            self._csv_headers = headers
        elif self._csv_rows:
            self._csv_headers = list(self._csv_rows[0].keys())
        else:
            self._csv_headers = []
        if suggestion:
            self._csv_suggest_name = suggestion
        if hasattr(self, "export_csv_btn"):
            self.export_csv_btn.setEnabled(bool(self._csv_rows))
        if hasattr(self, "_workspace_dirty") and not getattr(self, "_workspace_restoring", False):
            self._mark_workspace_dirty()
        if final_result and (self._csv_rows or self._csv_headers):
            self._clear_workbench_result_state()
        if hasattr(self, "refresh_workbench_result_rail"):
            self.refresh_workbench_result_rail()

    def refresh_workbench_result_rail(self) -> None:
        from app_desktop.workbench_results import refresh_result_overview

        if hasattr(self, "workbench_result_overview"):
            refresh_result_overview(self)
        if hasattr(self, "_result_status_strip_status"):
            from app_desktop.result_status_strip import refresh_result_status_strip

            refresh_result_status_strip(self)
        history_panel = getattr(self, "workbench_history_panel", None)
        if history_panel is not None:
            history_panel.refresh()
        self._refresh_toolbar_status_chip()

    def _refresh_toolbar_status_chip(self, *, running: bool | None = None) -> None:
        """Drive the toolbar status chip from the shared result state: a rich 5-state word
        (已就绪/计算中/失败/完成/等待) + a one-line summary (· N 行表格). The chip is the sole
        result-overview entry point now that the left-rail card is gone.

        ``running`` forces the running state for the run/stop button-mode path, which fires
        before the worker-state source reflects the transition."""
        chip = getattr(self, "job_status_label", None)
        if chip is None:
            return
        from app_desktop.workbench_results import _overview_state, _status_badge
        from app_desktop.result_overview_popover import _value_summary

        if running:
            chip.setText(self._tr("运行中", "Running"))
            return
        state = _overview_state(self)
        _status, label = _status_badge(self, state)
        summary = _value_summary(self, state, _status)
        # Drop the summary when it is empty, a dash, or identical to the status word — otherwise
        # failed/running states rendered "Failed · Failed" / "Running · Running" (review S5).
        show_summary = bool(summary) and summary != "—" and summary != label
        chip.setText(f"{label} · {summary}" if show_summary else label)

    def _open_result_overview_from_toolbar(self) -> None:
        """Open the (existing) result-overview popover, anchored to the toolbar status chip."""
        from app_desktop.result_overview_popover import open_result_overview_popover

        open_result_overview_popover(self)

    def _toggle_history_popup(self) -> None:
        """Open/close the history panel in a toolbar-anchored popup (moved off the result rail)."""
        from app_desktop.history_popup import toggle_history_popup

        toggle_history_popup(self)

    def _export_csv_data(self):
        if not getattr(self, "_csv_rows", None):
            QMessageBox.information(
                self,
                self._tr("无可导出的数据", "No data to export"),
                self._tr("请先运行计算以生成结果。", "Please run a calculation first."),
            )
            return
        default_name = getattr(self, "_csv_suggest_name", "results.csv") or "results.csv"
        initial_dir = getattr(self, "_last_export_dir", "")
        if initial_dir and Path(initial_dir).is_dir():
            initial_path = str(Path(initial_dir) / default_name)
        else:
            initial_path = default_name
        filename, _ = QFileDialog.getSaveFileName(
            self,
            self._tr("导出 CSV", "Export CSV"),
            initial_path,
            "CSV (*.csv);;All Files (*)",
        )
        if not filename:
            return
        try:
            with open(filename, "w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=self._csv_headers)
                writer.writeheader()
                writer.writerows(self._csv_rows)
            try:
                self._last_export_dir = str(Path(filename).parent)
            except Exception:
                pass
            QMessageBox.information(
                self,
                self._tr("已导出", "Exported"),
                self._tr(f"CSV 已保存到: {filename}", f"CSV saved to: {filename}"),
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, self._tr("导出失败", "Export failed"), str(exc))

    def remember_latex_inputs(self, kind: str, latex_inputs: dict[str, object]) -> None:
        """Stash the RESULT-DATA needed to rebuild LaTeX tex on demand for ``kind``.

        Kept in a SEPARATE store from ``_last_result_payloads`` on purpose: the latter is
        splatted into the per-mode display formatter by ``_refresh_display_format``
        (``formatter(**payload)``), which rejects unexpected keys — so tex-rebuild data must
        never live there. This store is never splatted; the on-demand tex builder reads
        result-data from here and format options live from widgets.
        """
        store = getattr(self, "_last_latex_inputs", None)
        if not isinstance(store, dict):
            store = {}
            self._last_latex_inputs = store
        store[kind] = latex_inputs

    def generate_latex_for_current_result(self) -> str | None:
        """Rebuild the LaTeX tex for the CURRENT result ON DEMAND, routing to the per-mode
        builder. Returns the tex path, or None if there is no rebuildable result stashed.

        Dispatch prefers the current result kind (``_last_result_kind``); if that has no
        stash it falls back to whichever mode's data IS stashed. The per-mode builders each
        read their own ``_last_latex_inputs`` entry + live format widgets.
        """
        # stash-key -> builder method name
        builders = {
            "root_solving": "generate_root_latex_on_demand",
            "extrapolation": "generate_extrapolation_latex_on_demand",
            "error": "generate_error_latex_on_demand",
            "statistics": "generate_statistics_latex_on_demand",
            "fit_single": "generate_fitting_latex_on_demand",
            "fit_batches": "generate_fitting_batches_latex_on_demand",
            "fitting_comparison": "generate_fitting_comparison_latex_on_demand",
        }
        store = getattr(self, "_last_latex_inputs", {}) or {}
        # Map the current result kind to its stash/builder key. Statistics result kinds are
        # granular (statistics_single/_batches/_grouped/…) but share the single "statistics"
        # builder + stash, so collapse them; other kinds already equal their builder key.
        current = (
            getattr(self, "_last_result_kind", None)
            or getattr(self, "_last_result_semantic_snapshot_kind", None)
        )
        if isinstance(current, str) and current.startswith("statistics"):
            current = "statistics"
        order = []
        if current in builders:
            order.append(current)
        for key in builders:
            if key not in order:
                order.append(key)
        for key in order:
            if key in store or (key == "statistics" and "statistics_workflow" in store):
                method = getattr(self, builders[key], None)
                if callable(method):
                    return method()
        return None

    def open_latex_preview(self, initial_tab: str = "tex") -> None:
        """Rebuild the current result's LaTeX tex on demand, then open the preview window on
        the requested tab. If there is no rebuildable result, inform the user instead of
        opening an empty window."""
        try:
            tex_path = self.generate_latex_for_current_result()
        except (ValueError, OSError, RuntimeError) as exc:
            # A builder can fail on a bad live format value or a temp-file write error — surface it
            # as a dialog rather than letting the exception escape the button slot (CodeRabbit).
            QMessageBox.warning(
                self,
                self._tr("生成 LaTeX 失败", "LaTeX generation failed"),
                self._localize_text(str(exc)),
            )
            return
        if tex_path is None:
            saved_tex = self.latex_edit.toPlainText().strip() if hasattr(self, "latex_edit") else ""
            if not saved_tex:
                QMessageBox.information(
                    self,
                    self._tr("暂无结果", "No result"),
                    self._tr(
                        "请先运行一次计算，然后再生成 LaTeX。",
                        "Run a calculation first, then generate LaTeX.",
                    ),
                )
                return
        from app_desktop.latex_preview_dialog import open_latex_preview_dialog

        open_latex_preview_dialog(self, initial_tab=initial_tab)

    def _remember_last_result(self, kind: str, payload: dict[str, object]):
        """Cache the most recent result payload so we can reformat without recomputation."""
        self._last_result_kind = kind
        self._last_result_semantic_snapshot = None
        self._last_result_semantic_snapshot_kind = None
        if not hasattr(self, "_last_result_payloads"):
            self._last_result_payloads = {}
        self._last_result_payloads[kind] = payload
        self._workspace_snapshot_only = False
        self._workspace_snapshot_stale = False
        self._set_snapshot_controls_enabled(True)
        if hasattr(self, "_workspace_dirty") and not getattr(self, "_workspace_restoring", False):
            self._mark_workspace_dirty()

    def _refresh_display_format(self):
        """Reformat the last shown results using the current display format controls."""
        kind = getattr(self, "_last_result_kind", None)
        payloads = getattr(self, "_last_result_payloads", {}) or {}
        if not kind or kind not in payloads:
            return
        payload = payloads[kind]
        try:
            if kind == "extrapolation":
                text, csv_rows = self._format_extrapolation_display(**payload)
                self._set_result_text(text)
                if csv_rows:
                    self._set_csv_data(csv_rows, result_csv_headers("extrapolation"), suggestion=result_csv_filename("extrapolation"))
                else:
                    self._reset_csv_data()
            elif kind == "error":
                text, csv_rows = self._format_error_display(
                    headers=payload.get("headers"),
                    data_rows=payload.get("data_rows"),
                    results=payload.get("results"),
                    formula=str(payload.get("formula") or ""),
                    units=payload.get("units"),
                )
                self._set_result_text(text)
                if csv_rows:
                    self._set_csv_data(csv_rows, _error_csv_headers_from_payload(payload), suggestion="error_propagation_results.csv")
                else:
                    self._reset_csv_data()
            elif kind == "statistics_single":
                text, csv_rows = self._format_statistics_display(**payload)
                self._set_result_text(text)
                if csv_rows:
                    self._set_csv_data(csv_rows, result_csv_headers("statistics"), suggestion=result_csv_filename("statistics"))
                else:
                    self._reset_csv_data()
            elif kind == "statistics_batches":
                text, csv_rows = self._format_statistics_batches_display(**payload)
                self._set_result_text(text)
                if csv_rows:
                    self._set_csv_data(csv_rows, result_csv_headers("statistics"), suggestion=result_csv_filename("statistics"))
                else:
                    self._reset_csv_data()
            elif kind in {
                "statistics_matrix",
                "statistics_bootstrap",
                "statistics_hypothesis_test",
                "statistics_time_series",
                "statistics_grouped",
            }:
                snapshot = build_statistics_result_snapshot(kind, payload)
                if snapshot is None:
                    self._reset_csv_data()
                    return
                semantic_outputs = render_statistics_snapshot_outputs(snapshot)
                if semantic_outputs is None:
                    self._reset_csv_data()
                    return
                text, csv_rows, headers = semantic_outputs
                self._set_result_text(text)
                self._set_csv_data(csv_rows, headers, suggestion=f"{kind}_results.csv")
            elif kind == "fit_single":
                text, csv_rows = self._format_fit_display(**payload)
                self._set_result_text(text)
                if csv_rows:
                    self._set_csv_data(
                        csv_rows,
                        result_csv_headers("fit_single"),
                        suggestion=result_csv_filename("fit_single"),
                    )
                else:
                    self._reset_csv_data()
            elif kind == "fitting_comparison":
                snapshot = build_fitting_comparison_result_snapshot(kind, payload)
                if snapshot is None:
                    self._reset_csv_data()
                    return
                semantic_outputs = render_fitting_comparison_snapshot_outputs(snapshot)
                if semantic_outputs is None:
                    self._reset_csv_data()
                    return
                text, csv_rows, headers = semantic_outputs
                self._set_result_text(text)
                self._set_csv_data(csv_rows, headers, suggestion="fitting_comparison_results.csv")
            elif kind == "fit_auto":
                self._set_result_text(
                    self._tr(
                        "旧版自动拟合结果快照无法重新渲染；请选择一个显式拟合模型后重新运行。",
                        "Legacy automatic fitting snapshots cannot be re-rendered; choose an explicit model and rerun.",
                    )
                )
                self._reset_csv_data()
            elif kind == "fit_batches":
                self._reformat_fit_batches(**payload)
            elif kind == "root_solving":
                markdown = str(payload.get("markdown", ""))
                csv_rows = payload.get("csv_rows")
                csv_headers = payload.get("csv_headers")
                self._set_result_text(markdown)
                if isinstance(csv_rows, list) and csv_rows:
                    headers = [str(header) for header in csv_headers] if isinstance(csv_headers, list) else None
                    self._set_csv_data(csv_rows, headers, suggestion="root_solving_results.csv")
                else:
                    self._reset_csv_data()
            else:
                return
        except Exception:
            # Avoid breaking UI on formatting errors
            return

    def _append_log(self, text: str):
        localized = "\n".join(self._localize_text(line) for line in text.splitlines())
        cursor = self.log_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(localized)
        cursor.insertText("\n" if not localized.endswith("\n") else "")
        self.log_edit.setTextCursor(cursor)
        self.log_edit.ensureCursorVisible()

    def _mp_to_float(self, value) -> float:
        try:
            mp_value = mp.mpf(value)
        except Exception:
            return float("nan")
        if mp.isnan(mp_value):
            return float("nan")
        if mp.isinf(mp_value):
            return float("inf") if mp_value > 0 else float("-inf")
        return float(mp_value)

    def _convert_mp_sequence(self, values: Sequence[mp.mpf]) -> list[float]:
        return [self._mp_to_float(value) for value in values]

    def _build_linear_plot_series(
        self,
        definition: AutoModelDefinition,
        fit_result: FitResult,
        x_series: list[mp.mpf],
        y_series: list[mp.mpf],
    ) -> tuple[list[float], list[float]]:
        evaluator = fit_result.details.get("evaluator")
        if callable(evaluator):
            samples = sample_mp_function(
                evaluator, x_series, precision=self._fit_output_digits
            )
        else:
            samples = [mp.mpf(value) for value in fit_result.fitted_curve]
        mp_targets = [mp.mpf(value) for value in y_series]
        residuals = [sample - target for sample, target in zip(samples, mp_targets)]
        return self._convert_mp_sequence(samples), self._convert_mp_sequence(residuals)

    def _build_standard_plot_series(self, fit_result: FitResult) -> tuple[list[float], list[float]]:
        return (
            self._convert_mp_sequence(fit_result.fitted_curve),
            self._convert_mp_sequence(fit_result.residuals),
        )

    def _set_fit_output_precision(self, digits: int):
        try:
            value = int(digits)
        except (TypeError, ValueError):
            value = 12
        self._fit_output_digits = max(6, value)

    def _format_precision_value(self, value: mp.mpf) -> str:
        return self._format_display_value(value)

    def _uncertainty_digits_value(self) -> int:
        if hasattr(self, "uncertainty_digits_spin"):
            return int(self.uncertainty_digits_spin.value())
        return 3

    def _latex_to_plain_uncertainty(self, latex_str: str) -> str:
        text = latex_str.replace(r"\\,", "")
        text = re.sub(r"\\text\{([^}]*)\}", r"\1", text)
        return text.replace("\\", "")

    def _format_uncertainty_value(self, value: mp.mpf, error: mp.mpf, latex: bool = False) -> str:
        precision_hint = getattr(self, "_current_precision", None)
        with _mp_precision_guard(precision_hint):
            try:
                err = error if isinstance(error, mp.mpf) else mp.mpf(error)
            except Exception:
                err = mp.mpf("0")
            if mp.isnan(err) or mp.isinf(err) or mp.almosteq(err, mp.mpf("0")):
                return self._format_precision_value(value)
            latex_value = format_result_with_uncertainty_latex(value, err, self._uncertainty_digits_value())
        if latex:
            return latex_value
        return self._latex_to_plain_uncertainty(latex_value)

    def _format_table_value(self, value: mp.mpf, sigma: mp.mpf | None, digits: int) -> str:
        precision_hint = getattr(self, "_current_precision", None)
        with _mp_precision_guard(precision_hint):
            if sigma is not None:
                try:
                    sigma_val = sigma if isinstance(sigma, mp.mpf) else mp.mpf(sigma)
                except Exception:
                    sigma_val = mp.mpf("0")
                if not (mp.isnan(sigma_val) or mp.isinf(sigma_val) or mp.almosteq(sigma_val, mp.mpf("0"))):
                    return format_result_with_uncertainty_latex(value, sigma_val, self._uncertainty_digits_value())
            mp_val = value if isinstance(value, mp.mpf) else mp.mpf(value)
            return self._latex_escape(mp.nstr(mp_val, digits))

    def closeEvent(self, event):
        """Handle window close event - stop any running workers before closing."""
        # Persist UI state unconditionally here. If the user later
        # clicks "No" on the running-worker dialog, the save is still
        # valid — the user's last splitter position should be
        # remembered whether or not the exit completes. On the next
        # real close, the then-current sizes overwrite this save.
        try:
            from shared.settings_store import (
                KEY_MAIN_SPLITTER_STATE,
                SettingsStore,
            )

            splitter = getattr(self, "_main_splitter", None)
            if splitter is not None:
                # Reuse the instance cached by build_ui so the load
                # path and the save path hit the same QSettings object.
                settings = getattr(self, "_settings_store", None)
                if settings is None:
                    settings = SettingsStore()
                    self._settings_store = settings
                settings.save_bytes(
                    KEY_MAIN_SPLITTER_STATE, splitter.saveState()
                )
        except Exception:
            # Never block exit on a settings write failure. Log at
            # debug level so an unexpected failure (including ImportError
            # from a broken settings_store install) is discoverable in
            # DATALAB_DEBUG=1 runs without noise in production logs.
            import logging

            logging.getLogger(__name__).debug(
                "Splitter state save skipped during close",
                exc_info=True,
            )

        if event.spontaneous() and not self._confirm_workspace_discard_or_save():
            event.ignore()
            return

        if self._has_running_task():
            reply = QMessageBox.question(
                self,
                self._tr("确认退出", "Confirm Exit"),
                self._tr(
                    "有任务或更新正在运行。确定要退出吗？\n运行中的计算将停止，更新任务将取消并等待。",
                    "A task or update is running. Are you sure you want to exit?\nCalculations will stop; update tasks will be cancelled and awaited."
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._stop_current_worker()
                update_controller = getattr(self, "_update_controller", None)
                if update_controller is not None:
                    update_controller.cancel_and_wait(2000)

                max_wait_ms = 2000
                while self._has_running_worker() and max_wait_ms > 0:
                    QApplication.processEvents()
                    if self._calc_worker:
                        self._calc_worker.wait(100)
                    if self._fit_worker:
                        self._fit_worker.wait(100)
                    if self._root_worker:
                        self._root_worker.wait(100)
                    latex_worker = getattr(self, "_latex_compile_worker", None)
                    if latex_worker:
                        latex_worker.wait(100)
                    max_wait_ms -= 100

                # Calculation workers retain their existing bounded shutdown behavior.
                if self._calc_worker and self._calc_worker.isRunning():
                    self._calc_worker.terminate()
                    self._calc_worker.wait()
                if self._fit_worker and self._fit_worker.isRunning():
                    self._fit_worker.terminate()
                    self._fit_worker.wait()
                if self._root_worker and self._root_worker.isRunning():
                    self._root_worker.terminate()
                    self._root_worker.wait()
                latex_worker = getattr(self, "_latex_compile_worker", None)
                if latex_worker is not None and latex_worker.isRunning():
                    latex_worker.request_kill()
                    latex_worker.wait(500)
                    if latex_worker.isRunning():
                        latex_worker.terminate()
                        latex_worker.wait()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()
