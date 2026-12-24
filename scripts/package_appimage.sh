#!/usr/bin/env bash
# package_appimage.sh — Сборка AppImage для Markdown Editor
#
# Использование:
#   ./scripts/package_appimage.sh <source_dir> <output_dir> <version>
#
# Пример:
#   ./scripts/package_appimage.sh dist/markdown-editor dist/appimage 1.1.0

set -euo pipefail

SOURCE_DIR="${1:?Usage: $0 <source_dir> <output_dir> <version>}"
OUTPUT_DIR="${2:?Usage: $0 <source_dir> <output_dir> <version>}"
VERSION="${3:?Usage: $0 <source_dir> <output_dir> <version>}"

APP_NAME="markdown-editor"
APPDIR="appimage-build/${APP_NAME}.appdir"

echo "[INFO] Подготовка AppImage v${VERSION}..."

# Очистка
rm -rf "appimage-build"
mkdir -p "$APPDIR/usr/bin"
mkdir -p "$APPDIR/usr/lib"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$APPDIR/usr/share/metainfo"

# Копируем собранные файлы
echo "[INFO] Подготовка бинарника..."
cp -a "$SOURCE_DIR"/* "$APPDIR/usr/bin/"

# Проверяем, что бинарник — ELF-файл
if grep -q "ELF" <(file "$APPDIR/usr/bin/${APP_NAME}"); then
    echo "[OK] Бинарник является ELF-файлом"
else
    echo "[ERROR] Бинарник не является ELF-файлом!"
    file "$APPDIR/usr/bin/${APP_NAME}"
    exit 1
fi

# Переименовываем оригинальный бинарник и создаём обёртку
# Обёртка устанавливает переменные окружения для предотвращения конфликтов
# системных GIO-модулей (glib version mismatch между дистрибутивами)
ORIG_BIN="$APPDIR/usr/bin/${APP_NAME}"
if [ -f "$ORIG_BIN" ]; then
    mv "$ORIG_BIN" "${ORIG_BIN}.bin"
    # Обёртка использует readlink -f для определения пути к AppImage.
    # Бинарник всегда в usr/bin/ относительно AppImage root.
    cat > "$ORIG_BIN" << WRAPPER
#!/bin/bash
# Обёртка для предотвращения конфликтов тем интеграции
# QT_QPA_PLATFORMTHEME=none — отключить тему интеграции (GTK/Qt конфликт)
export QT_QPA_PLATFORMTHEME=none
export QT_QPA_PLATFORM=xcb
# QTWEBENGINE_RESOURCES_PATH — icudtl.dat, qtwebengine_resources.pak
# QTWEBENGINE_LOCALES_PATH   — qtwebengine_locales/ (директория с en-US.pak)
# Структура: usr/lib/qt6/resources/ и usr/lib/qt6/translations/qtwebengine_locales/
_SCRIPT_DIR="\$(cd "\$(dirname "\$(readlink -f "\$0")")" && pwd)"
export QTWEBENGINE_RESOURCES_PATH="\${_SCRIPT_DIR}/../lib/qt6/resources"
export QTWEBENGINE_LOCALES_PATH="\${_SCRIPT_DIR}/../lib/qt6/translations/qtwebengine_locales"
exec "\${_SCRIPT_DIR}/${APP_NAME}.bin" "\$@"
WRAPPER
    chmod +x "$ORIG_BIN"
    echo "[OK] Обёртка создана"
else
    echo "[WARN] Бинарник не найден: $ORIG_BIN"
fi
echo "[OK] Файлы скопированы"

# ─── Упаковка браузеров Playwright ─────────────────────────────────────
if [ -f "icon.png" ]; then
    python3 -c '
from PIL import Image
src = Image.open("icon.png")
w, h = src.size
print(f"Icon original size: {w}x{h}")
src.thumbnail((256, 256), Image.LANCZOS)
if w != h:
    x = (w - h) // 2 if w > h else 0
    y = (h - w) // 2 if h > w else 0
    src = src.crop((x, y, x + min(w,h), y + min(w,h)))
    src = src.resize((256, 256), Image.LANCZOS)
src.save("appimage-build/markdown-editor.appdir/usr/share/icons/hicolor/256x256/apps/markdown-editor.png")
print("Icon resized to 256x256")
'
fi
echo "[OK] Иконка обработана"

# Metainfo
cat > "$APPDIR/usr/share/metainfo/${APP_NAME}.metainfo.xml" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>${APP_NAME}</id>
  <name>Markdown Editor</name>
  <summary>Простой редактор Markdown с предпросмотром и поддержкой LaTeX</summary>
  <description>
    <p>Markdown-редактор с live-предпросмотром, поддержкой LaTeX-формул (MathJax),
    синтаксическим выделением (Prism.js) и экспортом в PDF/HTML.</p>
  </description>
  <url type="homepage">https://github.com/afaist/markdown_editor</url>
  <provides>
    <binary>${APP_NAME}</binary>
  </provides>
  <launchable type="desktop-id">${APP_NAME}.desktop</launchable>
</component>
EOF
echo "[OK] Metainfo создан"

# Устанавливаем RPATH
echo "[INFO] Настройка RPATH..."
# RPATH: $ORIGIN — относительный путь к бинарнику при запуске из AppImage
# shellcheck disable=SC2016
RPATH_VAL='$ORIGIN/../lib/qt6:$ORIGIN'
patchelf --set-rpath "$RPATH_VAL" "$APPDIR/usr/bin/${APP_NAME}.bin" || true
echo "[OK] RPATH настроен"

# Копируем Qt6 библиотеки из pip-пакета
echo "[INFO] Копирование Qt6 библиотек..."
python3 << 'PYEOF'
import os
from pathlib import Path
import shutil
import PyQt6
import PyQt6.QtWebEngineCore

appdir = Path("appimage-build") / "markdown-editor.appdir"

pyqt6_base = Path(PyQt6.__file__).parent
qt_lib_dir = appdir / "usr" / "lib" / "qt6"
qt_lib_dir.mkdir(parents=True, exist_ok=True)

# Qt lib
qt6_lib = pyqt6_base / "Qt" / "lib"
if qt6_lib.exists():
    for item in qt6_lib.iterdir():
        if item.is_dir():
            shutil.copytree(item, qt_lib_dir / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, qt_lib_dir)

# Qt plugins
qt6_plugins = pyqt6_base / "Qt" / "plugins"
if qt6_plugins.exists():
    for plugin_subdir in qt6_plugins.iterdir():
        if plugin_subdir.is_dir():
            target = qt_lib_dir / "plugins" / plugin_subdir.name
            target.mkdir(parents=True, exist_ok=True)
            for pfile in plugin_subdir.iterdir():
                if pfile.is_file():
                    shutil.copy2(pfile, target)

# Qt qml
qt6_qml = pyqt6_base / "Qt" / "qml"
if qt6_qml.exists():
    for item in qt6_qml.iterdir():
        if item.is_dir():
            shutil.copytree(item, qt_lib_dir / "qml" / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, qt_lib_dir / "qml")

# Qt translations
qt6_trans = pyqt6_base / "Qt" / "translations"
if qt6_trans.exists():
    shutil.copytree(qt6_trans, qt_lib_dir / "translations", dirs_exist_ok=True)

# Qt6 translations (qtwebengine_locales) — PyQt6 >= 6.8
qt6_trans6 = pyqt6_base / "Qt6" / "translations"
if qt6_trans6.exists():
    shutil.copytree(qt6_trans6, qt_lib_dir / "translations", dirs_exist_ok=True)

# Qt6 resources (icudtl.dat, qtwebengine_resources.pak, etc.) — PyQt6 >= 6.8
qt6_resources = pyqt6_base / "Qt6" / "resources"
if qt6_resources.exists():
    shutil.copytree(qt6_resources, qt_lib_dir / "resources", dirs_exist_ok=True)

# Qt bin (icudtl.dat, etc.)
qt6_bin = pyqt6_base / "Qt" / "bin"
if qt6_bin.exists():
    for item in qt6_bin.iterdir():
        if item.is_file():
            shutil.copy2(item, qt_lib_dir / item.name)

# PyQt6 _internal
pyqt6_internal = pyqt6_base / "_internal"
if pyqt6_internal.exists():
    for item in pyqt6_internal.iterdir():
        if item.is_file():
            shutil.copy2(item, appdir / "usr" / "bin")

# PIL (Pillow) — используется для обработки иконки AppImage
try:
    import PIL
    pil_base = Path(PIL.__file__).parent
    pil_dest = appdir / "usr" / "bin" / "_internal"
    pil_dest.mkdir(parents=True, exist_ok=True)
    for item in pil_base.iterdir():
        if item.is_file():
            shutil.copy2(item, pil_dest)
    # pillow.libs (shared libs)
    pil_libs = pil_base / ".." / "pillow.libs"
    if pil_libs.exists():
        for item in pil_libs.iterdir():
            if item.is_file():
                shutil.copy2(item, pil_dest)
    print("[OK] PIL (Pillow) copied")
except ImportError:
    print("[WARN] PIL not installed, skipping")

print("Qt6 libraries copied successfully")
PYEOF

# Desktop file (создаём ДО секции Playwright, чтобы добавить Environment)
cp markdown-editor.desktop "$APPDIR/usr/share/applications/${APP_NAME}.desktop"
sed -i 's|Exec=/opt/markdown-editor/markdown-editor|Exec=markdown-editor|' \
    "$APPDIR/usr/share/applications/${APP_NAME}.desktop"
echo "[OK] Desktop файл создан"

# ─── Упаковка Playwright и браузеров ─────────────────────────────────────
echo "[INFO] Упаковка Playwright и браузеров..."
python3 << 'PYEOF'
import os
import shutil
from pathlib import Path

appdir = Path("appimage-build") / "markdown-editor.appdir"

# Находим установленный playwright
import playwright
playwright_base = Path(playwright.__file__).parent

# Структура внутри playwright: playwright/driver/package/
# Playwright ищет браузеры в: <driver_package_parent>/.local-browsers/
driver_package = playwright_base / "driver" / "package"

# Создаём структуру в AppImage:
#   usr/bin/playwright/driver/package/  — playwright driver
#   usr/bin/playwright/driver/.local-browsers/  — браузеры
playwright_app_path = appdir / "usr" / "bin" / "playwright"
driver_app_path = playwright_app_path / "driver" / "package"
browsers_app_path = playwright_app_path / "driver" / ".local-browsers"

driver_app_path.mkdir(parents=True, exist_ok=True)
browsers_app_path.mkdir(parents=True, exist_ok=True)

# Копируем playwright driver package
for item in driver_package.iterdir():
    if item.is_dir():
        shutil.copytree(item, driver_app_path / item.name, dirs_exist_ok=True)
    else:
        shutil.copy2(item, driver_app_path)

print(f"[OK] Playwright driver copied to {driver_app_path}")

# Копируем браузеры из кэша Playwright
cache_base = Path.home() / ".cache" / "ms-playwright"
if not cache_base.exists():
    # Пробуем альтернативные места
    cache_base = Path.home() / ".local" / "ms-playwright"
if not cache_base.exists():
    # Пробуем найти через playwright CLI
    import subprocess
    try:
        result = subprocess.run(
            ["python", "-m", "playwright", "install", "--list"],
            capture_output=True, text=True, timeout=30
        )
        print(f"[WARN] Cache not found at ~/.cache/ms-playwright, output: {result.stdout[:200]}")
    except Exception as e:
        print(f"[WARN] Could not list browsers: {e}")

if cache_base.exists():
    for browser_dir in cache_base.iterdir():
        if browser_dir.is_dir():
            target = browsers_app_path / browser_dir.name
            if not target.exists():
                shutil.copytree(browser_dir, target)
                print(f"  Copied browser: {browser_dir.name}")
            else:
                print(f"  Skipped (exists): {browser_dir.name}")
    print(f"[OK] Browsers copied from {cache_base}")
else:
    print(f"[WARN] Playwright browser cache not found at {cache_base}")
    print("[WARN] Browsers will not be bundled — PDF export will fail")
    print("[INFO] Install browsers before building: playwright install")

# Устанавливаем переменную окружения для поиска браузеров
# PLAYWRIGHT_BROWSERS_PATH=0 говорит Playwright искать в .local-browsers
# относительно директории driver package
desktop_file = appdir / "usr" / "share" / "applications" / "markdown-editor.desktop"
if desktop_file.exists():
    # Добавляем Environment в desktop file
    with open(desktop_file, "r") as f:
        content = f.read()
    if "PLAYWRIGHT_BROWSERS_PATH" not in content:
        # Вставляем Environment перед Terminal
        if "Terminal=true" in content:
            content = content.replace(
                "Terminal=true",
                "Environment=PLAYWRIGHT_BROWSERS_PATH=0\nTerminal=true"
            )
        else:
            content += "\nEnvironment=PLAYWRIGHT_BROWSERS_PATH=0"
        with open(desktop_file, "w") as f:
            f.write(content)
        print("[OK] PLAYWRIGHT_BROWSERS_PATH=0 added to desktop file")

print("Playwright bundling completed")
PYEOF

# Сборка AppImage
echo "[INFO] Сборка AppImage через linuxdeploy..."
export APPIMAGE_EXTRACT_AND_RUN=1

# Скачиваем новый runtime с glib 2.74+ (Ubuntu 22.04) для совместимости
RUNTIME_URL="https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-x86_64.AppImage"
RUNTIME_FILE="linuxdeploy-x86_64.AppImage"
if [ ! -f "$RUNTIME_FILE" ]; then
    echo "[INFO] Скачивание AppImage runtime..."
    wget -q -O "$RUNTIME_FILE" "$RUNTIME_URL"
    chmod +x "$RUNTIME_FILE"
fi

# Используем новый runtime с glib 2.74+ через переменную окружения
export APPIMAGE_RUNTIME="$RUNTIME_FILE"

# linuxdeploy требует ELF-бинарник для деплоя плагинов, поэтому используем .bin
linuxdeploy \
    --appdir "$APPDIR" \
    --desktop-file "$APPDIR/usr/share/applications/${APP_NAME}.desktop" \
    --icon-file "$APPDIR/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png" \
    --executable "$APPDIR/usr/bin/${APP_NAME}.bin" \
    --output appimage

# Переименовываем — ищем любой .AppImage файл в текущей директории
OUTPUT_FILE="${OUTPUT_DIR}/${APP_NAME}-x86_64.appimage"
echo "[INFO] Поиск созданного AppImage..."
APPIMAGE_SRC=$(find . -maxdepth 1 -name '*.AppImage' -print -quit 2>/dev/null)
if [ -z "$APPIMAGE_SRC" ]; then
    echo "[ERROR] AppImage файл не найден!"
    ls -la
    exit 1
fi
mv "$APPIMAGE_SRC" "$OUTPUT_FILE"
echo "[OK] AppImage переименована: $APPIMAGE_SRC -> $OUTPUT_FILE"

# Очистка
rm -rf "appimage-build"

echo "[OK] AppImage создана: $OUTPUT_FILE"
echo "[INFO] Размер: $(du -sh "$OUTPUT_FILE" 2>/dev/null | cut -f1)"
