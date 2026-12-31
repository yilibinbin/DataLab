"""Regression tests for PySide6 6.12 QPixmap.loadFromData format compatibility."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")


@pytest.mark.parametrize("error_type", [TypeError, ValueError])
def test_load_png_pixmap_falls_back_to_str_format(error_type) -> None:
    from app_desktop.formula_preview import _load_png_pixmap

    calls: list[tuple[bytes, object]] = []

    class FakePixmap:
        def loadFromData(self, data: bytes, fmt: object) -> bool:
            calls.append((data, fmt))
            if isinstance(fmt, bytes):
                raise error_type("bytes format rejected")
            return fmt == "PNG"

    assert _load_png_pixmap(FakePixmap(), b"png-bytes") is True  # type: ignore[arg-type]
    assert calls == [(b"png-bytes", b"PNG"), (b"png-bytes", "PNG")]


def test_load_png_pixmap_loads_real_png_bytes(qtbot) -> None:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QColor, QImage, QPixmap

    from app_desktop.formula_preview import _load_png_pixmap

    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    raw = QByteArray()
    buffer = QBuffer(raw)
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    buffer.close()

    pixmap = QPixmap()
    assert _load_png_pixmap(pixmap, bytes(raw.data())) is True
    assert not pixmap.isNull()
    assert pixmap.width() == 4 and pixmap.height() == 4
