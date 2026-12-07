"""Расширение для комментариев в Markdown.

Комментарии удаляются из текста и не попадают в HTML:

    Это видно в HTML.
    {# Это комментарий, его не будет в HTML #}
    Это тоже видно.

См. https://python-markdown.github.io/extensions/comments/
"""

from __future__ import annotations

import logging
import re

from markdown.extensions import Extension
from markdown.preprocessors import Preprocessor

logger = logging.getLogger(__name__)

COMMENT_PATTERN = re.compile(r"\{#.*?#\}", re.DOTALL | re.MULTILINE)


class CommentPreprocessor(Preprocessor):
    """Удаляет комментарии {# ... #} из Markdown-текста."""

    def run(self, lines: list[str]) -> list[str]:
        """Удалить строки с комментариями."""
        result = []
        for line in lines:
            line = COMMENT_PATTERN.sub("", line)
            result.append(line)
        return result


class CommentExtension(Extension):
    """Расширение для комментариев в Markdown."""

    def extendMarkdown(self, md) -> None:
        """Добавить препроцессор удаления комментариев."""
        md.preprocessors.register(
            CommentPreprocessor(md),
            "comment",
            0,  # самый высокий приоритет
        )


def makeExtension(**kwargs):
    return CommentExtension(**kwargs)
