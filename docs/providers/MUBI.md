# Mubi Provider

## Overview

- **Platform**: Mubi
- **Site**: `https://mubi.com`
- **Content**: Curated art-house and classic films (VOD only)
- **DRM**: Widevine via DRMtoday (castLabs)
- **Manifest**: DASH (`.mpd`) via secure URL API
- **Auth**: Session token from `lt` cookie (login token)

## Authentication Flow

1. User logs in via embedded browser at `mubi.com`
2. `lt` (login token) cookie is captured from `mubi.com` or `api.mubi.com`
3. Used as Bearer token for all API requests

**Cookie capture domains**: `mubi.com`, `api.mubi.com`

## Video Resolution

- URL pattern: `mubi.com/[locale/]films/<slug>`
- Regex: `mubi\.com/(?:\w{2}\/)?films/([^/?\s]+)`
- URL contains a **slug** (e.g., `the-pianist`), not a numeric ID

### Slug → Numeric ID Resolution

1. `GET https://api.mubi.com/v3/films/<slug>` → returns film JSON with `id` field
2. Numeric `id` is used for all subsequent API calls

## Playback Session

### Step 1: Start Viewing
**Endpoint**: `POST https://api.mubi.com/v3/films/<film_id>/viewing`

Creates a viewing session.

### Step 2: Get Secure URL
**Endpoint**: `GET https://api.mubi.com/v3/films/<film_id>/viewing/secure_url`

**Response** contains:
- `url` or `secure_url` → MPD manifest URL (signed, time-limited)
- `drm.asset_id` → DRMtoday asset identifier
- `mux.viewer_user_id` → user ID for DRMtoday custom data

**API headers** (all requests):
```
Authorization: Bearer <lt_token>
CLIENT: web
Client-Country: BR
Client-Accept-Video-Codecs: h265,vp9,h264
Client-Accept-Audio-Codecs: aac
Origin: https://mubi.com
Referer: https://mubi.com/
```

## DRM / License (DRMtoday)

- **License URL**: `https://lic.drmtoday.com/license-proxy-widevine/cenc/`
- **License system**: DRMtoday by castLabs
- **License response format**: JSON `{"status":"OK","license":"<base64>"}` — must extract and base64-decode the `license` field

### x-dt-custom-data Header

The DRMtoday license request requires an `x-dt-custom-data` header containing base64-encoded JSON:

```json
{
  "userId": <mux_viewer_user_id>,
  "sessionId": "<lt_token>",
  "merchant": "mubi"
}
```

**Full license headers**:
```python
headers = {
    "Content-Type": "application/octet-stream",
    "x-dt-custom-data": base64encode(json.dumps({
        "userId": session["mux"]["viewer_user_id"],
        "sessionId": lt_token,
        "merchant": "mubi",
    })),
}
```

### DRMtoday License Response Handling

Unlike standard Widevine, DRMtoday wraps the license in JSON. The Widevine module must:
1. POST the challenge to the license URL with the custom data header
2. Parse the JSON response
3. Extract and base64-decode the `license` field
4. Pass the decoded bytes back to the CDM

## Metadata

- Primary source: Mubi API film data (`GET /v3/films/<slug>`)
- **Fields**: title, original_title, year, duration, short_synopsis, excerpt, directors

## Download Headers

- CDN uses **signed URLs** — no Authorization header needed for segment downloads
- `get_download_headers()` returns empty list

## Common Issues

- **Slug-based URLs**: Must resolve slug → numeric ID before API calls
- **DRMtoday JSON response**: License response is NOT raw Widevine bytes — must unwrap from JSON
- **x-dt-custom-data**: Must be base64-encoded JSON with correct merchant, userId, sessionId
- **lt cookie expiration**: Session tokens expire; re-login via browser refreshes the cookie
- **Locale prefix**: URLs may have `/en/`, `/pt/`, etc. before `/films/` — regex handles this
- **Service certificate**: May be required depending on content

## File Naming

- Pattern: `{title}.{ext}` (Mubi has films only, no series)
- Title from API: `title` or `original_title` field
- Sanitized via `clean_filename()`

## Cover Image

The cover URL is extracted from the Mubi film data API (`api.mubi.com/v3/films/{slug}`).
Fields checked in order: `still_url`, `poster`, `image`, `stills.standard`.
