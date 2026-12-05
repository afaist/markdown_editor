"""Subscript extension for Python-Markdown.

Supports H~2~O syntax.
Output: H<sub>2</sub>O
"""

from __future__ import annotations

import xml.etree.ElementTree as etree

from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.util import AtomicString

# Use negative lookahead to avoid matching ~~ (which is strikethrough)
SUBSCRIPT_PATTERN = r"(?<!~)~([^~]+)~(?!~)"


class SubscriptInlineProcessor(InlineProcessor):
    """Inline pattern for ~~subscript~~ text."""

    def handleMatch(self, m, data):
        """Create <sub> element for subscript text."""
        text = m.group(1).strip()
        if not text:
            return None, None, None

        sub = etree.Element("sub")
        sub.text = AtomicString(text)
        return sub, m.start(0), m.end(0)


class SubscriptExtension(Extension):
    """Python-Markdown extension for subscript text."""

    def extendMarkdown(self, md):
        """Register the subscript inline pattern."""
        sub_pattern = SubscriptInlineProcessor(SUBSCRIPT_PATTERN, md)
        md.inlinePatterns.register(sub_pattern, "subscript", 75)
