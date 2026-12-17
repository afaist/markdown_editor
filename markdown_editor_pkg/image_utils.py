"""Утилиты для работы с изображениями в Markdown."""

from __future__ import annotations

import base64
import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from re import Match


def embed_images(html: str, file_dir: str) -> str:
    """Заменить src у <img> на data URI для корректного отображения.

    Используется при экспорте в PDF (временный HTML-файл не имеет доступа
    к относительным путям изображений).

    Args:
        html: HTML-строка с <img> тегами.
        file_dir: Директория markdown-файла для разрешения относительных путей.

    Returns:
        HTML-строка с встроенными изображениями как data URI.
    """

    def replace_img_src(match: Match) -> str:
        full_tag: str = match.group(0)
        src_match = re.search(r'src=["\']([^"\']*)["\']', full_tag)
        if not src_match:
            return full_tag

        src = src_match.group(1)
        # Пропускаем http(s), data:, и другие внешние URL
        if src.startswith(("http://", "https://", "data:", "mailto:")):
            return full_tag

        # Определяем MIME-тип по расширению
        ext = os.path.splitext(src)[1].lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".bmp": "image/bmp",
        }
        mime_type = mime_map.get(ext, "image/png")

        # Разрешаем путь относительно директории markdown-файла
        if not os.path.isabs(src):
            resolved = os.path.normpath(os.path.join(file_dir, src))
        else:
            resolved = src

        # Читаем файл и конвертируем в base64
        try:
            with open(resolved, "rb") as f:
                data = base64.b64encode(f.read()).decode("ascii")
            return full_tag.replace(src, f"data:{mime_type};base64,{data}", 1)
        except OSError:
            return full_tag

    return re.sub(r"<img[^>]+>", replace_img_src, html)
