"""
Spcine Play streaming provider (https://www.spcineplay.com.br).

Platform: EiTV Cloud (Bitmovin player + Widevine DRM).
Auth: cookie-based — the embedded browser captures ALL cookies for the
spcineplay.com.br domain and passes them as one string.

The MPD URL, title, and DRM entitlement token are all embedded in the
video page HTML, so we scrape them with a single GET request.
"""

import re
from typing import Dict, Optional

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

# ─── Spcine Endpoints ────────────────────────────────────────────────────────

SPCINE_BASE = "https://www.spcineplay.com.br"
SPCINE_LICENSE_URL = "https://spcine.drm.eitvcloud.com/BasicPlayback"


# ─── Auth ─────────────────────────────────────────────────────────────────────


class SpcineAuth(BaseAuth):
    """Cookie-based auth for Spcine Play (EiTV Cloud).

    The token is the full cookie string for spcineplay.com.br,
    e.g. ``_EitvCloud_session=...; tid=account351-i1342; ...``
    """

    def __init__(self, token: str = ""):
        self._token = token
        self.client = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Origin": SPCINE_BASE,
                "Referer": f"{SPCINE_BASE}/",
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
                "Spcine Play requires browser cookies. "
                "Log in via the embedded browser to capture your session."
            )
        return self._token

    def _build_cookies(self) -> str:
        return self._token

    def get_video_session(self, video_id: str) -> dict:
        """Fetch the video page and extract player configuration from JS."""
        r = self.client.get(
            f"{SPCINE_BASE}/videos/{video_id}",
            headers={
                "Cookie": self._build_cookies(),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        r.raise_for_status()
        html = r.text

        # Extract MPD URL from: var medium_url_dash = "https://...";
        mpd_match = re.search(
            r'var\s+medium_url_dash\s*=\s*"(https?://[^"]+)"',
            html,
        )
        mpd_url = mpd_match.group(1) if mpd_match else None

        # Extract title from: var medium_name = "...";
        title_match = re.search(
            r'var\s+medium_name\s*=\s*"([^"]+)"',
            html,
        )
        title = title_match.group(1) if title_match else None

        # Extract entitlement token from: var entitlement_token = '...';
        ent_match = re.search(
            r"var\s+entitlement_token\s*=\s*'([^']+)'",
            html,
        )
        entitlement_token = ent_match.group(1) if ent_match else None

        # Extract DRM license proxy URL from: var drm_proxy_url = "...";
        drm_match = re.search(
            r'var\s+drm_proxy_url\s*=\s*"(https?://[^"]+)"',
            html,
        )
        license_url = drm_match.group(1) if drm_match else None

        # Extract description from og:description
        desc_match = re.search(
            r'<meta\s+property="og:description"\s+content="([^"]*)"',
            html,
        )
        description = desc_match.group(1) if desc_match else None

        # Extract duration from page (e.g. "9 min, 25 seg")
        dur_match = re.search(
            r'(\d+)\s*min(?:,?\s*(\d+)\s*seg)?',
            html,
        )
        duration = None
        if dur_match:
            mins = int(dur_match.group(1))
            secs = int(dur_match.group(2) or 0)
            duration = str(mins * 60 + secs)

        # Extract year from description text (e.g., "Documentário | 2024 | Brasil")
        year = None
        if description:
            year_match = re.search(r'\|\s*(\d{4})\s*\|', description)
            if year_match:
                year = year_match.group(1)

        # Cover image from og:image meta tag
        cover_match = re.search(
            r'<meta\s+property=["\']og:image["\']\s+content=["\']([^"\']+)["\']',
            html,
        )
        cover_url = cover_match.group(1) if cover_match else None

        # Extract HLS URL from: var medium_url_hls = "https://...";
        hls_match = re.search(
            r'var\s+medium_url_hls\s*=\s*"(https?://[^"]+)"',
            html,
        )
        hls_url = hls_match.group(1) if hls_match else None

        return {
            "mpd_url": mpd_url,
            "hls_url": hls_url,
            "title": title,
            "entitlement_token": entitlement_token,
            "license_url": license_url,
            "description": description,
            "duration": duration,
            "year": year,
            "cover_url": cover_url,
        }

    def request_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Cookie": self._build_cookies(),
            "Origin": SPCINE_BASE,
            "Referer": f"{SPCINE_BASE}/",
        }

    def get_download_headers(self) -> list:
        """Pass cookies for site-proxied HLS URLs (non-CDN content)."""
        return ["--header", f"Cookie: {self._build_cookies()}"]


# ─── Video ────────────────────────────────────────────────────────────────────


class SpcineVideo(BaseVideo):
    """Video metadata for Spcine Play content."""

    VIDEO_ID_REGEX = re.compile(r"spcineplay\.com\.br/videos/(\d+)")

    def __init__(self, video_url: str, auth: SpcineAuth):
        self.auth = auth
        m = self.VIDEO_ID_REGEX.search(video_url)
        if not m:
            raise ValueError(f"Cannot extract video ID from URL: {video_url}")
        self.video_id = m.group(1)
        self._session: Optional[dict] = None

    def _ensure_session(self):
        if self._session is None:
            self._session = self.auth.get_video_session(self.video_id)

    def get_mpd_url(self) -> str:
        self._ensure_session()
        url = self._session.get("mpd_url") or self._session.get("hls_url")
        if not url:
            raise RuntimeError(
                f"Cannot find manifest URL in Spcine page for video {self.video_id}. "
                "Session cookie may be expired — try logging in again."
            )
        return url

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        # Only return license URL when Widevine DRM is present
        if not self._session.get("entitlement_token"):
            return None
        url = self._session.get("license_url")
        if url:
            return url
        return SPCINE_LICENSE_URL

    def get_license_headers(self) -> Optional[Dict[str, str]]:
        self._ensure_session()
        ent_token = self._session.get("entitlement_token")
        if not ent_token:
            return None
        return {
            "Content-Type": "application/octet-stream",
            "Authorization": ent_token,
        }

    def get_title(self) -> str:
        self._ensure_session()
        title = self._session.get("title") or f"spcine_{self.video_id}"
        return clean_filename(str(title))

    def get_metadata(self) -> Dict[str, Optional[str]]:
        self._ensure_session()
        s = self._session or {}
        return {
            "title": s.get("title"),
            "show_name": None,
            "season_number": None,
            "episode_number": None,
            "episode_title": None,
            "duration": s.get("duration"),
            "description": s.get("description"),
            "year": s.get("year"),
            "cover_url": s.get("cover_url"),
        }
