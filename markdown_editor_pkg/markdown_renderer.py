"""Рендеринг Markdown в HTML с поддержкой LaTeX, тем и GitHub Callouts."""

from __future__ import annotations

import importlib.resources
import logging
import re

import markdown

from markdown_editor_pkg.callout_processor import CalloutProcessor

# Custom extensions
from markdown_editor_pkg.extensions.abbr import AbbrExtension
from markdown_editor_pkg.extensions.attr_list import AttrListExtension
from markdown_editor_pkg.extensions.highlight import HighlightExtension
from markdown_editor_pkg.extensions.nl2br import Nl2BrExtension
from markdown_editor_pkg.extensions.sane_lists import SaneListExtension
from markdown_editor_pkg.extensions.subscript import SubscriptExtension
from markdown_editor_pkg.extensions.superscript import SuperscriptExtension
from markdown_editor_pkg.latex_processor import LaTeXProcessor, StrikethroughProcessor
from markdown_editor_pkg.prism_processor import PrismJSProcessor
from markdown_editor_pkg.themes import ThemesManager

logger = logging.getLogger(__name__)

# ─── Шаблоны из файлов ────────────────────────────────────────────────────


def _read_template(filename: str) -> str:
    """Read a template file from the templates package."""
    try:
        with (
            importlib.resources.files("markdown_editor_pkg.templates")
            .joinpath(filename)
            .open(encoding="utf-8") as f
        ):
            return f.read()
    except FileNotFoundError:
        return ""


def _read_mathjax_lib() -> str:
    """Прочитать MathJax библиотеку из package resources (работает в AppImage/PyInstaller)."""
    try:
        return (
            importlib.resources.files("markdown_editor_pkg.mathjax")
            .joinpath("tex-chtml-full.js")
            .read_text(encoding="utf-8")
        )
    except Exception:
        return ""


# MathJax загружается из локального файла
_MATHJAX_LOCAL_PATH = "mathjax/tex-chtml-full.js"


# Встроенная конфигурация MathJax (fallback, если templates не доступны)
_MATHJAX_SETUP_JS_FALLBACK = """<script>
window.MathJax = {
  tex: {
    inlineMath: [
      ['$', '$'],
      ['\\\\(', '\\\\)']
    ],
    displayMath: [
      ['$$', '$$'],
      ['\\\\[', '\\\\]']
    ],
    processEscapes: true,
    processEnvironments: true,
    packages: {
      '[+]': ['ams', 'bbox', 'textcomp']
    },
    tagSide: 'right',
    tagIndent: '0.8em'
  },
  options: {
    skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code', 'mjx-container'],
    renderActions: {
      addMenu: []
    }
  },
  chtml: {
    fontURL: ''
  },
  startup: {
    ready: function() {
      MathJax.startup.defaultReady();
      function typeset() {
        MathJax.typesetPromise().catch(function(err) {
          console.warn('MathJax typeset error:', err.message);
        });
      }
      if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", typeset);
      } else {
        typeset();
      }
    }
  }
};
</script>"""

_PRINT_STYLES_TEMPLATE: str = ""
_PAGE_NUMBERING_JS: str = ""

try:
    _PRINT_STYLES_TEMPLATE = _read_template("print_styles.css")
    _PAGE_NUMBERING_JS = _read_template("page_numbering.js")
except Exception:
    pass


# Читаем mathjax_setup.js при каждом вызове (для AppImage)
def _get_mathjax_setup_js() -> str:
    """Получить MathJax setup JS — из templates или fallback."""
    try:
        return _read_template("mathjax_setup.js")
    except Exception:
        pass
    return _MATHJAX_SETUP_JS_FALLBACK


class MarkdownRenderer:
    """Конвертирует Markdown-текст в полный HTML-документ с LaTeX и темами."""

    def __init__(self, themes: ThemesManager):
        """Инициализация рендерера Markdown.

        Args:
            themes: Экземпляр ThemesManager для управления темами.
        """
        self.themes = themes
        self.latex_processor = LaTeXProcessor()
        self.strikethrough_processor = StrikethroughProcessor()
        self.callout_processor = CalloutProcessor()
        self.prism_processor = PrismJSProcessor()
        self._meta: dict = {}

    # ─── Публичный API ─────────────────────────────────────────────────

    def render(
        self,
        text: str,
        theme_name: str = "light",
        base_dir: str = "",
        headers: dict | None = None,
    ) -> str:
        """Рендерит Markdown в полный HTML-документ."""
        try:
            return self._render_impl(text, theme_name, base_dir, headers)
        except Exception:
            logger.exception("MarkdownRenderer.render failed")
            raise

    def _render_impl(
        self,
        text: str,
        theme_name: str,
        base_dir: str,
        headers: dict | None,
    ) -> str:
        """Внутренняя реализация рендеринга."""
        logger.debug("MarkdownRenderer.render: processing %d chars", len(text))

        # Pipeline: Markdown → HTML
        processed_text = self._extract_latex(text)
        logger.debug(
            "LaTeX extraction done: %d display, %d inline formulas",
            len(self.latex_processor.display_math_cache),
            len(self.latex_processor.inline_math_cache),
        )

        html_content = self._markdown_to_html(processed_text)
        html_content = self._restore_latex(html_content)
        html_content = self._apply_strikethrough(html_content)
        html_content = self._apply_callouts(html_content)

        # Сборка полного HTML-документа
        theme_css = self.themes.get_preview_css()
        print_styles = _PRINT_STYLES_TEMPLATE.format(theme_css=theme_css)

        show_headers, header_text, footer_text = self._parse_headers(headers)
        header_html, footer_html = self._build_header_footer(show_headers, header_text, footer_text)

        # Инлайним MathJax setup + local script
        mathjax_setup_code = _get_mathjax_setup_js()
        mathjax_lib_js = _read_mathjax_lib()
        if mathjax_lib_js:
            mathjax_lib_code = f"<script>\n{mathjax_lib_js}\n</script>"
        else:
            mathjax_lib_code = f'<script src="{_MATHJAX_LOCAL_PATH}"></script>'
        mathjax_code = f"{mathjax_setup_code}\n{mathjax_lib_code}"
        page_numbering_js = self._build_page_numbering_js(show_headers)

        full_html = self._build_html_document(
            html_content,
            theme_name,
            print_styles,
            header_html,
            footer_html,
            mathjax_code,
            page_numbering_js,
        )

        # Встраиваем Prism.js
        full_html = self.prism_processor.inject_prism(full_html, theme_name, base_dir)

        logger.debug(
            "MarkdownRenderer.render: generated %d bytes HTML (theme: %s)",
            len(full_html),
            theme_name,
        )

        return full_html

    @property
    def meta(self) -> dict:
        """Возвращает мета-данные последнего рендеринга.

        Мета-данные задаются в начале Markdown-файла:

            Title: My Document
            Author: John Doe

            Текст документа...

        Returns:
            Словарь с мета-данными (ключи — строки, значения — списки строк).
        """
        return self._meta

    # ─── Pipeline stages ────────────────────────────────────────────────

    def _extract_latex(self, text: str) -> str:
        """Stage 1: Извлекаем LaTeX-формулы, заменяем плейсхолдерами."""
        self.latex_processor.reset()
        return self.latex_processor.process(text)

    def _extract_meta(self, text: str) -> dict:
        """Извлекает мета-данные из Markdown-текста до обработки LaTeX.

        Мета-данные (Title, Author и т.д.) должны парсироваться до извлечения
        LaTeX-формул, иначе плейсхолдеры будут интерпретированы как значения.
        """
        md = markdown.Markdown(extensions=["markdown.extensions.meta"])
        md.convert(text)
        return dict(md.Meta) if hasattr(md, "Meta") else {}

    @staticmethod
    def _strip_meta(text: str) -> str:
        """Удаляет мета-данные из начала Markdown-текста.

        Мета-данные — это строки вида `Key: Value` в начале файла,
        до первой пустой строки или контента.
        """
        lines = text.split("\n")
        start_idx = 0
        for i, line in enumerate(lines):
            # Пустая строка — конец блока meta
            if line.strip() == "":
                start_idx = i + 1
                break
            # Строка без ':' в начале — это контент
            if (
                ":" not in line
                or line.startswith(
                    (" ", "\t", "#", "*", "-", ">", "`", "!", "|", "~", "^", "[", "!", "---")
                )
            ) and not re.match(r"^[A-Za-z][A-Za-z0-9_ ]*\s*:", line):
                start_idx = i
                break

        return "\n".join(lines[start_idx:])

    @staticmethod
    def _strip_comments(text: str) -> str:
        """Удаляет комментарии {# ... #} из Markdown-текста."""
        return re.sub(r"\{#.*?#\}", "", text, flags=re.DOTALL)

    def _markdown_to_html(self, text: str) -> str:
        """Stage 2: Конвертируем Markdown → HTML.

        Мета-данные извлекаются отдельно до обработки LaTeX, чтобы избежать
        конфликта между синтаксисом мета-полей (Key: Value) и LaTeX-плейсхолдерами.
        """
        # Мета-данные извлекаются ДО обработки LaTeX-плейсхолдеров
        self._meta = self._extract_meta(text)

        # Удаляем мета-данные из текста перед конвертацией в HTML
        text = self._strip_meta(text)

        # Удаляем комментарии из текста
        text = self._strip_comments(text)

        md = markdown.Markdown(
            extensions=[
                # Built-in extensions
                "markdown.extensions.fenced_code",
                "markdown.extensions.tables",
                "markdown.extensions.toc",
                "markdown.extensions.footnotes",
                "markdown.extensions.def_list",
                "markdown.extensions.abbr",
                "markdown.extensions.attr_list",
                "markdown.extensions.admonition",
                "markdown.extensions.md_in_html",
                # Custom extensions
                "markdown_editor_pkg.extensions.nl2br",
                "markdown_editor_pkg.extensions.sane_lists",
            ],
            extension_configs={
                "highlight": {},
            },
        )
        # Register custom extensions (Meta is NOT included here — already extracted)
        md.registerExtensions(
            [
                HighlightExtension(),
                SubscriptExtension(),
                SuperscriptExtension(),
                AbbrExtension(),
                AttrListExtension(),
                Nl2BrExtension(),
                SaneListExtension(),
            ],
            {},
        )
        return str(md.convert(text))

    def _restore_latex(self, html: str) -> str:
        """Stage 3: Восстанавливаем LaTeX-формулы из плейсхолдеров."""
        html = self.latex_processor.restore_display(html)
        return self.latex_processor.restore_inline(html)

    def _apply_strikethrough(self, html: str) -> str:
        """Stage 4: Применяем зачёркивание."""
        return self.strikethrough_processor.apply(html)

    def _apply_callouts(self, html: str) -> str:
        """Stage 5: Применяем GitHub Callouts."""
        return self.callout_processor.process(html)

    # ─── Сборка HTML ────────────────────────────────────────────────────

    @staticmethod
    def _parse_headers(headers: dict | None) -> tuple[bool, str, str]:
        """Парсит настройки колонтитулов."""
        if not headers:
            return False, "", ""
        return (
            headers.get("show_headers", False),
            headers.get("header_text", ""),
            headers.get("footer_text", ""),
        )

    @staticmethod
    def _build_header_footer(show: bool, header_text: str, footer_text: str) -> tuple[str, str]:
        """Создаёт HTML колонтитулов."""
        if not show:
            return "", ""
        resolved_footer = footer_text.replace("{page}", "{PAGE_NUM}")
        header_html = f'<div class="page-header">{header_text}</div>\n'
        footer_html = f'<div class="page-footer">{resolved_footer}</div>\n'
        return header_html, footer_html

    @staticmethod
    def _build_page_numbering_js(enabled: bool) -> str:
        """Создаёт JavaScript для нумерации страниц (только при включённых колонтитулах).

        Использует CSS @media print для разбивки — безопаснее и проще, чем
        JS-бинарный поиск, который может разорвать HTML-теги.
        """
        if not enabled:
            return ""

        return _PAGE_NUMBERING_JS

    def _build_html_document(
        self,
        html_content: str,
        theme_name: str,
        print_styles: str,
        header_html: str,
        footer_html: str,
        mathjax_setup_code: str,
        page_numbering_js: str,
    ) -> str:
        """Собирает полный HTML-документ."""
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Markdown Preview — {theme_name}</title>
    {print_styles}
</head>
<body>
{header_html}
{html_content}
{footer_html}
{mathjax_setup_code}
{page_numbering_js}
</body>
</html>"""
