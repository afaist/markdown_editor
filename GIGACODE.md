# GIGACODE.md — Markdown Editor (PyQt6)

## Quick start

```bash
pip install -e .
python main.py
```

## Commands

| Command | Run |
| ------- | --- |
| Tests | `pytest tests/ -v` |
| Coverage | `pytest tests/ -v --cov=markdown_editor_pkg --cov-report=term-missing` |
| Lint + format | `ruff check markdown_editor_pkg/ tests/ && ruff format markdown_editor_pkg/ tests/` |
| Lint fix | `ruff check --fix markdown_editor_pkg/ tests/` |
| Type check | `mypy markdown_editor_pkg/` |
| Pre-commit | `pre-commit run --all-files` |
| i18n extract | `python -m markdown_editor_pkg.i18n_build lupdate` |
| i18n compile | `python -m markdown_editor_pkg.i18n_build lrelease` |
| Build binary | `./build.sh` (Linux/macOS) or `build.bat` (Windows) |
| Build AppImage | `./build_appimage.sh` (Linux) |

## Release build

For release builds, Playwright and Chromium must be installed:

```bash
pip install playwright
playwright install chromium
```

Then build with PyInstaller:

```bash
./build.sh        # Linux/macOS
build.bat         # Windows
```

## Architecture

- **Entry:** `main.py` → `MarkdownEditorPyQt()` in `markdown_editor_pkg/editor.py`
- **Pattern:** `MarkdownEditorPyQt` is a thin `QMainWindow` wrapper that instantiates handler components and delegates to them.
- **Package:** `markdown_editor_pkg/` — each `.py` file is a component:

| File | Role |
| ---- | ---- |
| `editor.py` | Main class, assembles components |
| `editor_components.py` | `UIBuilder`, `ToolbarBuilder`, `MenuBuilder` |
| `editor_events.py` | `EventHandler` — text change, preview, status |
| `editor_markdown_menu.py` | `MarkdownMenuBuilder` — formatting menu with hotkeys |
| `editor_session.py` | `SessionHandler` — last session |
| `editor_themes.py` | `ThemeFontHandler` — theme/font management |
| `editor_find.py` | `FindReplaceHandler` |
| `editor_help.py` | `HelpHandler` |
| `editor_close.py` | `CloseHandler` |
| `editor_keypress.py` | `MarkdownTextEdit` — custom QTextEdit |
| `themes.py` | CSS preview themes + QSS editor themes |
| `markdown_renderer.py` | `MarkdownRenderer` — MD → HTML |
| `latex_processor.py` | `LaTeXProcessor` — formula extraction/restoration |
| `callout_processor.py` | `CalloutProcessor` — GitHub Callouts |
| `prism_processor.py` | `PrismJSProcessor` — syntax highlighting |
| `text_insertions.py` | `TextInsertions` — formatted text insertion |
| `file_operations.py` | `FileIO`, `FileExport`, `EditorState` |
| `find_replace.py` | `FindReplaceDialog` (backward compat) |
| `session_manager.py` | `SessionManager` (backward compat) |
| `settings.py` | `Settings` — JSON-backed config at `~/.markdown_editor_config.json` |
| `i18n.py` | Qt QTranslator i18n (`tr()` wrapper) |
| `resource_path.py` | PyInstaller-aware resource path resolver |

- **Resources:** `katex/`, `prism/` — bundled client-side libraries
- **Toolbar:** Uses `QComboBox` dropdowns (headings, styles, lists, font) + `QPushButton` actions — not individual buttons for each format.

## PDF Export

PDF export uses **Playwright** (Chromium) for proper headers, footers, and page numbering.

```bash
pip install playwright
playwright install chromium
```

If Playwright is not installed, the user sees an error message with installation instructions.

## Testing

- Tests run headless via `QT_QPA_PLATFORM=offscreen` (set in `conftest.py`)
- Single `QApplication` instance reused across all tests
- Test files: `tests/test_*.py`

## Conventions

- Line length: 100 (ruff)
- Ruff ignores: `E501`, `N802` (PyQt overrides), `N815` (PyQt slots), `SIM105/108` (style)
- Tests exempt from `S101` (assert)
- mypy ignores missing imports; excludes `tests/` from pre-commit
- Translation strings use `tr("text")` — English source strings
- Settings persist to `~/.markdown_editor_config.json`
