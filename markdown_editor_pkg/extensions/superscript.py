"""Superscript extension for Python-Markdown.

Supports X^2^ syntax.
Output: X<sup>2</sup>
"""

from __future__ import annotations

import xml.etree.ElementTree as etree

from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.util import AtomicString

SUPERSCRIPT_PATTERN = r"\^([^\^]+)\^"


class SuperscriptInlineProcessor(InlineProcessor):
    """Inline pattern for ^^superscript^^ text."""

    def handleMatch(self, m, data):
        """Create <sup> element for superscript text."""
        text = m.group(1).strip()
        if not text:
            return None, None, None

        sup = etree.Element("sup")
        sup.text = AtomicString(text)
        return sup, m.start(0), m.end(0)


class SuperscriptExtension(Extension):
    """Python-Markdown extension for superscript text."""

    def extendMarkdown(self, md):
        """Register the superscript inline pattern."""
        sup_pattern = SuperscriptInlineProcessor(SUPERSCRIPT_PATTERN, md)
        md.inlinePatterns.register(sup_pattern, "superscript", 75)
