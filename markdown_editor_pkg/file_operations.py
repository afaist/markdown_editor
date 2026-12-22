"""Файловые операции: открытие, сохранение, экспорт."""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass

logger = logging.getLogger(__name__)

from PyQt6.QtCore import QStandardPaths, QUrl
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from markdown_editor_pkg.i18n import tr
from markdown_editor_pkg.image_utils import embed_images
from markdown_editor_pkg.markdown_renderer import MarkdownRenderer
from markdown_editor_pkg.resource_path import get_base_dir


@dataclass
class EditorState:
    """Контекст состояния редактора: текущий файл и чистота.

    Attributes:
        current_file: Путь к текущему открытому файлу или None.
        is_dirty: Флаг наличия несохранённых изменений (вычисляется автоматически).
    """

    current_file: str | None = None
    is_dirty: bool = False  # legacy: используется тестами, вычисляется через _last_saved_content
    _last_saved_content: str | None = None  # None = файл никогда не был сохранён
    _has_been_edited: bool = False  # True после первого редактирования

    def mark_clean(self) -> None:
        """Установить флаг is_dirty в False."""
        self.is_dirty = False

    def mark_dirty(self) -> None:
        """Установить флаг is_dirty в True."""
        self.is_dirty = True

    def mark_saved(self, content: str) -> None:
        """Зафиксировать текущее содержимое как сохранённое."""
        self._last_saved_content = content


class FileIO:
    """Открытие, сохранение, новые файлы."""

    def __init__(
        self,
        editor,
        statusbar,
        renderer: MarkdownRenderer,
        state: EditorState,
        recent_files=None,
    ):
        """Инициализация обработчика файловых операций.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
            statusbar: Ссылка на QStatusBar для сообщений.
            renderer: Экземпляр MarkdownRenderer для рендеринга.
            state: Экземпляр EditorState для управления состоянием.
            recent_files: Экземпляр RecentFilesManager для отслеживания открытых файлов.
        """
        self._editor = editor
        self._statusbar = statusbar
        self._renderer = renderer
        self._state = state
        self._recent_files = recent_files

    # ─── Вспомогательные методы ─────────────────────────────────────────

    def _status_msg(self, msg: str) -> None:
        if self._statusbar:
            self._statusbar.showMessage(msg)

    def _error_msg(self, title: str, message: str) -> None:
        QMessageBox.critical(self._editor, title, message)

    def _read_file(self, path: str) -> str:
        with open(path, encoding="utf-8") as f:
            return f.read()

    def _write_file(self, path: str, content: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    def _on_file_opened(self, filepath: str) -> None:
        """Общий хук после успешного открытия файла."""
        logger.info("Opening file: %s", filepath)
        try:
            content = self._read_file(filepath)
            logger.debug("File read successfully: %d chars", len(content))
        except Exception:
            logger.exception("Failed to read file: %s", filepath)
            raise

        self._editor._set_editor_text_without_dirty(content)
        self._state.current_file = filepath
        self._state.mark_saved(content)
        self._editor.update_preview()
        self._editor.update_char_count()
        self._editor.update_validation()
        self._editor.update_file_status()
        self._status_msg(tr("File opened: {path}").format(path=filepath))
        self._editor.save_last_session(filepath)
        if self._recent_files is not None:
            self._recent_files.add(filepath)

    # ─── Открытие / Сохранение ─────────────────────────────────────────

    def open_file(self) -> None:
        """Открыть Markdown-файл через диалог выбора файла.

        Показывает QFileDialog, читает содержимое, обновляет редактор,
        статус и предпросмотр. Если каталог по умолчанию не задан,
        использует последний открытый каталог. После успешного открытия
        предлагает сделать текущую папку папкой по умолчанию.
        """
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        default_dir = settings.get("default_directory", "")
        if not default_dir or not os.path.isdir(default_dir):
            # Fallback: используем последний открытый файл или Documents
            last_file = settings.get("last_file", "")
            if last_file:
                default_dir = os.path.dirname(os.path.abspath(last_file))
            else:
                default_dir = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DocumentsLocation
                )

        filepath, _ = QFileDialog.getOpenFileName(
            self._editor,
            tr("Open File"),
            default_dir,
            tr("Markdown files (*.md);;Text files (*.txt);;All files (*)"),
        )
        if not filepath:
            return

        try:
            self._on_file_opened(filepath)
        except Exception:
            logger.exception("Failed to open file: %s", filepath)
            self._error_msg(tr("Error"), tr("Failed to open file:\n{path}").format(path=filepath))
            return

        # Предложить сделать папку с файлом папкой по умолчанию
        file_dir = os.path.dirname(os.path.abspath(filepath))
        current_default = settings.get("default_directory", "")
        if current_default != file_dir:
            result = QMessageBox.question(
                self._editor,
                tr("Set default directory?"),
                tr("Make the folder of this file the default directory for opening files?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                settings.set("default_directory", file_dir)
                self._status_msg(tr("Default directory set: {path}").format(path=file_dir))

    def save_file(self) -> None:
        """Сохранить текущий файл в _state.current_file.

        Если путь не задан, вызывает save_file_as. Записывает содержимое
        редактора в файл и сбрасывает флаг is_dirty.
        """
        if not self._state.current_file:
            self.save_file_as()
            return

        try:
            content = self._editor.editor.toPlainText()
            self._write_file(self._state.current_file, content)
            self._state.mark_saved(content)
            self._editor.update_file_status()
            self._status_msg(tr("File saved: {path}").format(path=self._state.current_file))
            logger.info("File saved: %s (%d chars)", self._state.current_file, len(content))
        except Exception:
            logger.exception("Failed to save file: %s", self._state.current_file)
            self._error_msg(
                tr("Error"),
                tr("Failed to save file:\n{path}").format(path=self._state.current_file),
            )

    def save_file_as(self) -> None:
        """Сохранить файл под новым именем через диалог QFileDialog.

        Устанавливает новый путь в _state.current_file и вызывает save_file().
        Автоматически добавляет расширение .md, если оно не указано.
        Использует default_directory из настроек или текущую папку открытого файла.
        """
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        default_dir = settings.get("default_directory", "")
        if not default_dir or not os.path.isdir(default_dir):
            # Fallback: используем текущий открытый файл или Documents
            if self._state.current_file:
                default_dir = os.path.dirname(os.path.abspath(self._state.current_file))
            else:
                default_dir = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DocumentsLocation
                )

        filepath, _ = QFileDialog.getSaveFileName(
            self._editor,
            tr("Save As"),
            default_dir,
            tr("Markdown files (*.md);;Text files (*.txt);;All files (*)"),
        )
        if filepath:
            if not filepath.lower().endswith(".md"):
                filepath += ".md"
            self._state.current_file = filepath
            self.save_file()

    def new_file(self) -> None:
        """Создать новый файл, предложив сохранить текущий при наличии изменений.

        Если есть несохранённые изменения, показывает QMessageBox с вопросом
        о сохранении. Очищает редактор и сбрасывает состояние.
        """
        if self._state.is_dirty:
            result = QMessageBox.question(
                self._editor,
                tr("Save?"),
                tr("Save the current file?"),
            )
            if result == QMessageBox.StandardButton.Yes:
                self.save_file()
                if self._state.current_file is None:
                    return
            elif result == QMessageBox.StandardButton.Cancel:
                return

        self._editor._set_editor_text_without_dirty("")
        self._state.current_file = None
        self._state.mark_clean()
        # Очистить last_file в конфиге — нового файла пока нет
        from markdown_editor_pkg.settings import Settings

        Settings().set("last_file", "")
        self._editor.update_preview()
        self._editor.update_file_status()
        self._status_msg(tr("New file created"))


class FileExport:
    """Экспорт в HTML, PDF."""

    def __init__(
        self,
        editor,
        statusbar,
        renderer: MarkdownRenderer,
        state: EditorState,
    ):
        """Инициализация обработчика экспорта.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
            statusbar: Ссылка на QStatusBar для сообщений.
            renderer: Экземпляр MarkdownRenderer для рендеринга.
            state: Экземпляр EditorState для управления состоянием.
        """
        self._editor = editor
        self._statusbar = statusbar
        self._renderer = renderer
        self._state = state

    # ─── Вспомогательные методы ─────────────────────────────────────────

    def _status_msg(self, msg: str) -> None:
        if self._statusbar:
            self._statusbar.showMessage(msg)

    def _error_msg(self, title: str, message: str) -> None:
        QMessageBox.critical(self._editor, title, message)

    def _write_file(self, path: str, content: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    def _get_pdf_headers(self) -> dict:
        """Возвращает настройки колонтитулов для PDF-экспорта (Playwright генерирует автоматически)."""
        return {
            "show_headers": True,
            "header_text": tr("Markdown Editor — {theme}"),
            "footer_text": tr("Page {page} of {total}"),
        }

    def _embed_images(self, html: str, file_dir: str) -> str:
        """Заменить src у <img> на data URI (обёртка для обратной совместимости)."""
        return embed_images(html, file_dir)

    # ─── Экспорт ────────────────────────────────────────────────────────

    def export_to_html(self) -> None:
        """Экспортировать Markdown в HTML-файл."""
        filepath, _ = QFileDialog.getSaveFileName(
            self._editor, tr("Export to HTML"), "", tr("HTML files (*.html);;All files (*)")
        )
        if not filepath:
            return

        if not filepath.lower().endswith(".html"):
            filepath += ".html"

        try:
            logger.info("Exporting to HTML: %s", filepath)
            html = self._renderer.render(
                self._editor.editor.toPlainText(),
                theme_name=self._editor.theme_manager.theme_name,
                base_dir=get_base_dir(),
            )
            self._write_file(filepath, html)
            self._status_msg(tr("HTML export completed: {path}").format(path=filepath))
            logger.info("HTML export completed: %s (%d bytes)", filepath, len(html))
        except Exception:
            logger.exception("Failed to export HTML: %s", filepath)
            self._error_msg(
                tr("Error"), tr("Failed to export to HTML:\n{path}").format(path=filepath)
            )

    def export_to_pdf(self) -> None:
        """Экспортировать Markdown в PDF через Playwright.

        Генерирует временный HTML-файл, открывает его через Playwright Chromium
        и записывает PDF с колонтитулами и нумерацией страниц.
        """
        from datetime import date

        filepath, _ = QFileDialog.getSaveFileName(
            self._editor,
            tr("Export to PDF"),
            "",
            tr("PDF files (*.pdf);;All files (*)"),
        )
        if not filepath:
            return

        if not filepath.lower().endswith(".pdf"):
            filepath += ".pdf"

        self._status_msg(tr("Exporting to PDF... Generating PDF"))

        tmp_path: str | None = None
        try:
            html_content = self._render_pdf_html()
            tmp_path = self._write_temp_html_file(html_content)

            # Playwright header/footer templates
            header_template = (
                '<div style="font-size: 9pt; width: 100%; padding: 0 1.8cm; '
                "display: flex; justify-content: space-between; color: #888; "
                'border-bottom: 0.5pt solid #ddd;">'
                '<span class="title"></span>'
                "<span>" + date.today().strftime("%d.%m.%Y") + "</span>"
                "</div>"
            )
            footer_template = (
                '<div style="font-size: 9pt; width: 100%; text-align: center; '
                'color: #888; border-top: 0.5pt solid #ddd; padding-top: 2px;">'
                f'{tr("Page")} <span class="pageNumber"></span> {tr("of")} <span class="totalPages"></span>'
                "</div>"
            )

            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                page.goto(QUrl.fromLocalFile(tmp_path).toString())
                page.wait_for_timeout(300)

                page.pdf(
                    path=filepath,
                    format="A4",
                    print_background=True,
                    display_header_footer=True,
                    header_template=header_template,
                    footer_template=footer_template,
                    margin={
                        "top": "2.5cm",
                        "bottom": "2.5cm",
                        "left": "1.8cm",
                        "right": "1.8cm",
                    },
                )
                browser.close()

            self._status_msg(tr("PDF export completed: {path}").format(path=filepath))
            logger.info("PDF export completed: %s", filepath)
        except ImportError:
            self._error_msg(
                tr("Error"),
                tr(
                    "Playwright is not installed. "
                    "Install it with: pip install playwright && playwright install chromium"
                ),
            )
            self._status_msg("")
        except Exception as e:
            logger.exception("Failed to export PDF: %s", filepath)
            self._error_msg(tr("Error"), tr("Failed to export to PDF:\n{e}").format(e=str(e)))
            self._status_msg("")
        finally:
            if tmp_path is not None and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def _render_pdf_html(self) -> str:
        """Генерирует HTML для PDF-экспорта."""
        headers = self._get_pdf_headers()
        html_content = self._renderer.render(
            self._editor.editor.toPlainText(),
            theme_name=self._editor.theme_manager.theme_name,
            base_dir=get_base_dir(),
            headers=headers,
        )

        # Встраиваем изображения как data URI
        current_file = self._editor.current_file
        file_dir = ""
        if current_file:
            file_dir = os.path.dirname(os.path.abspath(current_file))

        html_content = embed_images(html_content, file_dir)
        return html_content

    def _write_temp_html_file(self, html_content: str) -> str:
        """Записывает HTML-контент во временный файл и возвращает его путь."""
        tmp_path: str | None = None
        with tempfile.NamedTemporaryFile(
            suffix=".html", delete=False, mode="w", encoding="utf-8"
        ) as tmp:
            tmp.write(html_content)
            tmp_path = tmp.name

        return tmp_path  # type: ignore[return-value]

    @staticmethod
    def _cleanup_temp_file(path: str | None) -> None:
        """Удаляет временный файл."""
        try:
            if path and os.path.exists(path):
                os.unlink(path)
        except OSError:
            logger.exception("Failed to cleanup temp file: %s", path)
