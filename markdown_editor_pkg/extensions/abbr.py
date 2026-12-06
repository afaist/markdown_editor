"""Расширение для сокращений и аббревиатур (abbr).

Позволяет определять сокращения, которые оборачиваются в `<abbr>` с подсказкой:

    The HTML specification is maintained by the W3C.

    *[HTML]: Hyper Text Markup Language
    *[W3C]: World Wide Web Consortium

В тексте: `*[HTML]` будет преобразовано в `<abbr title="Hyper Text Markup Language">HTML</abbr>`.

См. https://python-markdown.github.io/extensions/abbreviations/
"""

from __future__ import annotations

from markdown.extensions.abbr import AbbrExtension as _BuiltInAbbr


class AbbrExtension(_BuiltInAbbr):
    """Расширение для сокращений и аббревиатур.

    Определяется в конце документа или после текста:

    *[ABC]: Расшифровка аббревиатуры

    В тексте: `ABC` будет обернуто в `<abbr title="Расшифровка аббревиатуры">ABC</abbr>`.
    """


def makeExtension(**kwargs):
    return AbbrExtension(**kwargs)
