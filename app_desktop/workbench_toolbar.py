"""Modern icon toolbar for the desktop workbench."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, cast

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStyle,
    QToolButton,
    QWidget,
)

from app_desktop.icons import make_icon, toolbar_icon_colors
from app_desktop.theme import TOOLBAR_HEIGHT, is_dark_theme, workbench_toolbar_style
from app_desktop.workbench_visual_contract import TOOLBAR_OBJECT


class _OwnerProtocol(Protocol):
    def _register_text(self, widget: object, zh: str, en: str, attr: str = "setText") -> None: ...

    def _tr(self, zh: str, en: str) -> str: ...

    def style(self) -> QStyle: ...


def _dynamic_owner(owner: object) -> Any:
    return cast(Any, owner)


def _translate(owner: object, zh: str, en: str) -> str:
    translate = getattr(owner, "_tr", None)
    if callable(translate):
        typed_owner = cast(_OwnerProtocol, owner)
        return typed_owner._tr(zh, en)
    return zh


def _call_owner(owner: object, *method_names: str) -> Callable[[bool], None]:
    """Return a Qt slot that resolves the owner method at click time."""

    def _slot(_checked: bool = False) -> None:
        for method_name in method_names:
            method = getattr(owner, method_name, None)
            if callable(method):
                try:
                    method(_checked)
                except TypeError:
                    method()
                return

    return _slot


def _make_toolbar_divider() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.VLine)
    line.setFrameShadow(QFrame.Shadow.Plain)
    line.setProperty("datalab_toolbar_divider", True)
    line.setFixedHeight(28)
    return line


def _icon_for_role(icon_name: str, role: str, *, dark: bool):
    colors = toolbar_icon_colors(dark=dark)
    normal, disabled = colors.get(role, colors["default"])
    return make_icon(icon_name, color=normal, disabled_color=disabled, size=20)


def refresh_workbench_toolbar_icons(owner: object, *, dark: bool | None = None) -> None:
    """Re-tint every vector toolbar icon when the desktop theme toggles."""
    dark = is_dark_theme() if dark is None else bool(dark)
    toolbar = getattr(owner, "workbench_bar", None)
    if toolbar is None:
        return
    for button in toolbar.findChildren(QToolButton):
        icon_name = button.property("datalab_icon_name")
        if not icon_name:
            continue
        role = str(button.property("datalab_icon_role") or "default")
        button.setIcon(_icon_for_role(str(icon_name), role, dark=dark))


def make_toolbar_button(
    owner: object,
    text_zh: str,
    text_en: str,
    object_name: str,
    icon: str | QStyle.StandardPixmap,
    *methods: str,
    tooltip_zh: str,
    tooltip_en: str,
    icon_role: str = "default",
) -> QToolButton:
    button = QToolButton()
    button.setObjectName(object_name)
    button.setText(_translate(owner, text_zh, text_en))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    if isinstance(icon, str):
        button.setProperty("datalab_icon_name", icon)
        button.setProperty("datalab_icon_role", icon_role)
        button.setIcon(_icon_for_role(icon, icon_role, dark=is_dark_theme()))
    else:
        style_fn = getattr(owner, "style", None)
        if callable(style_fn):
            owner_style = style_fn()
            if owner_style is not None:
                button.setIcon(owner_style.standardIcon(icon))
    button.setIconSize(QSize(20, 20))
    button.setAutoRaise(True)
    button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    button.clicked.connect(_call_owner(owner, *methods))

    translated_tooltip = _translate(owner, tooltip_zh, tooltip_en)
    button.setToolTip(translated_tooltip)
    button.setAccessibleName(_translate(owner, text_zh, text_en))
    button.setAccessibleDescription(translated_tooltip)

    register = getattr(owner, "_register_text", None)
    if callable(register):
        typed_owner = cast(_OwnerProtocol, owner)
        typed_owner._register_text(button, text_zh, text_en)
        typed_owner._register_text(button, text_zh, text_en, "setAccessibleName")
        typed_owner._register_text(button, tooltip_zh, tooltip_en, "setToolTip")
        typed_owner._register_text(button, tooltip_zh, tooltip_en, "setAccessibleDescription")

    return button


def set_toolbar_run_state(owner: object, *, running: bool) -> None:
    """Enable toolbar Run only when idle and toolbar Stop only while a calculation runs."""
    run_button = getattr(owner, "workbench_run_button", None)
    if run_button is not None:
        run_button.setEnabled(not running)
    stop_button = getattr(owner, "workbench_stop_button", None)
    if stop_button is not None:
        stop_button.setEnabled(running)


def build_workbench_toolbar(owner: object) -> QWidget:
    dynamic_owner = _dynamic_owner(owner)
    toolbar = QFrame()
    toolbar.setObjectName(TOOLBAR_OBJECT)
    toolbar.setFrameShape(QFrame.Shape.NoFrame)
    toolbar.setMinimumHeight(TOOLBAR_HEIGHT)
    toolbar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    toolbar.setStyleSheet(workbench_toolbar_style())

    layout = QHBoxLayout(toolbar)
    layout.setContentsMargins(12, 5, 12, 5)
    layout.setSpacing(6)

    identity_label = QLabel("DataLab")
    identity_label.setObjectName("workbench_identity_label")
    layout.addWidget(identity_label)
    layout.addSpacing(8)

    mode_label = QLabel("模式：")
    mode_label.setObjectName("workbench_mode_label")
    register = getattr(owner, "_register_text", None)
    if callable(register):
        register(mode_label, "模式：", "Mode:")
    layout.addWidget(mode_label)
    mode_slot = QHBoxLayout()
    mode_slot.setContentsMargins(0, 0, 0, 0)
    mode_slot.setSpacing(0)
    dynamic_owner._toolbar_mode_slot = mode_slot
    layout.addLayout(mode_slot)
    layout.addSpacing(4)
    layout.addWidget(_make_toolbar_divider())
    layout.addSpacing(4)

    dynamic_owner.new_workspace_button = make_toolbar_button(
        owner,
        "新建",
        "New",
        "new_workspace_button",
        "file_plus",
        "new_workspace",
        tooltip_zh="新建空白工作区。",
        tooltip_en="Create a blank workspace.",
    )
    dynamic_owner.open_workspace_button = make_toolbar_button(
        owner,
        "打开",
        "Open",
        "open_workspace_button",
        "folder_open",
        "open_workspace",
        tooltip_zh="打开已有 .datalab 工作区。",
        tooltip_en="Open an existing .datalab workspace.",
    )
    dynamic_owner.save_workspace_button = make_toolbar_button(
        owner,
        "保存",
        "Save",
        "save_workspace_button",
        "save",
        "save_workspace",
        tooltip_zh="保存当前工作区；示例模板会要求另存为。",
        tooltip_en="Save the current workspace; example templates require Save As.",
    )
    dynamic_owner.open_examples_button = make_toolbar_button(
        owner,
        "示例",
        "Examples",
        "open_examples_button",
        "layout_grid",
        "open_example_workspace",
        tooltip_zh="打开内置示例工作区作为只读模板。",
        tooltip_en="Open a bundled example workspace as a read-only template.",
    )

    for widget in (
        dynamic_owner.new_workspace_button,
        dynamic_owner.open_workspace_button,
        dynamic_owner.save_workspace_button,
        dynamic_owner.open_examples_button,
    ):
        layout.addWidget(widget)

    layout.addSpacing(4)
    layout.addWidget(_make_toolbar_divider())
    layout.addSpacing(4)

    dynamic_owner.workbench_run_button = make_toolbar_button(
        owner,
        "运行",
        "Run",
        "workbench_run_button",
        "play",
        "_start_calculation_if_idle",
        tooltip_zh="运行当前配置的计算。",
        tooltip_en="Run the calculation with the current configuration.",
        icon_role="run",
    )
    dynamic_owner.workbench_stop_button = make_toolbar_button(
        owner,
        "停止",
        "Stop",
        "workbench_stop_button",
        "square_stop",
        "_stop_current_worker",
        tooltip_zh="停止正在运行的计算。",
        tooltip_en="Stop the running calculation.",
        icon_role="stop",
    )
    from PySide6.QtGui import QKeySequence

    dynamic_owner.workbench_run_button.setShortcut(QKeySequence("Ctrl+Return"))
    dynamic_owner.workbench_stop_button.setEnabled(False)
    layout.addWidget(dynamic_owner.workbench_run_button)
    layout.addWidget(dynamic_owner.workbench_stop_button)
    set_toolbar_run_state(owner, running=False)

    dynamic_owner.workbench_compute_options_button = make_toolbar_button(
        owner,
        "计算",
        "Compute",
        "workbench_compute_options_button",
        "sliders",
        tooltip_zh="精度与并行/资源选项。",
        tooltip_en="Precision and parallel/resource options.",
    )
    layout.addWidget(dynamic_owner.workbench_compute_options_button)

    layout.addStretch(1)

    dynamic_owner.job_status_label = QLabel()
    dynamic_owner.job_status_label.setObjectName("job_status_label")
    dynamic_owner.job_status_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
    dynamic_owner.workspace_status_label = QLabel()
    dynamic_owner.workspace_status_label.setObjectName("workspace_status_label")
    dynamic_owner.workspace_status_label.setAlignment(
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
    )
    layout.addWidget(dynamic_owner.job_status_label)
    layout.addWidget(dynamic_owner.workspace_status_label)

    layout.addSpacing(8)

    dynamic_owner.history_button = make_toolbar_button(
        owner,
        "历史",
        "History",
        "history_button",
        "history",
        "_toggle_history_popup",
        tooltip_zh="打开结果历史（恢复、对比、删除等）。",
        tooltip_en="Open the result history (restore, compare, delete, …).",
    )
    layout.addWidget(dynamic_owner.history_button)

    dynamic_owner.docs_button = make_toolbar_button(
        owner,
        "文档",
        "Docs",
        "docs_button",
        "book_open",
        "_show_docs",
        tooltip_zh="打开离线桌面帮助文档。",
        tooltip_en="Open the offline desktop documentation.",
    )
    dynamic_owner.check_updates_button = make_toolbar_button(
        owner,
        "检查更新",
        "Updates",
        "check_updates_button",
        "refresh_cw",
        "_check_for_updates",
        tooltip_zh="检查 GitHub 发布页上的新版本。",
        tooltip_en="Check GitHub releases for a newer version.",
    )
    layout.addWidget(dynamic_owner.docs_button)
    layout.addWidget(dynamic_owner.check_updates_button)

    return toolbar
