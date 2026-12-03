"""Runtime hook: set Qt platform plugin path and WebEngine paths for PyInstaller bundles."""

import os
import sys

if getattr(sys, "frozen", False):
    if hasattr(sys, "_MEIPASS"):
        bundle_dir = sys._MEIPASS
    else:
        bundle_dir = os.path.dirname(sys.executable)

    # Try both Qt6/ (>= 6.8) and Qt/ (<= 6.7)
    for qt_dir_name in ("Qt6", "Qt"):
        plugin_path = os.path.join(bundle_dir, "PyQt6", qt_dir_name, "plugins")
        if os.path.isdir(plugin_path):
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = plugin_path
            # Force Windows platform plugin on Windows
            if sys.platform == "win32":
                os.environ["QT_QPA_PLATFORM"] = "windows"
            break

    # QtWebEngine needs resource and locale paths in bundled mode.
    # icudtl.dat, qtwebengine_resources.pak, etc. live in PyQt6/Qt{6}/bin
    # qtwebengine_locales/ lives in PyQt6/Qt{6}/translations
    for qt_dir_name in ("Qt6", "Qt"):
        qt_base = os.path.join(bundle_dir, "PyQt6", qt_dir_name)
        if os.path.isdir(qt_base):
            resources_path = os.path.join(qt_base, "bin")
            locales_path = os.path.join(qt_base, "translations")
            if os.path.isdir(resources_path):
                os.environ["QTWEBENGINE_RESOURCES_PATH"] = resources_path
            if os.path.isdir(locales_path):
                os.environ["QTWEBENGINE_LOCALES_PATH"] = locales_path
            break
