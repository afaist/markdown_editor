"""Highlight extension for Python-Markdown.

Supports Obsidian-style ==highlighted== text.

Syntax: ==very important words==
Output: <mark class="highlight">very important words</mark>
"""

from __future__ import annotations

import xml.etree.ElementTree as etree

from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.util import AtomicString

HIGHLIGHT_PATTERN = r"==([^=]+)==\s*"


class HighlightInlineProcessor(InlineProcessor):
    """Inline pattern for ==highlighted== text."""

    def handleMatch(self, m, data):
        """Create <mark> element for highlighted text."""
        text = m.group(1).strip()
        if not text:
            return None, None, None

        mark = etree.Element("mark")
        mark.set("class", "highlight")
        mark.text = AtomicString(text)
        return mark, m.start(0), m.end(0)


class HighlightExtension(Extension):
    """Python-Markdown extension for text highlighting."""

    def extendMarkdown(self, md):
        """Register the highlight inline pattern."""
        hl_pattern = HighlightInlineProcessor(HIGHLIGHT_PATTERN, md)
        md.inlinePatterns.register(hl_pattern, "highlight", 75)
