#!/usr/bin/env bash
# package_appimage.sh — Сборка AppImage для Markdown Editor
#
# Использование:
#   ./scripts/package_appimage.sh <source_dir> <output_dir> <version>
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

SOURCE_DIR="${1:?Usage: $0 <source_dir> <output_dir> <version>}"
OUTPUT_DIR="${2:?Usage: $0 <source_dir> <output_dir> <version>}"
VERSION="${3:?Usage: $0 <source_dir> <output_dir> <version>}"

VERSION="${VERSION#v}"
if [[ ! "${VERSION}" =~ ^[0-9A-Za-z.+~]+$ ]]; then
    echo "[ERROR] Некорректная версия '${VERSION}'" >&2
    exit 1
fi

APP_NAME="markdown-editor"
ARCH="x86_64"
BUILD_ROOT="${REPO_ROOT}/appimage-build"
APPDIR="${BUILD_ROOT}/${APP_NAME}.appdir"
TMP_DIR="$(mktemp -d)"

cleanup() { rm -rf "${BUILD_ROOT}" "${TMP_DIR}"; }
trap cleanup EXIT

echo "[INFO] Подготовка AppImage v${VERSION}..."
rm -rf "${BUILD_ROOT}"
mkdir -p "${OUTPUT_DIR}"
mkdir -p "${APPDIR}/usr/bin" "${APPDIR}/usr/lib" \
    "${APPDIR}/usr/share/applications" \
    "${APPDIR}/usr/share/icons/hicolor/256x256/apps" \
    "${APPDIR}/usr/share/metainfo"

# --- Проверка входных файлов ---
for f in "${SOURCE_DIR}/${APP_NAME}" "markdown-editor.desktop" "icon.png"; do
    if [ ! -e "${f}" ]; then
        echo "[ERROR] Не найден файл '${f}' (запускайте из корня репозитория)" >&2
        exit 1
    fi
done

# --- Копируем собранные файлы ---
echo "[INFO] Подготовка бинарника..."
cp -a "${SOURCE_DIR}/." "${APPDIR}/usr/bin/"

ORIG_BIN="${APPDIR}/usr/bin/${APP_NAME}"
if [ -f "${ORIG_BIN}" ]; then
    mv "${ORIG_BIN}" "${ORIG_BIN}.bin"
    cat > "${ORIG_BIN}" << WRAPPER
#!/bin/bash
# Обёртка для предотвращения конфликтов тем интеграции
export QT_QPA_PLATFORMTHEME=none
export QT_QPA_PLATFORM=xcb
# QTWEBENGINE_RESOURCES_PATH — icudtl.dat, qtwebengine_resources.pak
# QTWEBENGINE_LOCALES_PATH   — qtwebengine_locales/
_SCRIPT_DIR="\$(cd "\$(dirname "\$(readlink -f "\$0")")" && pwd)"
export QTWEBENGINE_RESOURCES_PATH="\${_SCRIPT_DIR}/../lib/qt6/resources"
export QTWEBENGINE_LOCALES_PATH="\${_SCRIPT_DIR}/../lib/qt6/translations/qtwebengine_locales"
exec "\${_SCRIPT_DIR}/${APP_NAME}.bin" "\$@"
WRAPPER
    chmod +x "${ORIG_BIN}"
    echo "[OK] Обёртка создана"
else
    echo "[ERROR] Бинарник не найден: ${ORIG_BIN}" >&2
    exit 1
fi
echo "[OK] Файлы скопированы"

# Проверяем, что бинарник — ELF
if ! file --brief "${ORIG_BIN}.bin" | grep -q "ELF"; then
    echo "[ERROR] Бинарник не является ELF-файлом!" >&2
    file "${ORIG_BIN}.bin" >&2
    exit 1
fi

# ─── Иконка ─────────────────────────────────────────────────────────────
echo "[INFO] Обработка иконки..."
python3 -c '
from PIL import Image, ImageOps
src = Image.open("icon.png").convert("RGBA")
print(f"Icon original size: {src.size[0]}x{src.size[1]}")
# ImageOps.fit: кадрирование до квадрата + ресайз одним корректным шагом
icon = ImageOps.fit(src, (256, 256), Image.LANCZOS)
icon.save("appimage-build/markdown-editor.appdir/usr/share/icons/hicolor/256x256/apps/markdown-editor.png")
print("Icon resized to 256x256")
'
echo "[OK] Иконка обработана"

# ─── Metainfo ───────────────────────────────────────────────────────────
cat > "${APPDIR}/usr/share/metainfo/${APP_NAME}.metainfo.xml" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>io.github.afaist.MarkdownEditor</id>
  <name>Markdown Editor</name>
  <summary>Простой редактор Markdown с предпросмотром и поддержкой LaTeX</summary>
  <description>
    <p>Markdown-редактор с live-предпросмотром, поддержкой LaTeX-формул (MathJax),
    синтаксическим выделением (Prism.js) и экспортом в PDF/HTML.</p>
  </description>
  <url type="homepage">https://github.com/afaist/markdown_editor</url>
  <metadata_license>MIT</metadata_license>
  <project_license>MIT</project_license>
  <provides>
    <binary>${APP_NAME}</binary>
  </provides>
  <launchable type="desktop-id">${APP_NAME}.desktop</launchable>
</component>
EOF
echo "[OK] Metainfo создан"

# ─── RPATH ──────────────────────────────────────────────────────────────
echo "[INFO] Настройка RPATH..."
if ! command -v patchelf > /dev/null 2>&1; then
    echo "[ERROR] patchelf не найден в PATH — RPATH не будет установлен, Qt не запустится" >&2
    exit 1
fi
# shellcheck disable=SC2016
patchelf --set-rpath '$ORIGIN/../lib/qt6:$ORIGIN' "${ORIG_BIN}.bin"
echo "[OK] RPATH настроен"

# ─── Копирование Qt6 библиотек из pip-пакета ────────────────────────────
echo "[INFO] Копирование Qt6 библиотек..."
python3 << 'PYEOF'
import shutil
from pathlib import Path
import PyQt6
import PyQt6.QtWebEngineCore

appdir = Path("appimage-build") / "markdown-editor.appdir"
pyqt6_base = Path(PyQt6.__file__).parent
qt_lib_dir = appdir / "usr" / "lib" / "qt6"
qt_lib_dir.mkdir(parents=True, exist_ok=True)

def copytree_flat(src: Path, dst: Path):
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.is_dir():
            shutil.copytree(item, dst / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dst)

qt6_lib = pyqt6_base / "Qt" / "lib"
if qt6_lib.exists():
    copytree_flat(qt6_lib, qt_lib_dir)

qt6_plugins = pyqt6_base / "Qt" / "plugins"
if qt6_plugins.exists():
    for plugin_subdir in qt6_plugins.iterdir():
        if plugin_subdir.is_dir():
            copytree_flat(plugin_subdir, qt_lib_dir / "plugins" / plugin_subdir.name)

qt6_qml = pyqt6_base / "Qt" / "qml"
if qt6_qml.exists():
    copytree_flat(qt6_qml, qt_lib_dir / "qml")

qt6_trans = pyqt6_base / "Qt" / "translations"
if qt6_trans.exists():
    shutil.copytree(qt6_trans, qt_lib_dir / "translations", dirs_exist_ok=True)

# PyQt6 >= 6.8: ресурсы WebEngine в Qt6/
qt6_trans6 = pyqt6_base / "Qt6" / "translations"
if qt6_trans6.exists():
    shutil.copytree(qt6_trans6, qt_lib_dir / "translations", dirs_exist_ok=True)

qt6_resources = pyqt6_base / "Qt6" / "resources"
if qt6_resources.exists():
    shutil.copytree(qt6_resources, qt_lib_dir / "resources", dirs_exist_ok=True)

qt6_bin = pyqt6_base / "Qt" / "bin"
if qt6_bin.exists():
    for item in qt6_bin.iterdir():
        if item.is_file():
            shutil.copy2(item, qt_lib_dir / item.name)

# PyQt6 _internal (только файлы верхнего уровня)
pyqt6_internal = pyqt6_base / "_internal"
if pyqt6_internal.exists():
    for item in pyqt6_internal.iterdir():
        if item.is_file():
            shutil.copy2(item, appdir / "usr" / "bin")

print("Qt6 libraries copied successfully")
PYEOF

# ─── Desktop файл ───────────────────────────────────────────────────────
cp markdown-editor.desktop "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"
if ! sed -i 's|Exec=/opt/markdown-editor/markdown-editor|Exec=markdown-editor|' \
    "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"; then
    echo "[ERROR] Не удалось пропатчить Exec в desktop-файле" >&2
    exit 1
fi
# Проверяем, что Exec действительно исправлен
if grep -q "Exec=/opt" "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"; then
    echo "[ERROR] В desktop-файле остался абсолютный путь Exec — проверьте шаблон sed" >&2
    exit 1
fi
echo "[OK] Desktop файл создан"

# ─── Упаковка Playwright и браузеров ────────────────────────────────────
echo "[INFO] Упаковка Playwright и браузеров..."
python3 << 'PYEOF'
import shutil
import subprocess
from pathlib import Path

import playwright

appdir = Path("appimage-build") / "markdown-editor.appdir"
playwright_base = Path(playwright.__file__).parent
driver_package = playwright_base / "driver" / "package"

playwright_app_path = appdir / "usr" / "bin" / "_internal" / "playwright"
driver_app_path = playwright_app_path / "driver" / "package"
browsers_app_path = driver_app_path / ".local-browsers"

driver_app_path.mkdir(parents=True, exist_ok=True)
browsers_app_path.mkdir(parents=True, exist_ok=True)

for item in driver_package.iterdir():
    if item.is_dir():
        shutil.copytree(item, driver_app_path / item.name, dirs_exist_ok=True)
    else:
        shutil.copy2(item, driver_app_path)
print(f"[OK] Playwright driver copied to {driver_app_path}")

cache_base = Path.home() / ".cache" / "ms-playwright"
if not cache_base.exists():
    cache_base = Path.home() / ".local" / "ms-playwright"

if not cache_base.exists():
    try:
        result = subprocess.run(
            ["python3", "-m", "playwright", "install", "--dry-run"],
            capture_output=True, text=True, timeout=30,
        )
        print(f"[WARN] Cache not found, dry-run output: {result.stdout[:200]}")
    except Exception as e:
        print(f"[WARN] Could not list browsers: {e}")

if cache_base.exists():
    # Копируем только chromium — headless-shell и ffmpeg не нужны в пакете
    copied = 0
    for browser_dir in cache_base.iterdir():
        if browser_dir.is_dir() and browser_dir.name.startswith("chromium"):
            target = browsers_app_path / browser_dir.name
            if not target.exists():
                shutil.copytree(browser_dir, target)
                copied += 1
                print(f"  Copied browser: {browser_dir.name}")
    print(f"[OK] Copied {copied} chromium dirs from {cache_base}")
else:
    print("[WARN] Playwright browser cache not found — PDF export will fail")
    print("[INFO] Install browsers before building: playwright install")

print("Playwright bundling completed")
PYEOF

# ─── Сборка AppImage ────────────────────────────────────────────────────
echo "[INFO] Сборка AppImage через linuxdeploy..."
export APPIMAGE_EXTRACT_AND_RUN=1
# Переменные плагина: имя/версия в выходном файле, а не поиск по find
export LDAI_VERSION="${VERSION}"
export LDAI_OUTPUT="${APP_NAME}-${VERSION}-${ARCH}.AppImage"

if ! command -v linuxdeploy > /dev/null 2>&1; then
    echo "[INFO] linuxdeploy не найден в PATH, скачиваю..."
    LINUXDEPLOY_BIN="${TMP_DIR}/linuxdeploy-${ARCH}.AppImage"
    curl -fsSL "https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-${ARCH}.AppImage" \
        -o "${LINUXDEPLOY_BIN}"
    chmod +x "${LINUXDEPLOY_BIN}"
    DEPLOY_CMD=("${LINUXDEPLOY_BIN}")
else
    DEPLOY_CMD=(linuxdeploy)
fi

"${DEPLOY_CMD[@]}" \
    --appdir "${APPDIR}" \
    --desktop-file "${APPDIR}/usr/share/applications/${APP_NAME}.desktop" \
    --icon-file "${APPDIR}/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png" \
    --executable "${ORIG_BIN}.bin" \
    --output appimage

APPIMAGE_SRC="${REPO_ROOT}/${LDAI_OUTPUT}"
if [ ! -f "${APPIMAGE_SRC}" ]; then
    echo "[ERROR] AppImage файл не найден: ${APPIMAGE_SRC}" >&2
    ls -la >&2
    exit 1
fi

mv "${APPIMAGE_SRC}" "${OUTPUT_DIR}/${LDAI_OUTPUT}"
chmod +x "${OUTPUT_DIR}/${LDAI_OUTPUT}"

echo "[OK] AppImage создана: ${OUTPUT_DIR}/${LDAI_OUTPUT}"
echo "[INFO] Размер: $(du -sh "${OUTPUT_DIR}/${LDAI_OUTPUT}" | cut -f1)"
