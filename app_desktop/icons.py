"""Pure-Qt HiDPI vector icon renderer for the DataLab desktop workbench.

All icons are drawn directly with ``QPainter`` / ``QPainterPath`` on a 2x DPR
``QPixmap`` so the app avoids importing ``PySide6.QtSvg`` (excluded from
frozen desktop bundles by ``DataLab.spec`` and ``test_packaging_qt_excludes``).
"""

from __future__ import annotations

import atexit
from functools import lru_cache
from pathlib import Path
import shutil
import tempfile
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap

_DrawFn = Callable[[QPainter, QColor, float], None]


def _make_pen(color: QColor, width: float = 1.75) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw_file_plus(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.58, s * 0.12)
    path.lineTo(s * 0.25, s * 0.12)
    path.quadTo(s * 0.18, s * 0.12, s * 0.18, s * 0.20)
    path.lineTo(s * 0.18, s * 0.80)
    path.quadTo(s * 0.18, s * 0.88, s * 0.25, s * 0.88)
    path.lineTo(s * 0.75, s * 0.88)
    path.quadTo(s * 0.82, s * 0.88, s * 0.82, s * 0.80)
    path.lineTo(s * 0.82, s * 0.36)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(s * 0.58, s * 0.12), QPointF(s * 0.58, s * 0.36))
    p.drawLine(QPointF(s * 0.58, s * 0.36), QPointF(s * 0.82, s * 0.36))
    p.drawLine(QPointF(s * 0.50, s * 0.50), QPointF(s * 0.50, s * 0.74))
    p.drawLine(QPointF(s * 0.38, s * 0.62), QPointF(s * 0.62, s * 0.62))


def _draw_folder_open(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.12, s * 0.74)
    path.lineTo(s * 0.12, s * 0.28)
    path.quadTo(s * 0.12, s * 0.20, s * 0.20, s * 0.20)
    path.lineTo(s * 0.40, s * 0.20)
    path.lineTo(s * 0.48, s * 0.32)
    path.lineTo(s * 0.76, s * 0.32)
    path.quadTo(s * 0.83, s * 0.32, s * 0.83, s * 0.40)
    path.lineTo(s * 0.83, s * 0.46)
    p.drawPath(path)
    flap = QPainterPath()
    flap.moveTo(s * 0.12, s * 0.78)
    flap.lineTo(s * 0.24, s * 0.48)
    flap.lineTo(s * 0.90, s * 0.48)
    flap.lineTo(s * 0.78, s * 0.80)
    flap.lineTo(s * 0.18, s * 0.80)
    flap.closeSubpath()
    p.drawPath(flap)


def _draw_save(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    body = QPainterPath()
    body.moveTo(s * 0.16, s * 0.22)
    body.quadTo(s * 0.16, s * 0.14, s * 0.24, s * 0.14)
    body.lineTo(s * 0.68, s * 0.14)
    body.lineTo(s * 0.86, s * 0.32)
    body.lineTo(s * 0.86, s * 0.78)
    body.quadTo(s * 0.86, s * 0.86, s * 0.78, s * 0.86)
    body.lineTo(s * 0.24, s * 0.86)
    body.quadTo(s * 0.16, s * 0.86, s * 0.16, s * 0.78)
    body.closeSubpath()
    p.drawPath(body)
    p.drawRoundedRect(QRectF(s * 0.32, s * 0.54, s * 0.36, s * 0.32), s * 0.03, s * 0.03)
    p.drawLine(QPointF(s * 0.32, s * 0.14), QPointF(s * 0.32, s * 0.34))
    p.drawLine(QPointF(s * 0.32, s * 0.34), QPointF(s * 0.62, s * 0.34))
    p.drawLine(QPointF(s * 0.62, s * 0.34), QPointF(s * 0.62, s * 0.14))


def _draw_layout_grid(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    r = s * 0.06
    for x in (0.14, 0.56):
        for y in (0.14, 0.56):
            p.drawRoundedRect(QRectF(s * x, s * y, s * 0.30, s * 0.30), r, r)


def _draw_play(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.06))
    p.setBrush(c)
    tri = QPainterPath()
    tri.moveTo(s * 0.28, s * 0.18)
    tri.lineTo(s * 0.80, s * 0.50)
    tri.lineTo(s * 0.28, s * 0.82)
    tri.closeSubpath()
    p.drawPath(tri)


def _draw_square_stop(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.56), s * 0.10, s * 0.10)


def _draw_sliders(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for y, cx in ((0.26, 0.36), (0.50, 0.66), (0.74, 0.42)):
        p.drawLine(QPointF(s * 0.14, s * y), QPointF(s * (cx - 0.08), s * y))
        p.drawLine(QPointF(s * (cx + 0.08), s * y), QPointF(s * 0.86, s * y))
        p.drawEllipse(QPointF(s * cx, s * y), s * 0.08, s * 0.08)


def _draw_history(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    rect = QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68)
    p.drawArc(rect, 90 * 16, -270 * 16)
    p.drawArc(rect, 180 * 16, -65 * 16)
    # Arrowhead on top-left
    arrow = QPainterPath()
    arrow.moveTo(s * 0.16, s * 0.18)
    arrow.lineTo(s * 0.16, s * 0.38)
    arrow.lineTo(s * 0.36, s * 0.38)
    p.drawPath(arrow)
    # Clock hands
    p.drawLine(QPointF(s * 0.50, s * 0.32), QPointF(s * 0.50, s * 0.52))
    p.drawLine(QPointF(s * 0.50, s * 0.52), QPointF(s * 0.64, s * 0.60))


def _draw_book_open(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    left = QPainterPath()
    left.moveTo(s * 0.50, s * 0.26)
    left.quadTo(s * 0.34, s * 0.14, s * 0.14, s * 0.20)
    left.lineTo(s * 0.14, s * 0.78)
    left.quadTo(s * 0.34, s * 0.72, s * 0.50, s * 0.84)
    left.closeSubpath()
    p.drawPath(left)
    right = QPainterPath()
    right.moveTo(s * 0.50, s * 0.26)
    right.quadTo(s * 0.66, s * 0.14, s * 0.86, s * 0.20)
    right.lineTo(s * 0.86, s * 0.78)
    right.quadTo(s * 0.66, s * 0.72, s * 0.50, s * 0.84)
    right.closeSubpath()
    p.drawPath(right)


def _draw_refresh_cw(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.08))
    p.setBrush(Qt.BrushStyle.NoBrush)
    rect = QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68)
    p.drawArc(rect, 35 * 16, 130 * 16)
    p.drawArc(rect, 215 * 16, 130 * 16)
    top = QPainterPath()
    top.moveTo(s * 0.78, s * 0.14)
    top.lineTo(s * 0.78, s * 0.36)
    top.lineTo(s * 0.56, s * 0.36)
    p.drawPath(top)
    bot = QPainterPath()
    bot.moveTo(s * 0.22, s * 0.86)
    bot.lineTo(s * 0.22, s * 0.64)
    bot.lineTo(s * 0.44, s * 0.64)
    p.drawPath(bot)


def _draw_chevron_left(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.09))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.62, s * 0.20)
    path.lineTo(s * 0.34, s * 0.50)
    path.lineTo(s * 0.62, s * 0.80)
    p.drawPath(path)


def _draw_chevron_right(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.09))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.38, s * 0.20)
    path.lineTo(s * 0.66, s * 0.50)
    path.lineTo(s * 0.38, s * 0.80)
    p.drawPath(path)


def _draw_sparkles(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.065))
    p.setBrush(Qt.BrushStyle.NoBrush)
    star = QPainterPath()
    star.moveTo(s * 0.46, s * 0.14)
    star.quadTo(s * 0.50, s * 0.46, s * 0.80, s * 0.50)
    star.quadTo(s * 0.50, s * 0.54, s * 0.46, s * 0.86)
    star.quadTo(s * 0.42, s * 0.54, s * 0.12, s * 0.50)
    star.quadTo(s * 0.42, s * 0.46, s * 0.46, s * 0.14)
    star.closeSubpath()
    p.drawPath(star)
    # Small secondary accent sparkle
    p.drawLine(QPointF(s * 0.78, s * 0.14), QPointF(s * 0.78, s * 0.30))
    p.drawLine(QPointF(s * 0.70, s * 0.22), QPointF(s * 0.86, s * 0.22))


def _draw_check(p: QPainter, c: QColor, s: float) -> None:
    p.setPen(_make_pen(c, s * 0.14))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(s * 0.22, s * 0.54)
    path.lineTo(s * 0.42, s * 0.74)
    path.lineTo(s * 0.78, s * 0.28)
    p.drawPath(path)


_ICON_DRAWERS: dict[str, _DrawFn] = {
    "file_plus": _draw_file_plus,
    "folder_open": _draw_folder_open,
    "save": _draw_save,
    "layout_grid": _draw_layout_grid,
    "play": _draw_play,
    "square_stop": _draw_square_stop,
    "sliders": _draw_sliders,
    "history": _draw_history,
    "book_open": _draw_book_open,
    "refresh_cw": _draw_refresh_cw,
    "chevron_left": _draw_chevron_left,
    "chevron_right": _draw_chevron_right,
    "sparkles": _draw_sparkles,
    "check": _draw_check,
}

ICON_NAMES: tuple[str, ...] = tuple(_ICON_DRAWERS.keys())

_CHECKMARK_DIR: Path | None = None
_CHECKMARK_URLS: dict[str, str] = {}


def checkmark_icon_url(*, color: str) -> str:
    """Render and cache a crisp PNG checkmark for QSS ``QCheckBox::indicator``."""
    global _CHECKMARK_DIR
    if QGuiApplication.instance() is None:
        return ""
    cached = _CHECKMARK_URLS.get(color)
    if cached and Path(cached).is_file():
        return cached
    if _CHECKMARK_DIR is None or not _CHECKMARK_DIR.is_dir():
        try:
            _CHECKMARK_DIR = Path(tempfile.mkdtemp(prefix="datalab_icons_"))
        except OSError:
            return ""
        atexit.register(shutil.rmtree, _CHECKMARK_DIR, ignore_errors=True)
    safe_hex = color.lstrip("#").lower()
    path = _CHECKMARK_DIR / f"check_{safe_hex}.png"
    pixmap = render_icon_pixmap("check", color=color, size=12)
    try:
        if not pixmap.save(str(path), "PNG"):
            return ""
    except OSError:
        return ""
    url = path.as_posix()
    _CHECKMARK_URLS[color] = url
    return url


def render_icon_pixmap(name: str, *, color: str, size: int = 20) -> QPixmap:
    """Render a crisp 2x DPR ``QPixmap`` for the given icon name."""
    drawer = _ICON_DRAWERS.get(name)
    if drawer is None:
        raise ValueError(f"Unknown desktop icon name: {name!r}")
    backing = max(16, int(size) * 2)
    pixmap = QPixmap(backing, backing)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    drawer(painter, QColor(color), float(backing))
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return pixmap


@lru_cache(maxsize=128)
def make_icon(
    name: str,
    *,
    color: str,
    disabled_color: str | None = None,
    size: int = 20,
) -> QIcon:
    """Return a cached HiDPI ``QIcon`` with Normal and Disabled states."""
    icon = QIcon()
    normal_pm = render_icon_pixmap(name, color=color, size=size)
    icon.addPixmap(normal_pm, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(normal_pm, QIcon.Mode.Active, QIcon.State.Off)
    if disabled_color:
        disabled_pm = render_icon_pixmap(name, color=disabled_color, size=size)
        icon.addPixmap(disabled_pm, QIcon.Mode.Disabled, QIcon.State.Off)
    return icon


def toolbar_icon_colors(*, dark: bool) -> dict[str, tuple[str, str]]:
    """Return ``(normal, disabled)`` hex pairs for toolbar icon roles."""
    if dark:
        return {
            "default": ("#e5e7eb", "#64748b"),
            "run": ("#ffffff", "#94a3b8"),
            "stop": ("#ef4444", "#475569"),
        }
    return {
        "default": ("#1e293b", "#94a3b8"),
        "run": ("#ffffff", "#cbd5e1"),
        "stop": ("#dc2626", "#94a3b8"),
    }
