# Filmicca Provider

## Overview

- **Platform**: Filmicca (powered by Magine TV)
- **Site**: `https://assista.filmicca.com.br`
- **Content**: Curated art-house and classic films (VOD only, no series)
- **DRM**: Widevine
- **Manifest**: DASH (`.mpd`) via Magine preflight API
- **Auth**: Email/password or JWT token captured from embedded browser

## Authentication Flow

1. User logs in via embedded browser at `assista.filmicca.com.br`
2. Electron intercepts `Authorization: Bearer <jwt>` from requests to `client-api.magine.com/*`
3. JWT is stored as the Filmicca token
4. Alternative: manual token input in Settings

**Endpoints**:
- Login: `POST https://client-api.magine.com/api/login/v2/auth/email`
- Fixed app access token: `Magine-AccessToken: 6dcea280-6cab-489e-bd11-95d41467bf43`

**Session headers** (all requests to Magine API):
- `Authorization: Bearer <jwt>`
- `Magine-AccessToken: 6dcea280-6cab-489e-bd11-95d41467bf43`
- `Origin: https://assista.filmicca.com.br`
- `Referer: https://assista.filmicca.com.br/`

## Video Resolution (Critical)

- URL pattern: `assista.filmicca.com.br/watch/<UUID>`
- Regex: `filmicca\.com\.br/watch/([0-9a-f-]{36})`
- **IMPORTANT**: The UUID in the URL is the "magineId" (watch page ID), **NOT** the playable asset ID

### Asset ID Resolution

The watch page UUID must be resolved to the real VOD asset ID via Apollo SSR cache:

1. Fetch the watch page HTML: `GET https://assista.filmicca.com.br/watch/<magineId>`
2. Find `"ViewableInterface:<magineId>":` in the embedded Apollo state
3. Extract `defaultPlayable.__ref` → `"Playable:<vod-uuid>"`
4. Use the `<vod-uuid>` as the asset ID for entitlement/preflight

**Why scoped search matters**: The HTML contains both the movie's `ViewableInterface` and Trailer entries. A global search for `defaultPlayable` may match the Trailer's playable ID instead of the movie's. The search **MUST** be scoped to the `ViewableInterface:<magineId>` entry.

**Fallback**: If resolution fails, the original magineId is used (may cause 404).

## Playback Session

Two-step process:

### Step 1: Entitlement
**Endpoint**: `POST https://client-api.magine.com/api/entitlement/v2/asset/<asset_id>`

Returns an entitlement JWT token.

### Step 2: Preflight
**Endpoint**: `POST https://client-api.magine.com/api/playback/v1/preflight/asset/<asset_id>`

**Headers** (all required):
```
Authorization: Bearer <session_jwt>
Magine-Play-DeviceId: <random_nanoid_21>
Magine-Play-DeviceModel: chrome 133.0 / windows 10
Magine-Play-DevicePlatform: chrome
Magine-Play-DeviceType: web
Magine-Play-DRM: widevine
Magine-Play-Protocol: dashs
Magine-Play-EntitlementId: <entitlement_jwt>
Content-Type: text/plain;charset=UTF-8
```

**Response** contains:
- `playlist` → MPD manifest URL
- `license` → license URL
- `headers` → dict of `magine-play-*` headers for license requests

## DRM / License

- **License URL**: `https://client-api.magine.com/api/playback/v1/widevine/license` (from preflight response)
- **License headers**: Magine play headers from the preflight response + `Authorization` + `Magine-AccessToken`
- **Service certificate**: Required — uses `\x08\x04` certificate request before license exchange
- **PSSH**: Extracted from MPD init segments (preferred) or MPD XML `ContentProtection` elements

### License Header Construction

```python
headers = {
    "User-Agent": USER_AGENT,
    "Origin": "https://assista.filmicca.com.br",
    "Referer": "https://assista.filmicca.com.br/",
    **preflight_response["headers"],  # magine-play-* headers
    "Authorization": f"Bearer {session_jwt}",
    "Magine-AccessToken": FILMICCA_ACCESS_TOKEN,
}
```

## Metadata

- Source: Frontend DOM scraping only (no metadata API)
- **Title**: `<h1>` element on watch page
- **Year/Duration/Genres**: Info line text (e.g., "2006 | 1h 39min | Drama")
- **Description**: `<span>` with specific class containing film description

## Download Headers

- CDN uses **unsigned URLs** — no Authorization header needed for segment downloads
- `get_download_headers()` returns empty list

## Common Issues

- **magineId ≠ asset ID**: The URL UUID is NOT the playable VOD ID. Must resolve via Apollo cache
- **Trailer contamination**: Apollo cache contains Trailer entries with their own `defaultPlayable`. Must scope regex to `ViewableInterface:<magineId>` entry
- **Entitlement required**: Must get entitlement JWT before preflight
- **Device ID**: Random 21-char nanoid generated per session
- **Service certificate exchange**: Widevine license requires `\x08\x04` service cert request first — without it, license request returns 400
- **shaka-packager segfault**: Large binary-merged files from N_m3u8DL-RE crash shaka-packager. Use mp4decrypt (Bento4) instead

## File Naming

- Pattern: `{title}.{ext}` (Filmicca has films only, no series)
- Sanitized via `clean_filename()`

## Cover Image

Filmicca has no backend metadata API. The cover URL is scraped from the `og:image` meta tag in the watch page DOM and passed to the backend via `set_frontend_metadata()` as `cover_url`.
