# markdown_editor_pkg — пакет Markdown Editor (PyQt6)
"""Пакет для Markdown редактора с поддержкой LaTeX."""

from __future__ import annotations

import os
import subprocess

__all__: list[str] = []


def _get_version() -> str:
    """Возвращает версию приложения.

    Приоритет:
    1. Переменная окружения MARKDOWN_EDITOR_VERSION (передаётся CI/сборкой)
    2. Git-тег (git describe --tags)
    3. Fallback (пустая строка — покажет «unknown»)
    """
    env_ver = os.environ.get("MARKDOWN_EDITOR_VERSION")
    if env_ver:
        return env_ver

    try:
        # Возвращает тег вида v1.3.4 (без .dev суффикса)
        result = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip().lstrip("v")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return ""


__version__: str = _get_version()
