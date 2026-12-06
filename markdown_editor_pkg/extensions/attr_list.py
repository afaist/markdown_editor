"""Расширение для расширенных атрибутов элементов (attr_list).

Позволяет добавлять классы, ID и атрибуты к элементам Markdown:

    Этот текст { .class #id attr="value" }

    # Заголовок { .highlight }

    ![Изображение](img.png){ .rounded #logo }

    ```python { .code-block #example }
    print("hello")
    ```

См. https://python-markdown.github.io/extensions/attr_list/
"""

from __future__ import annotations

from markdown.extensions.attr_list import AttrListExtension as _BuiltInAttrList


class AttrListExtension(_BuiltInAttrList):
    """Расширение для добавления классов, ID и атрибутов к элементам Markdown.

    Синтаксис: `{ .class #id key="value" }` размещается сразу после элемента.
    """


def makeExtension(**kwargs):
    return AttrListExtension(**kwargs)
