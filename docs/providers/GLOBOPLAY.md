# Globoplay Provider

## Overview

- **Platform**: Globoplay (Grupo Globo)
- **Site**: `https://globoplay.globo.com`
- **Content**: Brazilian TV shows, series, movies, news (live & VOD)
- **DRM**: Widevine (some content is clear/unencrypted)
- **Manifest**: DASH (`.mpd`) — API returns `.m3u8`, converted to `.mpd`
- **Auth**: Email/password → GLBID token (cookie-based)

## Authentication Flow

1. User logs in via embedded browser → GLBID cookie captured automatically
2. Alternative: manual token input (paste GLBID cookie value)
3. GLBID is a Bearer token used in `Authorization` header

**Endpoints**:
- Login: `POST https://authx-api.globoid.globo.com/v1/auth/authenticate`
- Cookie name: `GLBID` — set on multiple domains (`globoplay.globo.com`, `login.globo.com`, `globo.com`)

## Video Resolution

- URL pattern: `globoplay.globo.com/v/<numeric_id>`
- Regex: `/v/(\d+)`
- Video ID is the numeric ID directly from the URL

## Playback Session

**Endpoint**: `POST https://playback.video.globo.com/v5/video-session`

**Request body**:
```json
{
  "player_type": "desktop",
  "video_id": "<id>",
  "quality": "max",
  "content_protection": "widevine",
  "vsid": "<uuid4>",
  "tz": "-03:00",
  "capabilities": { "low_latency": true, "smart_mosaic": true, "max_frame_rate": "60", "dvr": true },
  "consumption": "streaming",
  "metadata": { "name": "web", "device": { "type": "desktop", "os": {} } },
  "version": 2,
  "ts": <epoch_ms>
}
```

**Response** contains:
- `sources[].url` → manifest URL (`.m3u8` or `.mpd`)
- `sources[].type` → media type (look for "dash")
- `drm.widevine` or `protection.license_url` → license URL

## DRM / License

- **License URL**: `https://drm.globovideos.com/wvs` (default fallback)
- **License headers**: None required beyond standard Widevine challenge
- **PSSH**: Extracted from MPD init segments
- **Mixed encryption**: Some Globoplay content has unencrypted streams — the pipeline handles both transparently
- **Service certificate**: Not required (basic license exchange)

## Metadata

Metadata is assembled from three sources (priority order):
1. Frontend DOM scraping (webview): selectors like `.video-info__*`
2. Globoplay Content API: `GET https://api.globoplay.globo.com/v4/videos/{video_id}`
3. Playback session response

**Fields**: title, show_name, season_number, episode_number, episode_title, duration, description, year

## Download Headers

- CDN requires `Authorization: Bearer <GLBID>` header for manifest/segment requests
- Passed to N_m3u8DL-RE via `--header`

## Common Issues

- **GLBID expiration**: Tokens expire; re-login via browser refreshes the cookie
- **Mixed encryption**: Some videos have both encrypted and clear streams — the downloader detects and handles this
- **m3u8 → mpd conversion**: API returns HLS URLs, but we need DASH for Widevine — suffix replacement `.m3u8` → `.mpd`
- **Geo-restriction**: Content may be Brazil-only

## File Naming

- Pattern: `{show_name} - S{season}E{episode} - {episode_title}.{ext}` (series) or `{title}.{ext}` (movies)
- Sanitized via `clean_filename()` to remove filesystem-unsafe characters

## Cover Image

The cover URL is extracted from the Globoplay content API (`api.globoplay.globo.com/v4/videos/{id}`).
Fields checked in order: `cover`, `image`, `poster`, `images.landscape`, `images.poster`.
If available via frontend DOM scraping (`og:image` meta tag or `.video-poster img`), the frontend value takes priority and is passed via `set_frontend_metadata()`.
