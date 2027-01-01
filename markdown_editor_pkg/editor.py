"""Main MarkdownEditorPyQt class — thin wrapper assembling components."""

from __future__ import annotations

import json
import logging
import os
from typing import TYPE_CHECKING, ClassVar

from markdown_editor_pkg.editor_markdown_menu import MarkdownMenuBuilder

logger = logging.getLogger(__name__)

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QMainWindow, QPlainTextEdit

from markdown_editor_pkg.editor_close import CloseHandler
from markdown_editor_pkg.editor_components import MenuBuilder, ToolbarBuilder, UIBuilder
from markdown_editor_pkg.editor_events import EventHandler
from markdown_editor_pkg.editor_find import FindReplaceHandler
from markdown_editor_pkg.editor_help import HelpHandler
from markdown_editor_pkg.editor_session import SessionHandler
from markdown_editor_pkg.editor_themes import ThemeFontHandler
from markdown_editor_pkg.editor_update import UpdateHandler
from markdown_editor_pkg.examples_downloader import ExamplesDownloader
from markdown_editor_pkg.file_operations import EditorState, FileExport, FileIO
from markdown_editor_pkg.i18n import tr
from markdown_editor_pkg.latex_processor import LaTeXProcessor
from markdown_editor_pkg.markdown_renderer import MarkdownRenderer
from markdown_editor_pkg.markdown_validator import MarkdownValidator
from markdown_editor_pkg.recent_files import RecentFilesManager
from markdown_editor_pkg.resource_path import get_base_dir
from markdown_editor_pkg.scroll_sync import ScrollSyncManager
from markdown_editor_pkg.spell_checker import SpellCheckerHandler
from markdown_editor_pkg.text_insertions import TextInsertions
from markdown_editor_pkg.themes import ThemesManager

if TYPE_CHECKING:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import (
        QComboBox,
        QFrame,
        QLabel,
        QPushButton,
        QSplitter,
        QStatusBar,
        QTextEdit,
    )

    from markdown_editor_pkg.editor_events import EventHandler


class MarkdownEditorPyQt(QMainWindow):
    """Основной класс редактора Markdown с предпросмотром на PyQt6.

    Это тонкая обёртка, которая собирает компоненты и делегирует им работу.
    """

    def __init__(self, initial_file: str | None = None) -> None:
        """Инициализация редактора: создание компонентов, таймеров и загрузка сессии.

        Args:
            initial_file: Путь к файлу для открытия при запуске (из CLI или "Open with").
        """
        super().__init__()
        logger.info("Initializing MarkdownEditorPyQt")
        self._initial_file: str | None = initial_file
        self.setWindowTitle(tr("Markdown Editor (PyQt6)"))

        # Виджеты (заполняются UIBuilder)
        self.editor: QTextEdit | QPlainTextEdit
        self.preview: QWebEngineView
        self.splitter: QSplitter
        self.editor_frame: QFrame
        self.preview_frame: QFrame
        self._statusbar_ref: QStatusBar | None = None
        self.file_name_label: QLabel | None = None
        self.char_count_label: QLabel | None = None
        self.word_count_label: QLabel | None = None
        self.validation_label: QLabel | None = None
        self.font_combo: QComboBox | None = None
        self.font_size_label: QLabel | None = None
        self.font_increase_btn: QPushButton | None = None
        self.font_decrease_btn: QPushButton | None = None
        self.heading_combo: QComboBox | None = None
        self.style_combo: QComboBox | None = None
        self.list_style_combo: QComboBox | None = None
        self.insert_combo: QComboBox | None = None
        self.export_combo: QComboBox | None = None
        self.preview_theme_label: QLabel | None = None
        self.editor_theme_label: QLabel | None = None
        self.theme_label: QLabel | None = None

        # Scroll sync
        self.scroll_sync = ScrollSyncManager(self)

        # Подмодули
        self.theme_manager = ThemesManager()
        self.renderer = MarkdownRenderer(themes=self.theme_manager)
        self.latex_processor = LaTeXProcessor()
        self.validator = MarkdownValidator()
        # EditorState — единый контекст состояния файлов
        self._file_state = EditorState()
        self._update_window_title()

        # Менеджер недавно открытых файлов
        self.recent_files_manager = RecentFilesManager()

        self.file_io = FileIO(
            editor=self,
            statusbar=None,
            renderer=self.renderer,
            state=self._file_state,
            recent_files=self.recent_files_manager,
        )
        self.file_export = FileExport(
            editor=self, statusbar=None, renderer=self.renderer, state=self._file_state
        )

        # file_ops для обратной совместимости
        self.file_ops = self.file_io
        self.text_insertions = TextInsertions(editor=self)

        # Таймеры
        self.auto_save_timer = QTimer()
        self.auto_save_timer.timeout.connect(self.file_ops.save_file)
        self.auto_save_timer.setSingleShot(True)

        self.preview_timer = QTimer()
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.update_preview)

        # Компоненты
        self.ui_builder = UIBuilder(self)
        self.toolbar_builder = ToolbarBuilder(self)
        self.menu_builder = MenuBuilder(self)
        self.markdown_menu_builder = MarkdownMenuBuilder(self)
        self.event_handler = EventHandler(self)
        self.session_handler = SessionHandler(self)
        self.help_handler = HelpHandler(self)
        self.examples_downloader = ExamplesDownloader(self)
        self.theme_font_handler = ThemeFontHandler(self)
        self.find_replace_handler = FindReplaceHandler(self)
        self.close_handler = CloseHandler(self)
        # SpellCheckerHandler создаём до init_ui() — MenuBuilder читает is_enabled
        self.spell_checker = SpellCheckerHandler(self)

        # Update handler
        self.update_handler = UpdateHandler(self)

        # Auto-check updates timer (5 seconds after start)
        self._update_check_timer = QTimer()
        self._update_check_timer.setSingleShot(True)
        self._update_check_timer.timeout.connect(self._check_for_updates)

        # Инициализация
        try:
            self.init_ui()
        except Exception:
            logger.critical("Failed to initialize UI", exc_info=True)
            raise

        # Подключаем сигналы орфографии после создания editor.editor
        self.spell_checker.connect_signals()

        # Подменяю ссылку на statusbar в file_ops
        self.file_io._statusbar = self._statusbar_ref
        self.file_export._statusbar = self._statusbar_ref

        # Загрузка настроек (темы, шрифт)
        try:
            self._load_settings()
        except Exception:
            logger.warning("Failed to load settings, using defaults", exc_info=True)

        # Загрузка последней сессии
        try:
            self.session_handler.load_session()
        except Exception:
            logger.warning("Failed to load session", exc_info=True)

        # Открытие файла из CLI (переопределяет сессию)
        if self._initial_file and os.path.exists(self._initial_file):
            logger.info("Opening initial file from CLI: %s", self._initial_file)
            try:
                self.file_io._on_file_opened(self._initial_file)
            except Exception:
                logger.exception("Failed to open initial file: %s", self._initial_file)
        elif self._initial_file:
            logger.warning("Initial file does not exist: %s", self._initial_file)

        # Auto-check updates after 5 seconds
        self._update_check_timer.start(5000)

        logger.info("Editor initialization complete")

    # ─── Публичный API компонентов (обёртки) ───────────────────────────

    def init_ui(self) -> None:
        """Инициализация интерфейса (делегирование компонентам)."""
        self.ui_builder.build()
        self.toolbar_builder.build()
        self.menu_builder.build()
        # Инициализация синхронизации прокрутки
        self.init_scroll_sync()

    def _load_settings(self) -> None:
        """Загрузить сохранённые настройки тем и шрифтов из Settings."""
        from markdown_editor_pkg.settings import Settings

        settings = Settings()

        # Тема предпросмотра
        saved_theme = settings.get("theme", "light")
        self.theme_manager.set_preview_theme(saved_theme, persist=False)

        # Тема редактора
        saved_editor_theme = settings.get("editor_theme", "light")
        self.theme_manager.set_editor_theme(saved_editor_theme, self.editor, persist=False)

        # Обновить метку тем
        if self.theme_label is not None:
            self.theme_label.setText(
                f"{tr('Themes')}: {tr('editor')} - {self.theme_manager.editor_theme.capitalize()}, "
                f"{tr('preview')} - {self.theme_manager.theme_name.capitalize()}"
            )

        # Шрифт
        saved_font = settings.get("editor_font", "Consolas")
        saved_font_size = settings.get("editor_font_size", 11)
        self.theme_manager.set_font(saved_font, saved_font_size, self.editor, persist=False)
        self.theme_font_handler._update_font_size_label()
        if self.font_combo is not None:
            font_idx = self.font_combo.findText(saved_font, Qt.MatchFlag.MatchExactly)
            if font_idx >= 0:
                self.font_combo.setCurrentIndex(font_idx)

        # Номера строк
        show_ln = settings.get("show_line_numbers", False)
        # mypy: set_show_line_numbers is on MarkdownTextEdit, not base QTextEdit/QPlainTextEdit
        self.editor.set_show_line_numbers(bool(show_ln))  # type: ignore[union-attr]

        # Размер окна
        from PyQt6.QtGui import QGuiApplication

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            screen_size = screen.size()
        else:
            screen_size = None

        saved_w = settings.get("window_width", 1400)
        saved_h = settings.get("window_height", 800)

        if screen_size is not None:
            if saved_w > screen_size.width() or saved_h > screen_size.height():
                self.showFullScreen()
            else:
                self.resize(saved_w, saved_h)
        else:
            self.resize(saved_w, saved_h)

    # Обработчики событий
    def on_text_change(self) -> None:
        """Обработка изменения текста (делегирование)."""
        try:
            self.event_handler.on_text_change()
        except Exception:
            logger.exception("Error on text change")

    def update_file_status(self) -> None:
        """Обновить статус файла (делегирование)."""
        self.event_handler.update_file_status()
        self._update_window_title()

    def _update_window_title(self) -> None:
        """Обновить заголовок окна с именем файла и статусом."""
        base_title = tr("Markdown Editor (PyQt6)")
        filename = (
            os.path.basename(self._file_state.current_file) if self._file_state.current_file else ""
        )
        if filename:
            if self._file_state.is_dirty:
                self.setWindowTitle(f"*{filename} — {base_title}")
            else:
                self.setWindowTitle(f"{filename} — {base_title}")
        else:
            if self._file_state.is_dirty:
                self.setWindowTitle(f"*{tr('Untitled')} — {base_title}")
            else:
                self.setWindowTitle(base_title)

    def update_preview(self) -> None:
        """Обновить предпросмотр (делегирование)."""
        try:
            self.event_handler.update_preview()
        except Exception:
            logger.exception("Error updating preview")

    def update_char_count(self) -> None:
        """Обновить счётчики (делегирование)."""
        self.event_handler.update_char_count()

    def update_validation(self) -> None:
        """Обновить статус валидации Markdown (делегирование)."""
        self.event_handler.update_validation()

    def on_cursor_position_changed(self) -> None:
        """Синхронизация предпросмотра с позицией курсора (делегирование)."""
        self.event_handler.on_cursor_position_changed()

    def init_scroll_sync(self) -> None:
        """Инициализация синхронизации прокрутки между редактором и превью."""
        self.scroll_sync.init()

    def on_preview_scroll(self, scroll_pct: float) -> None:
        """Обработчик скролла превью (для обратной совместимости)."""
        self.event_handler.on_preview_scroll(scroll_pct)

    def _set_editor_text_without_dirty(self, text: str) -> None:
        """Установка текста без is_dirty (делегирование)."""
        self.event_handler.set_editor_text_without_dirty(text)

    # Темы и шрифты
    def _toggle_theme(self) -> None:
        self.theme_font_handler.toggle_theme()

    def set_theme(self, theme_name: str) -> None:
        """Установить тему предпросмотра."""
        self.theme_font_handler.set_theme(theme_name)

    def _toggle_editor_theme(self) -> None:
        self.theme_font_handler.toggle_editor_theme()

    def set_editor_theme(self, theme_name: str) -> None:
        """Установить тему редактора."""
        self.theme_font_handler.set_editor_theme(theme_name)

    def _on_font_changed(self, family: str) -> None:
        self.theme_font_handler.on_font_changed(family)

    def _increase_font(self) -> None:
        self.theme_font_handler.increase_font()

    def _decrease_font(self) -> None:
        self.theme_font_handler.decrease_font()

    def _reset_font(self) -> None:
        self.theme_font_handler.reset_font()

    # Номера строк
    def _toggle_line_numbers(self, checked: bool) -> None:
        """Обработчик сигнала triggered(bool) от QAction.

        Аргумент checked — уже новое состояние, устанавливаем его напрямую.
        """
        # mypy: set_show_line_numbers is on MarkdownTextEdit, not base QTextEdit/QPlainTextEdit
        self.editor.set_show_line_numbers(checked)  # type: ignore[union-attr]
        from markdown_editor_pkg.settings import Settings

        Settings().set("show_line_numbers", checked)

    # Emoji
    def _show_emoji_picker(self) -> None:
        """Показать диалог выбора emoji."""
        from markdown_editor_pkg.emoji_picker import EmojiPickerDialog

        picker = EmojiPickerDialog(self)
        picker.emoji_selected.connect(self.text_insertions.insert_emoji)
        picker.exec()

    # Поиск
    def _find_replace(self) -> None:
        self.find_replace_handler.find_replace()

    # Орфография
    def _toggle_spell_check(self) -> None:
        """Переключить проверку орфографии."""
        self.spell_checker.toggle()

    # Сессия
    def save_last_session(self, filepath: str) -> None:
        """Сохранить путь к файлу в сессии (обёртка)."""
        self.session_handler.save_session(filepath)

    def load_last_session(self) -> None:
        """Загрузить последнюю сессию (обёртка)."""
        self.session_handler.load_session()

    # Справка
    def _show_about(self) -> None:
        self.help_handler.show_about()

    def _show_shortcuts(self) -> None:
        self.help_handler.show_shortcuts()

    def _show_markdown_help(self) -> None:
        self.help_handler.show_markdown_help()

    def _show_download_examples(self) -> None:
        self.examples_downloader.download_examples()

    def _check_for_updates(self) -> None:
        """Check for updates (called by QTimer)."""
        try:
            self.update_handler.check_for_updates()
        except Exception:
            logger.warning("Update check failed", exc_info=True)

    def _show_restart_notification(self) -> None:
        """Show a notification that UI text will update on next restart."""
        from PyQt6.QtWidgets import QMessageBox

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle(tr("Language Changed"))
        msg.setText(tr("Language changed. Some UI elements will update after restart."))
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()

    def _show_gpu_restart_notification(self) -> None:
        """Show a notification that GPU settings require a restart."""
        from PyQt6.QtWidgets import QMessageBox

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle(tr("GPU Acceleration Changed"))
        msg.setText(
            tr(
                "GPU acceleration setting changed. The application must be restarted for changes to take effect."
            )
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()

    # Синхронизация редактора и предпросмотра
    def _scroll_preview_to_cursor(self) -> None:
        """Прокручивает предпросмотр к строке, где находится курсор.

        Вызывается из update_preview после обновления HTML, чтобы ID заголовков
        уже были доступны в DOM.
        """
        try:
            cursor = self.editor.textCursor()
            block = cursor.block()
            line_text = block.text().strip()
            if not line_text or not line_text.startswith("#"):
                return

            # Генерируем якорь как python-markdown toc extension:
            # lowercase, пробелы -> -, только алфавит+цифры+дефисы
            md_anchor = line_text.lstrip("#").strip().lower()
            md_anchor = md_anchor.replace(" ", "-")
            md_anchor = "".join(c if c.isalnum() or c == "-" else "" for c in md_anchor)
            while "--" in md_anchor:
                md_anchor = md_anchor.replace("--", "-")
            md_anchor = md_anchor.strip("-")
            if not md_anchor:
                return

            js = f"""
(function() {{
    var anchor = {json.dumps(md_anchor)};
    var el = document.getElementById(anchor);
    if (!el) {{
        var all = document.querySelectorAll('[id]');
        for (var i = 0; i < all.length; i++) {{
            if (all[i].id === anchor) {{
                el = all[i];
                break;
            }}
        }}
    }}
    if (el) {{
        el.scrollIntoView({{behavior: 'smooth', block: 'start'}});
    }}
}})();
"""
            if self.preview is not None:
                page = self.preview.page()
                if page is not None:
                    page.runJavaScript(js)

        except Exception:
            logger.exception("Scroll sync error in _scroll_preview_to_cursor")

    # Закрытие
    def closeEvent(self, event_: QCloseEvent | None) -> None:  # type: ignore[reportIncompatibleMethodOverride]
        """Обработчик закрытия окна: проверка чистоты и сохранение сессии."""
        logger.info("Closing editor, current_file=%s", self._file_state.current_file)
        self.scroll_sync.stop_timers()
        try:
            self.close_handler.on_close(event_)
        except Exception:
            logger.critical("Error during close", exc_info=True)
            if event_ is not None:
                event_.accept()

    # ─── Обратная совместимость (для старых тестов) ─────────────────────

    @property
    def current_file(self) -> str | None:
        return self._file_state.current_file

    @current_file.setter
    def current_file(self, value: str | None) -> None:
        """Установить текущий путь к файлу."""
        self._file_state.current_file = value

    @property
    def is_dirty(self) -> bool:
        """Флаг наличия несохранённых изменений.

        Вычисляется автоматически: True если текущий текст отличается
        от последнего сохранённого содержимого.
        """
        current_text = self.editor.toPlainText()
        saved = self._file_state._last_saved_content
        # _DIRTY_MARKER = принудительный dirty (установлен через setter is_dirty = True)
        if saved == self._DIRTY_MARKER:
            return True
        # None = файл никогда не был сохранён, эквивалентно пустому содержимому
        if saved is None:
            saved = ""
        # Если файл никогда не был сохранён и пользователь ещё не редактировал — чистый
        if self._file_state._last_saved_content is None and not self._file_state._has_been_edited:
            return False
        return current_text != saved

    @is_dirty.setter
    def is_dirty(self, value: bool) -> None:
        """Установить флаг наличия несохранённых изменений.

        Используется для обратной совместимости с тестами.
        """
        if value:
            # is_dirty=True → принудительно dirty (маркер)
            self._file_state._last_saved_content = self._DIRTY_MARKER
        else:
            # is_dirty=False → содержимое сохранено
            self._file_state._last_saved_content = self.editor.toPlainText()
        self._file_state.is_dirty = value

    @staticmethod
    def _dirty_marker() -> str:
        """Special marker for forced dirty state (setter compatibility)."""
        return "\x00_DIRTY_MARKER\x00"

    # Alias for use in property
    _DIRTY_MARKER: ClassVar[str] = "\x00_DIRTY_MARKER\x00"

    @property
    def theme_name(self) -> str:
        """Для совместимости: имя текущей темы предпросмотра."""
        return self.theme_manager.theme_name

    @property
    def editor_theme(self) -> str:
        """Для совместимости: имя текущей темы редактора."""
        return self.theme_manager.editor_theme

    @property
    def display_math_cache(self) -> list:
        """Для совместимости: кэш блочных формул."""
        return self.latex_processor.display_math_cache

    @display_math_cache.setter
    def display_math_cache(self, value: list) -> None:
        """Установить кэш блочных формул LaTeX."""
        self.latex_processor.display_math_cache = value

    @property
    def inline_math_cache(self) -> list:
        """Для совместимости: кэш встроенных формул."""
        return self.latex_processor.inline_math_cache

    @inline_math_cache.setter
    def inline_math_cache(self, value: list) -> None:
        """Установить кэш встроенных формул LaTeX."""
        self.latex_processor.inline_math_cache = value

    def process_latex_before_markdown(self, text: str) -> str:
        """Для совместимости: обработка LaTeX перед конвертацией Markdown."""
        return self.latex_processor.process(text)

    def render_markdown(self, text: str, theme_name: str = "light") -> str:
        """Для совместимости: рендеринг Markdown в HTML."""
        return self.renderer.render(
            text,
            theme_name=theme_name,
            base_dir=get_base_dir(),
        )

    def toggle_theme(self) -> None:
        """Для совместимости: переключить тему предпросмотра."""
        self._toggle_theme()
