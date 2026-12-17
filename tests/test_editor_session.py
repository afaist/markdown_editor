"""Tests for editor_session module."""

from unittest import mock


class TestSessionHandler:
    """Тесты SessionHandler."""

    def test_init(self, markdown_editor):
        """SessionHandler инициализируется с ссылкой на editor."""
        handler = markdown_editor.session_handler
        assert handler.editor is markdown_editor

    def test_save_session_calls_settings(self, markdown_editor):
        """save_session вызывает Settings.set()."""
        handler = markdown_editor.session_handler

        with mock.patch("markdown_editor_pkg.editor_session.Settings") as mock_settings:
            mock_instance = mock.Mock()
            mock_settings.return_value = mock_instance
            handler.save_session("/path/to/file.md")
            mock_instance.set.assert_called_once_with("last_file", "/path/to/file.md")

    def test_load_session_file_not_exists(self, markdown_editor):
        """load_session не делает ничего если файл не существует."""
        handler = markdown_editor.session_handler

        with mock.patch("markdown_editor_pkg.editor_session.Settings") as mock_settings:
            mock_instance = mock.Mock()
            mock_settings.return_value = mock_instance
            mock_instance.get.return_value = "/nonexistent/file.md"
            with mock.patch("os.path.exists", return_value=False):
                # Не должно вызвать исключение
                handler.load_session()

    def test_load_session_file_exists(self, markdown_editor, tmp_md):
        """load_session загружает существующий файл."""
        # Создаём тестовый файл
        tmp_md.write_text("# Test Content")

        handler = markdown_editor.session_handler

        with mock.patch("markdown_editor_pkg.editor_session.Settings") as mock_settings:
            mock_instance = mock.Mock()
            mock_settings.return_value = mock_instance
            mock_instance.get.return_value = str(tmp_md)

            handler.load_session()

            assert markdown_editor.editor.toPlainText() == "# Test Content"
            assert markdown_editor.current_file == str(tmp_md)
            assert markdown_editor.is_dirty is False

    def test_load_session_corrupted_file(self, markdown_editor):
        """load_session корректно обрабатывает нечитаемый файл."""
        handler = markdown_editor.session_handler

        with mock.patch("markdown_editor_pkg.editor_session.Settings") as mock_settings:
            mock_instance = mock.Mock()
            mock_settings.return_value = mock_instance
            mock_instance.get.return_value = "/path/to/corrupted.md"

        with (
            mock.patch("os.path.exists", return_value=True),
            mock.patch(
                "builtins.open", side_effect=UnicodeDecodeError("utf-8", b"", 0, 1, "test reason")
            ),
        ):
            # Должен обработать ошибку без падения
            # logger.exception вызывается внутри
            handler.load_session()
