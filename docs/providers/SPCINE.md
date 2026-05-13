# Spcine Play Provider

## Overview

- **Platform**: EiTV Cloud (Apache + Phusion Passenger, Ruby on Rails)
- **Site**: `https://www.spcineplay.com.br`
- **Content**: Curated Brazilian cinema and documentaries (VOD only, no series)
- **DRM**: Widevine (CENC) for newer content; AES-128 HLS for older content
- **Manifest**: DASH (`.mpd` via CloudFront CDN) or HLS (`.m3u8` proxied through the site)
- **Auth**: Cookie-based — all cookies for `spcineplay.com.br` captured from embedded browser
- **Player**: Bitmovin Player v8.x

## Authentication Flow

1. User logs in via embedded browser at `https://www.spcineplay.com.br`
2. Electron extracts **all cookies** for the domain (not just the session cookie) and joins them as a cookie header string
3. The full cookie string is stored as the provider token

**Key Cookies**:
| Cookie | Purpose |
|--------|---------|
| `_EitvCloud_session` | Session token (required) |
| `tid` | Tenant identifier — always `account351-i1342` (required for routing) |
| `device_id` | Device UUID (persistent) |
| `remember_token_cloud` | Persistent login token |
| `unique_token` | Per-session unique identifier |

> **Important**: Sending only `_EitvCloud_session` is not sufficient — the server requires `tid` for routing. The Electron handler extracts all cookies at once.

## Video Resolution

- URL pattern: `spcineplay.com.br/videos/<video_id>`
- Regex: `spcineplay\.com\.br/videos/(\d+)`
- Video ID is numeric

## Content Types

Spcine serves two types of content depending on the age/tier of the video:

### Type A — Widevine DASH (newer content)
- Manifest: `https://d3kq5ljgr6gsjg.cloudfront.net/account351-i1342/video/<id>/cmaf_raw_key_avc/auto.mpd`
- DRM: Widevine via `https://spcine.drm.eitvcloud.com/BasicPlayback`
- No download headers needed (CloudFront unsigned URLs)

### Type B — AES-128 HLS (older/non-DRM content)
- Manifest: `https://www.spcineplay.com.br/videos/<id>/playlist.m3u8?format=auto`
- DRM: None (Widevine not present)
- Sessions cookies required for HLS playlist requests (proxied through the site)

## Playback Session

All playback configuration is **embedded in the video page HTML** — no separate API call needed.

**Endpoint**: `GET https://www.spcineplay.com.br/videos/<video_id>`
**Required headers**: `Cookie: <full cookie string>`, `User-Agent`, `Referer`

**JavaScript variables extracted from HTML**:
| Variable | Description |
|----------|------------|
| `medium_name` | Video title |
| `medium_url_dash` | DASH manifest URL (present only for Widevine content) |
| `medium_url_hls` | HLS manifest URL (always present) |
| `entitlement_token` | Widevine entitlement JWT (present only for DRM content) |
| `drm_proxy_url` | License server URL (present only for DRM content) |

## DRM / License

**License URL**: `https://spcine.drm.eitvcloud.com/BasicPlayback`

**License headers**:
```
Content-Type: application/octet-stream
Authorization: <entitlement_token>
```

The `entitlement_token` is a JWT with payload:
```json
{
  "tid": "account351-i1342",
  "typ": "acc",
  "uid": <user_id>,
  "cid": "account351-i1342-v<video_id>",
  "ver": 0,
  "exp": <unix_timestamp>
}
```

## Download Headers

- **Widevine DASH content**: No extra headers needed (CloudFront CDN, unsigned URLs)
- **AES-128 HLS content**: Session cookies required via `--header 'Cookie: <cookie_string>'`

The provider always passes cookies via `get_download_headers()` — they are ignored by CloudFront but required for site-proxied HLS.

## Metadata

Extracted from the video page HTML:
- **Title**: `var medium_name = "..."`
- **Description**: `<meta property="og:description" ...>`
- **Duration**: Duration text in page body (e.g., "22 min, 15 seg")
- **Year**: Extracted from description pipe-separated metadata (e.g., `| 2024 |`)

## Common Issues

### "Cannot find manifest URL" error
- **Cause**: Session cookie expired or only `_EitvCloud_session` was captured (missing `tid`)
- **Fix**: Log out and log back in via the embedded browser

### Page redirects to `/signin`
- **Cause**: No valid session cookies or missing `tid` cookie
- **Fix**: Ensure full cookie extraction — not just `_EitvCloud_session`

### AES-128 HLS download fails
- **Cause**: Session cookies not passed to N_m3u8DL-RE
- **Fix**: `get_download_headers()` must return `--header 'Cookie: ...'`

## Cover Image

The cover URL is extracted from the `og:image` meta tag in the Spcine video page HTML during `get_video_session()` and returned as `cover_url` in `get_metadata()`.
