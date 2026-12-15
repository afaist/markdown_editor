"""Spell checker for Markdown — Russian + English, skipping code blocks.

Uses ``pyspellchecker`` to check plain text while ignoring:
- Fenced code blocks (```)
- Inline code (backticks)
- Code spans inside HTML <code> tags
- LaTeX formulas (inline `$...$` and block `$$...$$`)

Misspelled words are highlighted in the editor with red wavy underlines
via QTextCursor — the Qt-native way to highlight text in a
``QTextDocument`` without affecting undo/redo history.

Supports:
- On-demand checking (selection or entire document) when spell check is OFF
- Custom dictionary (words to always skip) persisted to ~/.markdown_editor_custom_dict.json
- Click on misspelled word → suggestions + "Add to dictionary"
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QPoint, Qt, QTimer
from PyQt6.QtGui import (
    QKeySequence,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

from markdown_editor_pkg.custom_dictionary import CustomDictionary
from markdown_editor_pkg.i18n import tr

logger = logging.getLogger(__name__)

# Максимальное количество слов для проверки (защита от зависаний)
_MAX_SPELL_CHECK_WORDS = 2000


# ─── Patterns для удаления кодовых блоков и LaTeX ──────────────────────────

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_HTML_CODE_RE = re.compile(r"<code[^>]*>[\s\S]*?</code>", re.IGNORECASE)
_LATEX_BLOCK_RE = re.compile(r"[$][$].*?[$][$]", re.DOTALL)
_LATEX_INLINE_RE = re.compile(r"(?<![$])[$][^$]*[$](?![/$])", re.DOTALL)
_LATEX_ENV_RE = re.compile(r"\\begin\{[^}]+\}[\s\S]*?\\end\{[^}]+\}", re.MULTILINE)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[A-Za-z\u0400-\u04FF\u0500-\u052F]+", re.UNICODE)


def _strip_code(text: str) -> str:
    """Удаляет из Markdown-текста все кодовые блоки и LaTeX, оставляя пробелы.

    Порядок важен: сначала блочные формулы $$...$$, потом inline $...$,
    чтобы inline-regex не совпадал с первым $ внутри $$ блока.
    """
    text = _FENCED_CODE_RE.sub(" ", text)
    text = _INLINE_CODE_RE.sub(" ", text)
    text = _HTML_CODE_RE.sub(" ", text)
    # Сначала блочные формулы (двойной $)
    text = _LATEX_BLOCK_RE.sub(" ", text)
    # Потом inline формулы (одинарный $) — после замены блоков они корректны
    text = _LATEX_INLINE_RE.sub(" ", text)
    text = _LATEX_ENV_RE.sub(" ", text)
    return text


def _strip_markup_keep_text(text: str) -> str:
    """Удаляет markdown-разметку, оставляя читаемый текст."""
    text = _IMAGE_RE.sub(r"\1", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _HTML_TAG_RE.sub(" ", text)
    return text


class _SpellHighlighter:
    """Подсветка неправильно написанных слов через QTextCursor.

    QSyntaxHighlighter не работает с QPlainTextEdit в PyQt6,
    поэтому используем QTextCursor напрямую для применения форматирования.

    Хранит список ранее подсвеченных слов, чтобы корректно снимать
    подчёркивание при изменении текста.
    """

    def __init__(self, document: QTextDocument, handler: SpellCheckerHandler) -> None:
        """Инициализация подсветчика.

        Args:
            document: QTextDocument, к которому привязан подсветчик.
            handler: Ссылка на SpellCheckerHandler для доступа к словарям.
        """
        self._document = document
        self._handler = handler
        self._format = QTextCharFormat()
        self._format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self._format.setForeground(
            QApplication.palette().color(QApplication.palette().ColorRole.Dark)
        )
        # Список ранее подсвеченных слов: (start_pos, end_pos, word)
        self._highlighted: list[tuple[int, int, str]] = []

    def rehighlight(self) -> None:
        """Пересчитывает подсветку для всего документа."""
        if not self._handler._enabled:
            return
        if self._handler._spell_en is None or self._handler._spell_ru is None:
            return

        # Блокируем сигналы редактора на время перерисовки, чтобы
        # mergeCharFormat() не вызывал textChanged → preview_timer → рекурсию
        editor_widget = self._handler.editor.editor  # type: ignore[attr-defined]
        if editor_widget is not None:
            editor_widget.blockSignals(True)

        try:
            # Собираем новые подсвеченные слова
            new_highlighted: list[tuple[int, int, str]] = []
            block = self._document.firstBlock()
            while block.isValid():
                self._highlight_block(block, new_highlighted)
                block = block.next()

            # Снимаем подчёркивание с ранее подсвеченных слов, которых больше нет
            self._remove_old_highlights(new_highlighted)

            # Применяем подчёркивание к новым словам
            self._apply_highlights(new_highlighted)

            self._highlighted = new_highlighted
        finally:
            if editor_widget is not None:
                editor_widget.blockSignals(False)

    def _remove_old_highlights(self, keep: list[tuple[int, int, str]]) -> None:
        """Снимает spell-check underline с ранее подсвеченных слов, которых нет в keep."""
        keep_set = {(s, e) for s, e, _ in keep}
        for start, end, _ in self._highlighted:
            if (start, end) not in keep_set:
                cursor = QTextCursor(self._document)
                cursor.setPosition(start)
                cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                # Убираем underline, сохраняя остальные стили
                fmt = cursor.charFormat()
                fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.NoUnderline)
                cursor.mergeCharFormat(fmt)

    def _apply_highlights(self, highlighted: list[tuple[int, int, str]]) -> None:
        """Применяет spell-check underline к словам."""
        for start, end, _ in highlighted:
            cursor = QTextCursor(self._document)
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(self._format)

    def clear(self) -> None:
        """Снимает spell-check underline со всех слов (не трогая другие стили)."""
        for start, end, _ in self._highlighted:
            cursor = QTextCursor(self._document)
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            fmt = cursor.charFormat()
            fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.NoUnderline)
            cursor.mergeCharFormat(fmt)
        self._highlighted.clear()

    def _extract_latex_block_regions(self) -> list[tuple[int, int]]:
        """Возвращает список регионов (start, end) многострочных $$...$$ блоков.

        Возвращает пустой список, если нет многострочных блоков.
        """
        doc = self._document
        full_text = doc.toPlainText()
        if not full_text:
            return []

        regions: list[tuple[int, int]] = []
        for m in _LATEX_BLOCK_RE.finditer(full_text):
            # Проверяем, что начало и конец на разных строках
            start_line = doc.findBlock(m.start()).blockNumber()
            end_line = doc.findBlock(m.end() - 2).blockNumber()
            if start_line != end_line:
                regions.append((m.start(), m.end()))
        return regions

    def _highlight_block(self, block, highlighted: list) -> None:
        """Собирает список неправильно написанных слов в блоке.

        Args:
            block: QTextBlock для подсветки.
            highlighted: Список для добавления (start, end, word).
        """
        text = block.text()
        if not text:
            return

        # Получаем регионы многострочных $$...$$ блоков из полного текста
        latex_regions = self._extract_latex_block_regions()

        # Очищаем код и разметку
        cleaned = _strip_code(text)
        cleaned = _strip_markup_keep_text(cleaned)

        # Извлекаем слова
        spans = _extract_word_spans(cleaned)
        if not spans:
            return

        # Защита от зависаний
        if len(spans) > _MAX_SPELL_CHECK_WORDS:
            return

        block_pos = block.position()

        # Разделяем слова по языкам, пропуская слова внутри многострочных LaTeX блоков
        en_words: list[str] = []
        ru_words: list[str] = []
        en_starts: list[int] = []
        ru_starts: list[int] = []
        for start, _end, word in spans:
            abs_pos = block_pos + start
            # Проверяем, не попадает ли слово в регион многострочного $$...$$
            in_latex_block = any(s <= abs_pos < e for s, e in latex_regions)
            if in_latex_block:
                continue
            lang = self._handler._detect_language(word)
            if lang == "ru":
                ru_words.append(word)
                ru_starts.append(start)
            else:
                en_words.append(word)
                en_starts.append(start)

        # Находим ошибки
        misspelled_starts: set[int] = set()
        misspelled_en = self._handler._spell_en.unknown(en_words)
        for w, s in zip(en_words, en_starts):
            if w in misspelled_en:
                misspelled_starts.add(s)
        misspelled_ru = self._handler._spell_ru.unknown(ru_words)
        for w, s in zip(ru_words, ru_starts):
            if w in misspelled_ru:
                misspelled_starts.add(s)

        # Собираем подсвеченные слова
        for start, _end, word in spans:
            abs_pos = block_pos + start
            in_latex_block = any(s <= abs_pos < e for s, e in latex_regions)
            if in_latex_block:
                continue
            if start in misspelled_starts:
                highlighted.append((block_pos + start, block_pos + start + len(word), word))


def _extract_word_spans(text: str) -> list[tuple[int, int, str]]:
    """Возвращает список кортежей (start, end, word)."""
    spans: list[tuple[int, int, str]] = []
    for match in _WORD_RE.finditer(text):
        word = match.group(0)
        if len(word) < 3:
            continue
        if word.isupper():
            continue
        spans.append((match.start(), match.end(), word))
    return spans


class SpellCheckerHandler(QObject):
    """Обработчик проверки орфографии в Markdown-редакторе.

    Проверяет русский и английский текст, игнорируя кодовые блоки.
    Подсвечивает неправильно написанные слова красной волнистой линией.

    По умолчанию проверка орфографии ВЫКЛЮЧЕНА.
    Состояние сохраняется в настройках.
    """

    def __init__(self, editor: object) -> None:
        """Инициализация обработчика орфографии.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        super().__init__(editor)  # type: ignore[arg-type]
        self.editor: MarkdownEditorPyQt = editor  # type: ignore[assignment]
        self._enabled = False
        self._highlighter: _SpellHighlighter | None = None
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check_spelling)
        self._load_dictionaries()
        self._custom_dict = CustomDictionary()
        self._load_custom_dictionary()

    def _load_dictionaries(self) -> None:
        """Загружает словари для русского и английского языков."""
        try:
            from spellchecker import SpellChecker

            self._spell_en = SpellChecker(language="en")
            self._spell_ru = SpellChecker(language="ru")
            logger.info("Spell checker dictionaries loaded (en, ru)")
        except ImportError:
            logger.warning("pyspellchecker not installed; spell checking disabled")
            self._spell_en = None  # type: ignore[assignment]
            self._spell_ru = None  # type: ignore[assignment]
        except Exception:
            logger.warning("Failed to load spell checker dictionaries", exc_info=True)
            self._spell_en = None  # type: ignore[assignment]
            self._spell_ru = None  # type: ignore[assignment]

    def _load_custom_dictionary(self) -> None:
        """Загружает пользовательский словарь из файла."""
        try:
            custom_words = self._custom_dict.get_all()
            # Добавляем слова в словари pyspellchecker
            if self._spell_en is not None:
                self._spell_en.word_frequency.load_words(custom_words)
            if self._spell_ru is not None:
                self._spell_ru.word_frequency.load_words(custom_words)
            logger.info("Loaded %d words from custom dictionary", len(custom_words))
        except Exception:
            logger.warning("Failed to load custom dictionary", exc_info=True)

    def _add_to_custom_dict(self, word: str) -> None:
        """Добавляет слово в пользовательский словарь.

        Args:
            word: Слово для добавления.
        """
        self._custom_dict.add(word)
        # Обновляем словари pyspellchecker
        if self._spell_en is not None:
            self._spell_en.word_frequency.load_words([word.lower()])
        if self._spell_ru is not None:
            self._spell_ru.word_frequency.load_words([word.lower()])
        # Пересчитываем подсветку
        self._check_spelling()

    def connect_signals(self) -> None:
        """Подключает сигналы редактора для автоматической проверки.

        Вызывается после инициализации UI, когда editor.editor уже существует.
        """
        try:
            editor_widget = self.editor.editor  # type: ignore[attr-defined]
            if editor_widget is not None and hasattr(editor_widget, "textChanged"):
                editor_widget.textChanged.connect(self._on_text_changed)

            # Создаём QSyntaxHighlighter для подсветки
            doc = editor_widget.document() if editor_widget is not None else None
            if doc is not None:
                self._highlighter = _SpellHighlighter(doc, self)

            # Подключаем контекстное меню и горячую клавишу
            self._setup_context_menu()
            self._setup_hotkeys()

            # Загружаем состояние из настроек
            self._load_state()
        except Exception:
            logger.warning("Failed to connect spell check signals", exc_info=True)

    def _load_state(self) -> None:
        """Загружает состояние проверки орфографии из настроек."""
        try:
            from markdown_editor_pkg.settings import Settings

            settings = Settings()
            enabled = settings.get("spell_check_enabled", False)
            if enabled:
                self.enable()
            else:
                self.disable()
        except Exception:
            logger.warning("Failed to load spell check state", exc_info=True)

    def _save_state(self) -> None:
        """Сохраняет состояние проверки орфографии в настройки."""
        try:
            from markdown_editor_pkg.settings import Settings

            settings = Settings()
            settings.set("spell_check_enabled", self._enabled)
        except Exception:
            logger.warning("Failed to save spell check state", exc_info=True)

    def _on_text_changed(self) -> None:
        """Запускает отложенную проверку орфографии при изменении текста."""
        if not self._enabled:
            return
        self._timer.start(800)

    def _check_spelling(self) -> None:
        """Запускает пересчёт подсветки через QSyntaxHighlighter."""
        if self._highlighter is not None:
            self._highlighter.rehighlight()

    def _setup_context_menu(self) -> None:
        """Настраивает контекстное меню редактора."""
        try:
            editor_widget = self.editor.editor  # type: ignore[attr-defined]
            if editor_widget is not None:
                editor_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                editor_widget.customContextMenuRequested.connect(  # type: ignore[attr-defined]
                    self._on_context_menu
                )
                # Также подключаем клик для misspelled words
                self._original_mouse_press = getattr(editor_widget, "mousePressEvent", None)
                editor_widget.mousePressEvent = self._on_mouse_press  # type: ignore[assignment]
        except Exception:
            logger.warning("Failed to setup context menu", exc_info=True)

    def _setup_hotkeys(self) -> None:
        """Настраивает горячие клавиши для проверки орфографии."""
        try:
            editor_widget = self.editor.editor  # type: ignore[attr-defined]
            if editor_widget is None:
                return

            # Ctrl+Shift+S — проверить выделенный текст
            shortcut_s = QShortcut(QKeySequence("Ctrl+Shift+S"), editor_widget)  # type: ignore[arg-type]
            shortcut_s.activated.connect(self._check_selection)

            # Ctrl+Shift+A — проверить всё
            shortcut_a = QShortcut(QKeySequence("Ctrl+Shift+A"), editor_widget)  # type: ignore[arg-type]
            shortcut_a.activated.connect(self._check_all)
        except Exception:
            logger.warning("Failed to setup hotkeys", exc_info=True)

    def _on_context_menu(self, pos: QPoint) -> None:
        """Показывает контекстное меню редактора со стандартными пунктами + наши."""
        editor_widget = self.editor.editor  # type: ignore[attr-defined]
        if editor_widget is None:
            return

        # Создаём меню вручную со стандартными действиями Qt
        menu = QMenu(editor_widget)  # type: ignore[arg-type]

        # Стандартные действия Qt
        cursor = editor_widget.textCursor()  # type: ignore[attr-defined]
        has_selection = cursor.hasSelection()

        # Undo
        undo_action = menu.addAction(tr("Undo"))  # type: ignore[union-attr]
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)  # type: ignore[union-attr]
        undo_action.setEnabled(editor_widget.document().isUndoAvailable())  # type: ignore[union-attr, attr-defined]
        undo_action.triggered.connect(editor_widget.undo)  # type: ignore[union-attr, attr-defined]

        # Redo
        redo_action = menu.addAction(tr("Redo"))  # type: ignore[union-attr]
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)  # type: ignore[union-attr]
        redo_action.setEnabled(editor_widget.document().isRedoAvailable())  # type: ignore[union-attr, attr-defined]
        redo_action.triggered.connect(editor_widget.redo)  # type: ignore[union-attr, attr-defined]

        menu.addSeparator()

        # Cut
        cut_action = menu.addAction(tr("Cut"))  # type: ignore[union-attr]
        cut_action.setShortcut(QKeySequence.StandardKey.Cut)  # type: ignore[union-attr]
        cut_action.setEnabled(has_selection)  # type: ignore[union-attr]
        cut_action.triggered.connect(editor_widget.cut)  # type: ignore[union-attr, attr-defined]

        # Copy
        copy_action = menu.addAction(tr("Copy"))  # type: ignore[union-attr]
        copy_action.setShortcut(QKeySequence.StandardKey.Copy)  # type: ignore[union-attr]
        copy_action.setEnabled(has_selection)  # type: ignore[union-attr]
        copy_action.triggered.connect(editor_widget.copy)  # type: ignore[union-attr, attr-defined]

        # Paste
        paste_action = menu.addAction(tr("Paste"))  # type: ignore[union-attr]
        paste_action.setShortcut(QKeySequence.StandardKey.Paste)  # type: ignore[union-attr]
        paste_action.setEnabled(editor_widget.canPaste())  # type: ignore[union-attr, attr-defined]
        paste_action.triggered.connect(editor_widget.paste)  # type: ignore[union-attr, attr-defined]

        # Delete
        delete_action = menu.addAction(tr("Delete"))  # type: ignore[union-attr]
        delete_action.setEnabled(has_selection)  # type: ignore[union-attr]
        delete_action.triggered.connect(  # type: ignore[union-attr]
            lambda: editor_widget.textCursor().removeSelectedText()  # type: ignore[attr-defined]
        )

        menu.addSeparator()

        # Select All
        select_all_action = menu.addAction(tr("Select All"))  # type: ignore[union-attr]
        select_all_action.setShortcut(QKeySequence.StandardKey.SelectAll)  # type: ignore[union-attr]
        select_all_action.triggered.connect(editor_widget.selectAll)  # type: ignore[union-attr, attr-defined]

        menu.addSeparator()

        if not self._enabled:
            # Когда проверка выключена — показываем действия проверки
            check_selection_action = menu.addAction(tr("Check Selection"))  # type: ignore[union-attr]
            check_selection_action.setEnabled(has_selection)  # type: ignore[union-attr]
            check_selection_action.triggered.connect(self._check_selection)  # type: ignore[union-attr]

            check_all_action = menu.addAction(tr("Check All"))  # type: ignore[union-attr]
            check_all_action.triggered.connect(self._check_all)  # type: ignore[union-attr]

            menu.addSeparator()

        # Переключить проверку орфографии
        toggle_action = menu.addAction(tr("Toggle Spell Check"))  # type: ignore[union-attr]
        toggle_action.setCheckable(True)  # type: ignore[union-attr]
        toggle_action.setChecked(self._enabled)  # type: ignore[union-attr]
        toggle_action.triggered.connect(self._toggle)  # type: ignore[union-attr]

        menu.exec(editor_widget.mapToGlobal(pos))  # type: ignore[attr-defined]

    def _on_mouse_press(self, event) -> None:
        """Обработчик нажатия мыши — проверяем, попал ли клик на misspelled word."""
        try:
            # Получаем позицию клика
            pos = event.pos()  # type: ignore[union-attr]
            editor_widget = self.editor.editor  # type: ignore[attr-defined]
            if editor_widget is None:
                return

            # Получаем блок и позицию в блоке
            doc = editor_widget.document()  # type: ignore[attr-defined]
            if doc is None:
                return

            pos_in_block = editor_widget.cursorForPosition(pos).position()  # type: ignore[attr-defined]
            # Находим блок, содержащий позицию
            block = doc.firstBlock()
            while block.isValid():
                if block.position() <= pos_in_block < block.position() + block.length():
                    break
                block = block.next()
            if not block.isValid():
                return

            text = block.text()
            pos_in_block = pos_in_block - block.position()

            # Ищем слово, содержащее позицию клика — перебираем все слова
            word_match = None
            for match in _WORD_RE.finditer(text):
                if match.start() <= pos_in_block < match.end():
                    word_match = match
                    break

            if word_match is None:
                # Если не попали на слово — вызываем стандартный обработчик
                if hasattr(self, "_original_mouse_press") and self._original_mouse_press:
                    self._original_mouse_press(event)
                else:
                    from PyQt6.QtWidgets import QPlainTextEdit

                    QPlainTextEdit.mousePressEvent(self.editor.editor, event)  # type: ignore[arg-type]
                return

            word = word_match.group(0)
            word_start = word_match.start() + block.position()
            word_end = word_match.end() + block.position()

            # Проверяем, действительно ли это misspelled слово
            if self._is_misspelled(word):
                self._show_suggestions(word, word_start, word_end)
                return

            # Если не попали на misspelled word — вызываем стандартный обработчик
            if hasattr(self, "_original_mouse_press") and self._original_mouse_press:
                self._original_mouse_press(event)
            else:
                from PyQt6.QtWidgets import QPlainTextEdit

                QPlainTextEdit.mousePressEvent(self.editor.editor, event)  # type: ignore[arg-type]
        except Exception:
            logger.warning("Error in mouse press handler", exc_info=True)

    def _is_misspelled(self, word: str) -> bool:
        """Проверяет, является ли слово неправильно написанным."""
        if self._custom_dict.contains(word):
            return False
        if len(word) < 3:
            return False

        lang = self._detect_language(word)
        if lang == "ru" and self._spell_ru is not None:
            return word in self._spell_ru.unknown([word])
        elif lang == "en" and self._spell_en is not None:
            return word in self._spell_en.unknown([word])
        return False

    def _get_suggestions(self, word: str) -> list[str]:
        """Возвращает варианты замены для слова."""
        if self._custom_dict.contains(word):
            return []

        lang = self._detect_language(word)
        if lang == "ru" and self._spell_ru is not None:
            suggestions = self._spell_ru.candidates(word)  # type: ignore[arg-type]
            return sorted(suggestions, key=len)[:5] if suggestions else []
        elif lang == "en" and self._spell_en is not None:
            suggestions = self._spell_en.candidates(word)  # type: ignore[arg-type]
            return sorted(suggestions, key=len)[:5] if suggestions else []
        return []

    def _show_suggestions(self, word: str, start: int, end: int) -> None:
        """Показывает диалог с вариантами замены и добавлением в словарь."""
        suggestions = self._get_suggestions(word)

        # Создаём диалог
        dialog = QMessageBox(self.editor)  # type: ignore[arg-type]
        dialog.setWindowTitle(tr("Spelling Suggestions"))
        dialog.setText(tr('Misspelled word: "{word}"').format(word=word))

        if suggestions:
            dialog.setInformativeText(tr("Suggestions:"))
            for sug in suggestions:
                btn = dialog.addButton(sug, QMessageBox.ButtonRole.AcceptRole)  # type: ignore[attr-defined]
                btn.clicked.connect(  # type: ignore[union-attr]
                    lambda _=False, s=sug, st=start, e=end: self._replace_word(s, st, e)
                )
        else:
            dialog.setInformativeText(tr("No suggestions found"))

        add_btn = dialog.addButton(tr("Add to Dictionary"), QMessageBox.ButtonRole.AcceptRole)
        add_btn.clicked.connect(lambda: self._add_to_custom_dict(word))  # type: ignore[union-attr]

        dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.exec()

    def _replace_word(self, suggestion: str, start: int, end: int) -> None:
        """Заменяет misspelled слово на suggestion."""
        cursor = self.editor.editor.textCursor()  # type: ignore[attr-defined]
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(suggestion)

    # ─── Публичный API ─────────────────────────────────────────────────

    def enable(self) -> None:
        """Включить проверку орфографии."""
        self._enabled = True
        self._save_state()
        self._update_menu_action()
        self._check_spelling()

    def disable(self) -> None:
        """Выключить проверку орфографии."""
        self._enabled = False
        self._save_state()
        self._update_menu_action()
        self._timer.stop()
        if self._highlighter is not None:
            self._highlighter.clear()

    def toggle(self) -> None:
        """Переключить состояние проверки орфографии."""
        if self._enabled:
            self.disable()
        else:
            self.enable()

    def _toggle(self) -> None:
        """Переключить состояние (для контекстного меню)."""
        self.toggle()

    def _update_menu_action(self) -> None:
        """Обновляет состояние действия в меню Edit."""
        action = getattr(self, "_spell_check_action", None)
        if action is not None:
            action.setChecked(self._enabled)

    @property
    def is_enabled(self) -> bool:
        """True если проверка орфографии включена."""
        return self._enabled

    def _check_selection(self) -> None:
        """Проверяет орфографию в выделенном тексте."""
        cursor = self.editor.editor.textCursor()  # type: ignore[attr-defined]
        if not cursor.hasSelection():
            return

        selected_text = cursor.selectedText()
        self._perform_check(selected_text, "selection")

    def _check_all(self) -> None:
        """Проверяет орфографию во всём документе."""
        text = self.editor.editor.toPlainText()  # type: ignore[attr-defined]
        self._perform_check(text, "all")

    def _perform_check(self, text: str, check_type: str) -> None:
        """Выполняет проверку орфографии.

        Args:
            text: Текст для проверки.
            check_type: 'selection' или 'all'.
        """
        if self._spell_en is None or self._spell_ru is None:
            QMessageBox.warning(  # type: ignore[attr-defined]
                self.editor,  # type: ignore[arg-type]
                tr("Spell Checker"),
                tr("Spell checker is not available (pyspellchecker not installed)"),
            )
            return

        # Очищаем код и разметку
        cleaned = _strip_code(text)
        cleaned = _strip_markup_keep_text(cleaned)

        # Извлекаем слова
        spans = _extract_word_spans(cleaned)
        if not spans:
            return

        # Разделяем слова по языкам
        en_words: list[str] = []
        ru_words: list[str] = []
        for _start, _end, word in spans:
            lang = self._detect_language(word)
            if lang == "ru":
                ru_words.append(word)
            else:
                en_words.append(word)

        # Находим ошибки
        misspelled_en = self._spell_en.unknown(en_words)
        misspelled_ru = self._spell_ru.unknown(ru_words)

        errors: list[tuple[int, str]] = []
        for start, _end, word in spans:
            lang = self._detect_language(word)
            if (lang == "ru" and word in misspelled_ru) or (lang != "ru" and word in misspelled_en):
                errors.append((start, word))

        if not errors:
            QMessageBox.information(  # type: ignore[attr-defined]
                self.editor,  # type: ignore[arg-type]
                tr("Spell Check Complete"),
                tr("No spelling errors found"),
            )
            return

        # Показываем результаты
        dialog = QDialog(self.editor)  # type: ignore[arg-type]
        dialog.setWindowTitle(tr("Spell Check Results"))
        dialog.setMinimumSize(500, 300)

        main_layout = QVBoxLayout(dialog)
        title_label = QLabel(tr("Found {count} spelling error(s)").format(count=len(errors)))
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        main_layout.addWidget(title_label)

        error_list = QTextEdit()
        error_list.setReadOnly(True)
        error_html = "<ul>"
        for _pos, word in errors:
            error_html += f"<li>{word}</li>"
        error_html += "</ul>"
        error_list.setHtml(error_html)
        error_list.setMaximumHeight(200)
        main_layout.addWidget(error_list)

        close_btn = QPushButton(tr("Close"))
        close_btn.clicked.connect(dialog.accept)
        main_layout.addWidget(close_btn)

        dialog.exec()

    @staticmethod
    def _detect_language(word: str) -> str | None:
        """Определяет язык слова: 'ru' или 'en'.

        Args:
            word: Слово для определения языка.

        Returns:
            'ru' если содержит кириллицу, 'en' если латиница, None иначе.
        """
        has_cyrillic = bool(re.search(r"[\u0400-\u04FF\u0500-\u052F]", word))
        has_latin = bool(re.search(r"[A-Za-z]", word))
        if has_cyrillic and not has_latin:
            return "ru"
        if has_latin and not has_cyrillic:
            return "en"
        return None
