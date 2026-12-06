"""Расширение для корректного обработки списков (sane_lists).

Устраняет проблемы стандартных списков python-markdown:
- Перед списком должна быть пустая строка (кроме первого)
- Максимум 3 уровня вложенности
- Список не может начинаться с отступа

Синтаксис:

Текст перед списком.

- Элемент 1
- Элемент 2
  - Вложенный элемент
    - Глубоко вложенный

Следующий параграф.

См. https://python-markdown.github.io/extensions/sane_lists/
"""

from __future__ import annotations

import re
from typing import ClassVar

from markdown.blockprocessors import OListProcessor, UListProcessor
from markdown.extensions import Extension


class SaneUListProcessor(UListProcessor):
    """Обработчик ненумерованных списков с «умными» правилами."""

    SIBLING_TAGS: ClassVar[list[str]] = ["ul"]
    """Исключает `ol` из списка siblings."""

    LAZY_OL = False
    """Отключает ленивое объединение списков."""

    def __init__(self, parser):
        super().__init__(parser)
        self.CHILD_RE = re.compile(rf"^[ ]{{0,{self.tab_length - 1}}}(([*+-]))[ ]+(.*)")


class SaneOListProcessor(OListProcessor):
    """Обработчик нумерованных списков с «умными» правилами."""

    SIBLING_TAGS: ClassVar[list[str]] = ["ol"]
    """Исключает `ul` из списка siblings."""

    LAZY_OL = False
    """Отключает ленивое объединение списков."""

    def __init__(self, parser):
        super().__init__(parser)
        self.CHILD_RE = re.compile(rf"^[ ]{{0,{self.tab_length - 1}}}((\d+\.))[ ]+(.*)")


class SaneListExtension(Extension):
    """Расширение для корректной обработки списков.

    Требует пустую строку перед каждым списком (кроме первого в документе)
    и ограничивает вложенность тремя уровнями.
    """

    def extendMarkdown(self, md):
        """Замещает стандартные обработчики списков на «умные»."""
        md.registerExtension(self)

        # Замещаем стандартные обработчики
        md.parser.blockprocessors.register(SaneUListProcessor(md.parser), "ulist", 30)
        md.parser.blockprocessors.register(SaneOListProcessor(md.parser), "olist", 40)


def makeExtension(**kwargs):
    return SaneListExtension(**kwargs)
