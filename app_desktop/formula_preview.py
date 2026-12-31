"""Rendered formula preview helpers for desktop formula editors."""

from __future__ import annotations

import re
import weakref
from collections.abc import Callable, Sequence
from dataclasses import replace
from io import StringIO
from typing import Final, cast

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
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
# The label reserves 12px padding + a 1px border on each side (formula_inline_preview_style). The
# rendered pixmap must fit INSIDE that inset, otherwise a tall formula fills the label edge-to-edge
# and paints over the bottom padding/rounded border (the "border not closed" bug). Cap the pixmap a
# little smaller than the label content box so the rounded border always stays visible.
_INLINE_PREVIEW_INSET: Final = 2 * (12 + 1)
_INLINE_PREVIEW_PIXMAP_MAX_HEIGHT: Final = _INLINE_PREVIEW_MAX_HEIGHT - _INLINE_PREVIEW_INSET
_INLINE_PREVIEW_PIXMAP_MAX_WIDTH: Final = _INLINE_PREVIEW_MAX_WIDTH - _INLINE_PREVIEW_INSET


class _PreviewText(str):
    """A bounded source prefix with its truncation state and deferred copy source."""

    def __new__(
        cls, text: str, *, truncated_chars: bool = False,
        copy_source: Callable[[], str] | None = None,
        document_revision: int | None = None,
        revision_source: Callable[[], int | None] | None = None,
    ) -> _PreviewText:
        instance = super().__new__(cls, text)
        instance.truncated_chars = truncated_chars
        instance.copy_source = copy_source
        instance.document_revision = document_revision
        instance.revision_source = revision_source
        return instance

    def strip(self, chars: str | None = None) -> _PreviewText:
        return _PreviewText(super().strip(chars), truncated_chars=self.truncated_chars,
                            copy_source=self.copy_source,
                            document_revision=self.document_revision,
                            revision_source=self.revision_source)


class _FormulaRows(tuple[tuple[str, str | None], ...]):
    def __new__(
        cls, rows: Sequence[tuple[str, str | None]], *,
        truncated_rows: bool = False, truncated_chars: bool = False,
        copy_source: Callable[[], str] | None = None,
        document_revision: int | None = None,
        revision_source: Callable[[], int | None] | None = None,
    ) -> _FormulaRows:
        instance = super().__new__(cls, rows)
        instance.truncated_rows = truncated_rows
        instance.truncated_chars = truncated_chars
        instance.truncated = truncated_rows or truncated_chars
        instance.copy_source = copy_source
        instance.document_revision = document_revision
        instance.revision_source = revision_source
        return instance


class FormulaPreviewLabel(QLabel):
    """Compact formula preview that opens the unified preview dialog on click."""

    def __init__(self) -> None:
        super().__init__()
        configure_formula_preview_label(self, constrain_size=True)
        self._preview_expression = ""
        self._preview_lhs: str | None = None
        self._preview_formulas: Sequence[tuple[str, str | None]] | None = None
        self._pending_refresh: tuple[QTimer, Callable[[], None]] | None = None

    def set_preview_source(self, expression: str, lhs: str | None) -> None:
        self._preview_expression = expression
        self._preview_lhs = lhs
        self._preview_formulas = None

    def set_pending_refresh(self, timer: QTimer, refresh: Callable[[], None]) -> None:
        """Run a still-pending delayed refresh before opening, so the dialog shows current text."""
        self._pending_refresh = (timer, refresh)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() == Qt.MouseButton.LeftButton and self._pending_refresh is not None:
            timer, refresh = self._pending_refresh
            if timer.isActive():
                timer.stop()
                refresh()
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
        source = formulas if formulas is not None else expression
        self._copy_source = getattr(source, "copy_source", None)
        self._document_revision = getattr(source, "document_revision", None)
        self._revision_source = getattr(source, "revision_source", None)
        if self._copy_source is None:
            self._copy_source = (
                (lambda: "\n".join(row[0] for row in formulas))
                if formulas is not None else lambda: str(expression)
            )
        self.formulas = _bounded_formula_rows(formulas) if formulas is not None else None
        bounded_expression = _bounded_expression(expression or "")
        self.expression = "\n".join(row[0] for row in self.formulas) if self.formulas is not None else bounded_expression
        limited = self.formulas if self.formulas is not None else bounded_expression
        self._preview_notice = _preview_limit_message(
            bool(getattr(limited, "truncated_rows", False)),
            bool(getattr(limited, "truncated_chars", False)),
        )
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
            self._show_limit_notice()
            return
        self.formula_surface.setPixmap(QPixmap())
        self.formula_surface.setText(self.expression)
        if self.expression.strip() and not self.error_label.text():
            self.error_label.setText(
                self._tr("公式渲染不可用；显示源文本。", "Formula rendering unavailable; showing source text.")
            )
            self.error_label.show()
        self._show_limit_notice()

    def _show_limit_notice(self) -> None:
        if self._preview_notice:
            notice = self._tr(*_split_dual(self._preview_notice))
            self.error_label.setText("\n".join(filter(None, (self.error_label.text(), notice))))
            self.error_label.show()

    def _copy_expression(self) -> None:
        if self._revision_source is not None:
            try:
                current_revision = self._revision_source()
            except Exception:  # noqa: BLE001
                current_revision = None
            if current_revision != self._document_revision:
                self.error_label.setText(
                    self._tr("公式已修改，请重新打开预览。", "The formula has changed; reopen the preview.")
                )
                self.error_label.show()
                return
        clipboard = QApplication.clipboard()
        clipboard.setText(self._copy_source())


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


def equation_preview_rows(expression: str) -> tuple[tuple[str, str | None], ...]:
    lines: list[str] = []
    max_total_chars = _PREVIEW_MAX_ROWS * _PREVIEW_MAX_EXPRESSION_CHARS
    source = expression[:max_total_chars]
    truncated_rows = False
    truncated_chars = bool(getattr(expression, "truncated_chars", False)) or len(source) < len(expression)
    for source_line in StringIO(source):
        line = source_line.strip()
        if not line:
            continue
        if len(lines) >= _PREVIEW_MAX_ROWS:
            truncated_rows = True
            break
        bounded = line[:_PREVIEW_MAX_EXPRESSION_CHARS]
        truncated_chars = truncated_chars or len(bounded) < len(line)
        lines.append(bounded)
    multiple = len(lines) > 1 or truncated_rows
    rows = tuple(
        (line, f"F_{{{index}}}" if index >= 10 else f"F_{index}" if multiple else "F")
        for index, line in enumerate(lines, start=1)
    )
    annotated_rows = tuple(
        (_PreviewText(line, truncated_chars=truncated_chars,
                      copy_source=getattr(expression, "copy_source", None) or (lambda: str(expression)),
                      document_revision=getattr(expression, "document_revision", None),
                      revision_source=getattr(expression, "revision_source", None)), lhs)
        for line, lhs in rows
    )
    return _FormulaRows(
        annotated_rows, truncated_rows=truncated_rows, truncated_chars=truncated_chars,
        copy_source=getattr(expression, "copy_source", None) or (lambda: str(expression)),
        document_revision=getattr(expression, "document_revision", None),
        revision_source=getattr(expression, "revision_source", None),
    )


def preview_editor_text(editor: QWidget) -> str:
    """Read a bounded, toPlainText-compatible prefix and defer full reads to Copy."""
    max_chars = _PREVIEW_MAX_ROWS * _PREVIEW_MAX_EXPRESSION_CHARS + 1
    to_plain_text = getattr(editor, "toPlainText", None)
    document_getter = getattr(editor, "document", None)
    if callable(document_getter):
        document = document_getter()
        cursor = QTextCursor(document)
        cursor.setPosition(0)
        cursor.movePosition(
            QTextCursor.MoveOperation.NextCharacter,
            QTextCursor.MoveMode.KeepAnchor,
            max_chars,
        )
        return _PreviewText(
            cursor.selectedText().replace("\u2029", "\n").replace("\u2028", "\n").replace("\u00a0", " "),
            truncated_chars=cursor.position() < document.characterCount() - 1,
            copy_source=to_plain_text,
            document_revision=document.revision(),
            revision_source=_editor_revision_source(editor),
        )
    getter = to_plain_text if callable(to_plain_text) else getattr(editor, "text", None)
    text = str(getter()) if callable(getter) else ""
    return _PreviewText(text[:max_chars], truncated_chars=len(text) > max_chars,
                        copy_source=getter if callable(getter) else None)


def _bounded_expression(expression: str) -> _PreviewText:
    return _PreviewText(
        expression[:_PREVIEW_MAX_EXPRESSION_CHARS],
        truncated_chars=bool(getattr(expression, "truncated_chars", False)) or len(expression) > _PREVIEW_MAX_EXPRESSION_CHARS,
        copy_source=getattr(expression, "copy_source", None),
        document_revision=getattr(expression, "document_revision", None),
        revision_source=getattr(expression, "revision_source", None),
    )


def _bounded_formula_rows(formulas: Sequence[tuple[str, str | None]]) -> _FormulaRows:
    return _FormulaRows(
        tuple((_bounded_expression(expression), lhs)
              for expression, lhs in formulas[:_PREVIEW_MAX_ROWS]),
        truncated_rows=bool(getattr(formulas, "truncated_rows", False)) or len(formulas) > _PREVIEW_MAX_ROWS,
        truncated_chars=bool(getattr(formulas, "truncated_chars", False)) or any(
            len(expression) > _PREVIEW_MAX_EXPRESSION_CHARS
            for expression, _lhs in formulas[:_PREVIEW_MAX_ROWS]
        ),
        copy_source=getattr(formulas, "copy_source", None),
        document_revision=getattr(formulas, "document_revision", None),
        revision_source=getattr(formulas, "revision_source", None),
    )


def _editor_revision_source(editor: QWidget) -> Callable[[], int | None]:
    editor_ref = weakref.ref(editor)

    def current_revision() -> int | None:
        current_editor = editor_ref()
        if current_editor is None:
            return None
        document_getter = getattr(current_editor, "document", None)
        document = document_getter() if callable(document_getter) else None
        revision = getattr(document, "revision", None)
        return int(revision()) if callable(revision) else None

    return current_revision


def _preview_limit_message(truncated_rows: bool | int, truncated_chars: bool = False) -> str:
    zh, en = [], []
    if truncated_rows:
        count = (
            min(truncated_rows, _PREVIEW_MAX_ROWS)
            if isinstance(truncated_rows, int) and not isinstance(truncated_rows, bool)
            else _PREVIEW_MAX_ROWS
        )
        zh.append(f"仅预览前 {count} 个方程")
        en.append(f"Previewing the first {count} equations")
    if truncated_chars:
        zh.append("公式预览已按字符上限截断")
        en.append("Formula preview truncated by character limit")
    return _dual_msg("；".join(zh), "; ".join(en)) if zh else ""


def render_formula_rows(
    formulas: Sequence[tuple[str, str | None]], *, color: str,
) -> RenderResult:
    """Render each row separately, then compose PNGs without parsing a multiline mathtext."""
    bounded = _bounded_formula_rows(formulas)
    results = [render_desktop_preview(RenderRequest(source=_ordinary_str(expression), lhs=lhs, color=color))
               for expression, lhs in bounded]
    if not results:
        return render_desktop_preview(RenderRequest(source="", color=color))
    source = "\n".join(_ordinary_str(expression) for expression, _lhs in bounded)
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
    # WA_StyledBackground makes Qt honour the stylesheet's border-radius on a QLabel — without
    # it the rounded background/border isn't clipped to the corners, so they look squared-off.
    label.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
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
    text = _ordinary_str(expression or "").strip()
    if not text:
        return None
    if lhs is not None and not _is_identifier(lhs):
        return None

    result = render_desktop_preview(
        RenderRequest(
            source=_ordinary_str(text),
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
    label.setProperty("datalab_preview_limit_message", "")
    label.setToolTip("")
    if not (expression or "").strip():
        label.setPixmap(QPixmap())
        label.setText(empty_text or "")
        return None
    bounded_formulas = _bounded_formula_rows(formulas) if formulas is not None else None
    bounded_expression = _bounded_expression(expression or "")
    limited = bounded_formulas if bounded_formulas is not None else bounded_expression
    preview_notice = _preview_limit_message(
        bool(getattr(limited, "truncated_rows", False)),
        bool(getattr(limited, "truncated_chars", False)),
    )
    label.setProperty("datalab_preview_limit_message", preview_notice)
    result = render_formula_rows(formulas, color=formula_preview_text_color()) if formulas is not None else render_desktop_preview(
        RenderRequest(
            source=_ordinary_str(bounded_expression.strip()),
            language=InputLanguage.DATALAB,
            lhs=lhs,
            color=formula_preview_text_color(),
        )
    )
    pixmap = QPixmap()
    if result.ok and result.png_bytes and _load_png_pixmap(pixmap, result.png_bytes):
        # Scale to fit INSIDE the label's padded content box (leaving the border visible), not to the
        # label's outer max size — see _INLINE_PREVIEW_PIXMAP_MAX_* above.
        if pixmap.width() > _INLINE_PREVIEW_PIXMAP_MAX_WIDTH:
            pixmap = pixmap.scaledToWidth(
                _INLINE_PREVIEW_PIXMAP_MAX_WIDTH,
                Qt.TransformationMode.SmoothTransformation,
            )
        if pixmap.height() > _INLINE_PREVIEW_PIXMAP_MAX_HEIGHT:
            pixmap = pixmap.scaledToHeight(
                _INLINE_PREVIEW_PIXMAP_MAX_HEIGHT,
                Qt.TransformationMode.SmoothTransformation,
            )
        label.setPixmap(pixmap)
        label.setText("")
        if preview_notice:
            label.setToolTip(_translate_for_widget(label, *_split_dual(preview_notice)))
        else:
            label.setToolTip(_translate_for_widget(label, "点击放大公式", "Click to enlarge formula"))
        return result

    label.clear()
    fallback = "\n".join(row for row, _lhs in bounded_formulas) if bounded_formulas is not None else str(bounded_expression)
    if preview_notice:
        fallback += "\n" + _translate_for_widget(label, *_split_dual(preview_notice))
        label.setToolTip(_translate_for_widget(label, *_split_dual(preview_notice)))
    label.setText(fallback)
    return result


def _is_identifier(value: str) -> bool:
    return bool(_IDENTIFIER_RE.fullmatch((value or "").strip()))


def _ordinary_str(value: object) -> str:
    if type(value) is str:
        return value
    if isinstance(value, str):
        return "".join((value,))
    return str(value)


def _load_png_pixmap(pixmap: QPixmap, data: bytes) -> bool:
    try:
        return pixmap.loadFromData(data, b"PNG")
    except (TypeError, ValueError):
        # Some PySide6 builds type the format as bytes but accept only str at runtime.
        return pixmap.loadFromData(data, cast(bytes, "PNG"))
