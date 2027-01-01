# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
import sysconfig
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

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

# ═══════════════════════════════════════════════════════════════════════
# Collect markdown_editor_pkg files manually
# ═══════════════════════════════════════════════════════════════════════
_pkg_base = Path('markdown_editor_pkg')
if _pkg_base.is_dir():
    for item in _pkg_base.iterdir():
        if item.is_file():
            if item.suffix in ('.py', '.pyi', '.pyd', '.pyx', '.pxd'):
                binaries.append((str(item), '.'))
            else:
                datas.append((str(item), 'markdown_editor_pkg'))
        elif item.is_dir() and item.name not in ('__pycache__', 'tests'):
            dst = os.path.join('markdown_editor_pkg', item.name)
            for root, _, files in os.walk(str(item)):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(root, str(item))
                    if f.endswith(('.py', '.pyi', '.pyd', '.pyx', '.pxd')):
                        binaries.append((src, os.path.join(dst, rel)))
                    else:
                        datas.append((src, os.path.join(dst, rel)))

# Remove unused mathjax file
datas = [(s, d) for s, d in datas if "tex-mml-chtml.js" not in s]

# Collect prism/ and mathjax/ as data files
for root, dirs, files in os.walk('markdown_editor_pkg/prism'):
    for f in files:
        src = os.path.join(root, f)
        dst = os.path.relpath(os.path.dirname(src), 'markdown_editor_pkg')
        datas.append((src, os.path.join('markdown_editor_pkg', dst)))

for fname in ('tex-chtml-full.js',):
    src = os.path.join('markdown_editor_pkg', 'mathjax', fname)
    if os.path.isfile(src):
        datas.append((src, 'markdown_editor_pkg/mathjax'))

# Collect themes_data
themes_data_dir = Path("markdown_editor_pkg/themes_data")
if themes_data_dir.is_dir():
    for f in themes_data_dir.iterdir():
        if f.is_file() and f.suffix in ('.css', '.qss'):
            datas.append((str(f), "markdown_editor_pkg/themes_data"))

# ═══════════════════════════════════════════════════════════════════════
# Collect PyQt6 using collect_submodules (NO collect_all — avoids playwright)
# collect_submodules only collects Python modules, not data files.
# Qt binaries are collected separately below.
# ═══════════════════════════════════════════════════════════════════════
# Collect PyQt6 submodules (Python code only), exclude playwright
_pyqt6_submodules = collect_submodules(
    'PyQt6',
    filter=lambda x: not x.startswith('playwright'),
)
for mod in _pyqt6_submodules:
    hiddenimports.append(mod)

# Collect PyQt6 Python package files
import importlib.util
_pyqt6_spec = importlib.util.find_spec('PyQt6')
_pyqt6_base = os.path.dirname(_pyqt6_spec.origin) if _pyqt6_spec else None
if _pyqt6_base:
    pyqt6_pkg = Path(_pyqt6_base)
    for item in pyqt6_pkg.iterdir():
        if item.is_file():
            if item.suffix in ('.py', '.pyi', '.pyd', '.pyx', '.pxd'):
                binaries.append((str(item), 'PyQt6'))
            else:
                datas.append((str(item), 'PyQt6'))
        elif item.is_dir() and item.name not in ('__pycache__', 'tests'):
            dst = os.path.join('PyQt6', item.name)
            for root, _, files in os.walk(str(item)):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(root, str(item))
                    if f.endswith(('.py', '.pyi', '.pyd', '.pyx', '.pxd')):
                        binaries.append((src, os.path.join(dst, rel)))
                    else:
                        datas.append((src, os.path.join(dst, rel)))

    # Collect Qt binaries (plugins, lib, bin, translations, etc.)
    for qt_dir_name in ('Qt6', 'Qt'):
        qt_base = os.path.join(_pyqt6_base, qt_dir_name)
        if os.path.isdir(qt_base):
            for root, dirs, files in os.walk(qt_base):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(src, _pyqt6_base)
                    dst = os.path.join('PyQt6', qt_dir_name, os.path.dirname(rel))
                    if f.endswith(('.dll', '.exe', '.so', '.dylib', '.a')):
                        binaries.append((src, dst))
                    else:
                        datas.append((src, dst))
            break

# ═══════════════════════════════════════════════════════════════════════
# Collect spellchecker data files
# ═══════════════════════════════════════════════════════════════════════
spellchecker_ret = collect_data_files('spellchecker')
datas += spellchecker_ret

# ═══════════════════════════════════════════════════════════════════════
# Collect playwright manually — NO collect_all, NO collect_submodules
# ═══════════════════════════════════════════════════════════════════════
# collect_all('playwright') bundles driver into _internal/_internal/
# collect_submodules('playwright') adds to hiddenimports (good) but we
# need to control the file destination.
#
# We collect playwright Python code into ms-playwright/ (relative to
# bundle root). The driver looks for browsers relative to its location.
# ═══════════════════════════════════════════════════════════════════════
if not os.environ.get("SKIP_PLAYWRIGHT"):
    import playwright
    _playwright_base = Path(playwright.__file__).parent
    _driver_pkg = _playwright_base / "driver" / "package"

    # Collect playwright Python code (all .py files, .pyi, etc.)
    # Skip driver/package/ — collected separately below
    for item in _playwright_base.iterdir():
        if item.is_file() and item.suffix in ('.py', '.pyi', '.pyd', '.pyx', '.pxd'):
            datas.append((str(item), "ms-playwright"))
        elif item.is_dir() and item.name not in ('driver', '__pycache__', 'tests'):
            # Collect subpackages (sync_api, _impl, etc.)
            dst = os.path.join("ms-playwright", item.name)
            for root, _, files in os.walk(str(item)):
                for f in files:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(root, str(item))
                    if f.endswith(('.py', '.pyi', '.pyd', '.pyx', '.pxd')):
                        datas.append((src, os.path.join(dst, rel)))

    # Collect driver manually into ms-playwright/driver/package
    if _driver_pkg.is_dir():
        for item in _driver_pkg.iterdir():
            if item.is_file():
                datas.append((str(item), "ms-playwright/driver/package"))
            elif item.is_dir():
                dst = os.path.join("ms-playwright", "driver", "package", item.name)
                for root, _, files in os.walk(str(item)):
                    for f in files:
                        src = os.path.join(root, f)
                        rel = os.path.relpath(root, str(item))
                        datas.append((src, os.path.join(dst, rel)))

    # Браузеры из кэша Playwright (стандартные места)
    # Собираем все браузеры: chromium, firefox, webkit
    _browser_cache_paths = [
        Path.home() / ".cache" / "ms-playwright",
        Path.home() / ".local" / "ms-playwright",
        Path("bundled-browsers"),
    ]
    for _cache in _browser_cache_paths:
        if _cache.is_dir():
            for browser_dir in _cache.iterdir():
                if browser_dir.is_dir() and browser_dir.name.startswith(("chromium", "firefox", "webkit")):
                    dst = os.path.join("ms-playwright", browser_dir.name)
                    for root, _, files in os.walk(str(browser_dir)):
                        for f in files:
                            src = os.path.join(root, f)
                            rel = os.path.relpath(root, str(browser_dir))
                            datas.append((src, os.path.join(dst, rel)))

# ═══════════════════════════════════════════════════════════════════════
# Other files
# ═══════════════════════════════════════════════════════════════════════
locales_dir = Path("locales")
if locales_dir.is_dir():
    for qm in locales_dir.glob("*.qm"):
        datas.append((str(qm), "locales"))

resources_dir = Path("markdown_editor_pkg/resources")
if resources_dir.is_dir():
    for json_file in resources_dir.glob("*.json"):
        datas.append((str(json_file), "resources"))

# Include libpython shared library (required when building with pyenv)
libpython = sysconfig.get_config_var('LIBPL')
if libpython:
    for f in os.listdir(libpython):
        if f.startswith('libpython') and (f.endswith('.so') or f.endswith('.so.1.0')):
            binaries.append((os.path.join(libpython, f), '.'))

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
