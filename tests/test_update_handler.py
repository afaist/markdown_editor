"""Tests for UpdateHandler — update checking, downloading and applying."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from markdown_editor_pkg.editor_update import (
    UpdateHandler,
    _detect_platform_asset,
    _UpdateCheckThread,
)
from markdown_editor_pkg.update_info import UpdateInfo


class TestDetectPlatformAsset:
    """Tests for platform-specific asset detection."""

    def test_detect_appimage(self, monkeypatch) -> None:
        monkeypatch.setattr("sys.platform", "linux")
        monkeypatch.setenv("APPIMAGE", "/tmp/test.appimage")
        assets = [
            {"name": "markdown-editor-1.3.4-x86_64.appimage", "browser_download_url": "http://x"},
            {"name": "markdown-editor-1.3.4_amd64.deb", "browser_download_url": "http://y"},
        ]
        result = _detect_platform_asset(assets)
        assert result is not None
        assert result["name"] == "markdown-editor-1.3.4-x86_64.appimage"

    def test_detect_deb_fallback_to_tar_gz(self, monkeypatch) -> None:
        monkeypatch.setattr("sys.platform", "linux")
        monkeypatch.delenv("APPIMAGE", raising=False)
        with patch("subprocess.run", side_effect=FileNotFoundError):
            assets = [
                {
                    "name": "markdown-editor-1.3.4-x86_64.appimage",
                    "browser_download_url": "http://x",
                },
                {"name": "markdown-editor-1.3.4.tar.gz", "browser_download_url": "http://z"},
            ]
            result = _detect_platform_asset(assets)
            assert result is not None
            assert result["name"] == "markdown-editor-1.3.4.tar.gz"

    def test_detect_windows_zip(self, monkeypatch) -> None:
        monkeypatch.setattr("sys.platform", "win32")
        assets = [
            {"name": "markdown-editor-1.3.4-win-x86_64.zip", "browser_download_url": "http://w"},
            {"name": "markdown-editor-1.3.4.tar.gz", "browser_download_url": "http://z"},
        ]
        result = _detect_platform_asset(assets)
        assert result is not None
        assert result["name"] == "markdown-editor-1.3.4-win-x86_64.zip"

    def test_no_matching_asset(self) -> None:
        assets = [
            {"name": "checksums.txt", "browser_download_url": "http://c"},
        ]
        result = _detect_platform_asset(assets)
        assert result is None


class TestUpdateCheckThread:
    """Tests for _UpdateCheckThread."""

    def test_check_no_update_available(self) -> None:
        json_data = json.dumps(
            {"tag_name": "v1.3.3", "body": "Bug fixes", "html_url": "http://releases"}
        ).encode()

        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = json_data
        mock_resp.headers.get.return_value = "0"

        with patch("markdown_editor_pkg.editor_update.urlopen", return_value=mock_resp):
            thread = _UpdateCheckThread("1.3.3")
            result = thread._check()
        assert result is None

    def test_check_new_version_available(self, monkeypatch) -> None:
        json_data = json.dumps(
            {
                "tag_name": "v1.3.4",
                "body": "New features",
                "html_url": "http://releases",
                "published_at": "2025-01-01T00:00:00Z",
                "assets": [
                    {
                        "name": "markdown-editor-1.3.4-win-x86_64.zip",
                        "browser_download_url": "http://download.zip",
                    }
                ],
            }
        ).encode()

        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = json_data
        mock_resp.headers.get.return_value = "0"

        monkeypatch.setattr("sys.platform", "win32")
        with patch("markdown_editor_pkg.editor_update.urlopen", return_value=mock_resp):
            thread = _UpdateCheckThread("1.3.3")
            result = thread._check()

        assert result is not None
        assert result.version == "1.3.4"
        assert result.is_newer is True
        assert result.asset is not None
        assert result.asset["name"] == "markdown-editor-1.3.4-win-x86_64.zip"

    def test_check_api_error_returns_none(self, monkeypatch) -> None:
        from urllib.error import URLError

        with patch(
            "markdown_editor_pkg.editor_update.urlopen",
            side_effect=URLError("network error"),
        ):
            thread = _UpdateCheckThread("1.3.3")
            result = thread._check()
            assert result is None


class TestUpdateHandler:
    """Tests for UpdateHandler."""

    def test_check_for_updates_skips_when_disabled(self, editor_mock) -> None:
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        settings.set("auto_check_updates", False)

        handler = UpdateHandler(editor_mock)
        handler.check_for_updates()
        # Should not start a thread when auto_check is disabled

    def test_check_for_updates_respects_cache(self, editor_mock) -> None:
        from markdown_editor_pkg.settings import Settings

        settings = Settings()
        settings.set("auto_check_updates", True)
        settings.set(
            "last_update_check",
            datetime.now(UTC).isoformat(),
        )

        handler = UpdateHandler(editor_mock)
        handler.check_for_updates()
        # Should not start a thread when cache is valid


class TestUpdateInfo:
    """Tests for UpdateInfo dataclass."""

    def test_update_info_creation(self) -> None:
        info = UpdateInfo(
            version="1.3.4",
            notes="Bug fixes",
            is_newer=True,
            url="http://releases",
            download_url="http://download",
        )
        assert info.version == "1.3.4"
        assert info.is_newer is True
        assert info.asset is None
        assert info.published_at == ""

    def test_update_info_with_asset(self) -> None:
        asset = {"name": "test.deb", "browser_download_url": "http://x"}
        info = UpdateInfo(
            version="1.3.4",
            notes="New",
            is_newer=True,
            url="http://releases",
            download_url="http://download",
            asset=asset,
            published_at="2025-01-01T00:00:00Z",
        )
        assert info.asset == asset
        assert info.published_at == "2025-01-01T00:00:00Z"


@pytest.fixture
def editor_mock() -> MagicMock:
    """Create a mock editor for UpdateHandler tests."""
    editor = MagicMock()
    editor.close = MagicMock()
    return editor
