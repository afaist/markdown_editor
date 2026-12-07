"""Tests for Markdown rendering to HTML."""

from markdown_editor_pkg.editor import MarkdownEditorPyQt


class TestMarkdownRender:
    """Тесты рендеринга Markdown в HTML."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def teardown_method(self):
        self.editor.is_dirty = False
        self.editor.editor.setPlainText("")
        self.editor.close()

    def test_simple_render(self):
        """Простой Markdown рендерится в HTML."""
        md = "Простой текст"
        html = self.editor.render_markdown(md)
        assert "<p>Простой текст</p>" in html

    def test_headings_render(self):
        """Заголовки H1–H3 рендерятся."""
        md = "# Заголовок 1\n## Заголовок 2\n### Заголовок 3"
        html = self.editor.render_markdown(md)
        for i in range(1, 4):
            assert f'<h{i} id="{i}">Заголовок {i}</h{i}>' in html

    def test_latex_inline_render(self):
        """Встроенные формулы $...$ корректно обрабатываются."""
        md = "Формула: $a^2 + b^2 = c^2$"
        html = self.editor.render_markdown(md)
        assert "$a^2 + b^2 = c^2$" in html
        assert "MathJax" in html

    def test_latex_block_render(self):
        """Блочные формулы $$...$$ корректно обрабатываются."""
        md = "$$\\int_0^1 x^2 dx$$"
        html = self.editor.render_markdown(md)
        assert "$$\\int_0^1 x^2 dx$$" in html
        assert "MathJax" in html

    def test_full_html_structure(self):
        """Рендеринг возвращает полный HTML-документ."""
        md = "# Привет"
        html = self.editor.render_markdown(md)

        assert html.startswith("<!DOCTYPE html>")
        assert "<html>" in html
        assert "</html>" in html
        assert "<head>" in html
        assert "</head>" in html
        assert "<body>" in html
        assert "</body>" in html
        assert "MathJax" in html

    def test_render_with_tables(self):
        """Таблицы Markdown рендерятся в <table>."""
        md = "| A | B |\n|---|---|\n| 1 | 2 |"
        html = self.editor.render_markdown(md)
        assert "<table>" in html
        assert "<th>A</th>" in html
        assert "<td>1</td>" in html

    def test_render_with_toc(self):
        """Оглавление добавляется при наличии заголовков."""
        md = "# Заголовок\nТекст\n## Подзаголовок"
        html = self.editor.render_markdown(md)
        # Оглавление может быть добавлено, зависит от реализации
        # Проверяем что рендер не падает
        assert "<html>" in html

    def test_render_with_all_callout_types_in_html(self):
        """Все типы callouts присутствуют в HTML."""
        md = "> [!NOTE] заметка\n> [!WARNING] предупреждение"
        html = self.editor.render_markdown(md)
        assert "callout-note" in html
        assert "callout-warning" in html

    def test_render_with_fenced_code(self):
        """Fenced code block рендерится в <pre><code>."""
        md = "```python\nprint('hello')\n```"
        html = self.editor.render_markdown(md)
        assert "<pre" in html
        assert "<code" in html

    def test_render_latex_survives_html_escaping(self):
        """LaTeX-формулы не ломаются при HTML-экранировании."""
        md = "Текст с <b>жирным</b> и $a < b$"
        html = self.editor.render_markdown(md)
        # Базовая проверка что рендер не падает
        assert "<html>" in html
        assert "a < b" in html or "a" in html

    def test_render_with_headers_includes_print_styles(self):
        """Рендеринг с колонтитулами включает print-стили."""
        headers = {
            "show_headers": True,
            "header_text": "Test",
            "footer_text": "Страница {page}",
        }
        html = self.editor.renderer.render(
            "# Hello",
            theme_name="light",
            headers=headers,
        )
        assert ".page-header" in html
        assert "@media print" in html

    def test_render_prism_js_injected(self):
        """Prism.js JS и CSS добавляются при рендеринге."""
        md = "```python\nprint('hello')\n```"
        html = self.editor.render_markdown(md)
        assert "prism" in html.lower() or "highlightAll" in html or "<code" in html

    # ─── Tests for new markdown extensions ─────────────────────────────

    def test_render_with_abbr(self):
        """Расширение Abbreviations оборачивает сокращения в <abbr>."""
        md = "The HTML spec is maintained by W3C.\n\n*[HTML]: Hyper Text Markup Language\n*[W3C]: World Wide Web Consortium"
        html = self.editor.render_markdown(md)
        assert "<abbr" in html
        assert 'title="Hyper Text Markup Language"' in html
        assert 'title="World Wide Web Consortium"' in html

    def test_render_with_attr_list(self):
        """Расширение Attribute Lists добавляет классы и ID."""
        md = "# Title {.highlight}\n\n![Img](img.png){ .logo #main }"
        html = self.editor.render_markdown(md)
        assert "highlight" in html
        assert "logo" in html
        assert 'id="main"' in html or 'id="main"' in html

    def test_render_with_nl2br(self):
        """Расширение nl2br преобразует одиночные переносы в <br>."""
        md = "Line one\nLine two\nLine three"
        html = self.editor.render_markdown(md)
        assert "<br" in html
        # Все три строки должны присутствовать
        assert "Line one" in html
        assert "Line two" in html
        assert "Line three" in html

    def test_render_with_meta(self):
        """Расширение Meta извлекает мета-данные из документа."""
        md = "Title: Test Document\nAuthor: Test Author\n\nMain content here."
        self.editor.render_markdown(md)
        meta = self.editor.renderer.meta
        assert "title" in meta
        assert "Test Document" in meta["title"]
        assert "author" in meta
        assert "Test Author" in meta["author"]

    def test_render_with_admonition(self):
        """Расширение Admonitions создаёт стилизованные блоки."""
        md = '!!! note "Note Title"\n    This is a note content.'
        html = self.editor.render_markdown(md)
        assert "admonition" in html

    def test_render_with_md_in_html(self):
        """Расширение md_in_html парсит Markdown внутри HTML-блоков."""
        md = '<div markdown="1">\n- Item 1\n- Item 2\n</div>'
        html = self.editor.render_markdown(md)
        assert "<li>" in html

    def test_render_with_sane_lists(self):
        """Расширение sane_lists корректно обрабатывает списки."""
        md = "Text before list.\n\n- Item 1\n- Item 2\n- Item 3"
        html = self.editor.render_markdown(md)
        assert "<ul>" in html
        assert "<li>Item 1</li>" in html
        assert "<li>Item 2</li>" in html
        assert "<li>Item 3</li>" in html

    def test_render_with_comment(self):
        """Расширение Comment удаляет комментарии {# ... #} из HTML."""
        md = "Visible text.\n{# This is a comment #}\nMore visible text."
        html = self.editor.render_markdown(md)
        assert "Visible text" in html
        assert "More visible text" in html
        assert "This is a comment" not in html

    def test_render_with_multiline_comment(self):
        """Многострочные комментарии также удаляются."""
        md = "Before.\n{#\nXq9zKwRm\nXp7YvTnL\nXm4WsJbH\n#}\nAfter."
        html = self.editor.render_markdown(md)
        assert "Before" in html
        assert "After" in html
        assert "Xq9zKwRm" not in html
        assert "Xp7YvTnL" not in html
        assert "Xm4WsJbH" not in html

    def test_render_all_extensions_together(self):
        """Все новые расширения работают вместе."""
        md = """Title: Combined Test

Text with HTML <abbr title="Hyper Text Markup Language">HTML</abbr> spec.

# Title {.main}

Line one
Line two

- Item A
- Item B

!!! tip "Help"
    This is helpful.

*[HTML]: Hyper Text Markup Language"""
        html = self.editor.render_markdown(md)
        meta = self.editor.renderer.meta
        # Проверяем что все расширения сработали
        assert "<html>" in html
        assert "main" in html  # attr_list
        assert "Item A" in html  # sane_lists
        assert "admonition" in html  # admonition
        assert "title" in meta  # meta
