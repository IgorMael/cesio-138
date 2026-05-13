"""
Abstract base classes for streaming service providers.
"""

from abc import ABC, abstractmethod
from typing import Dict, Optional


class BaseAuth(ABC):
    """Authentication interface for a streaming provider."""

    @abstractmethod
    def login(self) -> str:
        """Authenticate and return a session token."""

    @abstractmethod
    def get_video_session(self, video_id: str) -> dict:
        """Fetch video playback session data."""

    @abstractmethod
    def request_headers(self) -> dict:
        """Return headers needed for authenticated requests."""

    @property
    @abstractmethod
    def token(self) -> Optional[str]:
        """Current session token."""

    def get_download_headers(self) -> list:
        """Return a list of ['--header', 'Name: Value'] args for N_m3u8DL-RE.
        Override in subclasses for provider-specific CDN auth.
        """
        return []


class BaseVideo(ABC):
    """Video metadata interface for a streaming provider."""

    @abstractmethod
    def get_mpd_url(self) -> str:
        """Return the DASH MPD manifest URL."""

    @abstractmethod
    def get_license_url(self) -> Optional[str]:
        """Return Widevine license URL, or None if unencrypted."""

    @abstractmethod
    def get_title(self) -> str:
        """Return a clean title for the output file."""

    @abstractmethod
    def get_metadata(self) -> Dict[str, Optional[str]]:
        """Return rich metadata about the video.

        Expected keys: title, show_name, season_number, episode_number,
        episode_title, duration, description, year, cover_url.
        """

    def get_license_headers(self) -> Optional[Dict[str, str]]:
        """Return custom headers for Widevine license requests, or None for defaults."""
        return None

    def get_external_subtitles(self) -> list:
        """Return external subtitle URLs not present in the MPD.

        Returns a list of dicts: [{"lang": "pt", "url": "https://..."}]
        """
        return []

    def get_filename(self) -> str:
        """Build a descriptive filename from metadata."""
        meta = self.get_metadata()
        parts = []
        if meta.get("show_name"):
            parts.append(meta["show_name"])
        if meta.get("season_number") and meta.get("episode_number"):
            parts.append(f"S{meta['season_number'].zfill(2)}E{meta['episode_number'].zfill(2)}")
        elif meta.get("episode_number"):
            parts.append(f"E{meta['episode_number'].zfill(2)}")
        if meta.get("episode_title") and meta.get("episode_title") != meta.get("show_name"):
            parts.append(meta["episode_title"])
        elif not parts:
            parts.append(meta.get("title") or "video")
        from backend.cache import clean_filename
        return clean_filename(" - ".join(parts))
