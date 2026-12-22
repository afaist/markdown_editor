"""Download example Markdown files from the GitHub repository."""

from __future__ import annotations

import logging
import os
import urllib.request
from typing import TYPE_CHECKING

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout,
)

from markdown_editor_pkg.i18n import tr

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

logger = logging.getLogger(__name__)

# Example files to download from the GitHub repository
EXAMPLE_FILES: list[tuple[str, str]] = [
    ("examples.md", "examples.md"),
    ("examples.ru.md", "examples.ru.md"),
]

# GitHub raw content URL (main branch)
_GITHUB_RAW_BASE = "https://raw.githubusercontent.com/afaist/markdown_editor/main"


class ExamplesDownloader:
    """Handler for downloading example Markdown files from GitHub."""

    def __init__(self, editor: MarkdownEditorPyQt):
        self._editor = editor

    def download_examples(self) -> None:
        """Show dialog to download example files from GitHub."""
        # Default directory: configured default or Documents
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        default_dir = settings.get("default_directory", "")
        if not default_dir or not os.path.isdir(default_dir):
            default_dir = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DocumentsLocation
            )

        # Show directory picker
        target_dir = QFileDialog.getExistingDirectory(
            self._editor,
            tr("Select folder for examples"),
            default_dir,
        )
        if not target_dir:
            return

        # Show progress dialog
        dialog = QDialog(self._editor)
        dialog.setWindowTitle(tr("Download Examples"))
        dialog.setMinimumWidth(440)

        layout = QVBoxLayout(dialog)

        info = QLabel(tr("Download example Markdown files from the GitHub repository."))
        info.setWordWrap(True)
        layout.addWidget(info)

        # File list
        file_list = QLabel(
            "<ul>" + "".join(f"<li>{fname}</li>" for fname, _ in EXAMPLE_FILES) + "</ul>"
        )
        file_list.setWordWrap(True)
        layout.addWidget(file_list)

        # Progress label
        progress_label = QLabel()
        progress_label.setStyleSheet("color: #555;")
        layout.addWidget(progress_label)

        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert ok_btn is not None
        ok_btn.setEnabled(False)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        # Download files
        results: list[tuple[str, bool]] = []
        for filename, _ in EXAMPLE_FILES:
            url = f"{_GITHUB_RAW_BASE}/{filename}"
            progress_label.setText(tr("Downloading {file}...").format(file=filename))
            dialog.repaint()

            success = self._download_file(url, os.path.join(target_dir, filename))
            results.append((filename, success))

        # Show result
        ok_btn.setEnabled(True)
        dialog.repaint()
        dialog.exec()

        ok = sum(1 for _, s in results if s)
        total = len(results)
        failed = [fname for fname, s in results if not s]

        if failed:
            QMessageBox.warning(
                self._editor,
                tr("Partial success"),
                tr("Downloaded {ok}/{total} files.\nFailed: {failed}").format(
                    ok=ok, total=total, failed=", ".join(failed)
                ),
            )
        else:
            QMessageBox.information(
                self._editor,
                tr("Download complete"),
                tr("Successfully downloaded {n} files to:\n{path}").format(
                    n=total, path=target_dir
                ),
            )

        logger.info("Examples download finished: %s", target_dir)

    @staticmethod
    def _download_file(url: str, target_path: str) -> bool:
        """Download a single file and return success status."""
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                data = response.read()
            with open(target_path, "wb") as f:
                f.write(data)
            return True
        except Exception as exc:
            logger.warning("Failed to download %s: %s", url, exc)
            return False
