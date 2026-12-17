"""Pytest configuration for markdown_editor tests."""

import atexit
import os
import sys
import tempfile
from pathlib import Path as _RealPath

# Set environment BEFORE importing anything else
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--disable-gpu --disable-gpu-compositing --disable-software-rasterizer"
    " --disable-gpu-info-update"
)
os.environ["QTWEBENGINE_SETTINGS"] = '{"enable_gpu": "false"}'
os.environ["QT_LOGGING_RULES"] = "qt.webengine.*=false"

# Configure QtWebEngine storage paths to avoid dialogs
_temp_storage = tempfile.mkdtemp(prefix="qt_webengine_")
os.makedirs(_temp_storage, exist_ok=True)
os.environ["QTWEBENGINE_DIR_PATH"] = _temp_storage
os.environ["QTWEBENGINE_PACKAGES_PATH"] = _temp_storage
os.environ["QTWEBENGINE_CACHE_PATH"] = _temp_storage


# Import QApplication after QtWebEngineWidgets
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PyQt6.QtWidgets import QApplication

# Create a single QApplication instance for all tests
qt_app: QApplication | None = QApplication.instance()
if qt_app is None:
    qt_app = QApplication(sys.argv)


import pytest

# Track all created editors for cleanup
_editor_instances: list = []


@pytest.fixture(scope="session")
def qapp():
    """Session-scoped QApplication instance."""
    yield qt_app


@pytest.fixture
def markdown_editor():
    """Create a MarkdownEditorPyQt instance, yield it, then close."""
    from markdown_editor_pkg.editor import MarkdownEditorPyQt

    editor = MarkdownEditorPyQt()
    editor.setWindowTitle("Test Editor")
    # Stop auto_save_timer to prevent it from triggering during tests
    editor.auto_save_timer.stop()
    _editor_instances.append(editor)
    yield editor
    # Stop all timers before cleanup
    editor.auto_save_timer.stop()
    editor.preview_timer.stop()
    # Clear text and reset dirty flag to prevent save dialog on close
    editor.editor.setPlainText("")
    editor.is_dirty = False


@pytest.fixture
def tmp_md(tmp_path):
    """Create a temporary .md file path."""
    return tmp_path / "test.md"


@pytest.fixture(autouse=True)
def _isolate_settings(tmp_path, monkeypatch):
    """Isolate Settings from the real user config.

    Patches Path.home() to return a temp directory, and resets the
    Settings singleton so that tests never touch ~/.markdown_editor_config.json.
    """
    from markdown_editor_pkg import settings as _settings

    # Create a temporary "home" directory for this test
    _temp_home = tmp_path / "home"
    _temp_home.mkdir(exist_ok=True)

    # Patch Path.home() to return the temp directory
    monkeypatch.setattr(_RealPath, "home", lambda: _temp_home)

    # Also patch the module-level config paths
    _settings.CONFIG_FILE = _temp_home / "markdown_editor_config.json"

    # Reset Settings singleton
    _settings.Settings._instance = None
    _settings.Settings._instance_id = None

    yield

    # Restore original state
    _settings.Settings._instance = None
    _settings.Settings._instance_id = None


def _cleanup_webengine_resources() -> None:
    """Cleanup Qt WebEngine resources to prevent segfault on exit.

    Qt6 WebEngine segfault is caused by wrong destruction order:
    background Chromium threads keep running while QWebEnginePage/QWebEngineView
    are already destroyed by Python GC or C++ destructors.

    Correct order: view.setPage(None) -> page.deleteLater() -> view.deleteLater()
    -> window.deleteLater() -> app.processEvents()
    """
    app: QApplication | None = QApplication.instance()
    if app is None:
        return
    # Step 1: Detach page from view (stops Chromium IPC to the page)
    for editor in _editor_instances:
        if hasattr(editor, "preview") and editor.preview is not None:
            editor.preview.setPage(None)
    # Step 2: Schedule deferred deletion of the view and window
    for editor in _editor_instances:
        if hasattr(editor, "preview"):
            editor.preview.deleteLater()
        editor.deleteLater()
    _editor_instances.clear()
    # Step 3: Process events so Qt can run the deferred deletions
    app.processEvents()
    # Step 4: Terminate process before Python's atexit handlers run.
    # Python cleanup triggers Qt WebEngine segfault because
    # C++ destructors run in arbitrary order during interpreter shutdown.
    # pytest has already reported results at this point
    import os

    os._exit(0)


# Register atexit handler to cleanup Qt WebEngine resources before Python exit
atexit.register(_cleanup_webengine_resources)
