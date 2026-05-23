"""
Globoplay streaming provider.
"""

import json
import re
import time
import uuid
from typing import Dict, Optional

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

# ─── Globoplay API Endpoints ─────────────────────────────────────────────────

GLOBO_AUTH_URL = "https://authx-api.globoid.globo.com/v1/auth/authenticate"
GLOBO_PLAYBACK_URL = "https://playback.video.globo.com/v5/video-session"
GLOBO_LICENSE_URL = "https://drm.globovideos.com/wvs"
GLOBO_VIDEO_API = "https://api.globoplay.globo.com/v4/videos/{video_id}"


class GloboAuth(BaseAuth):
    """Authenticates with Conta Globo and manages the session."""

    def __init__(self, email: str = "", password: str = ""):
        self.email = email
        self.password = password
        self.glbid: Optional[str] = None
        self.client = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Origin": "https://globoplay.globo.com",
                "Referer": "https://globoplay.globo.com/",
            },
            follow_redirects=True,
            verify=SSL_VERIFY,
        )

    @property
    def token(self) -> Optional[str]:
        return self.glbid

    def login(self) -> str:
        payload = {
            "email": self.email,
            "password": self.password,
            "serviceId": 6888,
            "finishGloboAdsMigration": False,
        }
        r = self.client.post(
            GLOBO_AUTH_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        r.raise_for_status()
        data = r.json()

        self.glbid = (
            data.get("glbid")
            or data.get("userdata", {}).get("id")
            or self.client.cookies.get("GLBID")
        )
        if not self.glbid:
            raise RuntimeError(
                f"Login failed — could not find GLBID token.\n"
                f"Response: {json.dumps(data, indent=2)[:500]}\n\n"
                f"TIP: Set GLOBO_TOKEN env var with your GLBID cookie value instead."
            )
        return self.glbid

    def get_video_session(self, video_id: str) -> dict:
        payload = {
            "player_type": "desktop",
            "video_id": video_id,
            "quality": "max",
            "content_protection": "widevine",
            "vsid": str(uuid.uuid4()),
            "tz": "-03:00",
            "capabilities": {
                "low_latency": True,
                "smart_mosaic": True,
                "max_frame_rate": "60",
                "dvr": True,
            },
            "consumption": "streaming",
            "metadata": {
                "name": "web",
                "device": {"type": "desktop", "os": {}},
            },
            "version": 2,
            "ts": int(time.time() * 1000),
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.glbid}",
        }
        r = self.client.post(GLOBO_PLAYBACK_URL, json=payload, headers=headers)
        r.raise_for_status()
        return r.json()

    def request_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self.glbid}",
            "Origin": "https://globoplay.globo.com",
            "Referer": "https://globoplay.globo.com/",
        }

    def get_download_headers(self) -> list:
        return ["--header", f"Authorization: Bearer {self.glbid}"]


class GloboplayVideo(BaseVideo):
    """Fetches video session and exposes MPD URL, license URL, title, and rich metadata."""

    VIDEO_ID_REGEX = re.compile(r"/v/(\d+)")

    def __init__(self, video_url: str, auth: GloboAuth):
        self.auth = auth
        m = self.VIDEO_ID_REGEX.search(video_url)
        if not m:
            raise ValueError(f"Cannot extract video ID from URL: {video_url}")
        self.video_id = m.group(1)
        self._session: Optional[dict] = None
        self._video_meta: Optional[dict] = None
        self._frontend_meta: Optional[dict] = None

    def set_frontend_metadata(self, metadata: dict):
        """Accept metadata scraped from the webview DOM."""
        self._frontend_meta = metadata

    def _ensure_session(self):
        if self._session is None:
            self._session = self.auth.get_video_session(self.video_id)

    def _ensure_metadata(self):
        """Fetch rich metadata from the Globoplay content API."""
        if self._video_meta is not None:
            return
        try:
            url = GLOBO_VIDEO_API.format(video_id=self.video_id)
            r = self.auth.client.get(url, headers={
                "User-Agent": USER_AGENT,
                "Authorization": f"Bearer {self.auth.glbid}",
            })
            r.raise_for_status()
            data = r.json()
            # The response can have the video at the root or under "video"
            self._video_meta = data.get("video", data)
        except Exception:
            self._video_meta = {}

    def get_mpd_url(self) -> str:
        self._ensure_session()
        s = self._session

        for src in s.get("sources", []):
            url = src.get("url", "")
            t = src.get("type", "")
            if "dash" in t or url.endswith(".mpd"):
                return url
            if url.endswith(".m3u8"):
                return url.replace(".m3u8", ".mpd")

        url = s.get("url", "")
        if url:
            return url.replace(".m3u8", ".mpd") if url.endswith(".m3u8") else url

        url = s.get("media", {}).get("url", "")
        if url:
            return url.replace(".m3u8", ".mpd") if url.endswith(".m3u8") else url

        raise RuntimeError(
            f"Cannot find MPD URL in session response.\n"
            f"Full response: {json.dumps(s, indent=2)[:1000]}"
        )

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        s = self._session

        for key in ("drm", "protection"):
            drm = s.get(key, {})
            if isinstance(drm, dict):
                for sub in ("widevine", "license_url"):
                    url = drm.get(sub, "")
                    if url:
                        return url

        return s.get("license_url") or s.get("widevine_url") or GLOBO_LICENSE_URL

    def get_title(self) -> str:
        self._ensure_session()
        s = self._session
        title = (
            s.get("title")
            or s.get("name")
            or s.get("media", {}).get("title")
            or f"globoplay_{self.video_id}"
        )
        return clean_filename(str(title))

    def get_metadata(self) -> Dict[str, Optional[str]]:
        self._ensure_session()
        self._ensure_metadata()
        fm = self._frontend_meta or {}
        m = self._video_meta or {}
        s = self._session or {}

        # Frontend (webview DOM) metadata takes priority over API metadata
        # Title: the overall video title (show name or standalone title)
        title = (
            fm.get("show_name")
            or m.get("title")
            or s.get("title")
            or s.get("name")
            or s.get("media", {}).get("title")
        )
        # Program/show info
        program = m.get("program", {}) or {}
        show_name = (
            fm.get("show_name")
            or program.get("title")
            or m.get("program_title")
            or m.get("channel", {}).get("title")
        )
        # Episode title / subtitle (e.g. "Capítulo de 25/03/2026")
        episode_title = (
            fm.get("episode_title")
            or m.get("headline")
            or m.get("title")
        )
        # Episode info — try multiple fields
        season_number = (
            fm.get("season_number")
            or m.get("season_number")
            or m.get("season", {}).get("number")
            or m.get("seasonNumber")
        )
        episode_number = (
            fm.get("episode_number")
            or m.get("episode_number")
            or m.get("episode")
            or m.get("episodeNumber")
            or m.get("number")
        )
        # Duration — parse "35 min" from frontend or use API seconds
        duration_sec = None
        if fm.get("duration"):
            # Parse "35 min" → seconds
            dur_match = re.match(r"(\d+)\s*min", str(fm["duration"]))
            if dur_match:
                duration_sec = int(dur_match.group(1)) * 60
            else:
                try:
                    duration_sec = int(fm["duration"])
                except (ValueError, TypeError):
                    pass
        if not duration_sec:
            duration_sec = m.get("duration") or m.get("duration_in_milliseconds")
            if duration_sec and int(str(duration_sec)) > 100000:
                duration_sec = int(str(duration_sec)) // 1000
        duration = str(duration_sec) if duration_sec else None

        description = fm.get("description") or m.get("description") or m.get("headline")
        year = fm.get("year") or m.get("year") or m.get("exhibition_year")

        # Cover image URL from API metadata or frontend scraping
        cover_url = (
            fm.get("cover_url")
            or m.get("cover")
            or m.get("image")
            or m.get("poster")
            or (m.get("images", {}) or {}).get("landscape")
            or (m.get("images", {}) or {}).get("poster")
        )

        return {
            "title": str(title) if title else None,
            "show_name": str(show_name) if show_name else None,
            "season_number": str(season_number) if season_number else None,
            "episode_number": str(episode_number) if episode_number else None,
            "episode_title": str(episode_title) if episode_title else None,
            "duration": duration,
            "description": str(description) if description else None,
            "year": str(year) if year else None,
            "cover_url": str(cover_url) if cover_url else None,
        }
