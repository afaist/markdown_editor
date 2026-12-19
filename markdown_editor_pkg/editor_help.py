"""Help Handler — About dialog and Keyboard Shortcuts reference."""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from markdown_editor_pkg import __version__
from markdown_editor_pkg.i18n import tr
from markdown_editor_pkg.resource_path import resource_path

logger = logging.getLogger(__name__)

# Log directory for user reference
LOG_DIR = Path.home() / ".local" / "share" / "markdown_editor"

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

_GIGACODE_URL = "https://gigacode.ai"
_MARKDOWN_GUIDE_URL = "https://www.markdownguide.org"


class HelpHandler:
    """Help handler and About dialog."""

    _help_data: ClassVar[dict] = {}

    @classmethod
    def _load_help_data(cls) -> dict:
        """Загружает справочные данные из JSON-файла.

        Returns:
            Словарь с данными для справки.
        """
        if cls._help_data:
            return cls._help_data
        try:
            path = resource_path("resources/help_data.json")
            with open(path, encoding="utf-8") as f:
                cls._help_data = json.load(f)
        except (OSError, json.JSONDecodeError):
            cls._help_data = {}
        return cls._help_data

    def __init__(self, editor: MarkdownEditorPyQt):
        """Инициализация обработчика справки.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self.editor = editor
        HelpHandler._load_help_data()

    @staticmethod
    def _load_json(key: str) -> Any:
        """Загрузить JSON-файл из ресурсов.

        Args:
            key: Имя файла в resources/.

        Returns:
            Загруженные данные или пустой список при ошибке.
        """
        try:
            path = resource_path(key)
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            logger.exception("Failed to load %s", key)
            return []

    @staticmethod
    def _open_markdown_guide(url: str) -> None:
        """Открыть внешнюю ссылку в системном браузере, подавив stderr."""
        QDesktopServices.openUrl(QUrl(url))

    @staticmethod
    def _open_url_silent(url: str) -> None:
        """Открыть URL в системном браузере через xdg-open с подавлением GTK-ошибок."""
        if os.name == "posix":
            env = os.environ.copy()
            env["QT_QPA_PLATFORMTHEME"] = "none"
            env["GTK_CSD"] = "0"
            try:
                subprocess.Popen(
                    ["xdg-open", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=env,
                )
                return
            except OSError:
                pass
        QDesktopServices.openUrl(QUrl(url))

    def show_about(self) -> None:
        """Показать диалог «О программе» с информацией и ссылкой на GigaCode."""
        dialog = QDialog(self.editor)
        dialog.setWindowTitle(tr("About"))
        dialog.setMinimumWidth(420)

        layout = QVBoxLayout(dialog)

        title = QLabel(tr("Markdown Editor (PyQt6)"))
        title.setFont(QFont("", 0, QFont.Weight.Bold))
        layout.addWidget(title)

        version_label = QLabel(tr("Version: {}").format(__version__))
        version_label.setStyleSheet("margin-top: 4px;")
        layout.addWidget(version_label)

        info = QLabel(
            tr("Developed with Python 3.12+, PyQt6, QtWebEngine\nLaTeX and Markdown support.")
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        credits = QLabel(
            tr(
                'Author: A. Zinoviev (afaist)\nDevelopment assisted by <a href="{}">GigaCode</a>'
            ).format(_GIGACODE_URL)
        )
        credits.setWordWrap(True)
        credits.setTextFormat(Qt.TextFormat.RichText)
        credits.setOpenExternalLinks(True)
        layout.addWidget(credits)

        # Log file path for bug reports
        try:
            log_files = sorted(LOG_DIR.glob("markdown_editor_*.log"), reverse=True)
            if log_files:
                log_label = QLabel(
                    tr('Log file: <a href="{}">{}</a>').format(
                        log_files[0].as_uri(), str(log_files[0])
                    )
                )
                log_label.setWordWrap(True)
                log_label.setTextFormat(Qt.TextFormat.RichText)
                log_label.setOpenExternalLinks(True)
                log_label.setStyleSheet("color: #666; font-size: 10px;")
                layout.addWidget(log_label)
        except Exception:
            logger.debug("Could not determine log file path")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        dialog.exec()

    def show_shortcuts(self) -> None:
        """Показать диалог со справкой по горячим клавишам.

        Отображает таблицу сочетаний клавиш для всех разделов меню,
        загруженных из help_data.json.
        """
        dialog = QDialog(self.editor)
        dialog.setWindowTitle(tr("Keyboard Shortcuts"))
        dialog.setMinimumWidth(520)

        layout = QVBoxLayout(dialog)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)

        shortcuts_data = HelpHandler._help_data.get("shortcuts", {})

        for section_title, items in shortcuts_data.items():
            section_label = QLabel(tr(section_title))
            section_label.setFont(QFont("", 0, QFont.Weight.Bold))
            section_label.setStyleSheet("margin-top: 8px;")
            scroll_layout.addWidget(section_label)

            for action_name, shortcut in items:
                row = QLabel(f"{tr(action_name)}    {shortcut}")
                row.setStyleSheet("padding: 1px 0;")
                scroll_layout.addWidget(row)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        dialog.exec()

    def show_markdown_help(self) -> None:
        """Показать диалог-шпаргалку по синтаксису Markdown.

        Отображает примеры основных элементов синтаксиса и ссылку
        на подробное руководство на markdownguide.org.
        Данные загружаются из help_data.json.
        """
        dialog = QDialog(self.editor)
        dialog.setWindowTitle(tr("Markdown Help"))
        dialog.setMinimumWidth(560)
        # Dark background with white text for readability in any theme
        dialog.setStyleSheet(
            "QDialog { background-color: #2d2d2d; }"
            "QLabel { color: #f0f0f0; background-color: transparent; }"
            "QScrollArea { background-color: #2d2d2d; border: none; }"
        )

        layout = QVBoxLayout(dialog)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)

        markdown_help_data = HelpHandler._help_data.get("markdown_help", {})

        for section_title, items in markdown_help_data.items():
            section_label = QLabel(tr(section_title))
            section_label.setFont(QFont("", 0, QFont.Weight.Bold))
            section_label.setStyleSheet(
                "margin-top: 8px; color: #f0f0f0; background-color: transparent;"
            )
            scroll_layout.addWidget(section_label)

            for item in items:
                code_label = QLabel(item)
                code_label.setStyleSheet(
                    "background-color: #3c3c3c; color: #f0f0f0; padding: 2px 6px; "
                    "border-radius: 3px; font-family: Consolas, monospace;"
                )
                scroll_layout.addWidget(code_label)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        link_label = QLabel(
            tr(
                'For a detailed Markdown guide, visit: <a href="{}">www.markdownguide.org</a>'
            ).format(_MARKDOWN_GUIDE_URL)
        )
        link_label.setWordWrap(True)
        link_label.setTextFormat(Qt.TextFormat.RichText)
        link_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        link_label.linkActivated.connect(  # type: ignore[attr-defined]
            lambda url: HelpHandler._open_url_silent(url),
        )
        layout.addWidget(link_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        dialog.exec()
