#!/usr/bin/env bash
# package.sh — единая сборка .deb и/или AppImage для Markdown Editor
#
# Использование:
#   ./scripts/package.sh <source_dir> <output_dir> <version> [deb|appimage|all]
#
# Примеры:
#   ./scripts/package.sh dist/markdown-editor dist 1.1.0 all    # .deb + AppImage
#   ./scripts/package.sh dist/markdown-editor dist 1.1.0 deb     # только .deb
#   ./scripts/package.sh dist/markdown-editor dist 1.1.0 appimage # только AppImage
#
# Структура staging-директории (bin/ + lib/qt6):
#   bin/                          — бинарник + обёртка + playwright driver
#   ├── markdown-editor           — обёртка (wrapper), запускает .bin
#   ├── markdown-editor.bin       — оригинальный ELF-бинарник
#   ├── _internal/playwright/     — driver + браузеры ms-playwright/
#   ├── _internal/playwright/driver/package/
#   │   ├── driver.py
#   │   └── .local-browsers/      ← НЕ используется, оставлен для совместимости
#   └── ms-playwright/            ← браузеры chromium (используются через PLAYWRIGHT_BROWSERS_PATH)
#   lib/qt6/                      — Qt6-библиотеки из pip-пакета PyQt6
#       ├── Qt/                   — Qt <= 6.7
#       ├── Qt6/                  — Qt >= 6.8 (lib, translations, resources)
#       ├── plugins/              — Qt-плагины (platforms, webengineprocess, etc.)
#       ├── qml/                  — Qt QML-модули
#       └── translations/         — Qt-локали
#
# Раскладка AppImage (AppDir):
#   AppDir/
#   ├── AppRun                    — создаётся linuxdeploy
#   ├── usr/bin/                  — бинарник + обёртка + playwright
#   ├── usr/lib/                  — Qt6-библиотеки (копируются из staging/lib/qt6)
#   ├── usr/share/applications/   — .desktop-файл
#   ├── usr/share/icons/          — иконка 256x256
#   └── usr/share/metainfo/       — AppStream metainfo
#
# Раскладка DEB:
#   /opt/markdown-editor/
#   ├── bin/                      — бинарник + обёртка + playwright
#   └── lib/                      — Qt6-библиотеки
#
# Обёртка (wrapper) устанавливает переменные окружения:
#   QT_QPA_PLATFORMTHEME=none     — предотвращает конфликты тем
#   QT_QPA_PLATFORM=xcb           — принудительно X11 (не Wayland)
#   QTWEBENGINE_RESOURCES_PATH    — путь к icudtl.dat и ресурсам WebEngine
#   QTWEBENGINE_LOCALES_PATH      — путь к qtwebengine_locales/
#   PLAYWRIGHT_BROWSERS_PATH      — путь к браузерам для PDF-экспорта
#
# Сборка AppImage проходит в 3 фазы:
#   Фаза 1: linuxdeploy сканирует только бинарник → создаёт AppRun + RPATH
#   Фаза 2: докладываются Qt-библиотеки, playwright, метаданные
#   Фаза 3: standalone-плагин linuxdeploy-plugin-appimage собирает финальный .AppImage

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

SOURCE_DIR="${1:?Usage: $0 <source_dir> <output_dir> <version> [deb|appimage|all]}"
OUTPUT_DIR="${2:?Usage: $0 <source_dir> <output_dir> <version> [deb|appimage|all]}"
VERSION="${3:?Usage: $0 <source_dir> <output_dir> <version> [deb|appimage|all]}"
FORMAT="${4:-all}"

# Валидация формата сборки
case "${FORMAT}" in
    deb|appimage|all) ;;
    *) echo "[ERROR] FORMAT должен быть 'deb', 'appimage' или 'all', получено: '${FORMAT}'" >&2; exit 1 ;;
esac

# Убираем префикс 'v', если он есть (v1.1.0 → 1.1.0)
VERSION="${VERSION#v}"
if [[ ! "${VERSION}" =~ ^[0-9][0-9A-Za-z.+~]*$ ]]; then
    echo "[ERROR] Некорректная версия '${VERSION}' — должна начинаться с цифры" >&2
    exit 1
fi

# Передаём версию в Python-модули через env var — __init__.py читает её при импорте
export MARKDOWN_EDITOR_VERSION="${VERSION}"

APP_NAME="markdown-editor"
APP_ID="io.github.afaist.MarkdownEditor"
ARCH_DEB="$(dpkg --print-architecture)"
ARCH_AI="x86_64"

# Корневая директория для временных файлов сборки
BUILD_ROOT="${REPO_ROOT}/package-build"
TMP_DIR="$(mktemp -d)"
STAGE="${TMP_DIR}/stage"

# Очистка временных директорий при выходе
cleanup() { rm -rf "${BUILD_ROOT}" "${TMP_DIR}"; }
trap cleanup EXIT

echo "[INFO] Сборка v${VERSION}, формат: ${FORMAT}"

mkdir -p "${BUILD_ROOT}"

# --- Проверка окружения и входных файлов ---
# Проверяем наличие обязательных файлов: бинарник, иконка, desktop-файл
for f in "${SOURCE_DIR}/${APP_NAME}" "icon.png" "markdown-editor.desktop"; do
    if [ ! -e "${f}" ]; then
        echo "[ERROR] Не найден файл '${f}' (запускайте из корня репозитория)" >&2
        exit 1
    fi
done

# Проверка необходимых утилит
if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 не найден" >&2; exit 1
fi
if ! command -v patchelf >/dev/null 2>&1; then
    echo "[ERROR] patchelf не найден — RPATH не будет установлен, Qt не запустится" >&2
    exit 1
fi
if [[ "${FORMAT}" == "deb" || "${FORMAT}" == "all" ]] && ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "[ERROR] dpkg-deb не найден, нужна сборка deb" >&2; exit 1
fi

mkdir -p "${OUTPUT_DIR}"

# ════════════════════════════════════════════════════════════════════════
# Общая подготовка: staging со структурой bin/ + lib/qt6
# ════════════════════════════════════════════════════════════════════════

prepare_stage() {
    echo "[INFO] Подготовка staging..."
    mkdir -p "${STAGE}/bin" "${STAGE}/lib/qt6"

    # Копируем собранный бинарник из source_dir в staging
    cp -a "${SOURCE_DIR}/." "${STAGE}/bin/"

    # Переименовываем оригинальный бинарник и создаём обёртку
    # Обёртка устанавливает переменные окружения перед запуском основного бинарника
    ORIG_BIN="${STAGE}/bin/${APP_NAME}"
    if [ ! -f "${ORIG_BIN}" ]; then
        echo "[ERROR] Бинарник не найден: ${ORIG_BIN}" >&2
        exit 1
    fi
    mv "${ORIG_BIN}" "${ORIG_BIN}.bin"

    cat > "${ORIG_BIN}" << WRAPPER
#!/bin/bash
# Обёртка для предотвращения конфликтов тем интеграции и GIO-модулей
export QT_QPA_PLATFORMTHEME=none
export QT_QPA_PLATFORM=xcb
# Версия приложения — передаётся из env var, чтобы __init__.py могла её прочитать
export MARKDOWN_EDITOR_VERSION="${VERSION}"
# Пути к ресурсам QtWebEngine (icudtl.dat, qtwebengine_resources.pak, локали)
_SCRIPT_DIR="\$(cd "\$(dirname "\$(readlink -f "\$0")")" && pwd)"
export QTWEBENGINE_RESOURCES_PATH="\${_SCRIPT_DIR}/../lib/qt6/resources"
export QTWEBENGINE_LOCALES_PATH="\${_SCRIPT_DIR}/../lib/qt6/translations/qtwebengine_locales"
# Путь к браузерам Playwright для PDF-экспорта
export PLAYWRIGHT_BROWSERS_PATH="\${_SCRIPT_DIR}/ms-playwright"
exec "\${_SCRIPT_DIR}/${APP_NAME}.bin" "\$@"
WRAPPER
    chmod +x "${ORIG_BIN}"

    # Проверяем, что бинарь — ELF (не скрипт или другой формат)
    if ! grep -q "ELF" <<< "$(file --brief "${ORIG_BIN}.bin")"; then
        echo "[ERROR] Бинарник не является ELF-файлом" >&2
        file "${ORIG_BIN}.bin" >&2
        exit 1
    fi

    # RPATH: $ORIGIN/../lib/qt6 — ../lib/qt6 рядом с бинарём
    # В staging: bin/markdown-editor.bin → ../lib/qt6 = lib/qt6 ✓
    # shellcheck disable=SC2016
    patchelf --set-rpath '$ORIGIN/../lib/qt6:$ORIGIN' "${ORIG_BIN}.bin"

    # ─── RPATH на все Qt-библиотеки ───
    # Когда libQt6Multimedia подгружает libavutil, загрузчик смотрит RPATH
    # той библиотеки — ставим $ORIGIN чтобы она искала в той же папке.
    # shellcheck disable=SC2016
    find "${STAGE}/lib/qt6" -type f -name '*.so*' -print0 | xargs -0 -I{} \
        patchelf --set-rpath '$ORIGIN' "{}" 2>/dev/null || true

    # Иконка: кадрирование до квадрата + ресайз одним корректным шагом
    # Используем PIL (Pillow) вместо convert/imagemagick для надёжности
    ICON_SRC="$(pwd)/icon.png" \
    ICON_DST="${STAGE}/${APP_NAME}.png" \
    python3 -c '
import os
from PIL import Image, ImageOps
src = Image.open(os.environ["ICON_SRC"]).convert("RGBA")
print(f"Icon original size: {src.size[0]}x{src.size[1]}")
ImageOps.fit(src, (256, 256), Image.LANCZOS).save(os.environ["ICON_DST"])
print("Icon resized to 256x256")
'

    # Metainfo (AppStream работает и в deb, и в AppImage)
    # Содержит описание приложения для каталогов программ
    cat > "${STAGE}/${APP_NAME}.metainfo.xml" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>${APP_ID}</id>
  <name>Markdown Editor</name>
  <summary>Простой редактор Markdown с предпросмотром и поддержкой LaTeX</summary>
  <description>
    <p>Markdown-редактор с live-предпросмотром, поддержкой LaTeX-формул (MathJax),
    синтаксическим выделением (Prism.js) и экспортом в PDF/HTML.</p>
  </description>
  <url type="homepage">https://github.com/afaist/markdown_editor</url>
  <metadata_license>MIT</metadata_license>
  <project_license>MIT</project_license>
  <provides><binary>${APP_NAME}</binary></provides>
  <launchable type="desktop-id">${APP_NAME}.desktop</launchable>
</component>
EOF

    # Qt6-библиотеки из pip-пакета PyQt6
    # Копируем все необходимые поддиректории Qt в staging/lib/qt6/
    STAGE_DIR="${STAGE}" python3 << 'PYEOF'
import os
import shutil
from pathlib import Path

import PyQt6
import PyQt6.QtWebEngineCore

stage = Path(os.environ["STAGE_DIR"])
pyqt6_base = Path(PyQt6.__file__).parent

def copytree_flat(src: Path, dst: Path):
    """Копирует содержимое директории в dst, создавая dst при необходимости."""
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.is_dir():
            shutil.copytree(item, dst / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dst)

# PyQt6 <= 6.7: Qt/lib, PyQt6 >= 6.8: Qt6/lib
qt6_lib_old = pyqt6_base / "Qt" / "lib"
qt6_lib_new = pyqt6_base / "Qt6" / "lib"
qt_lib_dir = stage / "lib" / "qt6"
qt_lib_dir.mkdir(parents=True, exist_ok=True)

if qt6_lib_old.exists():
    copytree_flat(qt6_lib_old, qt_lib_dir)
elif qt6_lib_new.exists():
    copytree_flat(qt6_lib_new, qt_lib_dir)
else:
    print("[ERROR] Neither Qt/lib nor Qt6/lib found")
    exit(1)

# Qt-плагины (platforms, webengineprocess, iconengines, etc.)
qt_plugins = pyqt6_base / "Qt" / "plugins"
if qt_plugins.exists():
    for sub in qt_plugins.iterdir():
        if sub.is_dir():
            copytree_flat(sub, qt_lib_dir / "plugins" / sub.name)

# Qt QML-модули
qt_qml = pyqt6_base / "Qt" / "qml"
if qt_qml.exists():
    copytree_flat(qt_qml, qt_lib_dir / "qml")

# Qt-локали (translations)
qt_trans = pyqt6_base / "Qt" / "translations"
if qt_trans.exists():
    shutil.copytree(qt_trans, qt_lib_dir / "translations", dirs_exist_ok=True)

# PyQt6 >= 6.8: ресурсы и локали WebEngine переехали в Qt6/
qt6_trans = pyqt6_base / "Qt6" / "translations"
if qt6_trans.exists():
    shutil.copytree(qt6_trans, qt_lib_dir / "translations", dirs_exist_ok=True)

qt6_resources = pyqt6_base / "Qt6" / "resources"
if qt6_resources.exists():
    shutil.copytree(qt6_resources, qt_lib_dir / "resources", dirs_exist_ok=True)

# Qt-бинарники (например, qtwebengineprocess)
qt6_bin = pyqt6_base / "Qt" / "bin"
if qt6_bin.exists():
    for item in qt6_bin.iterdir():
        if item.is_file():
            shutil.copy2(item, qt_lib_dir / item.name)

# Файлы верхнего уровня _internal PyQt6 (включая playwright driver)
internal = pyqt6_base / "_internal"
if internal.exists():
    for item in internal.iterdir():
        if item.is_file():
            shutil.copy2(item, stage / "bin")
print("[OK] Qt6 libraries copied")
PYEOF

    # Playwright: только driver + chromium
    # Driver находится в bin/_internal/playwright/driver/package/ и ищет
    # браузеры в bin/ms-playwright/ (без префикса _internal/).
    # Бинарник получает PLAYWRIGHT_BROWSERS_PATH через обёртку.
    STAGE_DIR="${STAGE}" python3 << 'PYEOF'
import os
import shutil
from pathlib import Path

import playwright

stage = Path(os.environ["STAGE_DIR"])
playwright_base = Path(playwright.__file__).parent
driver_package = playwright_base / "driver" / "package"

# Копируем driver в staging/bin/_internal/playwright/driver/package/
driver_app_path = stage / "bin" / "_internal" / "playwright" / "driver" / "package"
# Браузеры: bin/ms-playwright/ (обёртка задаёт PLAYWRIGHT_BROWSERS_PATH)
browsers_app_path = stage / "bin" / "ms-playwright"
driver_app_path.mkdir(parents=True, exist_ok=True)
browsers_app_path.mkdir(parents=True, exist_ok=True)

for item in driver_package.iterdir():
    if item.is_dir():
        shutil.copytree(item, driver_app_path / item.name, dirs_exist_ok=True)
    else:
        shutil.copy2(item, driver_app_path)
print("[OK] Playwright driver copied")

# Ищем кэш браузеров в стандартных местах
cache_base = Path.home() / ".cache" / "ms-playwright"
if not cache_base.exists():
    cache_base = Path.home() / ".local" / "ms-playwright"

if cache_base.exists():
    copied = 0
    for browser_dir in cache_base.iterdir():
        # Копируем только chromium — headless-shell и ffmpeg не нужны
        if browser_dir.is_dir() and browser_dir.name.startswith("chromium"):
            shutil.copytree(browser_dir, browsers_app_path / browser_dir.name)
            copied += 1
            print(f"  Copied browser: {browser_dir.name}")
    print(f"[OK] Copied {copied} chromium dirs from {cache_base}")
else:
    print("[WARN] Playwright browser cache not found — PDF export will fail")
    print("[INFO] Установите браузеры до сборки: playwright install")
PYEOF

# Фикс: .deps файлы имеют 0600, но AppImage запускается от разных пользователей
chmod -R a+rX "${STAGE}/bin/ms-playwright" 2>/dev/null || true

echo "[OK] Staging готов: ${STAGE}"
}

# ════════════════════════════════════════════════════════════════════════
# AppImage — двухфазная сборка (пункт 2)
# ════════════════════════════════════════════════════════════════════════

build_appimage() {
    echo "[INFO] Сборка AppImage..."
    APPDIR="${TMP_DIR}/${APP_NAME}.appdir"
    mkdir -p "${APPDIR}/usr/bin" "${APPDIR}/usr/lib" \
        "${APPDIR}/usr/share/applications" \
        "${APPDIR}/usr/share/icons/hicolor/256x256/apps" \
        "${APPDIR}/usr/share/metainfo"

    # ─── Фаза 1: linuxdeploy видит ТОЛЬКО основной бинарь ───
    # linuxdeploy сканирует бинарник, находит зависимости и создаёт AppRun.
    # Если в staging скопировать всё сразу, linuxdeploy не увидит Qt-библиотеки,
    # так как они ещё не в AppDir. Поэтому сначала только бинарник.
    # Скачиваем linuxdeploy если нет в PATH
    export APPIMAGE_EXTRACT_AND_RUN=1
    if ! command -v linuxdeploy >/dev/null 2>&1; then
        echo "[INFO] linuxdeploy не найден в PATH, скачиваю..."
        LINUXDEPLOY_BIN="${TMP_DIR}/linuxdeploy-${ARCH_AI}.AppImage"
        curl -fsSL "https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-${ARCH_AI}.AppImage" \
            -o "${LINUXDEPLOY_BIN}"
        chmod +x "${LINUXDEPLOY_BIN}"
        DEPLOY_CMD=("${LINUXDEPLOY_BIN}")
    else
        DEPLOY_CMD=(linuxdeploy)
    fi

    # Копируем desktop-файл в AppDir и патчим копию — не трогаем оригинал в репозитории
    cp "${REPO_ROOT}/markdown-editor.desktop" "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"
    sed -i 's|Exec=/opt/markdown-editor/markdown-editor|Exec=markdown-editor|' \
        "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"
    sed -i 's|Icon=/.*|Icon=markdown-editor|' \
        "${APPDIR}/usr/share/applications/${APP_NAME}.desktop"

    # Фаза 1: копируем в AppDir только обёртку и .bin — linuxdeploy сканирует их
    cp "${STAGE}/bin/${APP_NAME}" "${APPDIR}/usr/bin/"
    cp "${STAGE}/bin/${APP_NAME}.bin" "${APPDIR}/usr/bin/"

    # Запускаем linuxdeploy только для бинаря — он создаст AppRun и
    # установит RPATH. Все Qt-библиотеки пока НЕ видны.
    "${DEPLOY_CMD[@]}" \
        --appdir "${APPDIR}" \
        --executable "${APPDIR}/usr/bin/${APP_NAME}.bin" \
        --desktop-file "${APPDIR}/usr/share/applications/${APP_NAME}.desktop" \
        --icon-file "${STAGE}/${APP_NAME}.png"

    # ─── Фаза 2: докладываем Qt, бинарь, метаданные ───
    # Теперь linuxdeploy их не увидит — сканирование уже прошло.
    # Копируем staging/bin/ поверх (обёртка уже есть) и staging/lib/ в AppDir
    cp -a "${STAGE}/bin/." "${APPDIR}/usr/bin/"
    cp -a "${STAGE}/lib/." "${APPDIR}/usr/lib/"
    # Фикс: гарантируем читаемость для всех пользователей AppImage
    chmod -R a+rX "${APPDIR}/usr/bin/_internal" 2>/dev/null || true
    chmod -R a+rX "${APPDIR}/usr/bin/ms-playwright" 2>/dev/null || true
    cp "${STAGE}/${APP_NAME}.png" \
        "${APPDIR}/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png"
    cp "${STAGE}/${APP_NAME}.metainfo.xml" \
        "${APPDIR}/usr/share/metainfo/${APP_NAME}.metainfo.xml"

    # ─── Фаза 3: бандлинг через standalone-плагин ───
    # linuxdeploy-plugin-appimage собирает AppDir в единый .AppImage файл
    export LDAI_VERSION="${VERSION}"
    export LDAI_OUTPUT="${APP_NAME}-${VERSION}-${ARCH_AI}.AppImage"

    LINUXDEPLOY_PLUGIN="${TMP_DIR}/linuxdeploy-plugin-appimage-${ARCH_AI}.AppImage"
    if [ ! -f "${LINUXDEPLOY_PLUGIN}" ]; then
        echo "[INFO] Скачиваю плагин appimage..."
        curl -fsSL "https://github.com/linuxdeploy/linuxdeploy-plugin-appimage/releases/download/continuous/linuxdeploy-plugin-appimage-${ARCH_AI}.AppImage" \
            -o "${LINUXDEPLOY_PLUGIN}"
        chmod +x "${LINUXDEPLOY_PLUGIN}"
    fi

    (
        cd "${BUILD_ROOT}" || exit 1
        "${LINUXDEPLOY_PLUGIN}" --appdir "${APPDIR}"
    )

    if [ ! -f "${BUILD_ROOT}/${LDAI_OUTPUT}" ]; then
        echo "[ERROR] AppImage не найден: ${BUILD_ROOT}/${LDAI_OUTPUT}" >&2
        ls -la >&2
        exit 1
    fi
    mv "${BUILD_ROOT}/${LDAI_OUTPUT}" "${OUTPUT_DIR}/${LDAI_OUTPUT}"
    chmod +x "${OUTPUT_DIR}/${LDAI_OUTPUT}"
    echo "[OK] AppImage: ${OUTPUT_DIR}/${LDAI_OUTPUT} ($(du -sh "${OUTPUT_DIR}/${LDAI_OUTPUT}" | cut -f1))"
}

# ════════════════════════════════════════════════════════════════════════
# DEB — структура bin/ + lib/ (пункт 3)
# ════════════════════════════════════════════════════════════════════════

build_deb() {
    echo "[INFO] Сборка .deb..."
    PKG_DIR="${BUILD_ROOT}/${APP_NAME}-deb/${APP_NAME}"
    mkdir -p "${PKG_DIR}/DEBIAN" \
        "${PKG_DIR}/usr/share/applications" \
        "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps" \
        "${PKG_DIR}/usr/share/metainfo"

    # ─── Раскладка DEB: bin/ + lib/ ───
    # В deb бинарь лежит в /opt/markdown-editor/bin/, lib — в /opt/markdown-editor/lib/
    # Тогда wrapper в bin/ вычисляет ../lib/qt6 = /opt/markdown-editor/lib/qt6 — всё сходится.
    mkdir -p "${PKG_DIR}/opt/${APP_NAME}/bin" "${PKG_DIR}/opt/${APP_NAME}/lib"
    cp -a "${STAGE}/bin/." "${PKG_DIR}/opt/${APP_NAME}/bin/"
    cp -a "${STAGE}/lib/." "${PKG_DIR}/opt/${APP_NAME}/lib/"

    cp "${STAGE}/${APP_NAME}.png" \
        "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png"
    cp "${STAGE}/${APP_NAME}.metainfo.xml" \
        "${PKG_DIR}/usr/share/metainfo/${APP_NAME}.metainfo.xml"

    # Desktop файл: копируем в пакет и патчим копию — не трогаем оригинал
    # sed покрывает ОБА варианта исходного Exec (из репозитория или из appimage)
    cp "markdown-editor.desktop" "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"
    sed -i -e "s|Exec=/opt/markdown-editor/markdown-editor|Exec=/opt/${APP_NAME}/bin/${APP_NAME}|" \
           -e "s|^Exec=markdown-editor|Exec=/opt/${APP_NAME}/bin/${APP_NAME}|" \
        "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"
    if grep -q '^Icon=/' "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"; then
        sed -i "s|^Icon=/.*|Icon=${APP_NAME}|" \
            "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"
    fi
    # Проверка: убеждаемся, что Exec исправлен корректно
    if grep -q 'Exec=/opt/markdown-editor/markdown-editor$' \
        "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"; then
        echo "[ERROR] В desktop-файле DEB остался старый Exec — проверьте sed-паттерны" >&2
        exit 1
    fi

    # Control-файл DEB-пакета: метаданные и зависимости
    INSTALLED_SIZE="$(du -sk "${PKG_DIR}/opt/${APP_NAME}" | awk '{print $1}')"
    cat > "${PKG_DIR}/DEBIAN/control" <<EOF
Package: ${APP_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH_DEB}
Depends: libgl1, libegl1, libxkbcommon-x11-0, libxkbcommon0, libxcb-cursor0, libfontconfig1, libfreetype6, libx11-6, libxcb1, libglib2.0-0, libdbus-1-3, libnss3, libnspr4, libasound2, libatk1.0-0, libatk-bridge2.0-0, libcups2, libdrm2, libgbm1, libxcomposite1, libxdamage1, libpango-1.0-0, libcairo2
Installed-Size: ${INSTALLED_SIZE}
Maintainer: afaist <afaist@users.noreply.github.com>
Homepage: https://github.com/afaist/markdown_editor
Description: Простой редактор Markdown с предпросмотром и поддержкой LaTeX
 Markdown-редактор с live-предпросмотром, поддержкой LaTeX-формул (MathJax),
 синтаксическим выделением (Prism.js) и экспортом в PDF/HTML.
EOF

    # postinst: обновляет кэш desktop-файлов после установки
    cat > "${PKG_DIR}/DEBIAN/postinst" <<'POSTEOF'
#!/bin/sh
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications 2>/dev/null || true
fi
exit 0
POSTEOF
    chmod 755 "${PKG_DIR}/DEBIAN/postinst"

    # symlink /usr/bin/markdown-editor для запуска из терминала
    mkdir -p "${PKG_DIR}/usr/bin"
    ln -sf "/opt/${APP_NAME}/bin/${APP_NAME}" "${PKG_DIR}/usr/bin/${APP_NAME}"

    # Создаём DEB-пакет
    DEB_NAME="${APP_NAME}_${VERSION}_${ARCH_DEB}.deb"
    dpkg-deb --build --root-owner-group "${PKG_DIR}" "${OUTPUT_DIR}/${DEB_NAME}"
    echo "[OK] Deb: ${OUTPUT_DIR}/${DEB_NAME} ($(du -sh "${OUTPUT_DIR}/${DEB_NAME}" | cut -f1))"
}

# ════════════════════════════════════════════════════════════════════════

# ════════════════════════════════════════════════════════════════════════
# Запуск сборки
# ════════════════════════════════════════════════════════════════════════
# prepare_stage создаёт staging-директорию с bin/ + lib/qt6
# build_appimage собирает AppImage из staging (3 фазы)
# build_deb собирает .deb из staging

prepare_stage
if [[ "${FORMAT}" == appimage || "${FORMAT}" == all ]]; then
    build_appimage
fi
if [[ "${FORMAT}" == deb || "${FORMAT}" == all ]]; then
    build_deb
fi

echo "[DONE] Готово."