"""Post-install hook: download Chromium for PDF export."""

import subprocess
import sys

from setuptools import setup


def post_install():
    """Install Playwright browsers after pip install."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("[markdown-editor] playwright not installed, skipping browser download")
        return

    print("[markdown-editor] Installing Chromium browser for PDF export...")
    try:
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=True,
        )
        print("[markdown-editor] Chromium installed successfully")
    except subprocess.CalledProcessError as e:
        print(f"[markdown-editor] Warning: failed to install Chromium: {e}")
        print("[markdown-editor] PDF export will not work until you run:")
        print("[markdown-editor]   playwright install chromium")


if __name__ == "__main__":
    post_install()
    setup()
