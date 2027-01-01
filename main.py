"""
Markdown Editor - A simple Markdown editor with preview and LaTeX support.
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# ── Logging setup (must be before Qt imports) ──────────────────────────

LOG_DIR = Path.home() / ".local" / "share" / "markdown_editor"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / f"markdown_editor_{datetime.now():%Y%m%d_%H%M%S}.log"

# Root logger — все модули используют logging.getLogger(__name__)
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)
logger.info("=== Markdown Editor starting ===")
logger.info("Log file: %s", LOG_FILE)

# Suppress noisy DEBUG logs from the markdown library
logging.getLogger("MARKDOWN").setLevel(logging.WARNING)

# ── GPU acceleration (must be set before any Qt import) ──────────────────

_config_path = Path.home() / ".markdown_editor_config.json"
_disable_gpu = False

if _config_path.exists():
    try:
        with open(_config_path, encoding="utf-8") as f:
            _cfg = json.load(f)
        _disable_gpu = bool(_cfg.get("disable_gpu", False))
    except (json.JSONDecodeError, OSError):
        pass

_chromium_flags = "--log-level=3 --no-sandbox --disable-gpu-info-update"

if _disable_gpu:
    _chromium_flags += " --disable-gpu --disable-gpu-compositing --disable-software-rasterizer"
    os.environ["QTWEBENGINE_SETTINGS"] = '{"enable_gpu": "false"}'

os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = _chromium_flags
os.environ["QT_LOGGING_RULES"] = "qt.webengine.services=false"

# ── Force xcb platform to avoid GNOME xsettings schema errors ─────────────
# GTK integration may fail with missing schema keys in newer GNOME versions.
# xcb is more stable and doesn't depend on GTK settings.
# On Windows, let the runtime hook set the platform plugin.
if "QT_QPA_PLATFORM" not in os.environ and os.name == "posix":
    os.environ["QT_QPA_PLATFORM"] = "xcb"


# ── Bundle Playwright browsers (Windows / PyInstaller) ────────────────────
# Playwright looks for browsers in ~/.cache/ms-playwright by default.
# In a PyInstaller bundle, browsers are shipped inside the app directory.
# We set PLAYWRIGHT_BROWSERS_PATH so playwright.sync_api finds them.
#
# Важно: используем os.environ.setdefault(), чтобы значение из обёртки
# (PLAYWRIGHT_BROWSERS_PATH=/usr/bin/ms-playwright) не перезаписывалось.
# В AppImage sys._MEIPASS указывает на squashfs-root/usr/bin/_internal,
# и жёсткое присваивание давало бы удвоение: _internal/_internal/ms-playwright.
def _bundle_playwright_browsers() -> None:
    """Bundle Playwright Chromium browsers inside the PyInstaller bundle.

    On Windows/AppImage the browsers are placed in ms-playwright/
    relative to the app directory. We set PLAYWRIGHT_BROWSERS_PATH
    so the playwright driver discovers them at runtime.
    """
    import sys

    meipass = getattr(sys, "_MEIPASS", None)  # PyInstaller temp extract
    if meipass is None:
        meipass = str(Path(__file__).resolve().parent)

    bundled_path = Path(meipass) / "ms-playwright"
    if bundled_path.is_dir():
        os.environ.setdefault(
            "PLAYWRIGHT_BROWSERS_PATH",
            str(bundled_path),
        )
        logger.info("PLAYWRIGHT_BROWSERS_PATH set to %s", bundled_path)


_bundle_playwright_browsers()

# ── Suppress Chromium/Mesa stderr messages (GBM, GPUInfo, etc.) ──────────
# These messages come from Mesa/Chromium directly to stderr, not via Qt.
# Redirect stderr to /dev/null before QApplication initialization,
# then restore it after the app is created so Python errors are visible.

# ── Disable GTK/GIO platform theme to avoid conflicts ────────────────────
# AppImage bundles its own Qt6 libraries. System GIO modules (libgvfsdbus.so)
# may be compiled against a different glib version, causing crashes.
# We disable the GTK platform theme to avoid this — the app still works fine
# without it. These settings are POSIX-specific and should not be set on Windows.
if os.name == "posix":
    os.environ["QT_QPA_PLATFORMTHEME"] = "none"

# ── Force stderr suppression on POSIX systems ──────────────────────────

_stderr_backup = None

if os.name == "posix":
    _devnull_fd = os.open(os.devnull, os.O_WRONLY)
    _stderr_backup = os.dup(2)
    os.dup2(_devnull_fd, 2)
    os.close(_devnull_fd)

from PyQt6.QtWidgets import QApplication, QMessageBox

from markdown_editor_pkg import __version__
from markdown_editor_pkg.editor import MarkdownEditorPyQt
from markdown_editor_pkg.i18n import setup_translator
from markdown_editor_pkg.log_cleaner import clean_old_logs

# ── Global exception handler ─────────────────────────────────────────────


def _uncaught_exception_handler(exc_type, exc_value, exc_traceback) -> None:
    """Catch all unhandled exceptions and show user-friendly dialog."""
    if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        return
    logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))
    # Show dialog
    import sys

    if hasattr(sys, "ps1"):
        # Interactive mode — don't show dialog
        return
    QMessageBox.critical(
        None,
        "Critical Error",
        f"An unexpected error occurred.\n\n"
        f"Details: {exc_type.__name__}: {exc_value}\n\n"
        f"Log file: {LOG_FILE}\n\n"
        f"Please report this issue with the log file.",
    )


sys.excepthook = _uncaught_exception_handler


def parse_args() -> list[str]:
    """Parse command-line arguments (file paths for "Open with").

    Uses parse_known_args() to ignore Qt/PyQt injected arguments
    (e.g. --webengine-resources-path) that runtime hooks append to sys.argv.
    """
    parser = argparse.ArgumentParser(
        description="Markdown Editor — open markdown files with preview",
    )
    parser.add_argument(
        "files",
        nargs="*",
        default=[],
        metavar="FILE",
        help="Markdown file(s) to open on startup",
    )
    known, _ = parser.parse_known_args()
    return list(known.files)


def main() -> None:
    """Main application entry point."""
    # Restore stderr after Qt initialization so Python errors are visible
    global _stderr_backup
    if _stderr_backup is not None:
        os.dup2(_stderr_backup, 2)
        os.close(_stderr_backup)
        _stderr_backup = None

    # Clean old log files
    clean_old_logs(days=7)

    # Parse CLI arguments (file paths from "Open with")
    cli_files = parse_args()
    initial_file: str | None = None
    if cli_files:
        initial_file = os.path.abspath(cli_files[0])
        logger.info("Opening file from CLI: %s", initial_file)

    try:
        app = QApplication(sys.argv)
        app.setApplicationName("Markdown Editor")
        app.setApplicationVersion(__version__)
        setup_translator(app)
        window = MarkdownEditorPyQt(initial_file=initial_file)
        window.show()
        logger.info("Application started successfully")
        sys.exit(app.exec())
    except Exception:
        logger.critical("Fatal error during startup", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
