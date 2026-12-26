"""Update handler — check, download and apply updates from GitHub Releases.

Uses GitHub API to check for the latest release, compares versions using
``packaging.version``, and provides dialogs for downloading and installing
updates.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QVBoxLayout,
)

from markdown_editor_pkg.i18n import tr
from markdown_editor_pkg.update_info import UpdateInfo

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

GITHUB_API_URL = "https://api.github.com/repos/afaist/markdown_editor/releases/latest"
DOWNLOAD_DIR = Path.home() / ".local" / "share" / "markdown_editor" / "downloads"


class _UpdateCheckThread(QThread):
    """Background thread for checking GitHub API."""

    result_signal = pyqtSignal(object, arguments=["info"])  # type: ignore[misc,call-arg]  # UpdateInfo | None
    error_signal = pyqtSignal(str, arguments=["msg"])  # type: ignore[misc,call-arg]
    no_update_signal = pyqtSignal()  # type: ignore[misc,call-arg]  # no update available

    def __init__(self, current_version: str, parent: QThread | None = None) -> None:
        super().__init__(parent)
        self._current_version = current_version

    def run(self) -> None:  # type: ignore[reportIncompatibleMethodOverride]
        try:
            info = self._check()
            if info is not None:
                self.result_signal.emit(info)
            else:
                self.no_update_signal.emit()
        except Exception as e:
            logger.debug("Update check failed: %s", e)
            self.error_signal.emit(str(e))

    @staticmethod
    def _check() -> UpdateInfo | None:
        """Query GitHub API and compare versions."""
        from packaging.version import Version

        try:
            req = Request(
                GITHUB_API_URL,
                headers={"Accept": "application/vnd.github.v3+json"},
            )
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (URLError, OSError, json.JSONDecodeError, ValueError):
            return None

        remote_version = data.get("tag_name", "").lstrip("v")
        if not remote_version:
            return None

        try:
            is_newer = Version(remote_version) > Version(
                __import__("markdown_editor_pkg").__version__
            )
        except Exception:
            return None

        if not is_newer:
            return None

        asset = _detect_platform_asset(data.get("assets", []))
        return UpdateInfo(
            version=remote_version,
            notes=data.get("body", tr("No release notes.")),
            is_newer=True,
            asset=asset,
            url=data.get("html_url", ""),
            download_url=asset.get("browser_download_url", "") if asset else "",
            published_at=data.get("published_at", ""),
        )


class _DownloadThread(QThread):
    """Background thread for downloading an update file."""

    progress_signal = pyqtSignal(int, arguments=["pct"])  # type: ignore[misc,call-arg]  # percentage
    finished_signal = pyqtSignal(str, arguments=["path"])  # type: ignore[misc,call-arg]  # file path
    error_signal = pyqtSignal(str, arguments=["msg"])  # type: ignore[misc,call-arg]

    def __init__(self, download_url: str, parent: QThread | None = None) -> None:
        super().__init__(parent)
        self._download_url = download_url

    def run(self) -> None:  # type: ignore[reportIncompatibleMethodOverride]
        try:
            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            filename = self._download_url.split("/")[-1]
            dest = DOWNLOAD_DIR / filename

            req = Request(self._download_url, headers={"Accept": "application/octet-stream"})
            with urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length", 0))
                downloaded = 0
                chunk_size = 1024 * 1024  # 1 MB

                with open(dest, "wb") as f:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = int(downloaded * 100 / total)
                            self.progress_signal.emit(pct)

            self.finished_signal.emit(str(dest))
        except Exception as e:
            logger.exception("Download failed")
            self.error_signal.emit(str(e))


def _detect_platform_asset(assets: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Find the best asset for the current platform.

    Args:
        assets: List of asset dicts from GitHub API.

    Returns:
        Matching asset dict, or None.
    """
    if sys.platform == "linux":
        if os.environ.get("APPIMAGE"):
            # AppImage: prefer x86_64.appimage
            for asset in assets:
                name = asset.get("name", "")
                if "-x86_64.appimage" in name or name.endswith(".AppImage"):
                    return asset
        else:
            # Check if installed via dpkg (DEB package)
            try:
                import subprocess

                subprocess.run(["dpkg", "-s", "markdown-editor"], capture_output=True, timeout=5)
                # DEB installed
                for asset in assets:
                    name = asset.get("name", "")
                    if "_amd64.deb" in name or name.endswith(".deb"):
                        return asset
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                pass
            # Fallback to tar.gz
            for asset in assets:
                name = asset.get("name", "")
                if "-linux-x86_64.tar.gz" in name or name.endswith(".tar.gz"):
                    return asset

    elif sys.platform == "win32":
        for asset in assets:
            name = asset.get("name", "")
            if "-win-x86_64.zip" in name or name.endswith(".zip"):
                return asset

    return None


class UpdateHandler:
    """Handles update checking, downloading and applying."""

    def __init__(self, editor: MarkdownEditorPyQt) -> None:
        """Инициализация обработчика обновлений.

        Args:
            editor: Ссылка на основной объект MarkdownEditorPyQt.
        """
        self._editor = editor
        self._current_check_thread: _UpdateCheckThread | None = None
        self._current_download_thread: _DownloadThread | None = None

    # ── Public API ────────────────────────────────────────────────────

    def check_for_updates(self) -> None:
        """Start checking for updates in a background thread.

        Respects the cache: if a check was done recently (within
        ``update_remind_days``), skips the API call and does nothing.
        """
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        auto_check = bool(settings.get("auto_check_updates", True))
        if not auto_check:
            return

        last_check = settings.get("last_update_check", "")
        remind_days = int(settings.get("update_remind_days", 7))
        if last_check:
            try:
                last_dt = datetime.fromisoformat(last_check)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=UTC)
                if datetime.now(UTC) - last_dt < timedelta(days=remind_days):
                    logger.debug("Update check skipped — last check was %s", last_check)
                    return
            except (ValueError, TypeError):
                pass

        from markdown_editor_pkg import __version__

        self._current_check_thread = _UpdateCheckThread(__version__)
        self._current_check_thread.result_signal.connect(self._on_check_result)
        self._current_check_thread.error_signal.connect(self._on_check_error)
        self._current_check_thread.no_update_signal.connect(self._on_no_update)
        self._current_check_thread.start()

    def show_update_dialog(self, update_info: UpdateInfo) -> None:
        """Show a dialog with release notes and action buttons.

        Args:
            update_info: Information about the available update.
        """
        dialog = QDialog(self._editor)
        dialog.setWindowTitle(tr("Update Available"))
        dialog.setMinimumWidth(500)
        dialog.setMinimumHeight(400)

        layout = QVBoxLayout(dialog)

        # Title
        title = QLabel(tr("Version {} is available!").format(update_info.version))
        title.setFont(QFont("", 0, QFont.Weight.Bold))
        layout.addWidget(title)

        # Release notes
        notes_label = QLabel(update_info.notes)
        notes_label.setWordWrap(True)
        notes_label.setTextFormat(Qt.TextFormat.RichText)
        notes_label.setOpenExternalLinks(True)
        notes_label.setStyleSheet("background: #f8f8f8; padding: 8px; border-radius: 4px;")

        from PyQt6.QtWidgets import QScrollArea

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QLabel()
        scroll_content.setText(update_info.notes)
        scroll_content.setWordWrap(True)
        scroll.setWidget(scroll_content)
        scroll.setStyleSheet("border: 1px solid #ddd;")
        layout.addWidget(scroll)

        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Discard
        )
        ok_btn = button_box.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        discard_btn = button_box.button(QDialogButtonBox.StandardButton.Discard)

        if ok_btn is not None:
            ok_btn.setText(tr("Download"))
            ok_btn.clicked.connect(dialog.accept)
        if cancel_btn is not None:
            cancel_btn.setText(tr("Remind Later"))
            cancel_btn.clicked.connect(dialog.reject)
        if discard_btn is not None:
            discard_btn.setText(tr("Don't Show Again"))
            discard_btn.clicked.connect(self._dont_show_again)

        layout.addWidget(button_box)

        result = dialog.exec()
        if result == QDialog.DialogCode.Accepted:
            self.download_update()

    def download_update(self) -> None:
        """Start downloading the update asset."""
        # Find the best asset
        asset = self._get_latest_asset()
        if asset is None:
            QMessageBox.warning(
                self._editor,
                tr("No Asset Found"),
                tr(
                    "No downloadable asset found for your platform. Please download manually from the release page."
                ),
            )
            return

        download_url = asset.get("browser_download_url", "")
        if not download_url:
            QMessageBox.warning(
                self._editor,
                tr("No Download URL"),
                tr("Could not determine download URL."),
            )
            return

        # Show progress dialog
        self._show_download_dialog(download_url)

    def apply_update(self, file_path: str) -> None:
        """Apply the downloaded update.

        Args:
            file_path: Path to the downloaded update file.
        """
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(
                self._editor,
                tr("Update Failed"),
                tr("Update file not found: {}").format(file_path),
            )
            return

        if sys.platform == "linux":
            if path.suffix == ".appimage":
                self._apply_appimage_update(path)
            elif path.suffix == ".deb":
                self._apply_deb_update(path)
            elif path.suffix == ".tar.gz":
                self._apply_tar_gz_update(path)
            else:
                QMessageBox.warning(
                    self._editor,
                    tr("Unsupported Format"),
                    tr("Unsupported update format: {}").format(path.suffix),
                )
        elif sys.platform == "win32":
            if path.suffix == ".zip":
                self._apply_windows_update(path)
            else:
                QMessageBox.warning(
                    self._editor,
                    tr("Unsupported Format"),
                    tr("Unsupported update format: {}").format(path.suffix),
                )
        else:
            QMessageBox.warning(
                self._editor,
                tr("Unsupported Platform"),
                tr("Automatic update is not supported on this platform."),
            )

    # ── Internal ──────────────────────────────────────────────────────

    def _on_check_result(self, info: UpdateInfo | None) -> None:
        """Handle successful update check result."""
        if info is None:
            logger.debug("No update found or API unavailable")
            return

        # Update last check timestamp
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        settings.set(
            "last_update_check",
            datetime.now(UTC).isoformat(),
        )

        self.show_update_dialog(info)

    def _on_check_error(self, error_msg: str) -> None:
        """Handle update check error (silent skip)."""
        logger.debug("Update check error (silent skip): %s", error_msg)

    def _on_no_update(self) -> None:
        """Handle case when no update is available."""
        from markdown_editor_pkg import __version__
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        settings.set(
            "last_update_check",
            datetime.now(UTC).isoformat(),
        )

        QMessageBox.information(
            self._editor,
            tr("No Update Available"),
            tr("You are using the latest version ({}).").format(__version__),
        )

    def _on_download_finished(self, file_path: str) -> None:
        """Handle download completion."""
        QMessageBox.information(
            self._editor,
            tr("Download Complete"),
            tr("Update downloaded successfully. Would you like to install it now?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

    def _show_download_dialog(self, download_url: str) -> None:
        """Show a download progress dialog."""
        from PyQt6.QtWidgets import QProgressDialog

        dialog = QProgressDialog(
            tr("Downloading update..."),
            tr("Cancel"),
            0,
            100,
            self._editor,
        )
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setWindowTitle(tr("Downloading"))
        dialog.show()

        self._current_download_thread = _DownloadThread(download_url)
        self._current_download_thread.progress_signal.connect(dialog.setValue)
        self._current_download_thread.finished_signal.connect(
            lambda fp: self._on_download_finished(fp)
        )
        self._current_download_thread.error_signal.connect(
            lambda msg: QMessageBox.critical(
                self._editor,
                tr("Download Error"),
                tr("Download failed: {}").format(msg),
            )
        )
        dialog.canceled.connect(self._current_download_thread.terminate)
        self._current_download_thread.start()

    def _apply_appimage_update(self, path: Path) -> None:
        """Handle AppImage update — offer to replace on restart."""
        result = QMessageBox.question(
            self._editor,
            tr("AppImage Update"),
            tr(
                "AppImage cannot be replaced while running.\n"
                "Would you like to close the editor and replace the AppImage file?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if result == QMessageBox.StandardButton.Yes:
            # Copy new AppImage over the old one
            appimage_path = os.environ.get("APPIMAGE")
            if appimage_path:
                try:
                    shutil.copy2(str(path), appimage_path)
                    QMessageBox.information(
                        self._editor,
                        tr("Update Ready"),
                        tr("Update applied. Please restart the application."),
                    )
                    self._editor.close()
                except OSError as e:
                    QMessageBox.critical(
                        self._editor,
                        tr("Copy Failed"),
                        tr("Failed to replace AppImage: {}").format(e),
                    )
            else:
                QMessageBox.warning(
                    self._editor,
                    tr("AppImage Not Detected"),
                    tr("Could not detect the AppImage path. Please replace the file manually."),
                )

    def _apply_deb_update(self, path: Path) -> None:
        """Handle DEB update — requires sudo dpkg -i."""
        result = QMessageBox.question(
            self._editor,
            tr("Install Update"),
            tr(
                "Installing the update requires administrator privileges.\n"
                "Do you want to install {} now?"
            ).format(path.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if result == QMessageBox.StandardButton.Yes:
            import subprocess

            try:
                proc = subprocess.run(
                    ["sudo", "dpkg", "-i", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if proc.returncode == 0:
                    QMessageBox.information(
                        self._editor,
                        tr("Update Installed"),
                        tr("Update installed successfully. Please restart the application."),
                    )
                    self._editor.close()
                else:
                    QMessageBox.critical(
                        self._editor,
                        tr("Installation Failed"),
                        tr("dpkg failed:\n{}").format(proc.stderr),
                    )
            except FileNotFoundError:
                QMessageBox.critical(
                    self._editor,
                    tr("dpkg Not Found"),
                    tr("dpkg command not found. Please install manually:\n sudo dpkg -i {}").format(
                        path.name
                    ),
                )
            except subprocess.TimeoutExpired:
                QMessageBox.critical(
                    self._editor,
                    tr("Installation Timeout"),
                    tr("Installation took too long."),
                )
            except OSError as e:
                QMessageBox.critical(
                    self._editor,
                    tr("Installation Error"),
                    tr("Failed to run dpkg: {}").format(e),
                )

    def _apply_tar_gz_update(self, path: Path) -> None:
        """Handle tar.gz update — extract to local directory."""
        QMessageBox.information(
            self._editor,
            tr("Manual Update Required"),
            tr(
                "Please extract {} to your installation directory manually.\n"
                "The file is located at:\n{}"
            ).format(path.name, path),
        )

    def _apply_windows_update(self, path: Path) -> None:
        """Handle Windows ZIP update — extract and replace."""
        import zipfile

        result = QMessageBox.question(
            self._editor,
            tr("Update"),
            tr("The application will be updated and restarted. Continue?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if result != QMessageBox.StandardButton.Yes:
            return

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(str(path), "r") as zf:
                    zf.extractall(tmpdir)

                # Find the extracted directory
                extracted = Path(tmpdir)

                # Copy files back to the installation directory
                install_dir = Path(__file__).resolve().parent.parent
                for item in extracted.rglob("*"):
                    if item.is_file():
                        rel_path = item.relative_to(extracted)
                        dest = install_dir / rel_path
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(str(item), str(dest))

                QMessageBox.information(
                    self._editor,
                    tr("Update Complete"),
                    tr("Update applied successfully. Please restart the application."),
                )
                self._editor.close()
        except zipfile.BadZipFile:
            QMessageBox.critical(
                self._editor,
                tr("Corrupted File"),
                tr("The downloaded file is corrupted. Please try downloading again."),
            )
        except Exception as e:
            QMessageBox.critical(
                self._editor,
                tr("Update Failed"),
                tr("Failed to apply update: {}").format(e),
            )

    def _get_latest_asset(self) -> dict[str, Any] | None:
        """Get the latest asset for the current platform.

        Returns:
            Asset dict from GitHub API, or None if not found.
        """
        try:
            req = Request(
                GITHUB_API_URL,
                headers={"Accept": "application/vnd.github.v3+json"},
            )
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (URLError, OSError, json.JSONDecodeError, ValueError):
            return None

        return _detect_platform_asset(data.get("assets", []))

    def _dont_show_again(self) -> None:
        """Remember user's choice to not show updates again."""
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        settings.set("auto_check_updates", False)
        logger.info("User disabled automatic update checks")
