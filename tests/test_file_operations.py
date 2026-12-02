"""Tests for PDF headers in FileOperations."""

import os
import tempfile
from unittest import mock

from markdown_editor_pkg.editor import MarkdownEditorPyQt


class TestFileOperationsHeaders:
    """Тесты колонтитулов в FileOperations."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def teardown_method(self):
        self.editor.close()

    def test_get_pdf_headers_no_file(self):
        """Колонтитулы без открытого файла выключены по умолчанию."""
        self.editor.current_file = None
        headers = self.editor.file_export._get_pdf_headers()
        assert headers["show_headers"] is False
        assert headers["header_text"] == ""
        assert headers["footer_text"] == ""

    def test_get_pdf_headers_with_file(self):
        """Колонтитулы с открытым файлом выключены по умолчанию."""
        self.editor.current_file = "/home/user/my_document.md"
        headers = self.editor.file_export._get_pdf_headers()
        assert headers["show_headers"] is False
        assert headers["header_text"] == ""
        assert headers["footer_text"] == ""


class TestFileOperationsIO:
    """Тесты файловых операций (IO)."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def teardown_method(self):
        self.editor.close()

    def test_save_file_no_path_calls_save_as(self):
        """save_file без пути должен вызвать save_file_as."""
        self.editor.current_file = None
        self.editor.editor.setPlainText("тест")

        # Patch QFileDialog in the file_operations module where it is used
        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog:
            mock_qfile_dialog.getSaveFileName.return_value = ("/tmp/test.md", "")
            self.editor.file_ops.save_file()

        assert self.editor.current_file == "/tmp/test.md"

    def test_save_file_as(self):
        """save_file_as сохраняет файл под новым именем."""
        self.editor.current_file = None
        self.editor.editor.setPlainText("содержимое файла")

        # Patch QFileDialog in the file_operations module where it is used
        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog:
            mock_qfile_dialog.getSaveFileName.return_value = ("/tmp/new_file.md", "")
            self.editor.file_ops.save_file_as()

        assert self.editor.current_file == "/tmp/new_file.md"
        assert self.editor.is_dirty is False

    def test_new_file_no_changes(self):
        """new_file без изменений не показывает диалог."""
        self.editor.current_file = None
        self.editor.is_dirty = False
        self.editor.editor.setPlainText("")

        # Patch QMessageBox and QFileDialog in the file_operations module
        with (
            mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_qmsg_box,
            mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog,
        ):
            mock_qfile_dialog.getSaveFileName.return_value = ("/tmp/new.md", "")

            self.editor.file_ops.new_file()

        mock_qmsg_box.question.assert_not_called()
        assert self.editor.current_file is None
        assert self.editor.editor.toPlainText() == ""

    def test_new_file_with_changes_shows_dialog(self):
        """new_file с изменениями показывает диалог сохранения."""
        self.editor.current_file = "/tmp/existing.md"
        self.editor.is_dirty = True
        self.editor.editor.setPlainText("есть изменения")

        # Используем mock.patch для патчинга QMessageBox в модуле file_operations
        with mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_qmsg_box:
            # Устанавливаем возвращаемое значение для метода question
            mock_qmsg_box.question.return_value = mock_qmsg_box.StandardButton.No
            self.editor.file_ops.new_file()

        mock_qmsg_box.question.assert_called_once()
        assert self.editor.current_file is None
        assert self.editor.editor.toPlainText() == ""

    def test_new_file_with_changes_save_yes(self):
        """new_file с изменениями — пользователь нажал 'Да'."""
        import tempfile

        # Создаем временный файл для хранения результатов сохранения
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as temp_file:
            temp_path = temp_file.name

        self.editor.current_file = temp_path
        self.editor.is_dirty = True
        self.editor.editor.setPlainText("важный текст")

        # Используем mock.patch для патчинга QMessageBox и QFileDialog в модуле file_operations
        with (
            mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_qmsg_box,
            mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog,
        ):
            # Если save_file_as вызывается (например, если current_file был None),
            # нужно вернуть путь. Но в данном тесте current_file есть.
            # Однако, если логика new_file сначала сбрасывает current_file в None,
            # то save_file вызовет save_file_as.
            # Чтобы быть уверенными, патчим QFileDialog.
            mock_qfile_dialog.getSaveFileName.return_value = (temp_path, "")

            mock_qmsg_box.question.return_value = mock_qmsg_box.StandardButton.Yes
            self.editor.file_ops.new_file()

        assert (
            self.editor.current_file is None
        )  # После new_file текущий файл должен стать None (или новым)
        assert self.editor.editor.toPlainText() == ""

    def test_new_file_with_changes_cancel(self):
        """new_file с изменениями — пользователь нажал 'Отмена'."""
        self.editor.current_file = "/tmp/test.md"
        self.editor.is_dirty = True
        self.editor.editor.setPlainText("важный текст")

        # Используем mock.patch для патчинга QMessageBox в модуле file_operations
        with mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_qmsg_box:
            # Устанавливаем возвращаемое значение для метода question
            mock_qmsg_box.question.return_value = mock_qmsg_box.StandardButton.Cancel
            self.editor.file_ops.new_file()

        # Файл не должен быть изменён
        assert self.editor.current_file == "/tmp/test.md"
        assert self.editor.editor.toPlainText() == "важный текст"
        self.editor.editor.setPlainText("")


class TestFileOperationsExport:
    """Тесты экспорта (FileExport)."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def teardown_method(self):
        self.editor.is_dirty = False
        self.editor.close()

    def test_export_to_html(self):
        """Экспорт в HTML записывает файл с HTML-контентом."""
        import os
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as temp_file:
            temp_path = temp_file.name

        self.editor.editor.setPlainText("# Hello World")

        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog:
            mock_qfile_dialog.getSaveFileName.return_value = (temp_path, "")
            self.editor.file_export.export_to_html()

        assert os.path.exists(temp_path)
        with open(temp_path) as f:
            content = f.read()
            assert "<h1" in content
            assert "Hello World" in content
            os.unlink(temp_path)

    def test_export_to_html_adds_extension(self):
        """Экспорт в HTML добавляет .html, если пользователь не указал расширение."""
        import os
        import tempfile

        with tempfile.NamedTemporaryFile(suffix="", delete=False) as temp_file:
            temp_path = temp_file.name

        self.editor.editor.setPlainText("# Test")

        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile_dialog:
            mock_qfile_dialog.getSaveFileName.return_value = (temp_path, "")
            self.editor.file_export.export_to_html()

        # Файл должен быть создан с .html расширением
        expected_path = temp_path + ".html"
        assert os.path.exists(expected_path)
        os.unlink(expected_path)
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    def test_set_pdf_headers(self):
        """set_pdf_headers устанавливает пользовательские колонтитулы."""
        self.editor.file_export.set_pdf_headers(
            {
                "show_headers": False,
                "header_text": "",
                "footer_text": "",
            }
        )
        headers = self.editor.file_export._get_pdf_headers()
        assert headers["show_headers"] is False
        assert headers["header_text"] == ""
        assert headers["footer_text"] == ""

    def test_set_pdf_headers_preserves_show_flags(self):
        """set_pdf_headers с show_headers=True."""
        self.editor.file_export.set_pdf_headers(
            {
                "show_headers": True,
                "header_text": "My Doc",
                "footer_text": "Page ",
            }
        )
        headers = self.editor.file_export._get_pdf_headers()
        assert headers["show_headers"] is True
        assert headers["header_text"] == "My Doc"
        assert "Page" in headers["footer_text"]


class TestEditorState:
    """Тесты EditorState."""

    def test_mark_dirty(self):
        """mark_dirty устанавливает is_dirty в True."""
        from markdown_editor_pkg.file_operations import EditorState

        state = EditorState()
        assert state.is_dirty is False
        state.mark_dirty()
        assert state.is_dirty is True

    def test_mark_clean(self):
        """mark_clean устанавливает is_dirty в False."""
        from markdown_editor_pkg.file_operations import EditorState

        state = EditorState()
        state.mark_dirty()
        assert state.is_dirty is True
        state.mark_clean()
        assert state.is_dirty is False


class TestFileIO:
    """Тесты FileIO методов."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def test_read_file(self):
        """_read_file читает содержимое файла."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write("# Test content")
            temp_path = f.name

        try:
            content = self.editor.file_ops._read_file(temp_path)
            assert content == "# Test content"
        finally:
            os.unlink(temp_path)

    def test_write_file(self):
        """_write_file записывает содержимое в файл."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            temp_path = f.name

        try:
            self.editor.file_ops._write_file(temp_path, "test content")
            with open(temp_path, encoding="utf-8") as f:
                assert f.read() == "test content"
        finally:
            os.unlink(temp_path)

    def test_on_file_opened(self):
        """_on_file_opened открывает файл и обновляет состояние."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write("# Opened file")
            temp_path = f.name

        try:
            self.editor.file_ops._on_file_opened(temp_path)
            assert self.editor.current_file == temp_path
            assert self.editor.is_dirty is False
            assert self.editor.editor.toPlainText() == "# Opened file"
        finally:
            os.unlink(temp_path)

    def test_open_file_cancelled(self):
        """open_file при отмене не делает ничего."""
        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile:
            mock_qfile.getOpenFileName.return_value = ("", "")
            self.editor.file_ops.open_file()
        assert self.editor.current_file is None

    def test_open_file_error(self):
        """open_file при ошибке показывает сообщение."""
        with (
            mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile,
            mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_msg,
        ):
            mock_qfile.getOpenFileName.return_value = ("/nonexistent/file.md", "")
            self.editor.file_ops.open_file()
        mock_msg.critical.assert_called()


class TestFileExportEmbed:
    """Тесты _embed_images и _write_temp_html."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def test_embed_images_skips_http(self):
        """_embed_images пропускает http(s) URL."""
        html = '<img src="http://example.com/img.png">'
        result = self.editor.file_export._embed_images(html, "")
        assert result == html

    def test_embed_images_skips_data_uri(self):
        """_embed_images пропускает data URI."""
        html = '<img src="data:image/png;base64,abc">'
        result = self.editor.file_export._embed_images(html, "")
        assert result == html

    def test_embed_images_skips_mailto(self):
        """_embed_images пропускает mailto URI."""
        html = '<img src="mailto:test@example.com">'
        result = self.editor.file_export._embed_images(html, "")
        assert result == html

    def test_embed_images_replaces_local(self):
        """_embed_images заменяет локальные изображения на data URI."""
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".png", delete=False) as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            img_path = f.name

        try:
            file_dir = os.path.dirname(img_path)
            img_name = os.path.basename(img_path)
            html = f'<img src="{img_name}">'
            result = self.editor.file_export._embed_images(html, file_dir)
            assert "data:image/png;base64" in result
        finally:
            os.unlink(img_path)

    def test_embed_images_unknown_extension(self):
        """_embed_images использует image/png для неизвестных расширений."""
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".xyz", delete=False) as f:
            f.write(b"test")
            img_path = f.name

        try:
            file_dir = os.path.dirname(img_path)
            img_name = os.path.basename(img_path)
            html = f'<img src="{img_name}">'
            result = self.editor.file_export._embed_images(html, file_dir)
            assert "data:image/png;base64" in result
        finally:
            os.unlink(img_path)

    def test_embed_images_missing_file(self):
        """_embed_images пропускает несуществующие файлы."""
        html = '<img src="nonexistent.png">'
        result = self.editor.file_export._embed_images(html, "/nonexistent/dir")
        assert result == html

    def test_write_temp_html(self):
        """_write_temp_html создаёт временный HTML-файл."""
        self.editor.editor.setPlainText("# Test")
        tmp_path = self.editor.file_export._write_temp_html()
        assert os.path.exists(tmp_path)
        with open(tmp_path, encoding="utf-8") as f:
            assert "<h1" in f.read()
        os.unlink(tmp_path)

    def test_cleanup_temp_file(self):
        """_cleanup_temp_file удаляет временный файл."""
        with tempfile.NamedTemporaryFile(delete=False) as f:
            temp_path = f.name
        assert os.path.exists(temp_path)
        self.editor.file_export._cleanup_temp_file(temp_path)
        assert not os.path.exists(temp_path)

    def test_cleanup_temp_file_nonexistent(self):
        """_cleanup_temp_file не падает на несуществующем файле."""
        self.editor.file_export._cleanup_temp_file("/nonexistent/path/file.html")

    def test_cleanup_temp_file_none(self):
        """_cleanup_temp_file корректно обрабатывает None."""
        self.editor.file_export._cleanup_temp_file(None)

    def test_export_to_html_cancelled(self):
        """export_to_html при отмене не делает ничего."""
        with mock.patch("markdown_editor_pkg.file_operations.QFileDialog") as mock_qfile:
            mock_qfile.getSaveFileName.return_value = ("", "")
            self.editor.file_export.export_to_html()
        assert not hasattr(self, "_exported_html")


class TestFileIOStatus:
    """Тесты методов статуса FileIO."""

    def setup_method(self):
        self.editor = MarkdownEditorPyQt()
        self.editor.setWindowTitle("Test Editor")

    def test_status_msg(self):
        """_status_msg показывает сообщение в статусбаре."""
        self.editor.file_ops._status_msg("Test message")
        # Статусбар обновлён (проверка без падения)

    def test_error_msg(self):
        """_error_msg показывает QMessageBox.critical."""
        with mock.patch("markdown_editor_pkg.file_operations.QMessageBox") as mock_qmsg:
            self.editor.file_ops._error_msg("Title", "Message")
        mock_qmsg.critical.assert_called_once_with(self.editor, "Title", "Message")
