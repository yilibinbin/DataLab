from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtGui import QColor, QImage, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

ICON_CANDIDATES = ("DataLab.ico", "DataLab.png")

try:
    from PIL import Image

    PIL_AVAILABLE = True
except ImportError:  # pragma: no cover
    PIL_AVAILABLE = False
    Image = object  # type: ignore[assignment]


def _augment_default_path() -> None:
    """Expose common package-manager paths when launched from Finder."""
    extra_dirs: list[str] = []
    if sys.platform == "darwin":
        prefixes = []
        brew_prefix = os.environ.get("HOMEBREW_PREFIX")
        if brew_prefix:
            prefixes.append(brew_prefix)
        prefixes.extend(["/opt/homebrew", "/usr/local"])
        for prefix in prefixes:
            extra_dirs.append(str(Path(prefix) / "bin"))
            extra_dirs.append(str(Path(prefix) / "sbin"))
        extra_dirs.extend(
            [
                "/opt/local/bin",
                "/opt/local/sbin",
                "/Library/TeX/texbin",
            ]
        )
    elif sys.platform.startswith("linux"):
        extra_dirs.extend(["/usr/local/bin", "/usr/local/sbin"])
    if not extra_dirs:
        return
    original = os.environ.get("PATH", "")
    parts = [segment for segment in original.split(os.pathsep) if segment]
    seen = set(parts)
    additions = []
    for candidate in extra_dirs:
        if candidate and candidate not in seen and Path(candidate).exists():
            additions.append(candidate)
            seen.add(candidate)
    if additions:
        os.environ["PATH"] = os.pathsep.join(additions + parts)


_DEFAULT_PATH_AUGMENTED = False


def _ensure_default_path_augmented() -> None:
    global _DEFAULT_PATH_AUGMENTED
    if _DEFAULT_PATH_AUGMENTED:
        return
    _augment_default_path()
    _DEFAULT_PATH_AUGMENTED = True


def _compute_default_pdf_dpi() -> int:
    try:
        screen = QApplication.primaryScreen()
        if screen:
            dpi = screen.logicalDotsPerInch()
            boosted = int(round(dpi * 1.5))
            return max(150, min(boosted, 300))
    except Exception:
        pass
    return 220


def _detect_windows_light_mode() -> bool | None:
    if os.name != "nt":
        return None
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return True if value == 1 else False
    except Exception:
        return None


def _detect_system_light_mode() -> bool | None:
    """Return True/False for the OS light/dark preference, or None if unknown.

    Cross-platform: Qt 6.5+ exposes the OS colour scheme via
    ``QStyleHints.colorScheme()`` on macOS, Linux (xdg-desktop-portal), and
    Windows — so DataLab's dark theme is no longer Windows-only. The Windows
    registry read is kept as a fallback for the case where Qt reports
    ``Unknown`` (e.g. an older style plugin) but the registry still knows.
    """
    app = QApplication.instance()
    if app is not None:
        hints = app.styleHints()
        color_scheme = getattr(hints, "colorScheme", None)
        if callable(color_scheme):
            try:
                # Qt.ColorScheme lives in the QtCore namespace; importing Qt from
                # QtGui works on some PySide6 builds but not all, and a failure
                # here is swallowed below — which would silently disable
                # cross-platform detection. Import from the canonical QtCore.
                from PySide6.QtCore import Qt

                scheme = color_scheme()
                if scheme == Qt.ColorScheme.Light:
                    return True
                if scheme == Qt.ColorScheme.Dark:
                    return False
            except Exception:
                pass
    # Fall back to the Windows registry when Qt could not tell us.
    return _detect_windows_light_mode()


def _build_palette(dark: bool) -> QPalette:
    palette = QPalette()
    if not dark:
        window = QColor("#f3f5f7")
        base = QColor("#ffffff")
        alt = QColor("#f8fafc")
        text = QColor("#0f172a")
        accent = QColor("#2563eb")
        palette.setColor(QPalette.ColorRole.Window, window)
        palette.setColor(QPalette.ColorRole.Base, base)
        palette.setColor(QPalette.ColorRole.AlternateBase, alt)
        palette.setColor(QPalette.ColorRole.ToolTipBase, base)
        palette.setColor(QPalette.ColorRole.ToolTipText, text)
        palette.setColor(QPalette.ColorRole.WindowText, text)
        palette.setColor(QPalette.ColorRole.Text, text)
        palette.setColor(QPalette.ColorRole.Button, alt)
        palette.setColor(QPalette.ColorRole.ButtonText, text)
        palette.setColor(QPalette.ColorRole.Highlight, accent)
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#64748b"))
        return palette
    window = QColor("#181a1f")
    base = QColor("#1a1e24")
    alt = QColor("#20242b")
    button = QColor("#262b34")
    text = QColor("#e5e7eb")
    accent = QColor("#2563eb")
    palette.setColor(QPalette.ColorRole.Window, window)
    palette.setColor(QPalette.ColorRole.Base, base)
    palette.setColor(QPalette.ColorRole.AlternateBase, alt)
    palette.setColor(QPalette.ColorRole.ToolTipBase, alt)
    palette.setColor(QPalette.ColorRole.ToolTipText, text)
    palette.setColor(QPalette.ColorRole.WindowText, text)
    palette.setColor(QPalette.ColorRole.Text, text)
    palette.setColor(QPalette.ColorRole.Button, button)
    palette.setColor(QPalette.ColorRole.ButtonText, text)
    palette.setColor(QPalette.ColorRole.Highlight, accent)
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8b949e"))
    palette.setColor(QPalette.ColorRole.Mid, QColor("#4b5563"))
    palette.setColor(QPalette.ColorRole.Dark, QColor("#374151"))
    return palette


def _apply_system_theme(app: QApplication, prefer_light: bool | None = None):
    prefer_light = _detect_system_light_mode() if prefer_light is None else prefer_light
    dark = prefer_light is not None and not prefer_light
    palette = _build_palette(dark=dark)
    try:
        app.setPalette(palette)
    except Exception:
        pass
    return prefer_light


def _resource_search_roots() -> list[Path]:
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        path = Path(meipass)
        roots.append(path)
        roots.append(path / "_internal")
    module_root = Path(__file__).resolve().parent
    roots.append(module_root)
    roots.append(module_root.parent)
    roots.append(module_root / "windows")
    roots.append(module_root / "_internal")
    roots.append(Path(sys.prefix) / "share" / "datalab" / "icons")
    roots.append(Path.cwd())
    return roots


def resolve_resource_path(relative: str | Path) -> Path | None:
    rel = Path(relative)
    seen: set[Path] = set()
    for root in _resource_search_roots():
        try:
            root = root.resolve()
        except Exception:
            continue
        if root in seen or not root.exists():
            continue
        seen.add(root)
        candidates = [
            root / rel,
            root / rel.name,
            root / rel / rel.name,
            root / rel.name / rel.name,
        ]
        for candidate in candidates:
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def _locate_icon_file() -> Path | None:
    for name in ICON_CANDIDATES:
        resolved = resolve_resource_path(name)
        if resolved and resolved.exists():
            return resolved
    for root in _resource_search_roots():
        try:
            root = root.resolve()
        except Exception:
            continue
        if not root.exists():
            continue
        try:
            pngs = sorted(root.glob("*.png"), key=lambda p: p.name.lower())
            for png in pngs:
                if png.is_file():
                    return png
        except OSError:
            continue
    return None


def _pil_to_qpixmap(image: Image.Image) -> QPixmap:
    if not PIL_AVAILABLE:
        raise RuntimeError("PIL not available")
    if getattr(image, "mode", "") not in ("RGBA", "BGRA"):
        working = image.convert("RGBA")
    else:
        working = image
    data = working.tobytes("raw", "RGBA")
    qimage = QImage(data, working.width, working.height, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimage)


def _is_running_inside_macos_app_bundle() -> bool:
    if sys.platform != "darwin":
        return False
    executable = Path(sys.executable).resolve()
    macos_dir = executable.parent
    contents_dir = macos_dir.parent
    app_dir = contents_dir.parent
    info_plist = contents_dir / "Info.plist"
    return (
        macos_dir.name == "MacOS"
        and contents_dir.name == "Contents"
        and app_dir.name.endswith(".app")
        and app_dir.is_dir()
        and contents_dir.is_dir()
        and macos_dir.is_dir()
        and info_plist.is_file()
    )


def should_set_runtime_app_icon() -> bool:
    if (
        sys.platform == "darwin"
        and getattr(sys, "frozen", False)
        and _is_running_inside_macos_app_bundle()
    ):
        return False
    return True


__all__ = [
    "ICON_CANDIDATES",
    "PIL_AVAILABLE",
    "_apply_system_theme",
    "_compute_default_pdf_dpi",
    "_detect_system_light_mode",
    "_detect_windows_light_mode",
    "_ensure_default_path_augmented",
    "_is_running_inside_macos_app_bundle",
    "_locate_icon_file",
    "_pil_to_qpixmap",
    "resolve_resource_path",
    "should_set_runtime_app_icon",
]
