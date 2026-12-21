"""Tests for PDF export via Playwright."""

from markdown_editor_pkg.editor import MarkdownEditorPyQt


class TestPdfExport:
    """Тесты экспорта в PDF через Playwright."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def teardown_method(self):
        self.editor.is_dirty = False
        self.editor.editor.setPlainText("")
        self.editor.close()

    def test_render_no_css_headers(self):
        """Рендеринг не включает CSS-колонтитулы (Playwright генерирует их сам)."""
        headers = {
            "show_headers": True,
            "header_text": "TestDoc.md",
            "footer_text": "Страница {page}",
        }
        html = self.editor.renderer.render(
            "# Hello",
            theme_name="light",
            headers=headers,
        )
        # Playwright генерирует колонтитулы сам, HTML не содержит .page-header
        assert '<div class="page-header">' not in html
        assert '<div class="page-footer">' not in html

    def test_render_default_no_css_headers(self):
        """Рендеринг без параметра headers не включает CSS-колонтитулы."""
        html = self.editor.renderer.render(
            "# Hello",
            theme_name="light",
        )
        assert '<div class="page-header">' not in html
        assert '<div class="page-footer">' not in html

    def test_print_styles_in_template(self):
        """Шаблон print_styles содержит @media print."""
        from markdown_editor_pkg.markdown_renderer import _PRINT_STYLES_TEMPLATE

        template = _PRINT_STYLES_TEMPLATE
        assert "@media print" in template
        # CSS-колонтитулы скрыты — Playwright генерирует их сам
        assert ".page-header" in template
        assert ".page-footer" in template

    def test_print_styles_no_css_position_fixed(self):
        """Шаблон print_styles не содержит position: fixed для колонтитулов."""
        from markdown_editor_pkg.markdown_renderer import _PRINT_STYLES_TEMPLATE

        template = _PRINT_STYLES_TEMPLATE
        assert "position: fixed" not in template
        assert "@top-center" not in template
        assert "@bottom-center" not in template
