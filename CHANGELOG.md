# Changelog

All notable changes to Cesio-138 are documented here.

---

## [1.5.0] — 2026-04-04

### Added
- **Spcine Play provider** (`spcineplay.com.br`) — full support for EiTV Cloud platform:
  - Cookie-based auth via embedded browser (all domain cookies captured, not just session)
  - Automatic detection of content type: Widevine DASH vs AES-128 HLS
  - MPD URL, HLS URL, title, and Widevine entitlement token extracted from server-rendered HTML
  - Session cookies passed as download headers for site-proxied HLS playlists
  - License auth via `Authorization: <JWT>` header to `spcine.drm.eitvcloud.com`
- **Download history persistence** — download list is now saved to disk and restored on next launch:
  - Items are only removed when explicitly deleted or cleared via "Clear Completed"
  - Downloads interrupted by closing the app are marked as failed with a clear message

### Fixed
- GitHub Actions build: `package-lock.json` sync with updated dependencies (`npm install` regenerated)
- GitHub Actions build: missing `looke` and `spcine` providers in PyInstaller hidden imports

---

## [1.4.0] — 2026-04-03

### Added
- **Looke provider** (`looke.com.br`) — full support for DRM-protected content:
  - Cookie-based auth via embedded browser (`.AspNetCore.Cookies` + `_X_LOOKE` + `dv`)
  - Auto-detection of `mm=wv` cookie to force Widevine HTML5 player mode
  - MPD and Widevine license URL extraction from play page JS
  - Deterministic device ID generation to avoid `ActivationLimitExceed` errors
  - External VTT subtitle download (subtitles are not embedded in the MPD)
  - Multi-audio support (Portuguese, Spanish, and other available tracks)
- **`get_external_subtitles()`** method on `BaseVideo` — allows providers to expose subtitle files not present in the MPD

### Fixed
- All audio tracks now download for all providers (`--select-audio best` → `--select-audio all`)
- Looke subtitles (external VTT from `captions-01.ottvs.com.br`) now download correctly
- Duplicate subtitle file prevention when both external and MPD-embedded subtitles are present

---

## [1.3.0]

### Added
- Filmicca provider support
- Series directory structure: `{show}/{Season NN}/`
- Movie subdirectory when subtitles are present
- Multi-threaded download toggle in settings

---

## [1.2.0]

### Added
- Mubi provider support
- Widevine key caching (`.keycache/`)
- SmartFilename builder with S00E00 formatting

---

## [1.1.0]

### Added
- Globoplay provider support
- Embedded Electron browser with persistent session
- Download panel with real-time log output and progress stages

---

## [1.0.0]

### Added
- Initial release
- Electron + React + Python backend architecture
- JSONL IPC over stdin/stdout between Electron and Python
- N_m3u8DL-RE + mp4decrypt pipeline
- AppImage build for Linux
