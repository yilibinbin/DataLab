"""Modern guided empty-state panel for the desktop workbench result rail."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app_desktop.icons import make_icon
from app_desktop.theme import is_dark_theme


def refresh_empty_state_icon(owner: Any, *, dark: bool | None = None) -> None:
    """Re-tint the empty-state accent vector icon when the theme changes."""
    icon_label = getattr(owner, "workbench_empty_icon_label", None)
    if icon_label is None:
        return
    dark = is_dark_theme() if dark is None else bool(dark)
    accent = "#3b82f6" if dark else "#2563eb"
    icon_label.setPixmap(make_icon("sparkles", color=accent, size=36).pixmap(36, 36))


def build_result_empty_panel(owner: Any) -> QWidget:
    """Build the guided empty-state panel while keeping the legacy label contract."""
    panel = QWidget()
    panel.setObjectName("workbench_result_details_empty_panel")
    outer = QVBoxLayout(panel)
    outer.setContentsMargins(24, 24, 24, 24)
    outer.setSpacing(10)
    outer.addStretch(1)

    card = QWidget()
    card.setObjectName("workbench_empty_card")
    card.setMaximumWidth(460)
    card_layout = QVBoxLayout(card)
    card_layout.setContentsMargins(16, 16, 16, 16)
    card_layout.setSpacing(10)
    card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    icon_label = QLabel()
    icon_label.setObjectName("workbench_empty_icon_label")
    icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    owner.workbench_empty_icon_label = icon_label
    refresh_empty_state_icon(owner)
    card_layout.addWidget(icon_label)

    title = QLabel(owner._tr("暂无结果详情", "No result details"))
    title.setObjectName("workbench_result_details_empty_label")
    title.setWordWrap(True)
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    owner._register_text(title, "暂无结果详情", "No result details")
    owner.workbench_result_details_empty_label = title
    card_layout.addWidget(title)

    hint_zh = "录入数据或打开内置示例，然后按 ⌘/Ctrl + Enter 运行计算。"
    hint_en = "Enter data or open a bundled example, then press ⌘/Ctrl + Enter to run."
    hint = QLabel(owner._tr(hint_zh, hint_en))
    hint.setObjectName("workbench_result_empty_hint")
    hint.setWordWrap(True)
    hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
    owner._register_text(hint, hint_zh, hint_en)
    owner.workbench_result_empty_hint = hint
    card_layout.addWidget(hint)

    cta_row = QHBoxLayout()
    cta_row.setSpacing(8)
    cta_row.addStretch(1)
    examples_btn = QPushButton(owner._tr("打开示例", "Open examples"))
    examples_btn.setObjectName("workbench_empty_examples_btn")
    examples_btn.clicked.connect(owner.open_example_workspace)
    owner._register_text(examples_btn, "打开示例", "Open examples")
    owner.workbench_empty_examples_btn = examples_btn

    run_btn = QPushButton(owner._tr("运行计算", "Run calculation"))
    run_btn.setObjectName("workbench_empty_run_btn")
    run_btn.clicked.connect(owner._start_calculation_if_idle)
    owner._register_text(run_btn, "运行计算", "Run calculation")
    owner.workbench_empty_run_btn = run_btn

    cta_row.addWidget(examples_btn)
    cta_row.addWidget(run_btn)
    cta_row.addStretch(1)
    card_layout.addLayout(cta_row)

    shortcuts_row = QHBoxLayout()
    shortcuts_row.setSpacing(6)
    shortcuts_row.addStretch(1)
    for zh_chip, en_chip in (
        ("⌘/Ctrl+Enter 运行", "⌘/Ctrl+Enter Run"),
        ("⌘/Ctrl+O 打开", "⌘/Ctrl+O Open"),
        ("⌘/Ctrl+S 保存", "⌘/Ctrl+S Save"),
    ):
        chip = QLabel(owner._tr(zh_chip, en_chip))
        chip.setProperty("datalab_shortcut_chip", True)
        owner._register_text(chip, zh_chip, en_chip)
        shortcuts_row.addWidget(chip)
    shortcuts_row.addStretch(1)
    card_layout.addLayout(shortcuts_row)

    center = QHBoxLayout()
    center.addStretch(1)
    center.addWidget(card)
    center.addStretch(1)
    outer.addLayout(center)
    outer.addStretch(1)
    return panel
