# Extending gdown to Other Streaming Services

## Purpose

This document provides a prescriptive guide for adding support for new streaming services to `gdown`. It is designed both for human developers and AI agents performing code generation tasks.

---

## Decision Framework: When to Extend vs. Fork

| Scenario | Recommendation |
|---|---|
| New service uses Widevine DRM + DASH/HLS | **Extend** — add a new provider module |
| New service uses a completely different DRM (e.g., FairPlay only) | **Fork** — different toolchain needed |
| New service is very similar to Globoplay (same CDN, same ISM) | **Extend** — likely same pipeline |
| You want a general-purpose multi-service tool | **Refactor first** — see Architecture section below |

---

## Step-by-Step: Adding a New Service

### Phase 1: Reconnaissance

Before writing code, capture the following from the target service using browser DevTools (Network tab). Store all captured data in `docs/providers/<service_name>/` for reference.

#### Required Information

| Item | How to Find | Example (Globoplay) |
|---|---|---|
| **Video page URL pattern** | Browser address bar | `https://globoplay.globo.com/v/<video_id>/` |
| **Video ID extraction regex** | Inspect URL structure | `/v/(\d+)/` |
| **Auth endpoint** | DevTools → filter `auth\|login\|token` | `authx-api.globoid.globo.com/v1/auth/authenticate` |
| **Auth method** | Inspect request body | POST JSON with email/password + captcha |
| **Session/token type** | Inspect response → cookies/headers | Cookie `GLBID`, used as `Bearer` token |
| **Playback API endpoint** | DevTools → filter `playback\|session\|manifest` | `playback.video.globo.com/v5/video-session` |
| **Playback API auth** | Inspect request headers | `Authorization: Bearer {GLBID}` |
| **Manifest format** | Inspect response / manifest URL | DASH (.mpd) via ISM endpoint |
| **DRM type** | Inspect MPD for `<ContentProtection>` | Widevine CENC (some content), none (other content) |
| **License server URL** | DevTools → filter `license\|drm\|widevine` (POST) | `drm.globovideos.com/wvs` |
| **License server auth** | Inspect license request headers | None — only browser headers |
| **License request body** | Inspect request payload | Raw Widevine challenge bytes |

#### Capture Commands

```
# In DevTools Console, get all XHR URLs:
performance.getEntriesByType("resource").filter(r => r.initiatorType === "xmlhttprequest").map(r => r.name)

# Copy license request as cURL: Right-click request → Copy → Copy as cURL
```

### Phase 2: Implement the Provider

#### Option A: Inline (simple, < 3 services)

Add a new class pair to `src/gdown.py`:

```python
class NewServiceAuth:
    """Auth for NewService."""
    def __init__(self, token: str):
        self.token = token
        self.client = httpx.Client(headers={...}, follow_redirects=True)

    def get_video_session(self, video_id: str) -> dict:
        # POST to service playback API
        ...

    def request_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", ...}


class NewServiceVideo:
    """Video info extractor for NewService."""
    VIDEO_ID_REGEX = r"/watch/(\w+)"    # Adjust per service
    LICENSE_URL = "https://..."          # Widevine license endpoint

    def __init__(self, video_url: str, auth: NewServiceAuth):
        m = re.search(self.VIDEO_ID_REGEX, video_url)
        if not m:
            raise ValueError(f"Cannot extract video ID from: {video_url}")
        self.video_id = m.group(1)
        self.auth = auth
        self._session = None

    def get_mpd_url(self) -> str: ...
    def get_license_url(self) -> Optional[str]: ...
    def get_title(self) -> str: ...
```

#### Option B: Modular (recommended for 3+ services)

Refactor to a provider-based architecture:

```
src/
├── gdown.py               # CLI entry point + download pipeline
├── providers/
│   ├── __init__.py
│   ├── base.py             # Abstract base provider
│   ├── globoplay.py        # Globoplay implementation
│   └── newservice.py       # New service implementation
├── drm/
│   ├── __init__.py
│   ├── widevine.py         # PSSH extraction + key retrieval
│   └── cache.py            # Key caching
└── utils.py                # clean_filename, etc.
```

#### Base Provider Interface

```python
# src/providers/base.py
from abc import ABC, abstractmethod
from typing import Optional

class BaseAuth(ABC):
    @abstractmethod
    def get_video_session(self, video_id: str) -> dict: ...

    @abstractmethod
    def request_headers(self) -> dict: ...

class BaseVideo(ABC):
    VIDEO_ID_REGEX: str   # Must be set by subclass

    @abstractmethod
    def get_mpd_url(self) -> str: ...

    @abstractmethod
    def get_license_url(self) -> Optional[str]: ...

    @abstractmethod
    def get_title(self) -> str: ...

    @abstractmethod
    def get_metadata(self) -> Dict[str, Optional[str]]:
        """Expected keys: title, show_name, season_number, episode_number,
        episode_title, duration, description, year, cover_url."""
        ...
```

#### Provider Registration

```python
# src/providers/__init__.py
PROVIDERS = {
    "globoplay.globo.com": ("globoplay", "GloboAuth", "GloboplayVideo"),
    "newservice.com": ("newservice", "NewServiceAuth", "NewServiceVideo"),
}

def detect_provider(url: str):
    """Return (AuthClass, VideoClass) for a URL."""
    from urllib.parse import urlparse
    host = urlparse(url).hostname
    for domain, (module, auth_cls, video_cls) in PROVIDERS.items():
        if domain in host:
            mod = __import__(f"src.providers.{module}", fromlist=[auth_cls, video_cls])
            return getattr(mod, auth_cls), getattr(mod, video_cls)
    raise ValueError(f"No provider found for: {host}")
```

### Phase 3: Integrate with Download Pipeline

The `download()` function remains generic. Only the provider detection changes:

```python
def download(video_url: str, token: str):
    AuthClass, VideoClass = detect_provider(video_url)
    auth = AuthClass(token)
    video = VideoClass(video_url, auth)

    mpd_url = video.get_mpd_url()
    license_url = video.get_license_url()
    title = video.get_title()

    # ... rest of pipeline is identical (PSSH → keys → N_m3u8DL-RE)
```

### Phase 4: Test

1. **Unit test**: Mock the playback API response and verify `get_mpd_url()`, `get_license_url()`, `get_title()`.
2. **Integration test**: Run against a real URL with a valid token. First test with unencrypted content, then encrypted.
3. **Edge cases**: Expired token, geo-blocked content, unavailable video, rate limiting.

---

## Common Service Patterns

### Pattern 1: Token in Cookie (Globoplay-like)

```
Auth: Copy cookie from browser → set as env var
Playback: POST with Bearer token → get signed manifest URL
License: POST raw Widevine challenge (no auth)
```

Services: Globoplay, many Brazilian services

### Pattern 2: OAuth + Separate License Auth

```
Auth: OAuth flow → get access_token + refresh_token
Playback: GET with Authorization header → get manifest URL
License: POST challenge with custom header (x-dt-auth-token, etc.)
```

Services: Many US/EU services

### Pattern 3: URL-Based Auth (no login)

```
Auth: None — manifest URLs are signed with time-limited tokens
Playback: Direct manifest URL from page source or API
License: POST challenge to embedded license URL in manifest
```

Services: Some IPTV/live TV services

### Pattern 4: Multi-Key Content

```
Same as above, but MPD contains multiple <ContentProtection> with different KIDs
per AdaptationSet (one for video, one for audio).
Must extract and use multiple --key arguments.
```

Services: Amazon Prime Video, some others

---

## Service-Specific Notes

### Common Complications

| Complication | Description | Solution |
|---|---|---|
| **Captcha** | Login requires solving CAPTCHA | Use token/cookie auth instead of email/password |
| **Geo-blocking** | Service checks IP location | VPN to target country; set appropriate `tz` in playback request |
| **Device limits** | Service limits concurrent streams | Ensure no other active playback session |
| **Rate limiting** | Too many requests → 429 | Add delay between requests; cache aggressively |
| **Custom PSSH** | PSSH not in MPD but in init segment | Download init segment → parse PSSH from MP4 box `pssh` |
| **Encrypted Client ID** | License server rejects generic CDM | May need to extract CDM from the actual service's app |
| **Certificate required** | `cdm.get_license_challenge()` needs a service certificate | Use `service_certificate` parameter in pywidevine |
| **JSON-wrapped license** | License response is JSON, not raw bytes | Extract the base64-encoded license from JSON field |

### JSON-Wrapped License Example

Some services wrap the Widevine license in JSON:

```python
resp = httpx.post(license_url, content=challenge, headers=headers)
data = resp.json()

# Common field names for the wrapped license:
license_b64 = (
    data.get("license")
    or data.get("lic")
    or data.get("widevine_license")
    or data.get("CkcResponse")
)

import base64
license_bytes = base64.b64decode(license_b64)
cdm.parse_license(session_id, license_bytes)
```

### Service Certificate Example

Some services require a certificate before requesting a license:

```python
# Get service certificate
cert_challenge = cdm.service_certificate_challenge
cert_resp = httpx.post(license_url, content=cert_challenge, headers=headers)
cdm.set_service_certificate(session_id, cert_resp.content)

# Then request the actual license
challenge = cdm.get_license_challenge(session_id, PSSH(pssh))
# ...
```

---

## Checklist for New Service Integration

```
□ Reconnaissance complete (all items from Phase 1 table captured)
□ Auth mechanism identified and tested (token or login)
□ Playback API request/response documented
□ Manifest format confirmed (DASH/HLS)
□ DRM status confirmed (encrypted / mixed / clear)
□ License server URL and auth requirements documented
□ License response format confirmed (raw bytes / JSON-wrapped / base64)
□ Provider class implemented (Auth + Video)
□ CLI integration (URL detection / --service flag)
□ Tested with real token + real video URL
□ Tested encrypted content (if applicable)
□ Tested unencrypted content (if applicable)
□ Key caching verified
□ Error handling for expired tokens
```

---

## File Templates

### Minimal Provider Template

```python
"""Provider for <ServiceName> (<service_url>)."""

import re
import json
import time
import uuid
from typing import Optional
import httpx

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# ─── Endpoints (fill in from reconnaissance) ─────────────────────────────────
PLAYBACK_URL = "https://..."
LICENSE_URL = "https://..."

# ─── Auth ─────────────────────────────────────────────────────────────────────

class ServiceAuth:
    def __init__(self, token: str):
        self.token = token
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )

    def get_video_session(self, video_id: str) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"}
        # TODO: implement actual API call
        r = self.client.post(PLAYBACK_URL, json={"video_id": video_id}, headers=headers)
        r.raise_for_status()
        return r.json()

    def request_headers(self) -> dict:
        return {
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self.token}",
        }


# ─── Video ────────────────────────────────────────────────────────────────────

class ServiceVideo:
    VIDEO_ID_REGEX = r"/watch/(\w+)"  # TODO: adjust

    def __init__(self, video_url: str, auth: ServiceAuth):
        m = re.search(self.VIDEO_ID_REGEX, video_url)
        if not m:
            raise ValueError(f"Cannot extract video ID from: {video_url}")
        self.video_id = m.group(1)
        self.auth = auth
        self._session: Optional[dict] = None

    def _ensure_session(self):
        if self._session is None:
            self._session = self.auth.get_video_session(self.video_id)

    def get_mpd_url(self) -> str:
        self._ensure_session()
        # TODO: extract MPD URL from session response
        raise NotImplementedError

    def get_license_url(self) -> Optional[str]:
        return LICENSE_URL

    def get_title(self) -> str:
        self._ensure_session()
        return self._session.get("title", f"video_{self.video_id}")
```

---

## Tooling Constants Reference

These binaries are already installed and available. Reuse them for any new service:

| Binary | Path | Purpose |
|---|---|---|
| `N_m3u8DL-RE` | `~/.local/bin/N_m3u8DL-RE` | Download DASH/HLS streams |
| `shaka-packager` | `~/.local/bin/shaka-packager` | Widevine CENC decryption |
| `ffmpeg` | `/usr/bin/ffmpeg` | Audio/video muxing |
| `mkvmerge` | `/usr/bin/mkvmerge` | MKV muxing (alternative) |

The `device.wvd` (L3 CDM) works across all Widevine-protected services. It is not service-specific.
