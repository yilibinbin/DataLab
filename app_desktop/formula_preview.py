"""Rendered formula preview helpers for desktop formula editors."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from io import StringIO
from typing import Final, cast

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QPlainTextEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from datalab_latex.formula_render_service import (
    InputLanguage,
    RenderRequest,
    RenderResult,
)
from app_desktop.formula_renderer import render_desktop_preview
from app_desktop.theme import (
    formula_inline_preview_style,
    formula_preview_error_surface_style,
    formula_preview_source_edit_style,
    formula_preview_surface_style,
    formula_preview_text_color,
)
from shared.bilingual import _dual_msg, _split_dual

_IDENTIFIER_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INLINE_PREVIEW_MAX_WIDTH: Final = 520
_INLINE_PREVIEW_MAX_HEIGHT: Final = 104
_PREVIEW_MAX_ROWS: Final = 20
_PREVIEW_MAX_EXPRESSION_CHARS: Final = 1000


class _FormulaRows(tuple[tuple[str, str], ...]):
    def __new__(
        cls, rows: Sequence[tuple[str, str]], *, truncated: bool = False,
    ) -> _FormulaRows:
        instance = super().__new__(cls, rows)
        instance.truncated = truncated
        return instance


class FormulaPreviewLabel(QLabel):
    """Compact formula preview that opens the unified preview dialog on click."""

    def __init__(self) -> None:
        super().__init__()
        configure_formula_preview_label(self, constrain_size=True)
        self._preview_expression = ""
        self._preview_lhs: str | None = None
        self._preview_formulas: Sequence[tuple[str, str | None]] | None = None

    def set_preview_source(self, expression: str, lhs: str | None) -> None:
        self._preview_expression = expression
        self._preview_lhs = lhs
        self._preview_formulas = None

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() != Qt.MouseButton.LeftButton or not self._preview_expression.strip():
            super().mousePressEvent(event)
            return
        kwargs = {"formulas": self._preview_formulas} if self._preview_formulas is not None else {}
        dialog = FormulaPreviewDialog(
            self, expression=self._preview_expression, lhs=self._preview_lhs, **kwargs
        )
        dialog.exec()


class FormulaPreviewDialog(QDialog):
    """Read-only formula preview dialog with a light rendering surface."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        expression: str = "",
        lhs: str | None = None,
        formulas: Sequence[tuple[str, str | None]] | None = None,
    ) -> None:
        super().__init__(parent)
        self.formulas, self._preview_truncated = (
            _bounded_formula_rows(formulas) if formulas is not None else (None, False)
        )
        self._preview_truncated = self._preview_truncated or bool(
            getattr(formulas, "truncated", False)
        )
        self.expression = "\n".join(row[0] for row in self.formulas) if self.formulas is not None else expression or ""
        self.lhs = lhs
        self.render_result: RenderResult | None = None
        self.setWindowTitle(self._tr("公式预览", "Formula Preview"))
        self.resize(560, 320)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        self.formula_surface = QLabel()
        self.formula_surface.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.formula_surface.setMinimumHeight(96)
        self.formula_surface.setStyleSheet(formula_preview_surface_style(dark=False))
        layout.addWidget(self.formula_surface)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet(formula_preview_error_surface_style(dark=False))
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        self.expression_text = QPlainTextEdit()
        self.expression_text.setReadOnly(True)
        self.expression_text.setPlainText(self.expression)
        self.expression_text.setMinimumHeight(84)
        self.expression_text.setStyleSheet(formula_preview_source_edit_style(dark=False))
        layout.addWidget(self.expression_text)

        button_row = QHBoxLayout()
        self.copy_button = QPushButton(self._tr("复制", "Copy"))
        self.copy_button.clicked.connect(self._copy_expression)
        button_row.addStretch(1)
        button_row.addWidget(self.copy_button)
        self.close_button = QPushButton(self._tr("关闭", "Close"))
        self.close_button.clicked.connect(self.accept)
        button_row.addWidget(self.close_button)
        layout.addLayout(button_row)

        self._render_formula()

    def _tr(self, zh: str, en: str) -> str:
        return _translate_for_widget(self.parentWidget(), zh, en)

    def _render_formula(self) -> None:
        self.error_label.clear()
        self.error_label.hide()
        pixmap: QPixmap | None
        try:
            color = formula_preview_text_color(dark=False)
            if self.formulas is not None:
                self.render_result = render_formula_rows(self.formulas, color=color)
                pixmap = QPixmap()
                if self.render_result.ok:
                    _load_png_pixmap(pixmap, self.render_result.png_bytes)
                else:
                    self.error_label.setText(self.render_result.error_message)
                    self.error_label.show()
            else:
                pixmap = render_formula_pixmap(self.expression, lhs=self.lhs, color=color)
        except Exception as exc:  # noqa: BLE001
            pixmap = None
            self.error_label.setText(str(exc))
            self.error_label.show()
        if pixmap is not None and not pixmap.isNull():
            self.formula_surface.setPixmap(pixmap)
            self.formula_surface.setText("")
            if self._preview_truncated:
                self.error_label.setText(self._tr(*_split_dual(_preview_limit_message(len(self.formulas or ())))))
                self.error_label.show()
            return
        self.formula_surface.setPixmap(QPixmap())
        self.formula_surface.setText(self.expression)
        if self.expression.strip() and not self.error_label.text():
            self.error_label.setText(
                self._tr("公式渲染不可用；显示源文本。", "Formula rendering unavailable; showing source text.")
            )
            self.error_label.show()
        if self._preview_truncated:
            self.error_label.setText(self._tr(*_split_dual(_preview_limit_message(len(self.formulas or ())))))
            self.error_label.show()

    def _copy_expression(self) -> None:
        clipboard = QApplication.clipboard()
        clipboard.setText(self.expression)


def open_formula_preview_dialog(
    parent: QWidget | None,
    expression: str = "",
    lhs: str | None = None,
    *,
    formulas: Sequence[tuple[str, str | None]] | None = None,
) -> FormulaPreviewDialog:
    dialog = FormulaPreviewDialog(parent, expression=expression, lhs=lhs, formulas=formulas)
    dialog.exec()
    return dialog


def equation_preview_rows(expression: str) -> tuple[tuple[str, str], ...]:
    lines: list[str] = []
    total_chars = 0
    max_total_chars = _PREVIEW_MAX_ROWS * _PREVIEW_MAX_EXPRESSION_CHARS
    source = expression[:max_total_chars]
    truncated = len(source) < len(expression)
    for source_line in StringIO(source):
        line = source_line.strip()
        if not line:
            continue
        if len(lines) >= _PREVIEW_MAX_ROWS:
            truncated = True
            break
        available = max_total_chars - total_chars
        if available <= 0:
            truncated = True
            break
        bounded = line[: min(_PREVIEW_MAX_EXPRESSION_CHARS, available)]
        if len(bounded) < len(line):
            truncated = True
        lines.append(bounded)
        total_chars += len(bounded)
    multiple = len(lines) > 1 or truncated
    rows = tuple(
        (line, f"F_{{{index}}}" if index >= 10 else f"F_{index}" if multiple else "F")
        for index, line in enumerate(lines, start=1)
    )
    return _FormulaRows(rows, truncated=truncated)


def preview_editor_text(editor: QWidget) -> str:
    """Read only the bounded prefix needed by formula previews."""
    max_chars = _PREVIEW_MAX_ROWS * _PREVIEW_MAX_EXPRESSION_CHARS + 1
    document_getter = getattr(editor, "document", None)
    if callable(document_getter):
        cursor = QTextCursor(document_getter())
        cursor.setPosition(0)
        cursor.movePosition(
            QTextCursor.MoveOperation.NextCharacter,
            QTextCursor.MoveMode.KeepAnchor,
            max_chars,
        )
        return cursor.selectedText().replace("\u2029", "\n")
    to_plain_text = getattr(editor, "toPlainText", None)
    if callable(to_plain_text):
        return str(to_plain_text())[:max_chars]
    text = getattr(editor, "text", None)
    return str(text())[:max_chars] if callable(text) else ""


def _bounded_formula_rows(
    formulas: Sequence[tuple[str, str | None]],
) -> tuple[tuple[tuple[str, str | None], ...], bool]:
    bounded: list[tuple[str, str | None]] = []
    truncated = len(formulas) > _PREVIEW_MAX_ROWS
    total = 0
    for expression, lhs in formulas[:_PREVIEW_MAX_ROWS]:
        remaining = _PREVIEW_MAX_ROWS * _PREVIEW_MAX_EXPRESSION_CHARS - total
        if remaining <= 0:
            truncated = True
            break
        value = expression[: min(_PREVIEW_MAX_EXPRESSION_CHARS, remaining)]
        if len(value) < len(expression):
            truncated = True
        bounded.append((value, lhs))
        total += len(value)
    return tuple(bounded), truncated


def _preview_limit_message(count: int) -> str:
    shown = min(count, _PREVIEW_MAX_ROWS)
    return _dual_msg(
        f"仅预览前 {shown} 个方程",
        f"Previewing the first {shown} equations",
    )


def render_formula_rows(
    formulas: Sequence[tuple[str, str | None]], *, color: str,
) -> RenderResult:
    """Render each row separately, then compose PNGs without parsing a multiline mathtext."""
    bounded, _truncated = _bounded_formula_rows(formulas)
    results = [render_desktop_preview(RenderRequest(source=expression, lhs=lhs, color=color))
               for expression, lhs in bounded]
    if not results:
        return render_desktop_preview(RenderRequest(source="", color=color))
    source = "\n".join(expression for expression, _lhs in bounded)
    for result in results:
        if not result.ok:
            return replace(result, source=source, fallback_text=source, png_bytes=b"")
    pixmaps = []
    for result in results:
        pixmap = QPixmap()
        if not _load_png_pixmap(pixmap, result.png_bytes) or pixmap.isNull():
            return replace(result, ok=False, source=source, fallback_text=source, png_bytes=b"",
                           error_message="公式渲染不可用 / Formula rendering unavailable")
        pixmaps.append(pixmap)
    gap = 12
    combined = QPixmap(max(p.width() for p in pixmaps),
                       sum(p.height() for p in pixmaps) + gap * (len(pixmaps) - 1))
    combined.fill(Qt.GlobalColor.transparent)
    painter = QPainter(combined)
    try:
        y = 0
        for pixmap in pixmaps:
            painter.drawPixmap(0, y, pixmap)
            y += pixmap.height() + gap
    finally:
        painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    combined.save(buffer, "PNG")
    return replace(results[0], source=source, fallback_text=source,
                   latex="\n".join(r.latex for r in results),
                   mathtext="\n".join(r.mathtext for r in results), png_bytes=bytes(buffer.data().data()))


def _translate_for_widget(widget: QWidget | None, zh: str, en: str) -> str:
    seen: set[int] = set()
    current = widget
    while current is not None:
        identity = id(current)
        if identity in seen:
            break
        seen.add(identity)
        translator = getattr(current, "_tr", None)
        if callable(translator):
            try:
                return str(translator(zh, en))
            except Exception:  # noqa: BLE001
                pass
        parent = current.parentWidget()
        if parent is None:
            top_level = current.window()
            if top_level is not current:
                current = top_level
                continue
        current = parent
    return zh


def configure_formula_preview_label(label: QLabel, *, constrain_size: bool = False) -> None:
    """Apply the inline workbench preview chrome when explicitly requested.

    Legacy call sites pass ordinary ``QLabel`` instances that may already be
    styled by their parent UI. Keep those labels untouched unless the caller
    opts in to workbench sizing/styling through ``constrain_size``.
    """
    if not constrain_size:
        return
    label.setWordWrap(True)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setMinimumHeight(92)
    label.setMaximumHeight(_INLINE_PREVIEW_MAX_HEIGHT)
    label.setMaximumWidth(_INLINE_PREVIEW_MAX_WIDTH + 24)
    label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    label.setCursor(Qt.CursorShape.PointingHandCursor)
    label.setToolTip(_translate_for_widget(label, "点击放大公式", "Click to enlarge formula"))
    label.setStyleSheet(formula_inline_preview_style())


def render_formula_pixmap(
    expression: str,
    lhs: str | None = None,
    *,
    language: InputLanguage | str = InputLanguage.DATALAB,
    color: str | None = None,
) -> QPixmap | None:
    """Render a display-only expression preview to a ``QPixmap``.

    Returns ``None`` for invalid/empty input or when the optional renderer is
    unavailable. This never calls external LaTeX; matplotlib is imported lazily
    and only uses its built-in mathtext renderer. The ``language`` keyword is a
    legacy compatibility shim and is intentionally ignored; preview input is
    always interpreted as DataLab formula syntax.
    """
    text = (expression or "").strip()
    if not text:
        return None
    if lhs is not None and not _is_identifier(lhs):
        return None

    result = render_desktop_preview(
        RenderRequest(
            source=text,
            language=InputLanguage.DATALAB,
            lhs=lhs,
            color=color if color is not None else formula_preview_text_color(),
        )
    )
    if not result.ok or not result.png_bytes:
        return None
    pixmap = QPixmap()
    if not _load_png_pixmap(pixmap, result.png_bytes):
        return None
    return pixmap


def update_formula_preview(label: QLabel, expression: str, lhs: str | None = None) -> RenderResult | None:
    """Update ``label`` with a rendered preview or plain-text fallback.

    Legacy callers keep empty formulas blank; workbench callers pass localized
    ``empty_text`` through ``update_formula_preview_with_empty_text``. Returns
    the structured render result for callers that want preview diagnostics.
    """
    return update_formula_preview_with_empty_text(label, expression, lhs=lhs)


def update_formula_preview_with_empty_text(
    label: QLabel,
    expression: str,
    lhs: str | None = None,
    *,
    empty_text: str | None = None,
    language: InputLanguage | str = InputLanguage.DATALAB,
    constrain_size: bool = False,
    formulas: Sequence[tuple[str, str | None]] | None = None,
) -> RenderResult | None:
    """Update ``label`` with a rendered preview, fallback text, or empty-state copy.

    The ``language`` keyword is retained for old callers but is intentionally
    inert; preview input is always interpreted as DataLab formula syntax.
    """
    configure_formula_preview_label(label, constrain_size=constrain_size)
    if hasattr(label, "set_preview_source"):
        label.set_preview_source(expression or "", lhs)
    if isinstance(label, FormulaPreviewLabel):
        label._preview_formulas = formulas
    if not (expression or "").strip():
        label.setPixmap(QPixmap())
        label.setText(empty_text or "")
        return None
    bounded_formulas = None
    preview_truncated = bool(getattr(formulas, "truncated", False))
    if formulas is not None:
        bounded_formulas, rows_truncated = _bounded_formula_rows(formulas)
        preview_truncated = preview_truncated or rows_truncated
    result = render_formula_rows(formulas, color=formula_preview_text_color()) if formulas is not None else render_desktop_preview(
        RenderRequest(
            source=(expression or "").strip(),
            language=InputLanguage.DATALAB,
            lhs=lhs,
            color=formula_preview_text_color(),
        )
    )
    pixmap = QPixmap()
    if result.ok and result.png_bytes and _load_png_pixmap(pixmap, result.png_bytes):
        if pixmap.width() > _INLINE_PREVIEW_MAX_WIDTH:
            pixmap = pixmap.scaledToWidth(
                _INLINE_PREVIEW_MAX_WIDTH,
                Qt.TransformationMode.SmoothTransformation,
            )
        if pixmap.height() > _INLINE_PREVIEW_MAX_HEIGHT:
            pixmap = pixmap.scaledToHeight(
                _INLINE_PREVIEW_MAX_HEIGHT,
                Qt.TransformationMode.SmoothTransformation,
            )
        label.setPixmap(pixmap)
        label.setText("")
        if preview_truncated:
            tooltip_message = _preview_limit_message(len(bounded_formulas or ()))
            label.setToolTip(_translate_for_widget(label, *_split_dual(tooltip_message)))
        else:
            label.setToolTip(_translate_for_widget(label, "点击放大公式", "Click to enlarge formula"))
        return result

    label.clear()
    fallback = expression or ""
    if bounded_formulas is not None:
        fallback = "\n".join(row for row, _lhs in bounded_formulas)
        if preview_truncated:
            zh, en = _split_dual(_preview_limit_message(len(bounded_formulas)))
            fallback += "\n" + _translate_for_widget(label, zh, en)
    label.setText(fallback)
    return result


def _is_identifier(value: str) -> bool:
    return bool(_IDENTIFIER_RE.fullmatch((value or "").strip()))


def _load_png_pixmap(pixmap: QPixmap, data: bytes) -> bool:
    try:
        return pixmap.loadFromData(data, b"PNG")
    except ValueError:
        # Some PySide6 builds type the format as bytes but accept only str at runtime.
        return pixmap.loadFromData(data, cast(bytes, "PNG"))
