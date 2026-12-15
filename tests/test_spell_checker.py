"""Tests for spell_checker module."""

from __future__ import annotations

from markdown_editor_pkg.spell_checker import (
    _WORD_RE,
    SpellCheckerHandler,
    _extract_word_spans,
    _strip_code,
    _strip_markup_keep_text,
)


class TestStripCode:
    """Тесты на удаление кодовых блоков."""

    def test_no_code(self) -> None:
        assert _strip_code("Hello world") == "Hello world"

    def test_fenced_code_block(self) -> None:
        text = """Hello world

```python
print("hello")
```

Goodbye"""
        result = _strip_code(text)
        assert "Hello world" in result
        assert "print" not in result
        assert "```" not in result

    def test_inline_code(self) -> None:
        text = "Use `print()` function"
        result = _strip_code(text)
        assert "Use" in result
        assert "print" not in result
        assert "`" not in result

    def test_multiple_code_blocks(self) -> None:
        text = """First ```code1``` Second ```code2``` Third"""
        result = _strip_code(text)
        assert "First" in result
        assert "code1" not in result
        assert "code2" not in result
        assert "Third" in result

    def test_html_code_tags(self) -> None:
        text = "Text <code>code here</code> more text"
        result = _strip_code(text)
        assert "Text" in result
        assert "code here" not in result
        assert "more text" in result

    def test_inline_latex(self) -> None:
        text = "Formula $x^2 + y^2 = r^2$ here"
        result = _strip_code(text)
        assert "Formula" in result
        assert "here" in result
        assert "x" not in result or "x^2" not in result  # math content stripped
        assert "$" not in result

    def test_single_line_latex_block(self) -> None:
        text = "Before $$E = mc^2$$ after"
        result = _strip_code(text)
        assert "Before" in result
        assert "after" in result
        assert "E" not in result or "mc" not in result
        assert "$$" not in result

    def test_multiline_latex_block(self) -> None:
        text = """Before $$
line1
line2
$$ after"""
        result = _strip_code(text)
        assert "Before" in result
        assert "after" in result
        assert "$$" not in result


class TestStripMarkup:
    """Тесты на удаление разметки с сохранением текста."""

    def test_image_markup(self) -> None:
        text = "See ![alt text](image.png)"
        result = _strip_markup_keep_text(text)
        assert "alt text" in result
        assert "image.png" not in result

    def test_link_markup(self) -> None:
        text = "Visit [Google](https://google.com) now"
        result = _strip_markup_keep_text(text)
        assert "Google" in result
        assert "https://google.com" not in result

    def test_html_tags(self) -> None:
        text = "<p>Hello</p> <span>World</span>"
        result = _strip_markup_keep_text(text)
        assert "Hello" in result
        assert "World" in result
        assert "<" not in result
        assert ">" not in result


class TestWordSpans:
    """Тесты на извлечение слов."""

    def test_simple_words(self) -> None:
        text = "Hello world"
        spans = _extract_word_spans(text)
        assert len(spans) == 2
        assert spans[0][2] == "Hello"
        assert spans[1][2] == "world"

    def test_short_words_filtered(self) -> None:
        text = "I am a boy"
        spans = _extract_word_spans(text)
        # "I", "am", "a" are < 3 chars
        assert len(spans) == 1
        assert spans[0][2] == "boy"

    def test_uppercase_words_filtered(self) -> None:
        text = "API and URL are acronyms"
        spans = _extract_word_spans(text)
        words = [s[2] for s in spans]
        assert "API" not in words
        assert "URL" not in words
        assert "acronyms" in words

    def test_cyrillic_words(self) -> None:
        text = "Привет мир"
        spans = _extract_word_spans(text)
        assert len(spans) == 2
        assert spans[0][2] == "Привет"
        assert spans[1][2] == "мир"


class TestDetectLanguage:
    """Тесты на определение языка через статический метод."""

    def test_english_word(self) -> None:
        assert SpellCheckerHandler._detect_language("hello") == "en"

    def test_russian_word(self) -> None:
        assert SpellCheckerHandler._detect_language("привет") == "ru"

    def test_mixed_word(self) -> None:
        # Contains both - returns None
        assert SpellCheckerHandler._detect_language("helloмир") is None

    def test_numbers_only(self) -> None:
        assert SpellCheckerHandler._detect_language("123") is None


class TestWordRegex:
    """Тесты на regex для поиска слов."""

    def test_english_word_match(self) -> None:
        matches = _WORD_RE.findall("Hello world")
        assert matches == ["Hello", "world"]

    def test_russian_word_match(self) -> None:
        matches = _WORD_RE.findall("Привет мир")
        assert matches == ["Привет", "мир"]

    def test_mixed_text(self) -> None:
        matches = _WORD_RE.findall("Hello Привет world")
        assert matches == ["Hello", "Привет", "world"]
