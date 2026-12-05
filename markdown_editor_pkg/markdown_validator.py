"""Валидация Markdown-синтаксиса.

Проверяет текст на распространённые ошибки разметки:
- незакрытые теги **/_, ~~/, `
- незакрытые блоки ```
- пустые ссылки и изображения
- несовпадающие маркеры списков
- незакрытые <br> и <hr>
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from markdown_editor_pkg.i18n import tr


@dataclass
class MarkdownIssue:
    """Одна проблема в Markdown-тексте."""

    severity: Literal["error", "warning", "info"]
    message: str
    line: int = 0
    char: int = 0
    fixable: bool = False
    category: str = ""  # "leading_blank", "trailing_whitespace", "consecutive_blank"


@dataclass
class ValidationReport:
    """Результат валидации Markdown."""

    issues: list[MarkdownIssue] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """True если нет ошибок (severity == 'error")."""
        return not any(i.severity == "error" for i in self.issues)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "warning")

    @property
    def info_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "info")

    @property
    def summary(self) -> str:
        parts: list[str] = []
        if self.error_count:
            parts.append(f"{tr('Errors')}: {self.error_count}")
        if self.warning_count:
            parts.append(f"{tr('Warnings')}: {self.warning_count}")
        if self.info_count:
            parts.append(f"{tr('Info')}: {self.info_count}")
        if not parts:
            return tr("No issues found")
        return ", ".join(parts)

    @property
    def summary_html(self) -> str:
        """Форматирует сводку в HTML с цветными частями."""
        parts: list[str] = []
        color_map: dict[str, str] = {
            "error": "#e53935",
            "warning": "#fdd835",
            "info": "#43a047",
        }
        if self.error_count:
            parts.append(
                f'<span style="color: {color_map["error"]};">'
                f"{tr('Errors')}: {self.error_count}</span>"
            )
        if self.warning_count:
            parts.append(
                f'<span style="color: {color_map["warning"]};">'
                f"{tr('Warnings')}: {self.warning_count}</span>"
            )
        if self.info_count:
            parts.append(
                f'<span style="color: {color_map["info"]};">{tr("Info")}: {self.info_count}</span>'
            )
        if not parts:
            return tr("No issues found")
        return ", ".join(parts)

    @property
    def details_html(self) -> str:
        """Форматирует все проблемы в HTML для отображения с цветами."""
        if not self.issues:
            return tr("No issues found.")

        lines: list[str] = []
        severity_icon: dict[str, str] = {
            "error": "✕",
            "warning": "⚠",
            "info": "ℹ",
        }
        severity_label: dict[str, str] = {
            "error": tr("Error"),
            "warning": tr("Warning"),
            "info": tr("Info"),
        }
        color_map: dict[str, str] = {
            "error": "#e53935",
            "warning": "#fdd835",
            "info": "#43a047",
        }

        for issue in self.issues:
            icon = severity_icon.get(issue.severity, "?")
            label = severity_label.get(issue.severity, issue.severity)
            color = color_map.get(issue.severity, "#000000")
            location = ""
            if issue.line > 0:
                location = f" {tr('line')}: {issue.line}"
                if issue.char > 0:
                    location += f", {tr('char')}: {issue.char}"
            lines.append(
                f'<span style="color: {color};">'
                f"  {icon} [{label}]{location}  {issue.message}"
                f"</span>"
            )

        return "<br>".join(lines)

    @property
    def details_text(self) -> str:
        """Форматирует все проблемы в многострочный текст для отображения."""
        if not self.issues:
            return tr("No issues found.")

        lines: list[str] = []
        severity_icon: dict[str, str] = {
            "error": "✕",
            "warning": "⚠",
            "info": "ℹ",
        }
        severity_label: dict[str, str] = {
            "error": tr("Error"),
            "warning": tr("Warning"),
            "info": tr("Info"),
        }

        for issue in self.issues:
            icon = severity_icon.get(issue.severity, "?")
            label = severity_label.get(issue.severity, issue.severity)
            location = ""
            if issue.line > 0:
                location = f" {tr('line')}: {issue.line}"
                if issue.char > 0:
                    location += f", {tr('char')}: {issue.char}"
            lines.append(f"  {icon} [{label}]{location}  {issue.message}")

        return "\n".join(lines)


class MarkdownValidator:
    """Валидатор Markdown-синтаксиса."""

    def validate(self, text: str) -> ValidationReport:
        """Валидирует Markdown-текст и возвращает отчёт.

        Args:
            text: Markdown-текст для проверки.

        Returns:
            ValidationReport с найденными проблемами.
        """
        report = ValidationReport()
        lines = text.splitlines()

        self._check_unclosed_code_blocks(text, lines, report)
        self._check_leading_blank_lines(lines, report)
        self._check_unclosed_inline_formatting(lines, report)
        self._check_empty_links_and_images(lines, report)
        self._check_unclosed_links(lines, report)
        self._check_list_consistency(lines, report)
        self._check_trailing_whitespace(lines, report)
        self._check_multiple_blank_lines(lines, report)
        self._check_html_tags(lines, report)
        self._check_table_alignment(lines, report)
        self._check_emphasis_as_heading(lines, report)
        self._check_strong_style(lines, report)

        return report

    # ─── Проверки ───────────────────────────────────────────────────────

    def _check_leading_blank_lines(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка пустых строк в начале файла.

        Пропускает файлы, состоящие полностью из пустых/пробельных строк.

        Args:
            lines: Список строк текста.
            report: Отчёт валидации для добавления проблем.
        """
        # Пропускаем файлы, состоящие полностью из пустых/пробельных строк
        if not any(line.strip() for line in lines):
            return

        blank_count = 0
        for line in lines:
            if not line.strip():
                blank_count += 1
            else:
                break

        if blank_count > 0:
            report.issues.append(
                MarkdownIssue(
                    severity="error",
                    message=tr("{count} leading blank line(s)").format(count=blank_count),
                    line=1,
                    fixable=True,
                    category="leading_blank",
                )
            )

    def _check_unclosed_code_blocks(
        self, text: str, lines: list[str], report: ValidationReport
    ) -> None:
        """Проверка незакрытых блоков кода ```."""
        in_code_block = False
        code_fence_line = 0

        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("```"):
                if not in_code_block:
                    in_code_block = True
                    code_fence_line = i
                else:
                    in_code_block = False

        if in_code_block:
            report.issues.append(
                MarkdownIssue(
                    severity="error",
                    message=tr("Unclosed code block starting at line {num}").format(
                        num=code_fence_line
                    ),
                    line=code_fence_line,
                )
            )

    def _is_inside_latex_block(self, lines: list[str], line_index: int) -> bool:
        """Проверяет, находится ли строка внутри блочного LaTeX $$...$$.

        Args:
            lines: Список строк текста.
            line_index: Индекс проверяемой строки (0-based).

        Returns:
            True если строка внутри $$ блока и должна быть пропущена.
        """
        if line_index < 0 or line_index >= len(lines):
            return False

        in_latex = False
        for i in range(line_index + 1):
            stripped = lines[i].strip()
            if stripped == "$$":
                in_latex = not in_latex

        return in_latex

    def _strip_latex(self, text: str) -> str:
        """Убирает весь LaTeX (inline $...$ и block $$...$$) из текста.

        Возвращает текст с заменёнными формулами на пробелы, чтобы
        валидатор не реагировал на _ и * внутри математики.

        Args:
            text: Markdown-текст.

        Returns:
            Текст без LaTeX-формул.
        """
        # Block LaTeX: $$...$$ (multiline-safe)
        text = re.sub(r"\$\$[\s\S]*?\$\$", " ", text)
        # Inline LaTeX: $...$ (single line only)
        text = re.sub(r"\$[^$\n]+\$", " ", text)
        return text

    def _check_unclosed_inline_formatting(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка незакрытых inline-форматов: **_, __/, ~~/, `."""
        for i, line in enumerate(lines, start=1):
            # Пропускаем строки внутри блоков кода
            if self._is_inside_code_block(lines, i - 1):
                continue
            # Пропускаем строки внутри блочного LaTeX $$...$$
            if self._is_inside_latex_block(lines, i - 1):
                continue

            # Убираем LaTeX из строки перед проверкой маркеров
            cleaned_line = self._strip_latex(line)

            # Проверка одиночных `
            self._check_unmatched_backticks(cleaned_line, i, report)
            # Проверка ** (bold)
            self._check_unmatched_markers(cleaned_line, i, report, "**", "bold")
            # Проверка __ (bold alt)
            self._check_unmatched_markers(cleaned_line, i, report, "__", "bold (__)")
            # Проверка ~~ (strikethrough)
            self._check_unmatched_markers(cleaned_line, i, report, "~~", "strikethrough")
            # Проверка одиночных * (italic)
            self._check_unmatched_markers(cleaned_line, i, report, "*", "italic (*)")
            # Проверка одиночных _ (italic alt)
            self._check_unmatched_markers(cleaned_line, i, report, "_", "italic (_)")

    def _check_unmatched_backticks(
        self, line: str, line_num: int, report: ValidationReport
    ) -> None:
        """Проверка несовпадающих обратных кавычек."""
        # Пропускаем строки-ограничители блоков кода (``` или ~~~)
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            return

        # Убираем экранированные бэктки
        cleaned = line.replace("\\`", "")
        count = 0
        i = 0
        while i < len(cleaned):
            if cleaned[i] == "`":
                # Считаем количество подряд идущих бэктков
                while i < len(cleaned) and cleaned[i] == "`":
                    i += 1
                count += 1
            else:
                i += 1

        if count % 2 != 0:
            report.issues.append(
                MarkdownIssue(
                    severity="error",
                    message=tr("Odd number of backticks (")
                    + "`"
                    + tr(") at char {char}").format(char=i),
                    line=line_num,
                )
            )

    def _check_unmatched_markers(
        self, line: str, line_num: int, report: ValidationReport, marker: str, name: str
    ) -> None:
        """Проверка несовпадающих маркеров форматирования."""
        # Пропускаем строки, где маркер используется как часть HTML-тега
        if marker in ("<", ">"):
            return

        pattern = f"(?<!\\\\){re.escape(marker)}"
        matches = list(re.finditer(pattern, line))

        if len(matches) % 2 != 0:
            # Проверяем, что это не часть блока кода (например, ``` или ~~~)
            for m in matches:
                start = m.start()
                # Проверяем что это не часть тройного маркера
                prefix = line[:start]
                suffix = line[m.end() :]
                if marker == "**" and (prefix.endswith("*") or suffix.startswith("*")):
                    continue
                if marker == "~~" and (prefix.endswith("~") or suffix.startswith("~")):
                    continue

                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Unclosed {name} marker").format(name=name),
                        line=line_num,
                        char=m.start(),
                    )
                )
                break  # Одна проблема на строку

    def _check_empty_links_and_images(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка пустых ссылок и изображений: [](), ![]."""
        for i, line in enumerate(lines, start=1):
            # Пустые изображения: ![]()
            if re.search(r"!\[\]\(\)", line):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Empty image placeholder"),
                        line=i,
                    )
                )
            # Пустые ссылки: []()
            if re.search(r"(?<!!)\[\]\(\)", line):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Empty link"),
                        line=i,
                    )
                )
            # Ссылка без текста: [text]()
            if re.search(r"\[.+?\]\(\s*\)", line):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Link without URL"),
                        line=i,
                    )
                )
            # Изображение без текста: ![alt]()
            if re.search(r"!\[.+?\]\(\s*\)", line):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Image without URL"),
                        line=i,
                    )
                )

    def _check_unclosed_links(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка незакрытых квадратных скобок ссылок."""
        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped == "$$":
                continue
            if self._is_inside_code_block(lines, i - 1):
                continue
            if self._is_inside_latex_block(lines, i - 1):
                continue

            # Убираем LaTeX перед проверкой
            cleaned_line = self._strip_latex(line)

            # Считаем [ и ] (без учёта ![])
            text_only = re.sub(r"!\[", "__IMG__", cleaned_line)
            open_count = text_only.count("[")
            close_count = text_only.count("]")

            if open_count > close_count:
                report.issues.append(
                    MarkdownIssue(
                        severity="error",
                        message=tr("Unclosed link bracket [ at line {num}").format(num=i),
                        line=i,
                    )
                )

    def _check_list_consistency(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка согласованности маркеров списков."""
        in_list = False
        list_marker: str | None = None
        list_indent = 0

        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue

            # Проверка unordered list markers
            ul_match = re.match(r"^(\s*)([-*+])\s+(\S.*)?$", line)
            if ul_match:
                indent = len(ul_match.group(1))
                marker = ul_match.group(2)
                if in_list and indent == list_indent and marker != list_marker:
                    report.issues.append(
                        MarkdownIssue(
                            severity="info",
                            message=tr(
                                "Mixed list markers ({prev} and {curr}) at line {num}"
                            ).format(prev=list_marker, curr=marker, num=i),
                            line=i,
                        )
                    )
                in_list = True
                list_marker = marker
                list_indent = indent
                continue

            # Проверка ordered list markers
            ol_match = re.match(r"^(\s*)(\d+)\.\s+(\S.*)?$", line)
            if ol_match:
                in_list = False
                list_marker = None
                continue

            # Если строка не является элементом списка
            if not stripped.startswith(("#", "```", "---", "***", ">")):
                in_list = False
                list_marker = None

    def _check_trailing_whitespace(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка завершающих пробелов — отчёт о каждой строке."""
        affected_lines: list[int] = []
        for i, line in enumerate(lines, start=1):
            if line != line.rstrip() and line.strip():
                affected_lines.append(i)
        if affected_lines:
            for ln in affected_lines:
                report.issues.append(
                    MarkdownIssue(
                        severity="info",
                        message=tr("Trailing whitespace"),
                        line=ln,
                        fixable=True,
                        category="trailing_whitespace",
                    )
                )

    def fix(self, text: str) -> str:
        """Исправляет все автоматически исправляемые проблемы.

        Args:
            text: Markdown-текст для исправления.

        Returns:
            Исправленный текст.
        """
        lines = text.splitlines()

        # 0. Удаляем пустые строки в начале файла
        content_start = 0
        for line in lines:
            if not line.strip():
                content_start += 1
            else:
                break

        fixed: list[str] = lines[content_start:]

        # 1. Удаляем завершающие пробелы со строк с контентом
        cleaned: list[str] = []
        for line in fixed:
            if line.strip():
                cleaned.append(line.rstrip())
            else:
                cleaned.append(line)
        fixed = cleaned

        # 2. Ограничиваем пустые строки подряд внутри файла (максимум 1)
        result: list[str] = []
        consecutive_blank = 0
        for line in fixed:
            if not line.strip():
                consecutive_blank += 1
                if consecutive_blank <= 1:
                    result.append(line)
            else:
                consecutive_blank = 0
                result.append(line)

        # 3. Удаляем пустые строки в конце файла
        while result and not result[-1].strip():
            result.pop()

        # Добавляем завершающий перевод строки, если текст не пустой
        if result:
            return "\n".join(result) + "\n"
        return ""

    def _check_multiple_blank_lines(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка множественных пустых строк — отчёты о каждой группе."""
        consecutive = 0
        blank_start = 0

        for i, line in enumerate(lines, start=1):
            if not line.strip():
                if consecutive == 0:
                    blank_start = i
                consecutive += 1
            else:
                if consecutive >= 2:
                    report.issues.append(
                        MarkdownIssue(
                            severity="info",
                            message=tr("{count} consecutive blank lines").format(count=consecutive),
                            line=blank_start,
                            fixable=True,
                            category="consecutive_blank",
                        )
                    )
                consecutive = 0

        # Последняя группа в файле
        if consecutive >= 2:
            report.issues.append(
                MarkdownIssue(
                    severity="info",
                    message=tr("{count} consecutive blank lines").format(count=consecutive),
                    line=blank_start,
                    fixable=True,
                    category="consecutive_blank",
                )
            )

    def _check_html_tags(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка незакрытых HTML-тегов."""
        open_tags: list[tuple[str, int]] = []
        void_elements = {
            "br",
            "hr",
            "img",
            "input",
            "meta",
            "link",
            "area",
            "base",
            "col",
            "embed",
            "source",
            "track",
            "wbr",
        }

        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped == "$$":
                continue
            if self._is_inside_code_block(lines, i - 1):
                continue
            if self._is_inside_latex_block(lines, i - 1):
                continue

            # Убираем LaTeX перед проверкой
            cleaned_line = self._strip_latex(line)

            # Находим HTML-теги
            for match in re.finditer(r"<(/?)(\w+)([^>]*)/?>", cleaned_line):
                is_closing = bool(match.group(1))
                tag_name = match.group(2).lower()

                if tag_name in void_elements:
                    continue

                if is_closing:
                    # Ищем соответствующий открытый тег
                    for j in range(len(open_tags) - 1, -1, -1):
                        if open_tags[j][0] == tag_name:
                            open_tags.pop(j)
                            break
                else:
                    open_tags.append((tag_name, i))

        for tag_name, line_num in open_tags[-3:]:  # Показываем последние 3
            report.issues.append(
                MarkdownIssue(
                    severity="warning",
                    message=tr("Unclosed HTML tag <{tag}> at line {num}").format(
                        tag=tag_name, num=line_num
                    ),
                    line=line_num,
                )
            )

    def _check_table_alignment(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка выравнивания столбцов в таблицах (MD060)."""
        i = 0
        while i < len(lines):
            stripped = lines[i].strip()
            # Проверяем, что это строка заголовка таблицы
            if not stripped.startswith("|") or not stripped.endswith("|"):
                i += 1
                continue

            # Следующая строка должна быть разделителем
            if i + 1 >= len(lines):
                i += 1
                continue

            separator = lines[i + 1].strip()
            if not separator.startswith("|") or not separator.endswith("|"):
                i += 1
                continue

            # Проверяем, что разделитель содержит двоеточия
            if ":" not in separator:
                i += 1
                continue

            # Парсим заголовок и разделитель
            header_cells = [c.strip() for c in stripped.split("|")[1:-1]]
            separator_cells = [c.strip() for c in separator.split("|")[1:-1]]

            # Количество ячеек должно совпадать
            if len(header_cells) != len(separator_cells):
                i += 1
                continue

            # Проверяем выравнивание каждой ячейки
            for j, (header, sep) in enumerate(zip(header_cells, separator_cells)):
                # Разделитель должен содержать только -, :, и пробелы
                stripped_sep = sep.replace(" ", "")
                if not all(c in "-:" for c in stripped_sep):
                    continue

                # Проверяем, что длина разделителя достаточна
                min_len = max(3, len(header) + 2)
                if len(sep) < min_len:
                    report.issues.append(
                        MarkdownIssue(
                            severity="warning",
                            message=tr(
                                "Table column style: column {num} does not align with header"
                            ).format(num=j + 1),
                            line=i + 1,
                            char=separator.find(sep),
                        )
                    )
                    break  # Одна проблема на строку разделителя

            i += 2  # Пропускаем строку заголовка и разделителя

    def _check_emphasis_as_heading(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка использования выделения вместо заголовков (MD036)."""
        for i, line in enumerate(lines, start=1):
            stripped = line.strip()

            # Пропускаем строки внутри блоков кода
            if self._is_inside_code_block(lines, i - 1):
                continue
            # Пропускаем строки внутри блочного LaTeX
            if self._is_inside_latex_block(lines, i - 1):
                continue
            # Пропускаем настоящие заголовки
            if stripped.startswith("#"):
                continue
            # Пропускаем пустые строки и разделители
            if not stripped or stripped in ("---", "***", "___"):
                continue

            # Проверяем, является ли строка только **текст** или __текст__
            # Без какого-либо другого контента
            if re.match(r"^\*\*[^*]+\*\*$", stripped) or re.match(r"^__[^_]+__$", stripped):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Emphasis used instead of a heading"),
                        line=i,
                    )
                )

    def _check_strong_style(self, lines: list[str], report: ValidationReport) -> None:
        """Проверка стиля strong:建议使用 asterisk 而不是 underscore (MD050)."""
        for i, line in enumerate(lines, start=1):
            stripped = line.strip()

            # Пропускаем строки внутри блоков кода
            if self._is_inside_code_block(lines, i - 1):
                continue
            # Пропускаем строки внутри блочного LaTeX
            if self._is_inside_latex_block(lines, i - 1):
                continue

            # Проверяем использование __ для bold
            if re.search(r"__\w", stripped):
                report.issues.append(
                    MarkdownIssue(
                        severity="warning",
                        message=tr("Strong style: Expected asterisk, Actual underscore"),
                        line=i,
                    )
                )

    # ─── Утилиты ────────────────────────────────────────────────────────

    @staticmethod
    def _is_inside_code_block(lines: list[str], line_index: int) -> bool:
        """Проверяет, находится ли строка внутри блока кода ```."""
        if line_index < 0 or line_index >= len(lines):
            return False

        in_code = False
        for i in range(line_index):
            stripped = lines[i].strip()
            if stripped.startswith("```"):
                in_code = not in_code
        return in_code
