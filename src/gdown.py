#!/usr/bin/env python3
"""
gdown.py — Globoplay Downloader
================================
Downloads a single video from Globoplay.

Usage:
    python src/gdown.py <globoplay_video_url>
    python src/gdown.py https://globoplay.globo.com/v/13383362/

Authentication (choose one):
    # Recommended — copy GLBID cookie from DevTools (Application → Cookies → GLBID)
    export GLOBO_TOKEN="1fd8b1ed4ee8..."

    # Alternative — email/password (may fail due to captcha)
    export GLOBO_EMAIL="you@email.com"
    export GLOBO_PASSWORD="yourpassword"

Requirements:
    - N_m3u8DL-RE in ~/.local/bin/ or PATH
    - ffmpeg in PATH
    - device.wvd in project root (only needed if content is DRM-encrypted)
"""

import os
import re
import sys
import json
import uuid
import time
import subprocess
import xml.etree.ElementTree as ET
from base64 import b64encode
from pathlib import Path
from typing import Optional

import httpx

# ─── Configuration ────────────────────────────────────────────────────────────

WVD_PATH = Path(__file__).parent.parent / "device.wvd"
OUTPUT_DIR = Path(__file__).parent.parent / "output"
TMP_DIR = Path(__file__).parent.parent / "tmp"
KEY_CACHE = Path(__file__).parent.parent / ".keycache" / "keys.json"

OUTPUT_FORMAT = "mp4"   # "mp4" or "mkv"
INCLUDE_SUBS = True
MULTI_THREAD = True

# ─── API Endpoints ────────────────────────────────────────────────────────────

GLOBO_AUTH_URL = "https://authx-api.globoid.globo.com/v1/auth/authenticate"
GLOBO_PLAYBACK_URL = "https://playback.video.globo.com/v5/video-session"
GLOBO_LICENSE_URL = "https://drm.globovideos.com/wvs"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:148.0) "
    "Gecko/20100101 Firefox/148.0"
)

N_M3U8DL_RE = str(Path.home() / ".local" / "bin" / "N_m3u8DL-RE")
SHAKA_PACKAGER = str(Path.home() / ".local" / "bin" / "shaka-packager")

# ─── Helpers ──────────────────────────────────────────────────────────────────


def clean_filename(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*]', '', s)
    s = re.sub(r'\s+', '_', s.strip())
    return s[:200]


def load_key_cache() -> dict:
    try:
        return json.loads(KEY_CACHE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_key_cache(cache: dict):
    KEY_CACHE.parent.mkdir(parents=True, exist_ok=True)
    KEY_CACHE.write_text(json.dumps(cache, indent=2))


# ─── PSSH / Widevine ──────────────────────────────────────────────────────────


def pssh_from_kid(kid: str) -> str:
    """Generate a Widevine PSSH blob from a KID (UUID string or hex)."""
    kid = kid.replace("-", "").lower()
    s = f"000000387073736800000000edef8ba979d64acea3c827dcd51d21ed000000181210{kid}48e3dc959b06"
    return b64encode(bytes.fromhex(s)).decode()


def extract_pssh_from_mpd(mpd_url: str, headers: dict) -> Optional[str]:
    """Return Widevine PSSH from MPD, or None if no DRM."""
    r = httpx.get(mpd_url, headers=headers, follow_redirects=True)
    r.raise_for_status()

    try:
        root = ET.fromstring(r.text)
        for elem in root.iter("{urn:mpeg:dash:schema:mpd:2011}ContentProtection"):
            scheme = elem.attrib.get("schemeIdUri", "").upper()
            if "EDEF8BA9" not in scheme:
                continue
            pssh_elem = elem.find("{urn:mpeg:cenc:2013}pssh")
            if pssh_elem is not None and pssh_elem.text:
                print(f"[+] PSSH found in MPD")
                return pssh_elem.text.strip()
            kid = elem.attrib.get("{urn:mpeg:cenc:2013}default_KID", "")
            if kid:
                print(f"[+] Deriving PSSH from KID: {kid}")
                return pssh_from_kid(kid)
    except ET.ParseError as e:
        print(f"[!] MPD XML parse error: {e}")

    print("[*] No DRM found in MPD — content is unencrypted")
    return None


def get_widevine_keys(pssh: str, license_url: str) -> list:
    """Request Widevine keys. Returns list of 'KID:KEY' strings."""
    from pywidevine.cdm import Cdm
    from pywidevine.device import Device
    from pywidevine.pssh import PSSH

    # License server only needs standard browser headers — no auth required
    license_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Origin": "https://globoplay.globo.com",
        "Referer": "https://globoplay.globo.com/",
    }

    device = Device.load(WVD_PATH)
    cdm = Cdm.from_device(device)
    session_id = cdm.open()
    try:
        challenge = cdm.get_license_challenge(session_id, PSSH(pssh))
        resp = httpx.post(license_url, content=challenge, headers=license_headers)
        resp.raise_for_status()
        cdm.parse_license(session_id, resp.content)
        return [
            f"{k.kid.hex}:{k.key.hex()}"
            for k in cdm.get_keys(session_id)
            if k.type == "CONTENT"
        ]
    finally:
        cdm.close(session_id)


# ─── Globoplay Auth ───────────────────────────────────────────────────────────


class GloboAuth:
    """Authenticates with Conta Globo and manages the session."""

    def __init__(self, email: str, password: str):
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
        )

    def login(self) -> str:
        """
        POST to Globo login, returns GLBID token.
        NOTE: Globo uses ArkoseLabs captcha — this will likely fail in automation.
        Use GLOBO_TOKEN env var instead (copy GLBID cookie from your browser).
        """
        payload = {
            "email": self.email,
            "password": self.password,
            "serviceId": 6888,
            "finishGloboAdsMigration": False,
            # captcha token required but cannot be automated easily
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

        print(f"[+] Authenticated as {self.email}")
        return self.glbid

    def get_video_session(self, video_id: str) -> dict:
        """POST to Globoplay playback API and return the session JSON."""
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


# ─── Globoplay Video ──────────────────────────────────────────────────────────


class GloboplayVideo:
    """Fetches video session and exposes MPD URL, license URL, title."""

    def __init__(self, video_url: str, auth: GloboAuth):
        self.auth = auth
        m = re.search(r"/v/(\d+)", video_url)
        if not m:
            raise ValueError(f"Cannot extract video ID from URL: {video_url}")
        self.video_id = m.group(1)
        self._session: Optional[dict] = None

    def _ensure_session(self):
        if self._session is None:
            print(f"[*] Fetching video session for ID {self.video_id}...")
            self._session = self.auth.get_video_session(self.video_id)
            print(f"[+] Session response keys: {list(self._session.keys())}")

    def get_mpd_url(self) -> str:
        self._ensure_session()
        s = self._session

        # Shape 1: {"sources": [{"url": "...", "type": "application/dash+xml"}]}
        for src in s.get("sources", []):
            url = src.get("url", "")
            t = src.get("type", "")
            if "dash" in t or url.endswith(".mpd"):
                return url
            if url.endswith(".m3u8"):
                return url.replace(".m3u8", ".mpd")

        # Shape 2: {"url": "..."} flat
        url = s.get("url", "")
        if url:
            return url.replace(".m3u8", ".mpd") if url.endswith(".m3u8") else url

        # Shape 3: {"media": {"url": "..."}}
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


# ─── Download Pipeline ────────────────────────────────────────────────────────


def download(video_url: str, token: Optional[str] = None, email: str = "", password: str = ""):
    """Full download pipeline for a single Globoplay video."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Authenticate
    auth = GloboAuth(email, password)
    if token:
        auth.glbid = token
        print("[+] Using provided GLOBO_TOKEN")
    else:
        print("[*] Authenticating with Globoplay (email/password)...")
        auth.login()

    # 2. Get video info
    video = GloboplayVideo(video_url, auth)
    mpd_url = video.get_mpd_url()
    license_url = video.get_license_url()
    title = video.get_title()

    print(f"[+] Title:       {title}")
    print(f"[+] MPD:         {mpd_url}")
    print(f"[+] License URL: {license_url or 'none (unencrypted)'}")

    # 3. Check for DRM
    key_args: list = []
    if license_url:
        cache = load_key_cache()
        if mpd_url in cache:
            print("[+] Using cached decryption key")
            key_args = ["--key", cache[mpd_url]]
        else:
            req_headers = auth.request_headers()
            pssh = extract_pssh_from_mpd(mpd_url, req_headers)
            # If no PSSH in MPD even though license_url exists, skip decryption
            if not pssh:
                license_url = None
            if pssh:
                if not WVD_PATH.exists():
                    raise RuntimeError(
                        f"DRM content but {WVD_PATH} not found. See CDM_EXTRACTION.md."
                    )
                print("[*] Requesting Widevine keys...")
                keys = get_widevine_keys(pssh, license_url)
                if not keys:
                    raise RuntimeError("No content keys returned from license server")
                print(f"[+] Keys: {keys}")
                cache[mpd_url] = keys[0]
                save_key_cache(cache)
                key_args = ["--key", keys[0]]

    # 4. Build and run N_m3u8DL-RE
    cmd = [
        N_M3U8DL_RE,
        mpd_url,
        "--save-name", title,
        "--save-dir", str(OUTPUT_DIR),
        "--tmp-dir", str(TMP_DIR),
        "--select-video", "best",
        "--select-audio", "best",
        "--mux-after-done", f"format={OUTPUT_FORMAT}",
        "--header", f"Authorization: Bearer {auth.glbid}",
        "--decryption-engine", "SHAKA_PACKAGER",
        "--decryption-binary-path", SHAKA_PACKAGER,
    ]

    if INCLUDE_SUBS:
        cmd += ["--select-subtitle", "all"]

    if MULTI_THREAD:
        cmd += ["-mt"]

    cmd += key_args

    print(f"\n[*] Downloading...\n")
    subprocess.run(cmd, check=True)
    print(f"\n[+] Done! Saved to: {OUTPUT_DIR}/{title}.{OUTPUT_FORMAT}")


# ─── Entry Point ──────────────────────────────────────────────────────────────


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    video_url = sys.argv[1]

    # Preferred: GLBID token directly (avoids captcha)
    token = os.environ.get("GLOBO_TOKEN")

    if not token:
        # Fallback: email/password login (may fail due to captcha)
        email = os.environ.get("GLOBO_EMAIL") or input("Globo email: ")
        password = os.environ.get("GLOBO_PASSWORD") or input("Globo password: ")
        download(video_url, email=email, password=password)
    else:
        download(video_url, token=token)


if __name__ == "__main__":
    main()
