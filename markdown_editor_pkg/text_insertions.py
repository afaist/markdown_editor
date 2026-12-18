"""Вставки текста и форматирование: жирный, курсив, списки, ссылки, изображения."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, ClassVar

from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QFileDialog, QInputDialog

from markdown_editor_pkg.i18n import tr
from markdown_editor_pkg.resource_path import resource_path

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QTextEdit


class EditorCursor:
    """Прокси для QTextCursor, убирающий прямой доступ к QTextEdit.

    Предоставляет удобные методы для работы с QTextCursor, включая
    оборачивание выделения в префикс/суффикс.
    """

    def __init__(self, text_edit: QTextEdit) -> None:
        """Инициализация прокси курсора.

        Args:
            text_edit: Ссылка на QTextEdit.
        """
        self._edit = text_edit

    @property
    def edit(self) -> QTextEdit:
        return self._edit

    def text_cursor(self) -> QTextCursor:
        """Получить текущий QTextCursor."""
        return self._edit.textCursor()

    def set_text_cursor(self, cursor: QTextCursor) -> None:
        """Установить QTextCursor."""
        self._edit.setTextCursor(cursor)

    def selected_text(self) -> str:
        return self._edit.textCursor().selectedText()

    def full_text(self) -> str:
        return self._edit.toPlainText()

    def insert_text(self, text: str) -> None:
        cursor = self._edit.textCursor()
        cursor.insertText(text)
        self._edit.setTextCursor(cursor)

    def wrap_selection(self, prefix: str, suffix: str, placeholder: str = "") -> None:
        """Оборачивает выделение в prefix/suffix.

        Если выделения нет — вставляет placeholder, обернутый в prefix/suffix,
        и выделяет сам placeholder (без prefix/suffix).
        Если выделен весь документ — считается «пустым выделением».
        """
        cursor = self._edit.textCursor()
        selection = cursor.selectedText()
        full = self.full_text()

        if selection == full and selection:
            selection = ""

        if not selection:
            if not placeholder:
                placeholder = tr("text")
            cursor.insertText(f"{prefix}{placeholder}{suffix}")
            end_pos = cursor.position()
            start_pos = end_pos - len(placeholder) - len(prefix)
            cursor.setPosition(start_pos)
            cursor.setPosition(start_pos + len(placeholder), QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.insertText(f"{prefix}{selection}{suffix}")

        self._edit.setTextCursor(cursor)


class TextInsertions:
    """Методы вставки форматированного текста в QTextEdit.

    Поддерживает вставку: жирного, курсива, зачёркивания, кода, заголовков,
    списков, цитат, LaTeX, ссылок, изображений и других элементов.

    LaTeX-шаблоны пакетов загружаются из resources/text_insertion_templates.json.
    """

    _templates: ClassVar[dict] = {}

    @classmethod
    def _load_templates(cls) -> dict:
        """Загружает шаблоны из JSON-файла.

        Returns:
            Словарь с шаблонами LaTeX-пакетов.
        """
        if cls._templates:
            return cls._templates
        try:
            path = resource_path("resources/text_insertion_templates.json")
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            cls._templates = data.get("latex_packages", {})
        except (OSError, json.JSONDecodeError):
            cls._templates = {}
        return cls._templates

    def __init__(self, editor):
        """Инициализация обработчика вставок текста.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self.editor = editor
        self._templates = self._load_templates()

    def _cursor(self) -> EditorCursor:
        return EditorCursor(self.editor.editor)

    def _notify(self) -> None:
        self.editor.update_preview()

    # ─── Вставка текста ─────────────────────────────────────────────────

    def insert_text(self, text: str) -> None:
        """Вставка текста в текущую позицию курсора."""
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        if "$" in text and text.count("$") == 1:
            cursor.insertText(text)
        else:
            cursor.insertText(text + selection)
        c.set_text_cursor(cursor)
        self._notify()

    # ─── Стили (wrap) ───────────────────────────────────────────────────

    def insert_bold(self) -> None:
        """Вставить выделение жирным: **текст**."""
        self._cursor().wrap_selection("**", "**", tr("text"))
        self._notify()

    def insert_italic(self) -> None:
        """Вставить курсив: *текст*."""
        self._cursor().wrap_selection("*", "*", tr("text"))
        self._notify()

    def insert_strikethrough(self) -> None:
        self._cursor().wrap_selection("~~", "~~", tr("text"))
        self._notify()

    def insert_inline_code(self) -> None:
        self._cursor().wrap_selection("`", "`", tr("code"))
        self._notify()

    # ─── Заголовки ──────────────────────────────────────────────────────

    def insert_heading(self, level: int) -> None:
        """Вставить заголовок Markdown уровня 1–7.

        Args:
            level: Уровень заголовка (1–7).
        """
        if not 1 <= level <= 7:
            return
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        full_text = c.full_text()
        # Если файл не пустой — добавляем пустую строку перед заголовком
        if full_text.strip() and not full_text.endswith("\n\n"):
            cursor.insertText("\n")
        hashes = "#" * level
        if selection:
            cursor.insertText(f"{hashes} {selection}")
        else:
            cursor.insertText(f"{hashes} ")
        c.set_text_cursor(cursor)
        self._notify()

    def insert_main_heading(self) -> None:
        """Вставить главный заголовок с классом: # Text {.main-title}."""
        c = self._cursor()
        cursor = c.text_cursor()
        full_text = c.full_text()
        # Если файл не пустой — добавляем пустую строку перед заголовком
        if full_text.strip() and not full_text.endswith("\n\n"):
            cursor.insertText("\n")
        cursor.insertText("# Text {.main-title}")
        # Выделяем "Text" для быстрого редактирования
        full = "# Text {.main-title}"
        start_pos = cursor.position() - len(full) + len("# ")
        end_pos = start_pos + len("Text")
        cursor.setPosition(start_pos)
        cursor.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_heading_by_level(self, level: int) -> None:
        """Вставка заголовка уровня level (1–6) — вызывается из комбобокса."""
        self.insert_heading(level)

    # ─── Списки ─────────────────────────────────────────────────────────

    def _insert_list(
        self,
        prefix: str,
        suffix: str = "",
        placeholder_key: str = "list item",
        numbered: bool = False,
    ) -> None:
        """Вставить список (маркированный, нумерованный или task-list).

        Args:
            prefix: Префикс элемента (например "- ", "1. ", "- [ ] ").
            suffix: Суффикс после элемента (например " ").
            placeholder_key: Ключ перевода для placeholder.
            numbered: True для нумерованного списка (автонумерация).
        """
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        full = c.full_text()

        if selection == full and selection:
            selection = ""

        if not selection:
            if full.strip() and not full.endswith("\n\n"):
                cursor.insertText("\n")
            placeholder = tr(placeholder_key)
            if numbered:
                text_to_insert = f"1. {placeholder}"
            else:
                text_to_insert = f"{prefix}{placeholder}{suffix}"
            cursor.insertText(text_to_insert)
            end_pos = cursor.position()
            start_pos = end_pos - len(placeholder)
            cursor.setPosition(start_pos)
            cursor.movePosition(
                QTextCursor.MoveOperation.Right,
                QTextCursor.MoveMode.KeepAnchor,
                len(placeholder),
            )
        else:
            lines = [line for line in selection.split("\n") if line.strip()]
            if numbered:
                list_items = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))
            else:
                list_items = "\n".join(f"{prefix}{line}{suffix}" for line in lines)
            cursor.insertText(list_items)

        c.set_text_cursor(cursor)
        self._notify()

    def insert_unordered_list(self) -> None:
        """Вставить маркированный список (- элемент) или применить к выделению."""
        self._insert_list("- ", suffix=" ")

    def insert_ordered_list(self) -> None:
        """Вставить нумерованный список (1. элемент) или применить к выделению."""
        self._insert_list("", suffix=" ", numbered=True)

    def insert_task_list(self) -> None:
        """Вставить список задач (- [ ] task) или применить к выделению."""
        self._insert_list("- [ ] ", placeholder_key="task")

    # ─── Цитата ─────────────────────────────────────────────────────────

    def insert_blockquote(self) -> None:
        """Вставить цитату (> ) или применить к выделению."""
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        if selection:
            lines = selection.split("\n")
            quoted = "\n".join(f"> {line}" for line in lines)
            cursor.insertText(quoted)
        else:
            cursor.insertText("> ")
        c.set_text_cursor(cursor)
        self._notify()

    # ─── Код (block) ────────────────────────────────────────────────────

    def insert_code_block(self, language: str = "") -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        lang = language if language else ""
        if lang:
            template = f"```{lang}\n\n```"
        else:
            template = "```\n\n```"
        cursor.insertText(template)
        cursor.movePosition(QTextCursor.MoveOperation.Left, n=4)
        c.set_text_cursor(cursor)
        self._notify()

    # ─── LaTeX ──────────────────────────────────────────────────────────

    def insert_inline_latex(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        full = c.full_text()

        if selection == full and selection:
            selection = ""

        if not selection:
            cursor.insertText("$$")
            cursor.movePosition(QTextCursor.MoveOperation.Left)
        else:
            cursor.removeSelectedText()
            cursor.insertText("$")
            cursor.insertText(selection)
            cursor.insertText("$")

        c.set_text_cursor(cursor)
        self._notify()

    def insert_block_latex(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()

        if not selection:
            cursor.insertText("\n$$\n\n$$")
            cursor.movePosition(QTextCursor.MoveOperation.Left, n=3)
        else:
            cursor.removeSelectedText()
            cursor.insertText("\n$$\n")
            cursor.insertText(selection)
            cursor.insertText("\n$$")
            cursor.movePosition(QTextCursor.MoveOperation.Left, n=2)

        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_fraction(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\\frac{}{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left, n=3)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_sqrt(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\\sqrt{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_superscript(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("^{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_subscript(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("_{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_sum(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\\sum_{}^{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left, n=4)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_integral(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\\int_{}^{}")
        cursor.movePosition(QTextCursor.MoveOperation.Left, n=4)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_latex_matrix(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\\begin{matrix}\n\t& \n\t& \n\\end{matrix}")
        cursor.movePosition(QTextCursor.MoveOperation.StartOfLine, n=2)
        cursor.movePosition(QTextCursor.MoveOperation.Right, n=2)
        c.set_text_cursor(cursor)
        self._notify()

    # ─── LaTeX Packages ─────────────────────────────────────────────────

    def _insert_block_latex_template(self, template: str, cursor_pos_offset: int = 0) -> None:
        """Вставляет шаблон в блочный LaTeX и перемещает курсор.

        Args:
            template: Шаблон для вставки (без $$).
            cursor_pos_offset: Смещение курсора от конца вставки (отрицательное).
        """
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()
        if full.strip() and not full.endswith("\n\n"):
            cursor.insertText("\n")
        cursor.insertText(f"\n$$\n{template}\n$$")
        if cursor_pos_offset:
            cursor.movePosition(QTextCursor.MoveOperation.StartOfLine, n=cursor_pos_offset)
        c.set_text_cursor(cursor)
        self._notify()

    def _insert_latex_package(self, key: str) -> None:
        """Вставляет шаблон LaTeX-пакета из JSON.

        Args:
            key: Ключ шаблона (например "ams", "mhchem", "bbox").
        """
        pkg = self._templates.get(key)
        if pkg is None:
            return
        template = pkg["template"].replace("\\n", "\n")
        cursor_offset = pkg.get("cursor_offset", 0)
        self._insert_block_latex_template(template, cursor_pos_offset=cursor_offset)

    # ── Обёртки для обратной совместимости ──────────────────────────────

    def insert_latex_package_ams(self) -> None:
        """Вставляет пример ams пакета (align, boxed)."""
        self._insert_latex_package("ams")

    def insert_latex_package_color(self) -> None:
        """Вставляет пример color пакета (textcolor, fcolorbox)."""
        self._insert_latex_package("color")

    def insert_latex_package_cancel(self) -> None:
        """Вставляет пример cancel пакета (cancel, bcancel, cancelto)."""
        self._insert_latex_package("cancel")

    def insert_latex_package_physics(self) -> None:
        """Вставляет пример physics пакета (dv, pdv, grad, div, curl)."""
        self._insert_latex_package("physics")

    def insert_latex_package_mhchem(self) -> None:
        """Вставляет пример mhchem пакета (chemical formulas)."""
        self._insert_latex_package("mhchem")

    def insert_latex_package_mhchem_redox(self) -> None:
        """Вставляет примеры redox реакций (окислительно-восстановительные)."""
        self._insert_latex_package("mhchem_redox")

    def insert_latex_package_mhchem_organic(self) -> None:
        """Вставляет примеры органических реакций."""
        self._insert_latex_package("mhchem_organic")

    def insert_latex_package_mhchem_ions(self) -> None:
        """Вставляет примеры ионных уравнений."""
        self._insert_latex_package("mhchem_ions")

    def insert_latex_package_bbox(self) -> None:
        """Вставляет пример bbox пакета (CSS-styled boxes)."""
        self._insert_latex_package("bbox")

    def insert_latex_package_mathtools(self) -> None:
        """Вставляет пример mathtools пакета (xrightarrow, colon, matrices)."""
        self._insert_latex_package("mathtools")

    def insert_latex_package_upgreek_boldsymbol(self) -> None:
        """Вставляет пример upgreek и boldsymbol пакетов (типографика)."""
        self._insert_latex_package("upgreek_boldsymbol")

    def insert_latex_package_enclose(self) -> None:
        """Вставляет пример enclose пакета (geometric outlines)."""
        self._insert_latex_package("enclose")

    # ─── Ссылки и изображения ───────────────────────────────────────────

    def insert_link(self) -> None:
        """Вставить ссылку через диалог ввода URL и текста."""
        url, ok1 = QInputDialog.getText(self.editor, tr("Insert Link"), tr("URL:"))
        if ok1 and url:
            text, ok2 = QInputDialog.getText(self.editor, tr("Insert Link"), tr("Link text:"))
            if ok2:
                c = self._cursor()
                cursor = c.text_cursor()
                cursor.insertText(f"[{text or url}]({url})")
                c.set_text_cursor(cursor)
                self._notify()

    def insert_image(self) -> None:
        """Вставить изображение через диалог выбора файла."""
        filepath, _ = QFileDialog.getOpenFileName(
            self.editor,
            tr("Insert Image"),
            "",
            "Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp);;All files (*)",
        )
        if filepath:
            display_path = filepath.replace("\\", "/")
            c = self._cursor()
            cursor = c.text_cursor()
            cursor.insertText(f"![{tr('image')}]({display_path})")
            c.set_text_cursor(cursor)
            self._notify()

    # ─── Дополнительные вставки ─────────────────────���───────────────────

    def insert_horizontal_rule(self) -> None:
        """Вставить горизонтальную линию (---)."""
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText("\n---\n")
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_table(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        table = (
            f"| {tr('Column 1')} | {tr('Column 2')} | {tr('Column 3')} |\n"
            f"|-----------|-----------|----------|\n"
            f"| {tr('Data')}    | {tr('Data')}    | {tr('Data')}   |\n"
            f"| {tr('Data')}    | {tr('Data')}    | {tr('Data')}   |"
        )
        cursor.insertText(table)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_html_comment(self) -> None:
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        if not selection:
            selection = tr("comment")
        cursor.insertText(f"<!-- {selection} -->")
        c.set_text_cursor(cursor)
        self._notify()

    def insert_callout(self, callout_type: str) -> None:
        """Вставляет GitHub-выноску указанного типа.

        Args:
            callout_type: Тип callout — "NOTE", "TIP", "IMPORTANT",
                "WARNING", "CAUTION".
        """
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        # Вставляем шаблон без завершающего \n, чтобы cursor.position()
        # указывал ровно в конце placeholder
        template = f"> [!{callout_type}]\n> "
        cursor.insertText(template)
        placeholder = tr("text")
        cursor.insertText(placeholder)
        cursor.insertText("\n")

        # Выделяем placeholder для быстрого редактирования
        end_pos = cursor.position() - 1  # перед \n
        start_pos = end_pos - len(placeholder)
        cursor.setPosition(start_pos)
        cursor.setPosition(start_pos + len(placeholder), QTextCursor.MoveMode.KeepAnchor)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_comment(self) -> None:
        """Вставляет Markdown-комментарий {# ... #}.

        Если есть выделение — оборачивает его в комментарий.
        Если выделения нет — вставляет пустой комментарий и выделяет placeholder.
        """
        c = self._cursor()
        cursor = c.text_cursor()
        selection = cursor.selectedText()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        if selection:
            cursor.insertText(f"\n{{# {selection} #}}\n")
        else:
            placeholder = tr("comment")
            cursor.insertText(f"\n{{# {placeholder} #}}\n")
            # Выделяем только placeholder: {# comment #} → comment
            # Строка: \n{# comment #}\n, cursor в конце. 4 = " #}}\n"
            start_pos = cursor.position() - len(placeholder) - 4
            cursor.setPosition(start_pos)
            cursor.setPosition(start_pos + len(placeholder), QTextCursor.MoveMode.KeepAnchor)

        c.set_text_cursor(cursor)
        self._notify()

    def insert_toc(self) -> None:
        """Вставляет [TOC] для генерации оглавления."""
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        cursor.insertText("\n[TOC]\n")
        c.set_text_cursor(cursor)
        self._notify()

    def insert_meta(self) -> None:
        """Вставляет блок метаданных в начало текста.

        Мета-данные (Title, Author и т.д.) вставляются в начало документа.
        Если метаданные уже есть — вставляет после существующего блока.
        """
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        # Находим позицию вставки (конец блока мета-данных или начало файла)
        insert_pos = 0
        lines = full.split("\n")
        meta_end_line = 0
        for i, line in enumerate(lines):
            if re.match(r"^[A-Za-z][A-Za-z0-9_ ]*\s*:", line):
                meta_end_line = i + 1
            else:
                if meta_end_line > 0:
                    break

        if meta_end_line > 0:
            # Вычисляем позицию после последней строки мета-данных
            insert_pos = sum(len(line) + 1 for line in lines[:meta_end_line])
            prefix = "\n"
        else:
            insert_pos = 0
            prefix = ""

        # Перемещаем курсор в позицию вставки
        cursor.setPosition(insert_pos)

        # Вставляем блок метаданных с placeholder
        meta_block = "Title: {title}\nAuthor: {author}\nLanguage: {language}\n"
        cursor.insertText(f"{prefix}{meta_block}")

        # Выделяем первое поле {title}
        title_start = insert_pos + len(prefix) + len("Title: ")
        title_end = title_start + len("{title}")
        cursor.setPosition(title_start)
        cursor.setPosition(title_end, QTextCursor.MoveMode.KeepAnchor)

        c.set_text_cursor(cursor)
        self._notify()

    # ─── Markdown Extensions ──────────────────────────────────────────────

    def insert_highlight(self) -> None:
        """Вставить выделение: ==текст==."""
        self._cursor().wrap_selection("==", "==", tr("text"))
        self._notify()

    def insert_abbr(self) -> None:
        """Вставить определение сокращения: *[ABC]: Full text."""
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        placeholder = tr("abbreviation")
        cursor.insertText(f"\n*[ABC]: {placeholder}\n")
        # Выделяем только placeholder: *[ABC]: abbreviation → abbreviation
        start_pos = cursor.position() - len(placeholder) - 1  # - "\n"
        cursor.setPosition(start_pos)
        cursor.setPosition(start_pos + len(placeholder), QTextCursor.MoveMode.KeepAnchor)
        c.set_text_cursor(cursor)
        self._notify()

    def insert_attr_list(self) -> None:
        """Вставить атрибуты элемента: { .class #id }."""
        self._cursor().wrap_selection("{ ", " }", tr("class"))
        self._notify()

    def insert_subscript(self) -> None:
        """Вставить нижний индекс: H~2~O."""
        self._cursor().wrap_selection("~", "~", tr("text"))
        self._notify()

    def insert_superscript(self) -> None:
        """Вставить верхний индекс: X^2^."""
        self._cursor().wrap_selection("^", "^", tr("text"))
        self._notify()

    def insert_definition_list(self) -> None:
        """Вставить список определений (definition list)."""
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        template = "Term 1\n: Definition 1\n\nTerm 2\n: Definition 2\n"
        cursor.insertText(template)
        # Выделяем первый термин
        start_pos = cursor.position() - len(template)
        cursor.setPosition(start_pos)
        cursor.setPosition(start_pos + len("Term 1"), QTextCursor.MoveMode.KeepAnchor)
        self._notify()

    def insert_footnote(self) -> None:
        """Вставить сноску: [^1] и [^1]: text."""
        c = self._cursor()
        cursor = c.text_cursor()
        full = c.full_text()

        if full.strip() and not full.endswith("\n"):
            cursor.insertText("\n")

        placeholder = tr("footnote text")
        cursor.insertText(f"[^{tr('num')}]{placeholder}")
        cursor.insertText(f"\n\n[^{tr('num')}]: {placeholder}")
        c.set_text_cursor(cursor)
        self._notify()

    # ─── Emoji ────────────────────────────────────────────────────────────

    def insert_emoji(self, emoji: str) -> None:
        """Вставить emoji в текущую позицию курсора.

        Args:
            emoji: Символ emoji для вставки.
        """
        c = self._cursor()
        cursor = c.text_cursor()
        cursor.insertText(emoji)
        c.set_text_cursor(cursor)
        self._notify()
