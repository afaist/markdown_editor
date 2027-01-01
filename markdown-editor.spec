# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
import sysconfig
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

# Version from environment (set by build script) or git tag
_version = os.environ.get('MARKDOWN_EDITOR_VERSION', '')
if not _version:
    try:
        import subprocess
        _git = subprocess.run(
            ['git', 'describe', '--tags', '--abbrev=0'],
            capture_output=True, text=True, timeout=5,
        )
        if _git.returncode == 0:
            _version = _git.stdout.strip().lstrip('v')
    except Exception:
        pass
if not _version:
    _version = 'unknown'

datas = []
binaries = []
hiddenimports = [
    'PyQt6', 'PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets',
    'PyQt6.QtWebEngineWidgets', 'PyQt6.QtWebEngineCore',
    'PyQt6.QtWebChannel', 'PyQt6.QtNetwork', 'PyQt6.QtOpenGL',
    'markdown', 'markdown.extensions.fenced_code',
    'markdown.extensions.tables', 'markdown.extensions.toc',
    'markdown_editor_pkg.themes_data',
    'spellchecker',
    'pyspellchecker',
]

# Collect all markdown_editor_pkg files
tmp_ret = collect_all('markdown_editor_pkg')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

# Remove unused mathjax file (tex-mml-chtml.js replaced by tex-chtml-full.js)
datas = [(s, d) for s, d in datas if "tex-mml-chtml.js" not in s]

# Explicitly collect themes_data files (PyInstaller collect_all may miss them)
themes_data_dir = Path("markdown_editor_pkg/themes_data")
if themes_data_dir.is_dir():
    for f in themes_data_dir.iterdir():
        if f.is_file() and f.suffix in ('.css', '.qss'):
            datas.append((str(f), "markdown_editor_pkg/themes_data"))

# Collect prism/ and mathjax/ as data files (not Python packages)
for root, dirs, files in os.walk('markdown_editor_pkg/prism'):
    for f in files:
        src = os.path.join(root, f)
        dst = os.path.relpath(os.path.dirname(src), 'markdown_editor_pkg')
        datas.append((src, os.path.join('markdown_editor_pkg', dst)))

# Only include tex-chtml-full.js (used by markdown_renderer._read_mathjax_lib)
for fname in ('tex-chtml-full.js',):
    src = os.path.join('markdown_editor_pkg', 'mathjax', fname)
    if os.path.isfile(src):
        datas.append((src, 'markdown_editor_pkg/mathjax'))

# Collect ALL PyQt6 files (submodules + binaries including Qt plugins)
tmp_ret = collect_all('PyQt6')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

# collect_all('PyQt6') only processes the PyQt6/ Python package.
# The Qt binaries (plugins, icudtl.dat, Qt6Core.dll, etc.) live in
# a sibling directory — name changed from Qt/ to Qt6/ in PyQt6 >= 6.8.
import importlib.util
_pyqt6_spec = importlib.util.find_spec('PyQt6')
_pyqt6_base = os.path.dirname(_pyqt6_spec.origin) if _pyqt6_spec else None
if _pyqt6_base:
    for qt_dir_name in ('Qt6', 'Qt'):
        qt_base = os.path.join(_pyqt6_base, qt_dir_name)
        if os.path.isdir(qt_base):
            # Walk all subdirectories (plugins, lib, bin, translations, etc.)
            for root, dirs, files in os.walk(qt_base):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(src, _pyqt6_base)
                    dst = os.path.join('PyQt6', qt_dir_name, os.path.dirname(rel))
                    if f.endswith(('.dll', '.exe', '.so', '.dylib', '.a')):
                        binaries.append((src, dst))
                    else:
                        datas.append((src, dst))
            break  # only one of Qt/ or Qt6/ exists

# Include libpython shared library (required when building with pyenv)
libpython = sysconfig.get_config_var('LIBPL')
if libpython:
    for f in os.listdir(libpython):
        if f.startswith('libpython') and (f.endswith('.so') or f.endswith('.so.1.0')):
            binaries.append((os.path.join(libpython, f), '.'))

# Collect spellchecker data files (language dictionaries)
spellchecker_ret = collect_data_files('spellchecker')
datas += spellchecker_ret

# ═══════════════════════════════════════════════════════════════════════
# Collect playwright manually — NO collect_all, NO hiddenimports
#
# collect_all('playwright') bundles driver into wrong path.
# hiddenimports=['playwright'] causes PyInstaller to auto-collect
# the entire playwright package including driver.
#
# We collect playwright Python code and driver manually into
# _internal/ms-playwright/ to have full control.
# ═══════════════════════════════════════════════════════════════════════
if not os.environ.get("SKIP_PLAYWRIGHT"):
    import playwright
    _playwright_base = Path(playwright.__file__).parent
    _driver_pkg = _playwright_base / "driver" / "package"

    # Collect playwright Python code (all .py files, .pyi, etc.)
    # Skip driver/package/ — collected separately below
    for item in _playwright_base.iterdir():
        if item.is_file() and item.suffix in ('.py', '.pyi', '.pyd', '.pyx', '.pxd'):
            datas.append((str(item), "_internal/ms-playwright"))
        elif item.is_dir() and item.name not in ('driver', '__pycache__', 'tests'):
            # Collect subpackages (sync_api, _impl, etc.)
            dst = os.path.join("_internal", "ms-playwright", item.name)
            for root, _, files in os.walk(str(item)):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(root, str(item))
                    if f.endswith(('.py', '.pyi', '.pyd', '.pyx', '.pxd')):
                        datas.append((src, os.path.join(dst, rel)))

    # Collect driver manually into _internal/ms-playwright/driver/package
    if _driver_pkg.is_dir():
        for item in _driver_pkg.iterdir():
            if item.is_file():
                datas.append((str(item), "_internal/ms-playwright/driver/package"))
            elif item.is_dir():
                dst = os.path.join("_internal", "ms-playwright", "driver", "package", item.name)
                for root, _, files in os.walk(str(item)):
                    for f in files:
                        src = os.path.join(root, f)
                        rel = os.path.relpath(root, str(item))
                        datas.append((src, os.path.join(dst, rel)))

    # Браузеры из кэша Playwright (стандартные места)
    _browser_cache_paths = [
        Path.home() / ".cache" / "ms-playwright",
        Path.home() / ".local" / "ms-playwright",
        Path("bundled-browsers"),
    ]
    for _cache in _browser_cache_paths:
        if _cache.is_dir():
            for browser_dir in _cache.iterdir():
                if browser_dir.is_dir() and browser_dir.name.startswith("chromium"):
                    dst = os.path.join("_internal", "ms-playwright", browser_dir.name)
                    for root, _, files in os.walk(str(browser_dir)):
                        for f in files:
                            src = os.path.join(root, f)
                            rel = os.path.relpath(root, str(browser_dir))
                            datas.append((src, os.path.join(dst, rel)))
                    break  # found browsers, stop searching

locales_dir = Path("locales")
if locales_dir.is_dir():
    for qm in locales_dir.glob("*.qm"):
        datas.append((str(qm), "locales"))

# Include editor help JSON resources
resources_dir = Path("markdown_editor_pkg/resources")
if resources_dir.is_dir():
    for json_file in resources_dir.glob("*.json"):
        datas.append((str(json_file), "resources"))

# Include runtime hooks
runtime_hooks = [
    str(Path("runtime_hook_gio.py")),
    str(Path("runtime_hook_qt_plugins.py")),
    str(Path("runtime_hook_qtwebengine_paths.py")),
]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=runtime_hooks,
    excludes=['playwright'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='markdown-editor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    env=[('MARKDOWN_EDITOR_VERSION', _version)],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='markdown-editor',
)
