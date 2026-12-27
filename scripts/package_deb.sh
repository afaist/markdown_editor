#!/usr/bin/env bash
# package_deb.sh — Сборка .deb пакета для Markdown Editor
#
# Использование:
#   ./scripts/package_deb.sh <source_dir> <output_dir> <version>
#
# Пример:
#   ./scripts/package_deb.sh dist/markdown-editor dist/deb 1.1.0
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

SOURCE_DIR="${1:?Usage: $0 <source_dir> <output_dir> <version>}"
OUTPUT_DIR="${2:?Usage: $0 <source_dir> <output_dir> <version>}"
VERSION="${3:?Usage: $0 <source_dir> <output_dir> <version>}"

# Убираем префикс 'v', если он есть (v1.1.0 → 1.1.0)
VERSION="${VERSION#v}"
# Debian-версия обязана начинаться с цифры
if [[ ! "${VERSION}" =~ ^[0-9][0-9A-Za-z.+~]*$ ]]; then
    echo "[ERROR] Некорректная версия '${VERSION}' — должна начинаться с цифры" >&2
    exit 1
fi

APP_NAME="markdown-editor"
ARCH="$(dpkg --print-architecture)"
BUILD_ROOT="${REPO_ROOT}/deb-build"
PKG_DIR="${BUILD_ROOT}/${APP_NAME}"
DEB_NAME="${APP_NAME}_${VERSION}_${ARCH}.deb"

cleanup() { rm -rf "${BUILD_ROOT}"; }
trap cleanup EXIT

echo "[INFO] Сборка .deb пакета v${VERSION} (${ARCH})..."

# --- Проверка входных файлов ---
for f in "${SOURCE_DIR}/${APP_NAME}" "markdown-editor.desktop" "icon.png"; do
    if [ ! -e "${f}" ]; then
        echo "[ERROR] Не найден файл '${f}' (запускайте из корня репозитория)" >&2
        exit 1
    fi
done

mkdir -p "${OUTPUT_DIR}"

# --- Структура пакета ---
mkdir -p "${PKG_DIR}/DEBIAN"
mkdir -p "${PKG_DIR}/opt/${APP_NAME}"
mkdir -p "${PKG_DIR}/usr/share/applications"
mkdir -p "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps"
mkdir -p "${PKG_DIR}/usr/share/metainfo"

# --- Копируем файлы ---
echo "[INFO] Копируем файлы..."
cp -a "${SOURCE_DIR}/." "${PKG_DIR}/opt/${APP_NAME}/"

# --- Иконка (в исходнике каталог pixmaps создавался пустым) ---
echo "[INFO] Устанавливаем иконку..."
cp "icon.png" "${PKG_DIR}/usr/share/icons/hicolor/256x256/apps/${APP_NAME}.png"

# --- Desktop файл ---
# Exec указывает на реальный путь бинаря в /opt — путь оставляем, no-op sed убран.
cp "markdown-editor.desktop" "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"
if grep -q '^Icon=/' "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"; then
    # Если в desktop-файле Icon= абсолютный путь — заменяем на имя из hicolor
    sed -i "s|^Icon=/.*|Icon=${APP_NAME}|" \
        "${PKG_DIR}/usr/share/applications/${APP_NAME}.desktop"
fi

# --- Control файл ---
echo "[INFO] Генерируем control..."
INSTALLED_SIZE="$(du -sk "${PKG_DIR}/opt/${APP_NAME}" | awk '{print $1}')"
cat > "${PKG_DIR}/DEBIAN/control" <<EOF
Package: ${APP_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: libgl1, libegl1, libxkbcommon-x11-0, libxcb-cursor0, libfontconfig1, libfreetype6, libx11-6, libxcb1, libglib2.0-0, libdbus-1-3
Installed-Size: ${INSTALLED_SIZE}
Maintainer: afaist <afaist@users.noreply.github.com>
Homepage: https://github.com/afaist/markdown_editor
Description: Простой редактор Markdown с предпросмотром и поддержкой LaTeX
 Markdown-редактор с live-предпросмотром, поддержкой LaTeX-формул (MathJax),
 синтаксическим выделением (Prism.js) и экспортом в PDF/HTML.
EOF

# --- Postinst: нужен, если desktop-файл объявляет MimeType ---
echo "[INFO] Генерируем postinst..."
cat > "${PKG_DIR}/DEBIAN/postinst" <<'POSTEOF'
#!/bin/sh
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications 2>/dev/null || true
fi
exit 0
POSTEOF
chmod 755 "${PKG_DIR}/DEBIAN/postinst"

# --- Собираем пакет ---
echo "[INFO] Собираем .deb..."
dpkg-deb --build --root-owner-group "${PKG_DIR}" "${OUTPUT_DIR}/${DEB_NAME}"

echo "[OK] .deb пакет создан: ${OUTPUT_DIR}/${DEB_NAME}"
echo "[INFO] Размер: $(du -sh "${OUTPUT_DIR}/${DEB_NAME}" | cut -f1)"
