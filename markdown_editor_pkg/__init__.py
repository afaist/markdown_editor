# markdown_editor_pkg — пакет Markdown Editor (PyQt6)
"""Пакет для Markdown редактора с поддержкой LaTeX."""

from __future__ import annotations

import os

__all__: list[str] = []

__version__ = os.environ.get(
    "MARKDOWN_EDITOR_VERSION",
    "1.3.3",
)
