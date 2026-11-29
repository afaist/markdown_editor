"""Load theme CSS/QSS from files in themes_data/."""

from __future__ import annotations

import logging
from importlib import resources

logger = logging.getLogger(__name__)


def _read_theme_file(package: str, filename: str) -> str:
    """Read a theme file from the themes_data package.

    Uses importlib.resources for reliable loading in both normal Python
    and PyInstaller frozen mode (AppImage).
    """
    try:
        pkg = resources.files(package)
        content = pkg.joinpath(filename).read_text(encoding="utf-8")
        return content
    except Exception:
        logger.warning("Failed to read theme file: %s/%s", package, filename)
        return ""


def load_preview_themes() -> dict[str, str]:
    """Load all preview CSS themes from files.

    Returns:
        Dictionary mapping theme names to their CSS content.
    """
    themes: dict[str, str] = {}
    package = "markdown_editor_pkg.themes_data"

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
        css = _read_theme_file(package, filename)
        if css:
            themes[theme_name] = css

    if not themes:
        logger.error("No preview themes loaded from %s", package)
    else:
        logger.info("Loaded %d preview themes: %s", len(themes), list(themes.keys()))

    return themes


def load_editor_themes() -> dict[str, str]:
    """Load all editor QSS themes from files.

    Returns:
        Dictionary mapping theme names to their QSS content.
    """
    themes: dict[str, str] = {}
    package = "markdown_editor_pkg.themes_data"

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
        qss = _read_theme_file(package, filename)
        if qss:
            themes[theme_name] = qss

    if not themes:
        logger.error("No editor themes loaded from %s", package)
    else:
        logger.info("Loaded %d editor themes: %s", len(themes), list(themes.keys()))

    return themes
