# Looke Provider

## Overview

- **Platform**: Looke (OTT VS platform)
- **Site**: `https://looke.com.br`
- **Content**: Movies, series — Brazilian and international catalog
- **DRM**: Widevine (CENC)
- **Manifest**: DASH (`.ism/.mpd`) via ISM/DASH hybrid
- **Auth**: Cookie-based (ASP.NET Core session cookies)

## Authentication Flow

1. User logs in via embedded browser → `.AspNetCore.Cookies` captured automatically
2. `_X_LOOKE` cookie contains user metadata (EncUserID, PlanID, etc.)
3. `dv` cookie is the persistent device UUID — **must be reused** to avoid activation limit errors

**Key Cookies**:
| Cookie | Purpose |
|--------|---------|
| `.AspNetCore.Cookies` | Session token (auth) |
| `_X_LOOKE` | User metadata (EncUserID, PlanID, email, profile) |
| `dv` | Persistent device UUID — prevents device limit issues |
| `mm` | Media mode (`wv` = Widevine, `pr` = PlayReady, `sl` = Silverlight) — set to `wv` |

## Video Resolution

- URL pattern: `looke.com.br/detalhes/<numeric_media_id>`
- Regex: `looke\.com\.br/detalhes/(\d+)`
- Media ID is the numeric ID from the URL

## Playback Session

**Flow**: The play page at `/History/Play?m=<media_id>` returns HTML containing the player initialization scripts. The `mm=wv` cookie forces the Widevine HTML5 player (vs. Silverlight fallback).

**Endpoint**: `GET https://looke.com.br/History/Play?m=<media_id>`

**Required cookies**: `.AspNetCore.Cookies`, `mm=wv`, `_X_LOOKE`, `dv`

**Response** contains (embedded in JS):
- `playPageForDash.load('<mpd_url>', security, ...)` → MPD manifest URL
- `var security = {"url":"...","drm":"com.widevine.alpha","uid":"...","dev":"..."}` → License config

**MPD URL pattern**: `https://asset-01.ottvs.com.br/asset/filtro480/<...>/std-<media_id>/<uuid>/<hash>_02.ism/.mpd`

## Service API Routes

Looke uses the OTTVS platform. API routing is discovered via:
`GET https://static-assets.ottvs.com.br/looke/route_overrides_tv.json`

Key routes (for reference — not used in current implementation):
- `/GetMediaUrl`: `https://looke-service.ottvs.com.br/v1/browser/GetMediaUrl`
- `/GetPlayerPlaylist`: `https://looke-service-media.ottvs.com.br/v1/browser/GetPlayerPlaylist`
- `/Entitle`: `https://looke-service-media.ottvs.com.br/v1/browser/Entitle`
- `/FindMediaWithUserInformationAsync`: `https://looke-service-media.ottvs.com.br/v1/browser/FindMediaWithUserInformationAsync`

> Note: These APIs require a service-level auth token (not the browser session cookie). Current implementation uses the play page HTML scraping approach instead.

## DRM / License

- **License URL**: `https://license.ottvs.com.br/widevine/api/LicenseProxy?userId=<EncUserID>&deviceId=<deviceId>`
- **License headers**: Standard browser headers with `Origin: https://looke.com.br`
- **Service certificate**: Supported — server responds to `\x08\x04` challenge
- **PSSH**: Extracted from MPD init segments
- **Device activation limit**: Looke enforces a device limit. The `dv` cookie must be passed consistently to reuse the same device registration.

## Metadata

Metadata extracted from:
1. Frontend DOM scraping (og:title, og:description meta tags)
2. Details page (`/detalhes/<media_id>`) HTML parsing

**Fields**: title, year (from og:title like "Title (2022)"), description

## Download Headers

- CDN uses unsigned URLs — no auth headers needed for segment downloads
- N_m3u8DL-RE downloads directly without extra headers

## Common Issues

- **SSL certificate errors on Windows builds**: If you get `[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed` when running the compiled executable on Windows, this is caused by Python's `ssl.create_default_context()` loading from the Windows certificate store (via `load_default_certs()`) instead of certifi. Setting `SSL_CERT_FILE` (the v2.1.1 approach) is an OpenSSL mechanism that Windows Python ignores. Fixed in **v2.1.2**: all `httpx.Client()` instances and standalone `httpx.get()`/`httpx.post()` calls now explicitly pass `verify=SSL_VERIFY` (the certifi CA bundle path exported from `backend.config`), bypassing the Windows cert store on all platforms. Build must include `--include-package=certifi --include-package-data=certifi` in the Nuitka invocation (already present in `build-dist.sh` and `build.yml`).
- **Device limit**: If you get "ActivationLimitExceed", ensure the `dv` cookie is being passed. Clear old devices in your Looke account settings.
- **Session expiration**: `.AspNetCore.Cookies` expire — re-login via browser to refresh
- **Silverlight fallback**: Without the `mm=wv` cookie, the play page returns a Silverlight player with no DASH URLs
- **Resolution**: Content may be limited to 480p/720p depending on subscription plan and content
- **Geo-restriction**: Content is Brazil-only

## File Naming

- Pattern: `{title}.{ext}` (movies) or `{show_name} - S{season}E{episode} - {episode_title}.{ext}` (series)
- Year is stripped from title (e.g., "Cheios de Graça (2022)" → "Cheios de Graça")
- Sanitized via `clean_filename()`

## Cover Image

The cover URL (`cover_url`) is extracted from the `og:image` meta tag in the Looke details page HTML, stored as `meta["image"]` in `_fetch_details()`, and returned as `cover_url` in `get_metadata()`.
