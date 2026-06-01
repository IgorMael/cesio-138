"""
Looke streaming provider (https://looke.com.br).

Auth is cookie-based: the embedded browser captures `.AspNetCore.Cookies`
and `_X_LOOKE` cookies. The token passed to LookeAuth is the full
`.AspNetCore.Cookies` value. The `_X_LOOKE` cookie provides EncUserID
needed for the license URL.
"""

import hashlib
import json
import re
import uuid
from typing import Dict, Optional
from urllib.parse import unquote

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

# ─── Looke Endpoints ─────────────────────────────────────────────────────────

LOOKE_BASE = "https://looke.com.br"
LOOKE_PLAY_URL = f"{LOOKE_BASE}/History/Play"
LOOKE_DETAILS_URL = f"{LOOKE_BASE}/detalhes"
LOOKE_RATING_URL = f"{LOOKE_BASE}/Details/GetRating"
LOOKE_LICENSE_BASE = "https://license.ottvs.com.br/widevine/api/LicenseProxy"


def _parse_looke_cookie(cookie_val: str) -> dict:
    """Parse the _X_LOOKE cookie into a dict of key=value pairs."""
    decoded = unquote(cookie_val)
    result = {}
    for part in decoded.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            result[k] = v
    return result


def _generate_device_id(user_id: str) -> str:
    """Generate a deterministic device ID from the user ID.

    Looke uses a long hex string as deviceId in the license URL.
    We generate one based on a hash of the user ID + a fixed salt
    to keep it stable across sessions.
    """
    raw = f"cesio138-looke-{user_id}".encode()
    return hashlib.sha512(raw).hexdigest().upper()


# ─── Auth ─────────────────────────────────────────────────────────────────────


class LookeAuth(BaseAuth):
    """Cookie-based auth for Looke.

    The token is the `.AspNetCore.Cookies` value. Additionally,
    `looke_cookie` carries the `_X_LOOKE` cookie value (with EncUserID etc.).
    `dv_cookie` carries the `dv` cookie (persistent device UUID).
    """

    def __init__(self, token: str = "", looke_cookie: str = "", dv_cookie: str = ""):
        self._token = token
        self._looke_cookie = looke_cookie
        self._dv_cookie = dv_cookie
        self._enc_user_id: Optional[str] = None
        self._device_id: Optional[str] = None
        self.client = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Origin": LOOKE_BASE,
                "Referer": f"{LOOKE_BASE}/",
            },
            follow_redirects=True,
            verify=SSL_VERIFY,
        )
        if looke_cookie:
            self._parse_user_info(looke_cookie)

    def _parse_user_info(self, looke_cookie: str):
        """Extract EncUserID from the _X_LOOKE cookie value."""
        parsed = _parse_looke_cookie(looke_cookie)
        self._enc_user_id = parsed.get("EncUserID")
        if self._enc_user_id:
            self._device_id = _generate_device_id(self._enc_user_id)

    @property
    def token(self) -> Optional[str]:
        return self._token

    @property
    def enc_user_id(self) -> Optional[str]:
        return self._enc_user_id

    @property
    def device_id(self) -> Optional[str]:
        return self._device_id

    def login(self) -> str:
        if not self._token:
            raise RuntimeError(
                "Looke requires browser cookies. "
                "Log in via the embedded browser to capture your session."
            )
        return self._token

    def _build_cookies(self) -> str:
        """Build cookie header string for requests."""
        parts = [
            f".AspNetCore.Cookies={self._token}",
            "mm=wv",  # Force Widevine HTML5 player mode
        ]
        if self._looke_cookie:
            parts.append(f"_X_LOOKE={self._looke_cookie}")
        if self._dv_cookie:
            parts.append(f"dv={self._dv_cookie}")
        return "; ".join(parts)

    def get_video_session(self, media_id: str) -> dict:
        """Fetch the play page (with mm=wv cookie) and extract player configuration."""
        r = self.client.get(
            LOOKE_PLAY_URL,
            params={"m": media_id},
            headers={
                "Cookie": self._build_cookies(),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        r.raise_for_status()
        html = r.text

        # Extract MPD URL from player page JS
        # Pattern: playPageForDash.load('https://.../.mpd', ...)
        mpd_match = re.search(
            r"playPageForDash\.load\(\s*'(https?://[^']+\.ism/\.mpd)'",
            html,
        )
        if not mpd_match:
            # Fallback: any .ism/.mpd URL
            mpd_match = re.search(
                r"(https?://asset[^'\"<>\s]+\.ism/\.mpd)",
                html,
            )
        mpd_url = mpd_match.group(1) if mpd_match else None

        # Extract security config: var security = {"url":"...","drm":"...","uid":"...","dev":"..."}
        security_match = re.search(
            r'var\s+security\s*=\s*(\{[^}]+\})',
            html,
        )
        license_url = None
        if security_match:
            try:
                import json
                sec = json.loads(security_match.group(1))
                base_url = sec.get("url", "")
                uid = sec.get("uid", "")
                dev = sec.get("dev", "")
                if base_url and uid:
                    license_url = f"{base_url}?userId={uid}&deviceId={dev}"
                    # Update our auth info from the actual server response
                    if not self._enc_user_id:
                        self._enc_user_id = uid
                    if dev:
                        self._device_id = dev
            except (json.JSONDecodeError, KeyError):
                pass

        # If no security config, try to find license URL directly
        if not license_url:
            lic_match = re.search(
                r'(https?://license\.ottvs\.com\.br/widevine/api/LicenseProxy\?[^"\'<>\s]+)',
                html,
            )
            if lic_match:
                license_url = lic_match.group(1)

        # Extract title from page
        title_match = re.search(r'<title>\s*(.+?)\s*</title>', html, re.IGNORECASE)
        title = title_match.group(1) if title_match else None

        # Extract subtitle URLs from addSubtitle() calls
        # Pattern: playPageForDash.addSubtitle('pt', 'https://looke.com.br/history/subtitle?targeturl=...')
        subtitles = []
        for sub_match in re.finditer(
            r"playPageForDash\.addSubtitle\(\s*'([^']+)'\s*,\s*'([^']+)'\s*\)",
            html,
        ):
            lang = sub_match.group(1)
            sub_url = sub_match.group(2)
            # Extract direct VTT URL from the redirect URL
            target_match = re.search(r'targeturl=(.+)', sub_url)
            if target_match:
                from urllib.parse import unquote as url_unquote
                direct_url = url_unquote(url_unquote(target_match.group(1)))
                subtitles.append({"lang": lang, "url": direct_url})
            else:
                subtitles.append({"lang": lang, "url": sub_url})

        return {
            "mpd_url": mpd_url,
            "license_url": license_url,
            "title": title,
            "html": html,
            "subtitles": subtitles,
        }

    def request_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Cookie": self._build_cookies(),
            "Origin": LOOKE_BASE,
            "Referer": f"{LOOKE_BASE}/",
        }

    def get_download_headers(self) -> list:
        """Looke CDN uses unsigned URLs — no auth needed for segment downloads."""
        return []


# ─── Video ────────────────────────────────────────────────────────────────────


class LookeVideo(BaseVideo):
    """Video metadata for Looke content."""

    # Matches: looke.com.br/detalhes/<media_id>
    VIDEO_ID_REGEX = re.compile(r"looke\.com\.br/detalhes/(\d+)")

    def __init__(self, video_url: str, auth: LookeAuth):
        self.auth = auth
        m = self.VIDEO_ID_REGEX.search(video_url)
        if not m:
            raise ValueError(f"Cannot extract media ID from URL: {video_url}")
        self.media_id = m.group(1)
        self._session: Optional[dict] = None
        self._frontend_meta: Optional[dict] = None
        self._details: Optional[dict] = None

    def set_frontend_metadata(self, metadata: dict):
        """Accept metadata scraped from the webview DOM."""
        self._frontend_meta = metadata

    def _ensure_session(self):
        if self._session is None:
            self._session = self.auth.get_video_session(self.media_id)

    def _fetch_details(self):
        """Fetch details page metadata via the HTML details page."""
        if self._details is not None:
            return
        try:
            r = self.auth.client.get(
                f"{LOOKE_DETAILS_URL}/{self.media_id}",
                headers={
                    "Cookie": self.auth._build_cookies(),
                    "Accept": "text/html,application/xhtml+xml",
                },
            )
            r.raise_for_status()
            html = r.text
            meta = {}

            # Title from og:title
            m = re.search(r'<meta\s+property=["\']og:title["\']\s+content=["\'](.+?)["\']', html)
            if m:
                import html as html_mod
                meta["title"] = html_mod.unescape(m.group(1))

            # Description from og:description
            m = re.search(r'<meta\s+(?:property|name)=["\'](?:og:)?description["\']\s+content=["\'](.+?)["\']', html)
            if m:
                import html as html_mod
                meta["description"] = html_mod.unescape(m.group(1))

            # Year from og:title like "Cheios de Graça (2022)"
            if meta.get("title"):
                ym = re.search(r'\((\d{4})\)', meta["title"])
                if ym:
                    meta["year"] = ym.group(1)
                    meta["title"] = re.sub(r'\s*\(\d{4}\)\s*$', '', meta["title"]).strip()

            # Image
            m = re.search(r'<meta\s+property=["\']og:image["\']\s+content=["\'](.+?)["\']', html)
            if m:
                meta["image"] = m.group(1)

            self._details = meta
        except Exception:
            self._details = {}

    def get_mpd_url(self) -> str:
        self._ensure_session()
        url = self._session.get("mpd_url")
        if not url:
            raise RuntimeError(
                f"Cannot find MPD URL for Looke media {self.media_id}.\n"
                f"The play page may require an active subscription or the video may be unavailable."
            )
        return url

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        license_url = self._session.get("license_url")
        if license_url:
            return license_url

        # Build from parts
        user_id = self.auth.enc_user_id
        device_id = self.auth.device_id
        if user_id and device_id:
            return f"{LOOKE_LICENSE_BASE}?userId={user_id}&deviceId={device_id}"

        return None

    def get_license_headers(self) -> Optional[Dict[str, str]]:
        """Return headers needed for Looke Widevine license requests."""
        return {
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Origin": LOOKE_BASE,
            "Referer": f"{LOOKE_BASE}/",
        }

    def get_external_subtitles(self) -> list:
        """Return subtitle URLs extracted from the Looke play page."""
        self._ensure_session()
        return self._session.get("subtitles", [])

    def get_title(self) -> str:
        fm = self._frontend_meta or {}
        title = fm.get("title")
        if not title:
            self._fetch_details()
            title = (self._details or {}).get("title")
        if not title:
            self._ensure_session()
            title = self._session.get("title", "").replace(" - Looke", "").strip()
        return clean_filename(title or f"looke_{self.media_id}")

    def get_metadata(self) -> Dict[str, Optional[str]]:
        fm = self._frontend_meta or {}
        self._fetch_details()
        details = self._details or {}

        title = fm.get("title") or details.get("title")
        year = fm.get("year") or details.get("year")
        description = fm.get("description") or details.get("description")
        duration = fm.get("duration")

        cover_url = fm.get("cover_url") or details.get("image")

        return {
            "title": title,
            "show_name": None,
            "season_number": None,
            "episode_number": None,
            "episode_title": None,
            "duration": duration,
            "description": description,
            "year": year,
            "cover_url": cover_url,
        }
