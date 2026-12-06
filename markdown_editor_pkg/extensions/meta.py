"""Расширение для мета-данных документа (meta).

Позволяет задавать мета-данные в начале Markdown-файла:

    Title: My Document
    Author: John Doe
    Date: 2024-01-01

    Обычный Markdown-текст начинается здесь.

Мета-данные доступны через `md.Meta` после вызова `convert()`.

См. https://python-markdown.github.io/extensions/meta_data/
"""

from __future__ import annotations

from markdown.extensions.meta import MetaExtension as _BuiltInMeta


class MetaExtension(_BuiltInMeta):
    """Расширение для мета-данных документа.

    Позволяет задавать заголовок, автора, дату и другие метаданные
    в начале Markdown-файла. Доступны через `md.Meta` после рендеринга.
    """


def makeExtension(**kwargs):
    return MetaExtension(**kwargs)
