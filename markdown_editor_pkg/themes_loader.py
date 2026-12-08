"""Load theme CSS/QSS from files in themes_data/."""

from __future__ import annotations

import logging
import os
import sys

logger = logging.getLogger(__name__)


def _get_themes_data_dir() -> str:
    """Get the themes_data directory path, working in both dev and frozen mode."""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            # onefile: extracted temp directory
            base = sys._MEIPASS
        else:
            # onedir (PyInstaller / AppImage):
            # files are in _internal/ subdirectory (PyInstaller COLLECT)
            base = os.path.dirname(sys.executable)
            internal = os.path.join(base, "_internal")
            if os.path.isdir(internal):
                base = internal
        return os.path.join(base, "markdown_editor_pkg", "themes_data")
    # Development mode
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "themes_data")


def _read_theme_file(filename: str) -> str:
    """Read a theme file from themes_data/.

    Args:
        filename: Name of the file in themes_data/.

    Returns:
        File content as string, or empty string on failure.
    """
    themes_dir = _get_themes_data_dir()
    filepath = os.path.join(themes_dir, filename)
    try:
        with open(filepath, encoding="utf-8") as f:
            return f.read()
    except Exception:
        logger.warning("Failed to read theme file: %s", filename)
        return ""


def load_preview_themes() -> dict[str, str]:
    """Load all preview CSS themes from files.

    Returns:
        Dictionary mapping theme names to their CSS content.
    """
    themes: dict[str, str] = {}
    mapping = [
        ("light", "preview_light.css"),
        ("dark", "preview_dark.css"),
        ("contrast", "preview_contrast.css"),
        ("monokai", "preview_monokai.css"),
        ("dracula", "preview_dracula.css"),
        ("one-dark", "preview_one_dark.css"),
        ("github-dark", "preview_github_dark.css"),
        ("solarized-dark", "preview_solarized_dark.css"),
    ]

    for theme_name, filename in mapping:
        css = _read_theme_file(filename)
        if css:
            themes[theme_name] = css

    if not themes:
        logger.error("No preview themes loaded from themes_data/")
    else:
        logger.info("Loaded %d preview themes: %s", len(themes), list(themes.keys()))

    return themes


def load_editor_themes() -> dict[str, str]:
    """Load all editor QSS themes from files.

    Returns:
        Dictionary mapping theme names to their QSS content.
    """
    themes: dict[str, str] = {}
    mapping = [
        ("light", "editor_light.qss"),
        ("dark", "editor_dark.qss"),
        ("contrast", "editor_contrast.qss"),
        ("monokai", "editor_monokai.qss"),
        ("dracula", "editor_dracula.qss"),
        ("one-dark", "editor_one_dark.qss"),
        ("github-dark", "editor_github_dark.qss"),
        ("solarized-dark", "editor_solarized_dark.qss"),
    ]

    for theme_name, filename in mapping:
        qss = _read_theme_file(filename)
        if qss:
            themes[theme_name] = qss

    if not themes:
        logger.error("No editor themes loaded from themes_data/")
    else:
        logger.info("Loaded %d editor themes: %s", len(themes), list(themes.keys()))

    return themes
