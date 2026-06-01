"""
Filmicca streaming provider (Magine platform).
"""

import json
import re
import uuid
from typing import Dict, Optional

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

# ─── Magine / Filmicca API Endpoints ─────────────────────────────────────────

MAGINE_API_BASE = "https://client-api.magine.com"
MAGINE_LOGIN_URL = f"{MAGINE_API_BASE}/api/login/v2/auth/email"
MAGINE_ENTITLEMENT_URL = f"{MAGINE_API_BASE}/api/entitlement/v2/asset"
MAGINE_PREFLIGHT_URL = f"{MAGINE_API_BASE}/api/playback/v1/preflight/asset"
MAGINE_LICENSE_URL = f"{MAGINE_API_BASE}/api/playback/v1/widevine/license"

# Fixed app-level access token for Filmicca on Magine
FILMICCA_ACCESS_TOKEN = "6dcea280-6cab-489e-bd11-95d41467bf43"


def _generate_device_id() -> str:
    """Generate a random device ID similar to the browser's nanoid."""
    import secrets
    import string
    chars = string.ascii_letters + string.digits + "_-"
    return "".join(secrets.choice(chars) for _ in range(21))


class FilmiccaAuth(BaseAuth):
    """Token-based auth for Filmicca (Magine platform)."""

    def __init__(self, token: str = "", email: str = "", password: str = ""):
        self.email = email
        self.password = password
        self._token: Optional[str] = token or None
        self.device_id = _generate_device_id()
        self.client = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Origin": "https://assista.filmicca.com.br",
                "Referer": "https://assista.filmicca.com.br/",
                "Magine-AccessToken": FILMICCA_ACCESS_TOKEN,
            },
            follow_redirects=True,
            verify=SSL_VERIFY,
        )

    @property
    def token(self) -> Optional[str]:
        return self._token

    def login(self) -> str:
        if self._token:
            return self._token
        if not self.email or not self.password:
            raise RuntimeError(
                "Filmicca requires a session token. "
                "Log in via the embedded browser or set FILMICCA_TOKEN env var."
            )
        r = self.client.post(
            MAGINE_LOGIN_URL,
            json={"identity": self.email, "accessKey": self.password},
            headers={"Content-Type": "application/json"},
        )
        r.raise_for_status()
        data = r.json()
        self._token = data.get("token") or data.get("sessionToken")
        if not self._token:
            raise RuntimeError(
                f"Filmicca login failed — no token in response.\n"
                f"Response: {json.dumps(data, indent=2)[:500]}"
            )
        return self._token

    def _get_entitlement(self, asset_id: str) -> str:
        """Get an entitlement JWT for a specific asset."""
        r = self.client.post(
            f"{MAGINE_ENTITLEMENT_URL}/{asset_id}",
            json={},
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._token}",
            },
        )
        r.raise_for_status()
        data = r.json()
        entitlement = data.get("token")
        if not entitlement:
            raise RuntimeError(
                f"No entitlement token for asset {asset_id}.\n"
                f"Response: {json.dumps(data, indent=2)[:500]}"
            )
        return entitlement

    def get_video_session(self, asset_id: str) -> dict:
        """Run entitlement + preflight to get playback session."""
        entitlement = self._get_entitlement(asset_id)

        device_model = "chrome 133.0 / windows 10"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "text/plain;charset=UTF-8",
            "Magine-Play-DeviceId": self.device_id,
            "Magine-Play-DeviceModel": device_model,
            "Magine-Play-DevicePlatform": "chrome",
            "Magine-Play-DeviceType": "web",
            "Magine-Play-DRM": "widevine",
            "Magine-Play-Protocol": "dashs",
            "Magine-Play-EntitlementId": entitlement,
        }
        r = self.client.post(
            f"{MAGINE_PREFLIGHT_URL}/{asset_id}",
            content="{}",
            headers=headers,
        )
        r.raise_for_status()
        return r.json()

    def request_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self._token}",
            "Magine-AccessToken": FILMICCA_ACCESS_TOKEN,
            "Origin": "https://assista.filmicca.com.br",
            "Referer": "https://assista.filmicca.com.br/",
        }

    def get_download_headers(self) -> list:
        """Filmicca CDN uses unsigned URLs — no Authorization header needed."""
        return []


class FilmiccaVideo(BaseVideo):
    """Video metadata for Filmicca content."""

    # Matches: assista.filmicca.com.br/watch/<UUID>
    VIDEO_ID_REGEX = re.compile(
        r"filmicca\.com\.br/watch/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    )

    def __init__(self, video_url: str, auth: FilmiccaAuth):
        self.auth = auth
        m = self.VIDEO_ID_REGEX.search(video_url)
        if not m:
            raise ValueError(f"Cannot extract asset ID from URL: {video_url}")
        self._magine_id = m.group(1)  # The watch-page "magine ID"
        self.asset_id = self._resolve_vod_asset_id(self._magine_id)
        self._session: Optional[dict] = None
        self._frontend_meta: Optional[dict] = None

    @staticmethod
    def _resolve_vod_asset_id(magine_id: str) -> str:
        """Resolve the watch-page magineId to the real VOD playable asset ID.

        Filmicca's SSR HTML embeds Apollo cache state containing a
        ``ViewableInterface:<magineId>`` entry with a ``defaultPlayable``
        reference like ``{"__ref": "Playable:<vod-uuid>"}``.
        We must find the one inside the specific ViewableInterface entry
        (not a Trailer entry).
        """
        page_url = f"https://assista.filmicca.com.br/watch/{magine_id}"
        try:
            r = httpx.get(
                page_url,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=True,
                timeout=15,
                verify=SSL_VERIFY,
            )
            r.raise_for_status()
            # Find the ViewableInterface entry for this specific magineId
            # and extract its defaultPlayable
            key = f'"ViewableInterface:{magine_id}":'
            idx = r.text.find(key)
            if idx >= 0:
                # Search within a reasonable window after the key
                chunk = r.text[idx:idx + 3000]
                m = re.search(
                    r'"defaultPlayable"\s*:\s*\{\s*"__ref"\s*:\s*"Playable:([0-9a-f-]{36})"\s*\}',
                    chunk,
                )
                if m:
                    return m.group(1)
        except Exception:
            pass
        # Fallback: assume the URL ID is the asset ID (old behaviour).
        return magine_id

    def set_frontend_metadata(self, metadata: dict):
        """Accept metadata scraped from the webview DOM."""
        self._frontend_meta = metadata

    def _ensure_session(self):
        if self._session is None:
            self._session = self.auth.get_video_session(self.asset_id)

    def get_mpd_url(self) -> str:
        self._ensure_session()
        url = self._session.get("playlist", "")
        if not url:
            raise RuntimeError(
                f"Cannot find manifest URL in Filmicca preflight response.\n"
                f"Keys: {list(self._session.keys())}"
            )
        return url

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        return self._session.get("license") or MAGINE_LICENSE_URL

    def get_license_headers(self) -> Optional[Dict[str, str]]:
        """Return the magine-play-* headers needed for the license request."""
        self._ensure_session()
        headers = self._session.get("headers", {})
        if not headers:
            return None
        # Merge session play-headers with required auth & browser headers
        result = {
            "User-Agent": USER_AGENT,
            "Origin": "https://assista.filmicca.com.br",
            "Referer": "https://assista.filmicca.com.br/",
        }
        result.update(headers)
        result["Authorization"] = f"Bearer {self.auth.token}"
        result["Magine-AccessToken"] = FILMICCA_ACCESS_TOKEN
        return result

    def get_title(self) -> str:
        fm = self._frontend_meta or {}
        title = fm.get("title") or f"filmicca_{self.asset_id}"
        return clean_filename(str(title))

    def get_metadata(self) -> Dict[str, Optional[str]]:
        fm = self._frontend_meta or {}

        title = fm.get("title")
        year = fm.get("year")
        duration = fm.get("duration")
        description = fm.get("description")

        # Parse duration like "1h 49min" → seconds
        duration_sec = None
        if duration:
            h_match = re.search(r"(\d+)\s*h", str(duration))
            m_match = re.search(r"(\d+)\s*min", str(duration))
            hours = int(h_match.group(1)) if h_match else 0
            mins = int(m_match.group(1)) if m_match else 0
            if hours or mins:
                duration_sec = hours * 3600 + mins * 60
            else:
                try:
                    duration_sec = int(duration)
                except (ValueError, TypeError):
                    pass

        cover_url = fm.get("cover_url")

        return {
            "title": str(title) if title else None,
            "show_name": None,  # Filmicca content is films, not series
            "season_number": None,
            "episode_number": None,
            "episode_title": None,
            "duration": str(duration_sec) if duration_sec else None,
            "description": str(description) if description else None,
            "year": str(year) if year else None,
            "cover_url": str(cover_url) if cover_url else None,
        }
