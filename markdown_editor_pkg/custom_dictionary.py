"""Custom dictionary for spell checker — persisted to a separate JSON file.

Words added via "Add to Dictionary" are stored in:
    ~/.markdown_editor_custom_dict.json

This keeps the main settings file clean and allows easy backup/restore
of the custom dictionary independently.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

CUSTOM_DICT_FILE: Path = Path.home() / ".markdown_editor_custom_dict.json"


class CustomDictionary:
    """Manages a separate custom dictionary file for spell checker words."""

    def __init__(self, filepath: Path | None = None) -> None:
        """Инициализация менеджера пользовательского словаря.

        Args:
            filepath: Путь к файлу словаря. По умолчанию ~/.markdown_editor_custom_dict.json
        """
        self._filepath = filepath or CUSTOM_DICT_FILE
        self._words: set[str] = set()
        self._load()

    def _load(self) -> None:
        """Загружает слова из файла словаря."""
        try:
            if self._filepath.exists():
                with open(self._filepath, encoding="utf-8") as f:
                    data: dict[str, Any] = json.load(f)
                if isinstance(data, list):
                    self._words = set(w.lower() for w in data if isinstance(w, str))
                elif isinstance(data, dict):
                    # Поддержка старого формата: {"words": [...]}
                    words_list = data.get("words", [])
                    self._words = set(w.lower() for w in words_list if isinstance(w, str))
                else:
                    self._words = set()
                logger.info("Loaded %d words from custom dictionary", len(self._words))
            else:
                self._words = set()
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Failed to load custom dictionary: %s", e)
            self._words = set()

    def _save(self) -> None:
        """Сохраняет слова в файл словаря."""
        try:
            # Создаём директорию если не существует
            self._filepath.parent.mkdir(parents=True, exist_ok=True)
            with open(self._filepath, "w", encoding="utf-8") as f:
                json.dump(sorted(self._words), f, indent=2, ensure_ascii=False)
            logger.info("Saved %d words to custom dictionary", len(self._words))
        except OSError as e:
            logger.warning("Failed to save custom dictionary: %s", e)

    def add(self, word: str) -> None:
        """Добавляет слово в словарь и сохраняет.

        Args:
            word: Слово для добавления (регистр не важен).
        """
        word_lower = word.lower()
        if word_lower not in self._words:
            self._words.add(word_lower)
            self._save()

    def remove(self, word: str) -> bool:
        """Удаляет слово из словаря и сохраняет.

        Args:
            word: Слово для удаления (регистр не важен).

        Returns:
            True если слово было удалено, False если не найдено.
        """
        word_lower = word.lower()
        if word_lower in self._words:
            self._words.discard(word_lower)
            self._save()
            return True
        return False

    def contains(self, word: str) -> bool:
        """Проверяет, содержится ли слово в словаре.

        Args:
            word: Слово для проверки (регистр не важен).

        Returns:
            True если слово содержится в словаре.
        """
        return word.lower() in self._words

    def get_all(self) -> set[str]:
        """Возвращает все слова в словаре.

        Returns:
            Множество слов в нижнем регистре.
        """
        return set(self._words)

    def clear(self) -> None:
        """Удаляет все слова из словаря и сохраняет пустой файл."""
        if self._words:
            self._words.clear()
            self._save()

    @property
    def word_count(self) -> int:
        """Возвращает количество слов в словаре."""
        return len(self._words)

    @property
    def filepath(self) -> Path:
        """Возвращает путь к файлу словаря."""
        return self._filepath
