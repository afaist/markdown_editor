"""Runtime hook: set QtWebEngine resource/locale paths for PyInstaller bundles.

QtWebEngine reads --webengine-resources-path and --webengine-locales-path from
command-line arguments. We inject them into sys.argv and set env vars.
"""

import os
import sys


def _find_qt_base():
    """Find the PyQt6/Qt{6,}/ directory in a PyInstaller bundle."""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            bundle_dir = sys._MEIPASS
        else:
            bundle_dir = os.path.dirname(sys.executable)
        for qt_dir_name in ("Qt6", "Qt"):
            qt_base = os.path.join(bundle_dir, "PyQt6", qt_dir_name)
            if os.path.isdir(qt_base):
                return qt_base
    return None


def _setup_qtwebengine_paths():
    """Set QtWebEngine resource and locale paths for bundled builds."""
    qt_base = _find_qt_base()
    if qt_base is None:
        return

    # PyQt6 >= 6.8: resources/ dir
    # PyQt6 <= 6.7: bin/ dir
    resources_path = os.path.join(qt_base, "resources")
    if not os.path.isdir(resources_path):
        resources_path = os.path.join(qt_base, "bin")
    # qtwebengine_locales/ lives inside translations/
    locales_path = os.path.join(qt_base, "translations", "qtwebengine_locales")

    if os.path.isdir(resources_path):
        os.environ["QTWEBENGINE_RESOURCES_PATH"] = resources_path
        if "--webengine-resources-path" not in sys.argv:
            sys.argv.extend(["--webengine-resources-path", resources_path])
    if os.path.isdir(locales_path):
        os.environ["QTWEBENGINE_LOCALES_PATH"] = locales_path
        if "--webengine-locales-path" not in sys.argv:
            sys.argv.extend(["--webengine-locales-path", locales_path])


_setup_qtwebengine_paths()
