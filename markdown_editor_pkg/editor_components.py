"""UI combiners for MarkdownEditorPyQt — building the interface from components.

Contains:
- UIBuilder — creates main UI (splitter, editor, preview, statusbar)
- ToolbarBuilder — creates the toolbar
- MenuBuilder — creates menus (File, Edit, View, Help)
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QAction, QFont, QKeySequence, QTextCursor
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from markdown_editor_pkg.editor_keypress import MarkdownTextEdit
from markdown_editor_pkg.i18n import tr

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt
    from markdown_editor_pkg.markdown_validator import ValidationReport


class PreviewPage(QWebEnginePage):
    """Кастомная QWebEnginePage, разрешающая view-source: навигацию."""

    def acceptNavigationRequest(self, *args) -> bool:  # type: ignore[reportIncompatibleMethodOverride]
        # args: (self, url, nav_type, is_main_frame)
        if len(args) >= 2 and isinstance(args[1], QUrl):
            url = args[1]
            if url.scheme() in ("view-source", "data"):
                return True
        return super().acceptNavigationRequest(*args)  # type: ignore[arg-type]


class ValidationLabel(QLabel):
    """QLabel с поддержкой клика для показа деталей валидации."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._validation_report = None  # type: ignore[attr-defined]

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._show_validation_dialog()
        super().mousePressEvent(event)

    def _show_validation_dialog(self) -> None:
        report = getattr(self, "_validation_report", None)
        if report is None:
            return

        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTextEdit, QVBoxLayout

        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Markdown Validation"))
        dialog.setMinimumSize(500, 400)

        layout = QVBoxLayout(dialog)

        title = QLabel(tr("Validation Report"))
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)

        summary_parts: list[str] = []
        if report.error_count:
            summary_parts.append(f"{tr('Errors')}: {report.error_count}")
        if report.warning_count:
            summary_parts.append(f"{tr('Warnings')}: {report.warning_count}")
        if report.info_count:
            summary_parts.append(f"{tr('Info')}: {report.info_count}")
        if not summary_parts:
            summary_parts.append(tr("No issues found"))

        summary_label = QLabel(", ".join(summary_parts))
        summary_label.setStyleSheet("color: #555;")
        layout.addWidget(summary_label)

        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setHtml(report.details_html)
        text_edit.setStyleSheet(
            "font-family: monospace; font-size: 11px; padding: 8px; "
            "background: #f8f8f8; border: 1px solid #ddd; border-radius: 4px;"
        )
        layout.addWidget(text_edit)

        # Показываем информацию о возможности исправления
        fixable = self._get_fixable_issues(report)
        if fixable:
            fix_label = QLabel(tr("These issues can be auto-fixed:"))
            fix_label.setStyleSheet("color: #228822; font-weight: bold; margin-top: 6px;")
            layout.addWidget(fix_label)

            fix_list = QTextEdit()
            fix_list.setReadOnly(True)
            fix_list.setPlainText(fixable)
            fix_list.setStyleSheet(
                "font-family: monospace; font-size: 11px; padding: 6px; "
                "background: #f0fff0; border: 1px solid #a0d0a0; border-radius: 4px;"
            )
            fix_list.setMaximumHeight(80)
            layout.addWidget(fix_list)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(dialog.accept)
        layout.addWidget(button_box)

        dialog.exec()

    @staticmethod
    def _get_fixable_issues(report: ValidationReport) -> str:
        """Возвращает список автоматически исправляемых проблем.

        Args:
            report: Отчёт валидации.

        Returns:
            Многострочный текст со списком исправляемых проблем.
        """
        seen: set[str] = set()
        result: list[str] = []
        for issue in report.issues:
            if not issue.fixable:
                continue
            key = issue.category
            if key not in seen:
                seen.add(key)
                if key == "leading_blank":
                    result.append(tr("- Leading blank lines"))
                elif key == "trailing_whitespace":
                    result.append(tr("- Trailing whitespace"))
                elif key == "consecutive_blank":
                    result.append(tr("- Multiple consecutive blank lines"))
        return "\n".join(result)


class UIBuilder:
    """Создаёт основной UI: сплиттер, редактор, предпросмотр, статусбар."""

    def __init__(self, editor: MarkdownEditorPyQt) -> None:
        """Инициализация сборщика UI.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self._editor = editor

    def build(self, parent: QMainWindow | None = None) -> None:
        """Собрать весь UI и добавить его в parent (MarkdownEditorPyQt).

        Создаёт сплиттер с редактором и превью, строит строку состояния
        и подключает сигналы editor.textChanged.

        Args:
            parent: Родительский QMainWindow; по умолчанию используется self._editor.
        """
        p = parent or self._editor
        self._build_splitter(p)
        self._build_statusbar(p)
        self._connect_signals(p)

    def _build_splitter(self, parent: QMainWindow) -> None:
        """Создать QSplitter с редактором и предпросмотром."""
        splitter = QSplitter(Qt.Orientation.Horizontal)
        parent.setCentralWidget(splitter)

        # -- Редактор --
        editor_frame = QFrame()
        editor_layout = QVBoxLayout()
        editor_layout.setSpacing(0)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_frame.setLayout(editor_layout)

        editor_label = QLabel(tr("Editor Markdown"))
        editor_label.setStyleSheet("background-color: #f0f0f0; color: #333333;")
        editor_label.setMinimumHeight(25)
        editor_label.setMaximumHeight(25)
        editor_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        editor_layout.addWidget(editor_label)

        text_edit = MarkdownTextEdit()
        text_edit.setFont(QFont("Consolas", 11))
        self._editor.theme_manager.set_editor_theme("light", text_edit, persist=False)
        editor_layout.addWidget(text_edit)
        self._editor.editor = text_edit  # type: ignore[assignment]

        splitter.addWidget(editor_frame)

        # -- Предпросмотр --
        preview_frame = QFrame()
        preview_layout = QVBoxLayout()
        preview_layout.setSpacing(0)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_frame.setLayout(preview_layout)

        preview_label = QLabel(tr("Preview"))
        preview_label.setStyleSheet("background-color: #f0f0f0; color: #333333;")
        preview_label.setMinimumHeight(25)
        preview_label.setMaximumHeight(25)
        preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(preview_label)

        preview = QWebEngineView()
        preview.setPage(PreviewPage(preview))
        preview.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        preview.customContextMenuRequested.connect(self._on_preview_context_menu)  # type: ignore[attr-defined]
        preview_layout.addWidget(preview)
        self._editor.preview = preview  # type: ignore[attr-defined]

        splitter.addWidget(preview_frame)
        splitter.setSizes([600, 600])

    def _build_statusbar(self, parent: QMainWindow) -> None:
        """Создать строку состояния с метками."""
        statusbar = QStatusBar()
        parent.setStatusBar(statusbar)
        self._editor._statusbar_ref = statusbar  # type: ignore[attr-defined]

        char_count_label = QLabel(tr("Characters: 0"))
        word_count_label = QLabel(tr("Words: 0"))
        validation_label = ValidationLabel("")
        validation_label.setMinimumWidth(200)
        validation_label.setToolTip(tr("Click to see details"))
        file_name_label = QLabel("")
        file_name_label.setMinimumWidth(250)
        theme_label = QLabel(f"{tr('Themes')}: {tr('editor')} - Light, {tr('preview')} - Light")
        theme_label.setMinimumWidth(300)

        statusbar.addPermanentWidget(file_name_label)
        statusbar.addPermanentWidget(char_count_label)
        statusbar.addPermanentWidget(word_count_label)
        statusbar.addPermanentWidget(validation_label)
        statusbar.addPermanentWidget(theme_label)

        self._editor.file_name_label = file_name_label  # type: ignore[attr-defined]
        self._editor.char_count_label = char_count_label  # type: ignore[attr-defined]
        self._editor.word_count_label = word_count_label  # type: ignore[attr-defined]
        self._editor.validation_label = validation_label  # type: ignore[attr-defined]
        self._editor.theme_label = theme_label  # type: ignore[attr-defined]

    def _on_preview_context_menu(self, pos) -> None:  # type: ignore[reportUnknownParameterType]
        """Обработчик контекстного меню превью — добавляем 'View page source'."""
        menu = QMenu(self._editor.preview)  # type: ignore[arg-type]

        view_source_action = QAction(tr("View page source"), menu)
        view_source_action.triggered.connect(self._show_page_source)
        menu.addAction(view_source_action)

        menu.exec(self._editor.preview.mapToGlobal(pos))  # type: ignore[arg-type]

    def _show_page_source(self) -> None:
        """Открыть исходный HTML предпросмотра в новом окне."""

        def _callback(html_content: str) -> None:
            window = QMainWindow(self._editor.preview)  # type: ignore[arg-type]
            window.setWindowTitle(tr("Page Source"))

            # Central widget with search bar + text edit
            central = QWidget()
            layout = QVBoxLayout(central)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            # Search bar
            search_bar = QWidget()
            search_layout = QHBoxLayout(search_bar)
            search_layout.setContentsMargins(4, 4, 4, 4)
            search_layout.setSpacing(4)

            search_label = QLabel(tr("Find:"))
            search_label.setStyleSheet("color: #cccccc;")
            search_edit = QLineEdit()
            search_edit.setPlaceholderText(tr("Search in source..."))
            search_edit.setMinimumWidth(250)
            search_btn = QPushButton(tr("Find:"))
            search_btn.setStyleSheet("QPushButton { padding: 2px 10px; }")
            search_btn.clicked.connect(
                lambda: self._find_in_source(text_edit, search_edit)  # type: ignore[union-attr]
            )

            search_layout.addWidget(search_label)
            search_layout.addWidget(search_edit)
            search_layout.addWidget(search_btn)
            search_layout.addStretch()

            # Text edit
            text_edit = QTextEdit()
            text_edit.setReadOnly(True)
            text_edit.setPlainText(html_content)
            text_edit.setFont(QFont("Consolas", 10))

            layout.addWidget(search_bar)
            layout.addWidget(text_edit)

            window.setCentralWidget(central)
            window.resize(800, 600)

            # Enter key triggers search
            search_edit.returnPressed.connect(
                lambda: self._find_in_source(text_edit, search_edit)  # type: ignore[union-attr]
            )

            window.show()

        self._editor.preview.page().toHtml(_callback)  # type: ignore[union-attr,arg-type]

    @staticmethod
    def _find_in_source(text_edit: QTextEdit, search_edit: QLineEdit) -> None:
        """Найти строку в QTextEdit."""
        search_text = search_edit.text()
        if not search_text:
            return

        cursor = text_edit.textCursor()
        # Если текст выделен и совпадает с поиском — ищем дальше
        if cursor.hasSelection() and cursor.selectedText() == search_text:
            cursor = text_edit.textCursor()
            cursor.setPosition(cursor.position() + len(search_text))
            text_edit.setTextCursor(cursor)

        found = text_edit.find(search_text)
        if not found:
            # С начала документа
            cursor = text_edit.textCursor()
            cursor.select(QTextCursor.SelectionType.Document)
            text_edit.setTextCursor(cursor)
            text_edit.find(search_text)

    def _connect_signals(self, parent: QMainWindow) -> None:
        """Подключить сигналы editor.textChanged."""
        parent.editor.textChanged.connect(parent.on_text_change)  # type: ignore[attr-defined]
        parent.editor.textChanged.connect(parent.update_char_count)  # type: ignore[attr-defined]
        parent.editor.textChanged.connect(parent.update_file_status)  # type: ignore[attr-defined]
        parent.editor.textChanged.connect(parent.update_validation)  # type: ignore[attr-defined]


class ToolbarBuilder:
    """Создаёт панель инструментов (QToolBar) с кнопками форматирования."""

    def __init__(self, editor: MarkdownEditorPyQt) -> None:
        """Инициализация сборщика панели инструментов.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self._editor = editor

    def build(self) -> None:
        """Собрать панель инструментов с комбобоксами, кнопками и действиями.

        Создаёт QToolBar с комбобоксами для заголовков, стилей, типов списков,
        кнопками форматирования, файловых действий и элементов управления шрифтом.
        """

        # style_sheet_lbl = "color: white;"
        style_sheet_lbl = ""

        parent = self._editor
        toolbar = QToolBar(tr("Formatting"))
        parent.addToolBar(toolbar)

        lbl_headers = QLabel(tr("Headings: "))
        lbl_headers.setStyleSheet(style_sheet_lbl)
        lbl_headers.adjustSize()
        toolbar.addWidget(lbl_headers)

        # -- Выбор уровня заголовка --
        heading_combo = QComboBox()
        for lvl in range(1, 7):
            heading_combo.addItem(f"H{lvl}")
        heading_combo.setCurrentIndex(0)
        heading_combo.setToolTip(tr("Heading level (1–6)"))
        heading_combo.activated.connect(self._on_heading_combo_activated)  # type: ignore[attr-defined]

        heading_combo.setMinimumWidth(80)
        toolbar.addWidget(heading_combo)
        parent.heading_combo = heading_combo  # type: ignore[attr-defined]
        toolbar.addSeparator()

        lbl_formating = QLabel(tr("Styles: "))
        lbl_formating.setStyleSheet(style_sheet_lbl)
        lbl_formating.adjustSize()
        toolbar.addWidget(lbl_formating)

        # -- Комбобокс стилей --
        style_combo = QComboBox()
        style_combo.addItems([tr("Bold"), tr("Italic"), tr("Strikethrough"), tr("Code")])
        style_combo.setMinimumWidth(120)
        style_combo.setToolTip(tr("Select formatting style"))
        style_combo.activated.connect(self._on_style_combo_activated)  # type: ignore[attr-defined]
        toolbar.addWidget(style_combo)
        parent.style_combo = style_combo  # type: ignore[attr-defined]
        toolbar.addSeparator()

        # -- Список: комбобокс стилей --
        lbl_list = QLabel(tr("List: "))
        lbl_list.setStyleSheet(style_sheet_lbl)
        lbl_list.adjustSize()
        toolbar.addWidget(lbl_list)

        list_style_combo = QComboBox()
        list_style_combo.addItems([tr("Bulleted"), tr("Numbered"), tr("Task List")])
        list_style_combo.setMinimumWidth(120)
        list_style_combo.setToolTip(tr("Select list style"))
        list_style_combo.activated.connect(self._on_list_style_combo_activated)  # type: ignore[attr-defined]
        toolbar.addWidget(list_style_combo)
        parent.list_style_combo = list_style_combo  # type: ignore[attr-defined]
        toolbar.addSeparator()

        # -- Комбо-бокс "Вставить" --
        lbl_insert = QLabel(tr("Insert") + ":")
        lbl_insert.setStyleSheet(style_sheet_lbl)
        lbl_insert.adjustSize()
        toolbar.addWidget(lbl_insert)

        insert_combo = QComboBox()
        insert_items: list[tuple[str, Callable[[], None]]] = [
            (tr("Quote"), lambda: parent.text_insertions.insert_text("> ")),  # type: ignore[attr-defined]
            (tr("Code"), lambda: parent.text_insertions.insert_text("```\n```")),  # type: ignore[attr-defined]
            (tr("LaTeX inline"), parent.text_insertions.insert_inline_latex),  # type: ignore[attr-defined]
            (tr("LaTeX block"), parent.text_insertions.insert_block_latex),  # type: ignore[attr-defined]
            (tr("Link"), parent.text_insertions.insert_link),  # type: ignore[attr-defined]
            (tr("Image"), parent.text_insertions.insert_image),  # type: ignore[attr-defined]
        ]
        for text, _ in insert_items:
            insert_combo.addItem(text)
        insert_combo.setMinimumWidth(140)
        insert_combo.setToolTip(tr("Insert formatting"))
        insert_combo.activated.connect(self._on_insert_combo_activated)  # type: ignore[attr-defined]
        toolbar.addWidget(insert_combo)
        parent.insert_combo = insert_combo  # type: ignore[attr-defined]
        toolbar.addSeparator()

        # -- Комбо-бокс "Экспорт" --
        export_combo = QComboBox()
        export_combo.addItem(tr("Export to PDF"), "pdf")
        export_combo.addItem(tr("Export to HTML"), "html")
        export_combo.setMinimumWidth(140)
        export_combo.setToolTip(tr("Export document"))
        export_combo.activated.connect(self._on_export_combo_activated)  # type: ignore[attr-defined]
        toolbar.addWidget(export_combo)
        parent.export_combo = export_combo  # type: ignore[attr-defined]
        toolbar.addSeparator()

        # -- Кнопка Emoji --
        emoji_btn = QPushButton("😀")
        emoji_btn.setToolTip(tr("Insert Emoji"))
        emoji_btn.setFixedWidth(32)
        emoji_btn.clicked.connect(parent._show_emoji_picker)  # type: ignore[attr-defined]
        toolbar.addWidget(emoji_btn)

        self._build_font_controls(toolbar, parent)

        # -- Сброс шрифта --
        toolbar.addSeparator()
        reset_action = QAction(tr("Reset Font"), parent)
        reset_action.setToolTip(tr("Reset font and size to defaults"))
        reset_action.triggered.connect(parent._reset_font)  # type: ignore[attr-defined]
        toolbar.addAction(reset_action)

    def _on_heading_combo_activated(self) -> None:
        """Обработчик выбора уровня заголовка в комбобоксе."""
        if self._editor.heading_combo is not None:
            level = self._editor.heading_combo.currentIndex() + 1
            self._editor.text_insertions.insert_heading(level)

    def _on_style_combo_activated(self) -> None:
        """Обработчик выбора стиля в комбобоксе."""
        parent = self._editor
        if parent.style_combo is not None:
            idx = parent.style_combo.currentIndex()
            if idx == 0:
                parent.text_insertions.insert_bold()
            elif idx == 1:
                parent.text_insertions.insert_italic()
            elif idx == 2:
                parent.text_insertions.insert_strikethrough()
            elif idx == 3:
                parent.text_insertions.insert_inline_code()

    def _on_list_style_combo_activated(self) -> None:
        """Обработчик выбора стиля списка в комбобоксе."""
        parent = self._editor
        if parent.list_style_combo is not None:
            idx = parent.list_style_combo.currentIndex()
            if idx == 0:
                parent.text_insertions.insert_unordered_list()
            elif idx == 1:
                parent.text_insertions.insert_ordered_list()
            elif idx == 2:
                parent.text_insertions.insert_task_list()

    def _on_insert_combo_activated(self) -> None:
        """Обработчик выбора элемента в комбобоксе «Вставить»."""
        parent = self._editor
        if parent.insert_combo is not None:
            idx = parent.insert_combo.currentIndex()
            insert_handlers: list[Callable[[], None]] = [
                lambda: parent.text_insertions.insert_text("> "),  # Quote
                lambda: parent.text_insertions.insert_text("```\n```"),  # Code
                parent.text_insertions.insert_inline_latex,  # LaTeX inline
                parent.text_insertions.insert_block_latex,  # LaTeX block
                parent.text_insertions.insert_link,  # Link
                parent.text_insertions.insert_image,  # Image
            ]
            if 0 <= idx < len(insert_handlers):
                insert_handlers[idx]()

    def _on_export_combo_activated(self) -> None:
        """Обработчик выбора формата в комбобоксе «Экспорт»."""
        parent = self._editor
        if parent.export_combo is not None:
            idx = parent.export_combo.currentIndex()
            if idx == 0:
                parent.file_export.export_to_pdf()
            elif idx == 1:
                parent.file_export.export_to_html()

    def _build_font_controls(self, toolbar: QToolBar, parent: QMainWindow) -> None:
        """Создать комбобокс и кнопки управления шрифтом."""
        theme_mgr = parent.theme_manager  # type: ignore[attr-defined]

        font_combo = QComboBox()
        available_fonts = theme_mgr.get_available_fonts()
        font_combo.addItems(available_fonts)

        current_family = theme_mgr.font_family
        font_idx = font_combo.findText(current_family, Qt.MatchFlag.MatchExactly)

        if font_idx >= 0:
            font_combo.setCurrentIndex(font_idx)
        else:
            consolas_idx = font_combo.findText("Consolas", Qt.MatchFlag.MatchExactly)
            if consolas_idx >= 0:
                font_combo.setCurrentIndex(consolas_idx)
            else:
                font_combo.setCurrentIndex(0)

        font_combo.currentTextChanged.connect(parent._on_font_changed)  # type: ignore[attr-defined]
        font_combo.setMinimumWidth(160)
        toolbar.addWidget(font_combo)
        parent.font_combo = font_combo  # type: ignore[attr-defined]

        # -- Размер шрифта: + --
        font_increase_btn = QPushButton("+")
        font_increase_btn.setToolTip(tr("Increase font size"))
        font_increase_btn.setFixedWidth(32)
        font_increase_btn.clicked.connect(parent._increase_font)  # type: ignore[attr-defined]
        toolbar.addWidget(font_increase_btn)
        parent.font_increase_btn = font_increase_btn  # type: ignore[attr-defined]

        # -- Отображение размера шрифта --
        font_size_label = QLabel("11")
        font_size_label.setToolTip(tr("Font size"))
        font_size_label.setFixedWidth(30)
        font_size_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar.addWidget(font_size_label)
        parent.font_size_label = font_size_label  # type: ignore[attr-defined]

        # -- Размер шрифта: - --
        font_decrease_btn = QPushButton("-")
        font_decrease_btn.setToolTip(tr("Decrease font size"))
        font_decrease_btn.setFixedWidth(32)
        font_decrease_btn.clicked.connect(parent._decrease_font)  # type: ignore[attr-defined]
        toolbar.addWidget(font_decrease_btn)
        parent.font_decrease_btn = font_decrease_btn  # type: ignore[attr-defined]


class MenuBuilder:
    """Создаёт меню: Файл, Правка, Вид, Справка."""

    def __init__(self, editor: MarkdownEditorPyQt) -> None:
        """Инициализация сборщика меню.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self._editor = editor

    def build(self) -> None:
        """Собрать все меню (File, Edit, View, Markdown, Help) и добавить в menubar."""
        parent: MarkdownEditorPyQt = self._editor
        menubar = parent.menuBar()
        assert menubar is not None

        self._build_file_menu(menubar, parent)
        self._build_edit_menu(menubar, parent)
        self._build_view_menu(menubar, parent)
        self._build_options_menu(menubar, parent)
        # Markdown menu must be before Help (Help is always last)
        self._editor.markdown_menu_builder.build()
        self._build_help_menu(menubar, parent)

    def _build_file_menu(self, menubar: QMenuBar, parent: MarkdownEditorPyQt) -> None:
        """Create File menu."""
        file_menu = menubar.addMenu(tr("File"))
        assert file_menu is not None

        self._add_action(
            file_menu,
            tr("New"),
            parent.file_ops.new_file,
            QKeySequence.StandardKey.New,
        )
        self._add_action(
            file_menu,
            tr("Open"),
            parent.file_ops.open_file,
            QKeySequence.StandardKey.Open,
        )
        # Open Recent submenu
        self._recent_files_menu = QMenu(tr("Open Recent"), file_menu)
        file_menu.addMenu(self._recent_files_menu)
        self._update_recent_files_menu(parent)
        self._add_action(
            file_menu,
            tr("Save"),
            parent.file_ops.save_file,
            QKeySequence.StandardKey.Save,
        )
        self._add_action(file_menu, tr("Save As..."), parent.file_ops.save_file_as)
        file_menu.addSeparator()
        self._add_action(
            file_menu,
            tr("Close"),
            parent.close,
            QKeySequence.StandardKey.Close,
        )
        file_menu.addSeparator()
        self._add_action(file_menu, tr("Export to HTML"), parent.file_export.export_to_html)
        self._add_action(file_menu, tr("Export to PDF"), parent.file_export.export_to_pdf)
        file_menu.addSeparator()
        self._add_action(
            file_menu,
            tr("Exit"),
            parent.close,
            QKeySequence.StandardKey.Quit,
        )

    def _build_edit_menu(self, menubar: QMenuBar, parent: MarkdownEditorPyQt) -> None:
        """Create Edit menu."""
        edit_menu = menubar.addMenu(tr("Edit"))
        assert edit_menu is not None

        self._add_action(
            edit_menu,
            tr("Undo"),
            parent.editor.undo,
            QKeySequence.StandardKey.Undo,
        )
        self._add_action(
            edit_menu,
            tr("Redo"),
            parent.editor.redo,
            QKeySequence.StandardKey.Redo,
        )
        edit_menu.addSeparator()
        self._add_action(
            edit_menu,
            tr("Cut"),
            parent.editor.cut,
            QKeySequence.StandardKey.Cut,
        )
        self._add_action(
            edit_menu,
            tr("Copy"),
            parent.editor.copy,
            QKeySequence.StandardKey.Copy,
        )
        self._add_action(
            edit_menu,
            tr("Paste"),
            parent.editor.paste,
            QKeySequence.StandardKey.Paste,
        )
        edit_menu.addSeparator()
        self._add_action(
            edit_menu,
            tr("Find and Replace"),
            parent._find_replace,
            QKeySequence.StandardKey.Find,
        )
        edit_menu.addSeparator()
        self._add_action(
            edit_menu,
            tr("Insert Image..."),
            parent.text_insertions.insert_image,
        )
        edit_menu.addSeparator()

        # Fix submenu
        fix_menu = edit_menu.addMenu(tr("Fix"))
        assert fix_menu is not None
        fix_all_action = QAction(tr("Fix All"), parent)
        fix_all_action.setShortcut(QKeySequence("Ctrl+Shift+F"))
        fix_all_action.triggered.connect(parent.event_handler.fix_all)  # type: ignore[attr-defined]
        fix_menu.addAction(fix_all_action)

        fix_ws_action = QAction(tr("Remove Trailing Whitespace"), parent)
        fix_ws_action.setShortcut(QKeySequence("Ctrl+Shift+K"))
        fix_ws_action.triggered.connect(parent.event_handler.fix_trailing_whitespace)  # type: ignore[attr-defined]
        fix_menu.addAction(fix_ws_action)

    def _build_view_menu(self, menubar: QMenuBar, parent: MarkdownEditorPyQt) -> None:
        """Создать меню Вид."""
        view_menu = menubar.addMenu(tr("View"))
        assert view_menu is not None

        self._add_action(view_menu, tr("Refresh Preview"), parent.update_preview)
        view_menu.addSeparator()

        # Line numbers
        self._line_numbers_action = QAction(tr("Show Line Numbers"), parent)
        self._line_numbers_action.setCheckable(True)
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        show_ln = bool(settings.get("show_line_numbers", False))
        self._line_numbers_action.setChecked(show_ln)
        self._line_numbers_action.triggered.connect(
            lambda checked: parent._toggle_line_numbers(checked)
        )
        view_menu.addAction(self._line_numbers_action)
        view_menu.addSeparator()

        # Preview themes
        self._add_action(view_menu, tr("Theme: Light"), lambda: parent.set_theme("light"))
        self._add_action(view_menu, tr("Theme: Dark"), lambda: parent.set_theme("dark"))
        self._add_action(view_menu, tr("Theme: Contrast"), lambda: parent.set_theme("contrast"))
        view_menu.addSeparator()
        self._add_action(view_menu, tr("Theme: Monokai"), lambda: parent.set_theme("monokai"))
        self._add_action(view_menu, tr("Theme: Dracula"), lambda: parent.set_theme("dracula"))
        self._add_action(view_menu, tr("Theme: One Dark"), lambda: parent.set_theme("one-dark"))
        self._add_action(
            view_menu, tr("Theme: GitHub Dark"), lambda: parent.set_theme("github-dark")
        )
        self._add_action(
            view_menu, tr("Theme: Solarized Dark"), lambda: parent.set_theme("solarized-dark")
        )
        view_menu.addSeparator()

        # Editor themes
        self._add_action(
            view_menu,
            tr("Editor Theme: Light"),
            lambda: parent.set_editor_theme("light"),
        )
        self._add_action(
            view_menu, tr("Editor Theme: Dark"), lambda: parent.set_editor_theme("dark")
        )
        self._add_action(
            view_menu,
            tr("Editor Theme: Contrast"),
            lambda: parent.set_editor_theme("contrast"),
        )
        view_menu.addSeparator()
        self._add_action(
            view_menu,
            tr("Editor Theme: Monokai"),
            lambda: parent.set_editor_theme("monokai"),
        )
        self._add_action(
            view_menu,
            tr("Editor Theme: Dracula"),
            lambda: parent.set_editor_theme("dracula"),
        )
        self._add_action(
            view_menu,
            tr("Editor Theme: One Dark"),
            lambda: parent.set_editor_theme("one-dark"),
        )
        self._add_action(
            view_menu,
            tr("Editor Theme: GitHub Dark"),
            lambda: parent.set_editor_theme("github-dark"),
        )
        self._add_action(
            view_menu,
            tr("Editor Theme: Solarized Dark"),
            lambda: parent.set_editor_theme("solarized-dark"),
        )
        view_menu.addSeparator()

        # Font
        self._add_action(
            view_menu,
            tr("Increase Font"),
            parent._increase_font,
            QKeySequence.StandardKey.ZoomIn,
        )
        self._add_action(
            view_menu,
            tr("Decrease Font"),
            parent._decrease_font,
            QKeySequence.StandardKey.ZoomOut,
        )
        self._add_action(
            view_menu,
            tr("Reset Font"),
            parent._reset_font,
            QKeySequence("Ctrl+0"),
        )
        view_menu.addSeparator()

    def _build_options_menu(self, menubar: QMenuBar, parent: MarkdownEditorPyQt) -> None:
        """Создать меню Параметры."""
        from markdown_editor_pkg.i18n import get_available_languages
        from markdown_editor_pkg.settings import Settings

        options_menu = menubar.addMenu(tr("Options"))
        assert options_menu is not None

        # ── Language selector ──────────────────────────────────────────
        lang_settings = Settings()
        lang_menu = options_menu.addMenu(tr("Language"))
        for lang in get_available_languages():
            lang_action = QAction(lang["name"], parent)
            lang_action.setCheckable(True)
            current_lang = lang_settings.get("language", "en")
            if lang["code"] == current_lang:
                lang_action.setChecked(True)

            def _make_lang_callback(code: str) -> Callable[[], None]:
                def _callback() -> None:
                    lang_settings.set("language", code)

                    # Сохраняем текущий файл перед перезапуском
                    if parent._file_state.current_file:
                        try:
                            content = parent.editor.toPlainText()
                            with open(parent._file_state.current_file, "w", encoding="utf-8") as f:
                                f.write(content)
                            parent._file_state.mark_saved(content)
                            logger.info(
                                "File saved before language restart: %s",
                                parent._file_state.current_file,
                            )
                        except OSError:
                            logger.exception("Failed to save file before restart")

                    # Перезапускаем приложение
                    import os
                    import sys

                    os.execv(sys.executable, [sys.executable, *sys.argv])

                return _callback

            lang_action.triggered.connect(_make_lang_callback(lang["code"]))
            assert lang_menu is not None
            lang_menu.addAction(lang_action)

        options_menu.addSeparator()

        # ── GPU acceleration toggle ────────────────────────────────────
        gpu_settings = Settings()
        _disable_gpu = bool(gpu_settings.get("disable_gpu", False))

        _gpu_action = QAction(
            tr("GPU acceleration: disabled") if _disable_gpu else tr("GPU acceleration: enabled"),
            parent,
        )
        _gpu_action.setCheckable(True)
        _gpu_action.setChecked(not _disable_gpu)

        def _toggle_gpu(checked: bool) -> None:
            gpu_settings.set("disable_gpu", not checked)
            _gpu_action.setText(
                tr("GPU acceleration: disabled") if not checked else tr("GPU acceleration: enabled")
            )
            parent._show_gpu_restart_notification()

        _gpu_action.triggered.connect(_toggle_gpu)
        options_menu.addAction(_gpu_action)

        options_menu.addSeparator()

        # ── Spell check toggle ─────────────────────────────────────────
        self._spell_check_action = QAction(tr("Spell Check"), parent)
        self._spell_check_action.setCheckable(True)
        self._spell_check_action.setChecked(parent.spell_checker.is_enabled)  # type: ignore[attr-defined]
        self._spell_check_action.triggered.connect(
            lambda checked: (
                parent.spell_checker.enable() if checked else parent.spell_checker.disable()  # type: ignore[attr-defined]
            )
        )
        options_menu.addAction(self._spell_check_action)

        # Обновляем состояние при загрузке
        parent.spell_checker._spell_check_action = self._spell_check_action  # type: ignore[attr-defined]

        # ── Open last file on start ────────────────────────────────────
        open_last_settings = Settings()
        _open_last_on_start = bool(open_last_settings.get("open_last_file_on_start", True))

        _open_last_action = QAction(tr("Open last file on start"), parent)
        _open_last_action.setCheckable(True)
        _open_last_action.setChecked(_open_last_on_start)

        def _toggle_open_last() -> None:
            new_val = not _open_last_on_start
            open_last_settings.set("open_last_file_on_start", new_val)
            _open_last_action.setChecked(new_val)

        _open_last_action.triggered.connect(_toggle_open_last)
        options_menu.addAction(_open_last_action)

        options_menu.addSeparator()

        # ── Default directory ──────────────────────────────────────────
        default_dir_menu = options_menu.addMenu(tr("Default directory"))
        assert default_dir_menu is not None

        def _change_default_directory() -> None:
            from PyQt6.QtWidgets import QFileDialog

            current = lang_settings.get("default_directory", "")
            if not current or not os.path.isdir(current):
                current = ""

            directory = QFileDialog.getExistingDirectory(
                parent,
                tr("Select default directory"),
                current,
            )
            if directory:
                lang_settings.set("default_directory", directory)
                if parent._statusbar_ref is not None:
                    parent._statusbar_ref.showMessage(
                        tr("Default directory set: {path}").format(path=directory)
                    )

        def _clear_default_directory() -> None:
            lang_settings.set("default_directory", "")
            if parent._statusbar_ref is not None:
                parent._statusbar_ref.showMessage(tr("Default directory cleared"))

        _change_action = QAction(tr("Change..."), parent)
        _change_action.triggered.connect(_change_default_directory)
        default_dir_menu.addAction(_change_action)

        _clear_action = QAction(tr("Clear"), parent)
        _clear_action.triggered.connect(_clear_default_directory)
        default_dir_menu.addAction(_clear_action)

        # ── Show settings ──────────────────────────────────────────────
        def _show_settings_dialog() -> None:
            from PyQt6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

            settings = Settings()
            all_settings = settings.get_all()

            dialog = QDialog(parent)
            dialog.setWindowTitle(tr("Settings"))
            dialog.setMinimumSize(500, 400)

            layout = QVBoxLayout(dialog)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll_content = QWidget()
            scroll_layout = QVBoxLayout(scroll_content)

            for key, value in sorted(all_settings.items()):
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 2, 0, 2)

                label = QLabel(f"<b>{key}</b>")
                value_label = QLabel(str(value))
                value_label.setWordWrap(True)

                row_layout.addWidget(label)
                row_layout.addStretch()
                row_layout.addWidget(value_label)

                scroll_layout.addWidget(row)

            scroll_layout.addStretch()
            scroll.setWidget(scroll_content)
            layout.addWidget(scroll)

            close_button = QPushButton(tr("Close"))
            close_button.clicked.connect(dialog.accept)
            layout.addWidget(close_button)

            dialog.exec()

        _show_settings_action = QAction(tr("Show settings..."), parent)
        _show_settings_action.triggered.connect(_show_settings_dialog)
        options_menu.addAction(_show_settings_action)

        options_menu.addSeparator()

        # ── Reset all settings ─────────────────────────────────────────
        def _reset_all_settings() -> None:
            result = QMessageBox.question(
                parent,
                tr("Reset settings"),
                tr("Are you sure you want to reset all settings? The application will restart."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                from pathlib import Path

                config_path = Path.home() / ".markdown_editor_config.json"

                try:
                    if config_path.exists():
                        config_path.unlink()
                        logger.info("Config file deleted: %s", config_path)
                    else:
                        logger.info("Config file not found: %s", config_path)
                except OSError:
                    logger.exception("Failed to delete config file: %s", config_path)

                # Replace current process with a new one (clears all in-memory state)
                import os
                import sys

                os.execv(sys.executable, [sys.executable, *sys.argv])

        _reset_action = QAction(tr("Reset all settings..."), parent)
        _reset_action.triggered.connect(_reset_all_settings)
        options_menu.addAction(_reset_action)

    def _build_help_menu(self, menubar: QMenuBar, parent: MarkdownEditorPyQt) -> None:
        """Создать меню Справка."""
        help_menu = menubar.addMenu(tr("Help"))
        assert help_menu is not None

        self._add_action(help_menu, tr("About"), parent._show_about)
        self._add_action(help_menu, tr("Check for Updates..."), parent._check_for_updates)
        self._add_action(help_menu, tr("Keyboard Shortcuts"), parent._show_shortcuts)
        self._add_action(help_menu, tr("Markdown Help"), parent._show_markdown_help)
        self._add_action(help_menu, tr("Download Examples"), parent._show_download_examples)

    def _update_recent_files_menu(self, parent: MarkdownEditorPyQt) -> None:
        """Обновить подменю Open Recent списками файлов."""
        from markdown_editor_pkg.recent_files import MAX_RECENT

        self._recent_files_menu.clear()
        recent = parent.recent_files_manager.get()

        if not recent:
            no_files_action = QAction(tr("No recent files"), self._recent_files_menu)
            no_files_action.setEnabled(False)
            self._recent_files_menu.addAction(no_files_action)
            # Очистить разделитель если есть
            return

        for _idx, filepath in enumerate(recent[:MAX_RECENT]):
            # Показываем короткое имя файла + полный путь в подсказке
            from pathlib import Path

            display = Path(filepath).name
            action = QAction(display, self._recent_files_menu)
            action.setToolTip(filepath)
            action.setData(filepath)

            def _make_open_callback(path: str) -> Callable[[], None]:
                def _open() -> None:
                    try:
                        parent.file_ops._on_file_opened(path)
                    except Exception as e:
                        parent.file_ops._error_msg(
                            tr("Error"), f"{tr('Failed to open file')}: {e!s}"
                        )

                return _open

            action.triggered.connect(_make_open_callback(filepath))
            self._recent_files_menu.addAction(action)

        # Разделитель и пункт очистки
        self._recent_files_menu.addSeparator()
        clear_action = QAction(tr("Clear Recent"), self._recent_files_menu)
        clear_action.triggered.connect(parent.recent_files_manager.clear)
        clear_action.triggered.connect(lambda: self._update_recent_files_menu(parent))
        self._recent_files_menu.addAction(clear_action)

    @staticmethod
    def _add_action(
        menu: QMenu,
        text: str,
        callback: Callable[[], None] | Callable[[], bool],  # type: ignore[type-arg]
        shortcut: QKeySequence | QKeySequence.StandardKey | None = None,
    ) -> None:
        """Добавить QAction в меню."""
        action = QAction(text, menu)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(callback)
        menu.addAction(action)
