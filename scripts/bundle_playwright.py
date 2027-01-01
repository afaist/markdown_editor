"""Bundle Playwright driver and browsers into a PyInstaller output directory.

Usage:
    python scripts/bundle_playwright.py <bundle_dir>

Copies:
    - playwright driver (driver/package/*)
    - playwright Python modules
    - browser caches from ~/.cache/ms-playwright
"""

import shutil
import sys
from pathlib import Path

import playwright


def bundle(bundle_dir: str) -> None:
    pw_base = Path(playwright.__file__).parent
    driver_pkg = pw_base / "driver" / "package"
    ms_playwright_dir = Path(bundle_dir) / "_internal" / "ms-playwright"
    driver_dst = ms_playwright_dir / "driver" / "package"
    browsers_dst = ms_playwright_dir

    # Copy driver
    driver_dst.mkdir(parents=True, exist_ok=True)
    for item in driver_pkg.iterdir():
        if item.is_dir():
            shutil.copytree(item, driver_dst / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, driver_dst)
    print("[OK] Playwright driver copied")

    # Copy browsers from cache
    cache_paths = [
        Path.home() / ".cache" / "ms-playwright",
        Path.home() / ".local" / "ms-playwright",
    ]
    for cache in cache_paths:
        if cache.is_dir():
            copied = 0
            for browser_dir in cache.iterdir():
                if browser_dir.is_dir() and browser_dir.name.startswith(
                    ("chromium", "firefox", "webkit")
                ):
                    shutil.copytree(browser_dir, browsers_dst / browser_dir.name)
                    print(f"  Bundled browser: {browser_dir.name}")
                    copied += 1
            if copied:
                print(f"[OK] Copied {copied} browser(s) from {cache}")
                return
    print("[WARN] Playwright browser cache not found — PDF export will fail")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: bundle_playwright.py <bundle_dir>")
        sys.exit(1)
    bundle(sys.argv[1])
