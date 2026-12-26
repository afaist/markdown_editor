"""Update information dataclass for release updates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class UpdateInfo:
    """Information about a available update.

    Attributes:
        version: New version string (e.g. "1.3.4").
        notes: Release notes in Markdown format.
        is_newer: True if the version is newer than the current one.
        asset: GitHub API asset dict for the current platform, or None.
        url: URL of the release on GitHub.
        download_url: Direct download URL for the asset.
        published_at: Publication date string from GitHub API.
    """

    version: str
    notes: str
    is_newer: bool
    url: str
    download_url: str
    asset: dict[str, Any] | None = None
    published_at: str = ""
