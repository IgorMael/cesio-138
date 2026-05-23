"""
Criterion Channel streaming provider (VHX/Vimeo OTT).

Auth:    Cookie-based (_session).
Flow:    Play page → embed.vhx.tv → Vimeo config JSON → ExpressPlay license URL.
DRM:     Widevine CENC (mp4decrypt engine). No custom license headers needed.
"""

import re
import time
from html import unescape
from typing import Dict, Optional

import httpx

from backend.cache import clean_filename
from backend.config import USER_AGENT, SSL_VERIFY
from backend.providers.base import BaseAuth, BaseVideo

_VIMEO_ORIGIN = "https://embed.vhx.tv"


class CriterionAuth(BaseAuth):
    """Cookie-based auth for Criterion Channel (VHX/Vimeo OTT)."""

    def __init__(self, token: str = ""):
        self._token = token  # value of _session cookie
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            verify=SSL_VERIFY,
        )

    @property
    def token(self) -> Optional[str]:
        return self._token

    def login(self) -> str:
        if not self._token:
            raise RuntimeError(
                "Criterion Channel requires a _session cookie. "
                "Log in via the embedded browser."
            )
        return self._token

    def get_video_session(self, video_url: str) -> dict:
        """Run the 4-step VHX/Vimeo resolution chain.

        Returns a dict with: mpd_url, license_url, page_html (for metadata caching).
        """
        play_html = self._fetch_play_page(video_url)
        embed_url = self._extract_embed_url(play_html)
        embed_html = self._fetch_vhx_embed(embed_url)
        config_url = self._extract_config_url(embed_html)
        config = self._fetch_vimeo_config(config_url)
        license_url = self._fetch_license_url(config, video_url)
        mpd_url = self._extract_mpd_url(config)

        return {
            "mpd_url": mpd_url,
            "license_url": license_url,
            "page_html": play_html,
        }

    def request_headers(self) -> dict:
        return {"Cookie": f"_session={self._token}"}

    def get_download_headers(self) -> list:
        """HMAC-signed CDN URLs — no Authorization header needed."""
        return []

    # ─── Internal helpers ─────────────────────────────────────────────────────

    def _fetch_play_page(self, video_url: str) -> str:
        r = self.client.get(
            video_url,
            headers={
                "User-Agent": USER_AGENT,
                "Cookie": f"_session={self._token}",
                "Accept": "text/html",
            },
        )
        r.raise_for_status()
        return r.text

    def _extract_embed_url(self, html: str) -> str:
        """Extract the embed.vhx.tv URL from the play page HTML.

        Tries two locations:
        1. <iframe src="https://embed.vhx.tv/videos/..."> (most pages)
        2. embed_url: "https://embed.vhx.tv/videos/..." JS variable (some pages)
        """
        # 1. Standard iframe src attribute
        m = re.search(r'<iframe[^>]+src="(https://embed\.vhx\.tv/videos/[^"]+)"', html)
        if not m:
            m = re.search(
                r'<iframe[^>]+src="(https://embed\.vhx\.tv/videos/[^"]+)"',
                unescape(html),
            )
        if m:
            return unescape(m.group(1))

        # 2. JavaScript embed_url variable (used on some direct /videos/ URLs)
        m = re.search(r'embed_url:\s*"(https://embed\.vhx\.tv/videos/[^"]+)"', html)
        if not m:
            m = re.search(
                r'embed_url:\s*"(https://embed\.vhx\.tv/videos/[^"]+)"',
                unescape(html),
            )
        if m:
            return unescape(m.group(1))

        raise RuntimeError(
            "Cannot find embed.vhx.tv iframe in Criterion Channel play page"
        )

    def _fetch_vhx_embed(self, embed_url: str) -> str:
        r = self.client.get(
            embed_url,
            headers={
                "User-Agent": USER_AGENT,
                "Referer": "https://www.criterionchannel.com/",
                "Accept": "text/html",
            },
        )
        r.raise_for_status()
        return r.text

    def _extract_config_url(self, html: str) -> str:
        """Extract the player.vimeo.com config URL from the VHX embed HTML/JS.

        The URL sometimes uses \\u0026 unicode escapes for '&', so we decode
        those before searching.
        """
        # Decode \uXXXX unicode escapes (e.g. \u0026 → &) used in most VHX pages
        decoded = re.sub(
            r'\\u([0-9a-fA-F]{4})',
            lambda x: chr(int(x.group(1), 16)),
            html,
        )
        m = re.search(r'(https://player\.vimeo\.com/video/\d+/config[^"\'<\s]+)', decoded)
        if not m:
            # Fallback: try raw and html-unescaped variants
            m = re.search(r'(https://player\.vimeo\.com/video/\d+/config[^"\'\\]+)', html)
        if not m:
            m = re.search(r'(https://player\.vimeo\.com/video/\d+/config[^"\'\\]+)', unescape(html))
        if not m:
            raise RuntimeError("Cannot find Vimeo config URL in embed.vhx.tv page")
        url = unescape(m.group(1))
        if "trick_play" not in url:
            url += "&trick_play=1"
        return url

    def _fetch_vimeo_config(self, config_url: str) -> dict:
        r = self.client.get(
            config_url,
            headers={
                "User-Agent": USER_AGENT,
                "Origin": _VIMEO_ORIGIN,
                "Referer": "https://embed.vhx.tv/",
                "Accept": "*/*",
            },
        )
        r.raise_for_status()
        return r.json()

    def _extract_mpd_url(self, config: dict) -> str:
        cdns = (
            config.get("request", {})
            .get("files", {})
            .get("dash", {})
            .get("cdns", {})
        )
        # Prefer known good CDN keys; fall back to first available
        for cdn_key in (
            "akfire_interconnect_quic",
            "fastly_skyfire",
            "akfire_interconnect_quic_sep",
        ):
            if cdn_key in cdns and cdns[cdn_key].get("url"):
                return cdns[cdn_key]["url"]
        if cdns:
            first = next(iter(cdns.values()))
            if first.get("url"):
                return first["url"]
        raise RuntimeError("Cannot find MPD URL in Vimeo config response")

    def _fetch_license_url(self, config: dict, referrer_url: str) -> str:
        """Request the Widevine license from Vimeo; returns the ExpressPlay URL."""
        req = config.get("request", {})

        # Use the pre-built license URL from the DRM config (includes s= already)
        wv_license_base = (
            config.get("request", {})
            .get("drm", {})
            .get("cdms", {})
            .get("widevine", {})
            .get("license_url", "")
        )
        if not wv_license_base:
            # Fallback: build from request fields (older format)
            vimeo_id = str(config.get("video", {}).get("id", ""))
            expires = str(req.get("expires", ""))
            signature = str(req.get("signature", ""))
            s = f"{expires}-{signature}"
            wv_license_base = (
                f"https://player.vimeo.com/video/{vimeo_id}/license/widevine"
                f"?asset_id={vimeo_id}&s={s}&version=derived"
            )

        # Append session/tracking params that Vimeo requires
        atid = req.get("atid") or f"{req.get('id', '')}.{req.get('timestamp', int(time.time()))}"

        from urllib.parse import urlencode
        extra = urlencode({
            "atid": atid,
            "referrer": referrer_url,
            "first_log": "1",
            "player_location": "onsite",
            "playback_route": "player_embed_ott",
        })
        full_url = f"{wv_license_base}&{extra}"

        r = self.client.get(
            full_url,
            headers={
                "User-Agent": USER_AGENT,
                "Origin": _VIMEO_ORIGIN,
                "Referer": "https://embed.vhx.tv/",
                "Accept": "*/*",
            },
        )
        r.raise_for_status()
        express_url = r.text.strip()
        if not express_url.startswith("https://"):
            raise RuntimeError(
                f"Unexpected Widevine license response (expected ExpressPlay URL): "
                f"{express_url[:200]}"
            )
        return express_url


class CriterionVideo(BaseVideo):
    """Video metadata for Criterion Channel (VHX/Vimeo OTT)."""

    VIDEO_ID_REGEX = re.compile(
        r"criterionchannel\.com/(?:[^/]+/)?videos/([^/?\s]+)"
    )

    def __init__(self, video_url: str, auth: CriterionAuth):
        self.auth = auth
        self._video_url = video_url
        self._session: Optional[dict] = None
        self._page_html: Optional[str] = None

    def _ensure_session(self) -> None:
        if self._session is not None:
            return
        self._session = self.auth.get_video_session(self._video_url)
        # Reuse the page HTML already fetched during session setup
        if self._page_html is None:
            self._page_html = self._session.get("page_html")

    def _ensure_page_html(self) -> None:
        if self._page_html is not None:
            return
        r = self.auth.client.get(
            self._video_url,
            headers={
                "User-Agent": USER_AGENT,
                "Cookie": f"_session={self.auth.token}",
                "Accept": "text/html",
            },
        )
        r.raise_for_status()
        self._page_html = r.text

    def get_mpd_url(self) -> str:
        self._ensure_session()
        return self._session["mpd_url"]  # type: ignore[index]

    def get_license_url(self) -> Optional[str]:
        self._ensure_session()
        return self._session["license_url"]  # type: ignore[index]

    def get_title(self) -> str:
        self._ensure_page_html()
        html = self._page_html or ""

        # Try og:title
        m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', html)
        if not m:
            m = re.search(
                r'<meta[^>]+content="([^"]+)"[^>]+property="og:title"', html
            )
        if m:
            title = unescape(m.group(1)).strip()
            # Remove " - The Criterion Channel" suffix
            title = re.sub(
                r'\s*[-–]\s*The Criterion Channel\s*$', "", title, flags=re.IGNORECASE
            )
            return clean_filename(title)

        # Fall back to h1.video-title
        m2 = re.search(
            r'<h1[^>]*video-title[^>]*>.*?<strong>([^<]+)</strong>', html, re.DOTALL
        )
        if m2:
            return clean_filename(unescape(m2.group(1)).strip())

        # Last resort: URL slug
        m3 = self.VIDEO_ID_REGEX.search(self._video_url)
        slug = m3.group(1) if m3 else "criterion"
        return clean_filename(slug.replace("-", " ").title())

    def get_metadata(self) -> Dict[str, Optional[str]]:
        self._ensure_page_html()
        html = self._page_html or ""

        title = self.get_title()

        # og:description
        m = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]+)"', html)
        if not m:
            m = re.search(
                r'<meta[^>]+content="([^"]+)"[^>]+property="og:description"', html
            )
        description = unescape(m.group(1)).strip() if m else None

        # Year from description: "Directed by ... • YYYY •"
        year: Optional[str] = None
        m_yr = re.search(r'•\s*(\d{4})\s*•', html)
        if m_yr:
            year = m_yr.group(1)

        # og:image for cover
        m_img = re.search(
            r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html
        )
        if not m_img:
            m_img = re.search(
                r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html
            )
        cover_url = unescape(m_img.group(1)).strip() if m_img else None

        return {
            "title": title,
            "show_name": None,
            "season_number": None,
            "episode_number": None,
            "episode_title": None,
            "duration": None,
            "description": description,
            "year": year,
            "cover_url": cover_url,
        }
