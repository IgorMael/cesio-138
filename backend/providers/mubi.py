"""
Mubi streaming provider.
"""

import json
import re
from base64 import b64encode
from typing import Dict, Optional

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

# ─── Mubi API Endpoints ──────────────────────────────────────────────────────

MUBI_API_BASE = "https://api.mubi.com/v3"
MUBI_API_V4 = "https://api.mubi.com/v4"
DRMTODAY_LICENSE_URL = "https://lic.drmtoday.com/license-proxy-widevine/cenc/"


class MubiAuth(BaseAuth):
    """Token-based auth for Mubi."""

    def __init__(self, token: str = ""):
        self._token = token
        self.client = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Origin": "https://mubi.com",
                "Referer": "https://mubi.com/",
                "CLIENT": "web",
                "Client-Country": "BR",
                "Client-Accept-Video-Codecs": "h265,vp9,h264",
                "Client-Accept-Audio-Codecs": "aac",
            },
            follow_redirects=True,
            verify=SSL_VERIFY,
        )

    @property
    def token(self) -> Optional[str]:
        return self._token

    def login(self) -> str:
        if not self._token:
            raise RuntimeError(
                "Mubi requires a session token. "
                "Log in via the embedded browser or set MUBI_TOKEN env var."
            )
        return self._token

    def get_video_session(self, film_id: str) -> dict:
        headers = self._api_headers()

        # Start viewing session
        r = self.client.post(
            f"{MUBI_API_BASE}/films/{film_id}/viewing",
            headers=headers,
        )
        r.raise_for_status()
        viewing = r.json()

        # Get secure streaming URL
        r = self.client.get(
            f"{MUBI_API_BASE}/films/{film_id}/viewing/secure_url",
            headers=headers,
        )
        r.raise_for_status()
        secure = r.json()

        return {**viewing, **secure}

    def request_headers(self) -> dict:
        return self._api_headers()

    def get_download_headers(self) -> list:
        """Mubi CDN uses signed URLs — no Authorization header needed."""
        return []

    def _api_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self._token}",
            "CLIENT": "web",
            "Client-Country": "BR",
            "Client-Accept-Video-Codecs": "h265,vp9,h264",
            "Client-Accept-Audio-Codecs": "aac",
            "Origin": "https://mubi.com",
            "Referer": "https://mubi.com/",
        }


class MubiVideo(BaseVideo):
    """Video metadata for Mubi films."""

    # Matches: /films/<slug_or_id> with optional locale prefix like /en/ /pt/ etc.
    VIDEO_ID_REGEX = re.compile(r"mubi\.com/(?:\w{2}/)?films/([^/?\s]+)")

    def __init__(self, video_url: str, auth: MubiAuth):
        self.auth = auth
        m = self.VIDEO_ID_REGEX.search(video_url)
        if not m:
            raise ValueError(f"Cannot extract film slug from URL: {video_url}")
        self.film_slug = m.group(1)
        self.film_id: Optional[str] = None
        self._film_data: Optional[dict] = None
        self._session: Optional[dict] = None

    def _ensure_film_data(self):
        """Fetch film metadata and resolve slug to numeric ID."""
        if self._film_data is not None:
            return
        headers = self.auth.request_headers()
        r = self.auth.client.get(
            f"{MUBI_API_BASE}/films/{self.film_slug}",
            headers=headers,
        )
        r.raise_for_status()
        self._film_data = r.json()
        self.film_id = str(self._film_data.get("id", self.film_slug))

    def _ensure_session(self):
        if self._session is not None:
            return
        self._ensure_film_data()
        self._session = self.auth.get_video_session(self.film_id)

    def get_mpd_url(self) -> str:
        self._ensure_session()
        url = self._session.get("url", "")
        if not url:
            url = self._session.get("secure_url", "")
        if not url:
            raise RuntimeError(
                f"Cannot find streaming URL in Mubi session response.\n"
                f"Keys: {list(self._session.keys())}"
            )
        return url

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        drm = self._session.get("drm", {})
        if isinstance(drm, dict) and drm.get("asset_id"):
            return DRMTODAY_LICENSE_URL
        return None

    def get_license_headers(self) -> Optional[Dict[str, str]]:
        self._ensure_session()
        user_id = self._session.get("mux", {}).get("viewer_user_id")
        custom_data = json.dumps({
            "userId": user_id,
            "sessionId": self.auth.token,
            "merchant": "mubi",
        }, separators=(",", ":"))
        return {
            "Content-Type": "application/octet-stream",
            "x-dt-custom-data": b64encode(custom_data.encode()).decode(),
        }

    def get_title(self) -> str:
        self._ensure_film_data()
        title = (
            self._film_data.get("title")
            or self._film_data.get("original_title")
            or f"mubi_{self.film_slug}"
        )
        return clean_filename(str(title))

    def get_metadata(self) -> Dict[str, Optional[str]]:
        self._ensure_film_data()
        f = self._film_data or {}

        title = f.get("title") or f.get("original_title")
        year = f.get("year")
        duration = f.get("duration")
        description = f.get("short_synopsis") or f.get("excerpt")

        directors = f.get("directors", [])
        director = directors[0].get("name") if directors else None

        # Cover image: "still_url" or "poster" in film data
        cover_url = (
            f.get("still_url")
            or f.get("poster")
            or f.get("image")
            or (f.get("stills", {}) or {}).get("standard")
        )

        return {
            "title": str(title) if title else None,
            "show_name": None,  # Mubi content is films, not series
            "season_number": None,
            "episode_number": None,
            "episode_title": None,
            "duration": str(duration) if duration else None,
            "description": str(description) if description else None,
            "year": str(year) if year else None,
            "cover_url": str(cover_url) if cover_url else None,
        }
