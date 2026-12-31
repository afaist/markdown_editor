#!/usr/bin/env bash
# build.sh — Скрипт сборки Markdown Editor для Linux
#
# Использование:
#   ./build.sh              # Сборка в папку (onedir)
#   ./build.sh onefile      # Сборка в один файл
#   ./build.sh deb          # Сборка .deb пакета
#   ./build.sh clean        # Очистка артефактов сборки
#
# Требования:
#   pip install pyinstaller PyQt6 PyQt6-WebEngine markdown

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ─── Цвета для вывода ──────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info()  { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ─── Определение версии из git-тега ─────────────────────────────────────
get_version() {
    local ver
    ver=$(git describe --tags --abbrev=0 2>/dev/null | sed 's/^v//') || true
    if [ -n "$ver" ]; then
        echo "$ver"
    else
        echo "unknown"
    fi
}

APP_VERSION="$(get_version)"
log_info "Версия: $APP_VERSION"
export MARKDOWN_EDITOR_VERSION="$APP_VERSION"

# ─── Проверка зависимостей ─────────────────────────────────────────────
check_dependencies() {
    log_info "Проверка зависимостей..."

    if ! command -v python3 &>/dev/null; then
        log_error "python3 не найден. Установите Python 3.12+"
        exit 1
    fi

    if ! command -v pyinstaller &>/dev/null; then
        log_warn "PyInstaller не найден. Устанавливаю..."
        pip3 install --user pyinstaller
    fi

    if [ ! -d "markdown_editor_pkg/prism" ]; then
        log_warn "Папка prism не найдена. Скачиваю ресурсы..."
        python3 markdown_editor_pkg/download_prism.py
    fi

    if [ ! -f "markdown_editor_pkg/mathjax/tex-chtml-full.js" ]; then
        log_warn "MathJax не найден. Скачиваю..."
        python3 markdown_editor_pkg/download_mathjax.py
    fi

    log_success "Зависимости проверены"
}

# ─── Сборка ────────────────────────────────────────────────────────────
build() {
    local mode="${1:-onedir}"

    log_info "Сборка в режиме: $mode"

    # Режим определяется markdown-editor.spec (COLLECT = onedir)
    log_info "Запуск PyInstaller..."
    pyinstaller --clean --noconfirm markdown-editor.spec

    log_success "Сборка завершена!"
    log_info "Артефакты в: dist/"

    # Упаковка браузеров Playwright (для PDF-экспорта)
    if [ "$mode" = "onedir" ]; then
        local dist_dir="dist/markdown-editor"
        local playwright_cache="${HOME}/.cache/ms-playwright"
        local bundled_browsers="$dist_dir/playwright-browsers"

        if [ -d "$playwright_cache" ]; then
            mkdir -p "$bundled_browsers"
            for browser_dir in "$playwright_cache"/chromium* "$playwright_cache"/firefox* "$playwright_cache"/webkit*; do
                if [ -d "$browser_dir" ]; then
                    cp -a "$browser_dir" "$bundled_browsers/"
                    log_info "  Браузер упакован: $(basename "$browser_dir")"
                fi
            done

            # Копируем браузеры в кэш Playwright внутри сборки
            # Playwright хранит жёстко закодированный путь к браузерам в
            # _internal/playwright/driver/package/.local-browsers/
            local pw_internal_browsers="$dist_dir/_internal/playwright/driver/package/.local-browsers"
            mkdir -p "$pw_internal_browsers"
            for browser_dir in "$playwright_cache"/chromium* "$playwright_cache"/firefox* "$playwright_cache"/webkit*; do
                if [ -d "$browser_dir" ]; then
                    local bname
                    bname=$(basename "$browser_dir")
                    # Копируем каталог с версией целиком
                    cp -a "$browser_dir" "$pw_internal_browsers/"
                    log_info "  Скопирован: $bname"
                fi
            done
        fi

        # Создаём обёртку с PLAYWRIGHT_BROWSERS_PATH и MARKDOWN_EDITOR_VERSION
        local orig_bin="$dist_dir/markdown-editor"
        if [ -f "$orig_bin" ]; then
            mv "$orig_bin" "${orig_bin}.bin"
            cat > "$orig_bin" << WRAPPER
#!/bin/bash
_SCRIPT_DIR="\$(cd "\$(dirname "\$(readlink -f "\$0")")" && pwd)"
export PLAYWRIGHT_BROWSERS_PATH="\${_SCRIPT_DIR}/playwright-browsers"
export MARKDOWN_EDITOR_VERSION="${APP_VERSION}"
exec "\${_SCRIPT_DIR}/markdown-editor.bin" "\$@"
WRAPPER
            chmod +x "$orig_bin"
            log_info "Обёртка создана"
        fi

        # Показываем размер
        local size
        size=$(du -sh "$dist_dir" 2>/dev/null | cut -f1)
        log_info "Размер сборки: $size"
    fi
}

# ─── Сборка .deb пакета ────────────────────────────────────────────────
build_deb() {
    log_info "Сборка .deb пакета..."

    # Сначала собираем in onedir
    build "onedir"

    # Проверяем наличие fpm
    if ! command -v fpm &>/dev/null; then
        log_warn "fpm не найден. Установка через gem..."
        sudo apt-get install -y ruby gem 2>/dev/null || true
        sudo gem install fpm 2>/dev/null || {
            log_error "Не удалось установить fpm. Создаю .deb вручную."
            build_deb_manual
            return
        }
    fi

    # Создаём .deb через fpm
    local fpm_args=(
        --input-type dir
        --output-type deb
        --name "markdown-editor"
        --version "$APP_VERSION"
        --architecture "$(dpkg --print-architecture)"
        --description "Простой редактор Markdown с предпросмотром и поддержкой LaTeX"
        --maintainer "Markdown Editor Authors"
        --url "https://github.com/USER/markdown_editor"
        --depends "libgl1"
        --depends "libxkbcommon0"
        --depends "libegl1"
        --depends "libxcb-cursor0"
        --depends "libwayland-client0"
        --depends "libxkbcommon-x11-0"
        --deb-systemd-template "markdown-editor.service"
        --package "dist/markdown-editor_${APP_VERSION}_$(dpkg --print-architecture).deb"
    )

    # symlink для терминала
    ln -sf /opt/markdown-editor/markdown-editor "/tmp/markdown-editor-bin-symlink"
    fpm_args+=("/tmp/markdown-editor-bin-symlink=/usr/bin/markdown-editor")

    # .desktop файл
    fpm_args+=("markdown-editor.desktop=/usr/share/applications/markdown-editor.desktop")

    # иконка
    if [ -f "markdown-editor.png" ]; then
        fpm_args+=("markdown-editor.png=/usr/share/icons/hicolor/128x128/apps/markdown-editor.png")
    fi

    # основное приложение
    fpm_args+=("dist/markdown-editor/=/opt/markdown-editor")

    fpm "${fpm_args[@]}"

    log_success ".deb пакет создан: dist/markdown-editor_${APP_VERSION}_$(dpkg --print-architecture).deb"
}

# ─── Ручная сборка .deb ────────────────────────────────────────────────
build_deb_manual() {
    log_info "Создание .deb пакета вручную..."

    local deb_dir="deb-build/markdown-editor/opt/markdown-editor"
    mkdir -p "$deb_dir"

    # Копируем собранные файлы
    cp -a dist/markdown-editor/* "$deb_dir/"

    # Создаём .desktop файл
    mkdir -p "deb-build/markdown-editor/DEBIAN"
    cat > "deb-build/markdown-editor/DEBIAN/control" <<EOF
Package: markdown-editor
Version: $APP_VERSION
Section: utils
Priority: optional
Architecture: $(dpkg --print-architecture)
Depends: libgl1, libxkbcommon0, libegl1, libxcb-cursor0, libwayland-client0, libxkbcommon-x11-0
Maintainer: Markdown Editor Authors
Description: Простой редактор Markdown с предпросмотром и поддержкой LaTeX
EOF

    # Создаём .desktop файл
    mkdir -p "deb-build/markdown-editor/usr/share/applications"
    cat > "deb-build/markdown-editor/usr/share/applications/markdown-editor.desktop" <<EOF
[Desktop Entry]
Name=Markdown Editor
Name[ru]=Редактор Markdown
Comment=A simple Markdown editor with preview and LaTeX support
Comment[ru]=Простой редактор Markdown с предпросмотром и поддержкой LaTeX
Exec=/opt/markdown-editor/markdown-editor
Icon=markdown-editor
Terminal=false
Type=Application
Categories=Utility;TextEditor;
MimeType=text/markdown;text/x-markdown;
Keywords=markdown;latex;editor;
EOF

    # Создаём symlink в /usr/bin/ для запуска из терминала
    mkdir -p "deb-build/markdown-editor/usr/bin"
    ln -sf /opt/markdown-editor/markdown-editor "deb-build/markdown-editor/usr/bin/markdown-editor"

    # Копируем иконку (markdown-editor.png → icon.png)
    local icon_src=""
    if [ -f "markdown-editor.png" ]; then
        icon_src="markdown-editor.png"
    elif [ -f "icon.png" ]; then
        icon_src="icon.png"
    fi
    if [ -n "$icon_src" ]; then
        mkdir -p "deb-build/markdown-editor/usr/share/icons/hicolor/128x128/apps"
        cp "$icon_src" "deb-build/markdown-editor/usr/share/icons/hicolor/128x128/apps/markdown-editor.png"
    fi

    # Создаём deb
    dpkg-deb --build "deb-build/markdown-editor" "dist/markdown-editor_${APP_VERSION}_$(dpkg --print-architecture).deb"

    log_success ".deb пакет создан: dist/markdown-editor_${APP_VERSION}_$(dpkg --print-architecture).deb"
}

# ─── Очистка ───────────────────────────────────────────────────────────
clean() {
    log_info "Очистка артефактов сборки..."
    rm -rf build dist markdown_editor.spec.spec
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -type f -name "*.pyc" -delete 2>/dev/null || true
    rm -rf deb-build 2>/dev/null || true
    log_success "Очистка завершена"
}

# ─── Главный скрипт ────────────────────────────────────────────────────
main() {
    local command="${1:-build}"

    case "$command" in
        build|onedir|onefile)
            check_dependencies
            build "$command"
            ;;
        deb)
            check_dependencies
            build_deb
            ;;
        clean)
            clean
            ;;
        *)
            echo "Использование: $0 [build|onedir|onefile|deb|clean]"
            echo ""
            echo "  build    - Сборка в папку (по умолчанию)"
            echo "  onedir   - Сборка в одну папку"
            echo "  onefile  - Сборка в один файл"
            echo "  deb      - Сборка .deb пакета"
            echo "  clean    - Очистка артефактов"
            exit 1
            ;;
    esac
}

main "$@"
