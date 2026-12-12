"""Spell checker for Markdown — Russian + English, skipping code blocks.

Uses ``pyspellchecker`` to check plain text while ignoring:
- Fenced code blocks (```)
- Inline code (backticks)
- Code spans inside HTML <code> tags

Misspelled words are highlighted in the editor with red wavy underlines
via ``QSyntaxHighlighter`` — the Qt-native way to highlight text in a
``QTextDocument`` without affecting undo/redo history.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QSyntaxHighlighter, QTextCharFormat, QTextDocument
from PyQt6.QtWidgets import QApplication

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Максимальное количество слов для проверки (защита от зависаний)
_MAX_SPELL_CHECK_WORDS = 2000


# ─── Patterns для удаления кодовых блоков ──────────────────────────────────

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_HTML_CODE_RE = re.compile(r"<code[^>]*>[\s\S]*?</code>", re.IGNORECASE)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[A-Za-z\u0400-\u04FF\u0500-\u052F]+", re.UNICODE)


def _strip_code(text: str) -> str:
    """Удаляет из Markdown-текста все кодовые блоки, оставляя пробелы."""
    text = _FENCED_CODE_RE.sub(" ", text)
    text = _INLINE_CODE_RE.sub(" ", text)
    text = _HTML_CODE_RE.sub(" ", text)
    return text


def _strip_markup_keep_text(text: str) -> str:
    """Удаляет markdown-разметку, оставляя читаемый текст."""
    text = _IMAGE_RE.sub(r"\1", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _HTML_TAG_RE.sub(" ", text)
    return text


class _SpellHighlighter(QSyntaxHighlighter):
    """QSyntaxHighlighter для подсветки неправильно написанных слов.

    При каждом перерисовке блока:
    1. Очищает код и markdown-разметку
    2. Проверяет слова через pyspellchecker
    3. Подсвечивает ошибки
    """

    def __init__(self, document: QTextDocument, handler: SpellCheckerHandler) -> None:
        """Инициализация подсветчика.

        Args:
            document: QTextDocument, к которому привязан подсветчик.
            handler: Ссылка на SpellCheckerHandler для доступа к словарям.
        """
        super().__init__(document)
        self._handler = handler
        self._format = QTextCharFormat()
        self._format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self._format.setForeground(
            QApplication.palette().color(QApplication.palette().ColorRole.Dark)
        )

    def rehighlight(self) -> None:
        """Пересчитывает подсветку для всего документа."""
        if not self._handler._enabled:
            return
        if self._handler._spell_en is None or self._handler._spell_ru is None:
            return
        super().rehighlight()

    def highlightBlock(self, text: str | None) -> None:
        """Подсвечивает неправильно написанные слова в текущем блоке.

        Args:
            text: Текст текущего блока (Markdown).
        """
        if text is None:
            return
        if self._handler._spell_en is None or self._handler._spell_ru is None:
            return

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

        # Разделяем слова по языкам
        en_words: list[str] = []
        ru_words: list[str] = []
        en_starts: list[int] = []
        ru_starts: list[int] = []
        for start, _end, word in spans:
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

        # Подсвечиваем ошибки
        for start, _end, word in spans:
            if start in misspelled_starts:
                self.setFormat(start, len(word), self._format)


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
    """

    def __init__(self, editor: object) -> None:
        """Инициализация обработчика орфографии.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        super().__init__(editor)  # type: ignore[arg-type]
        self.editor = editor  # type: ignore[assignment]
        self._enabled = True
        self._highlighter: _SpellHighlighter | None = None
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check_spelling)
        self._load_dictionaries()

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
        except Exception:
            logger.warning("Failed to connect spell check signals", exc_info=True)

    def _on_text_changed(self) -> None:
        """Запускает отложенную проверку орфографии при изменении текста."""
        if not self._enabled:
            return
        self._timer.start(800)

    def _check_spelling(self) -> None:
        """Запускает пересчёт подсветки через QSyntaxHighlighter."""
        if self._highlighter is not None:
            self._highlighter.rehighlight()

    # ─── Публичный API ─────────────────────────────────────────────────

    def enable(self) -> None:
        """Включить проверку орфографии."""
        self._enabled = True
        self._check_spelling()

    def disable(self) -> None:
        """Выключить проверку орфографии."""
        self._enabled = False
        self._timer.stop()
        if self._highlighter is not None:
            self._highlighter.rehighlight()

    def toggle(self) -> None:
        """Переключить состояние проверки орфографии."""
        if self._enabled:
            self.disable()
        else:
            self.enable()

    @property
    def is_enabled(self) -> bool:
        """True если проверка орфографии включена."""
        return self._enabled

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
