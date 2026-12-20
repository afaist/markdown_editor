"""Session Handler — управление сессиями."""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING

from markdown_editor_pkg.settings import Settings

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

logger = logging.getLogger(__name__)


class SessionHandler:
    """Обработчик сессий: сохранение/загрузка последнего файла."""

    def __init__(self, editor: MarkdownEditorPyQt):
        """Инициализация обработчика сессий.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self.editor = editor

    def save_session(self, filepath: str) -> None:
        """Сохранить путь к файлу в сессии через Settings.

        Args:
            filepath: Абсолютный путь к сохранённому файлу.
        """
        Settings().set("last_file", filepath)

    def load_session(self) -> None:
        """Загрузить последнюю сессию: открыть последний файл, если он существует.

        Читает содержимое последнего файла, устанавливает текст в редактор,
        обновляет статус и предпросмотр. Открывает файл только если включена
        настройка open_last_file_on_start.
        """
        settings = Settings()
        open_last = bool(settings.get("open_last_file_on_start", True))
        if not open_last:
            logger.debug("Open last file on start is disabled, skipping")
            return

        last_file = settings.get("last_file", "")
        if last_file and os.path.exists(last_file):
            self.editor.preview_timer.stop()
            try:
                with open(last_file, encoding="utf-8") as f:
                    content = f.read()
                self.editor._set_editor_text_without_dirty(content)
                self.editor.current_file = last_file
                self.editor.is_dirty = False
                self.editor.update_preview()
                self.editor.update_char_count()
                self.editor.update_validation()
                self.editor.update_file_status()
            except (OSError, UnicodeDecodeError):
                logger.exception("Ошибка при загрузке сессии")
