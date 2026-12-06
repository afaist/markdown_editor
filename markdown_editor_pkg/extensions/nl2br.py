"""Расширение для автоматической вставки переносов строк (nl2br).

Каждый одиночный символ новой строки в тексте преобразуется в <br>.
Для создания нового параграфа требуется пустая строка.

Синтаксис:
    Текст с одиночным переносом строки.
    И продолжение той же строки.

    Новый параграф начинается с пустой строки.

См. https://python-markdown.github.io/extensions/nl2br/
"""

from __future__ import annotations

from markdown.extensions.nl2br import Nl2BrExtension as _BuiltInNl2Br


class Nl2BrExtension(_BuiltInNl2Br):
    """Расширение для вставки <br> при одиночных переносах строк."""


def makeExtension(**kwargs):
    return Nl2BrExtension(**kwargs)
