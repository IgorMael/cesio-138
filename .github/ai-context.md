# AI Context — Cesio-138

This directory helps AI assistants navigate the codebase efficiently.

## Project Overview

Cesio-138 is an Electron + Python streaming video downloader with an embedded browser.
It supports multiple streaming providers via a modular architecture.

## Key Documentation

| Topic | File |
|-------|------|
| Architecture & design decisions | [docs/PROJECT.md](../../docs/PROJECT.md) |
| Adding new providers | [docs/EXTENDING.md](../../docs/EXTENDING.md) |
| DRM/Widevine reference | [docs/REFERENCE.md](../../docs/REFERENCE.md) |
| CDM extraction guide | [docs/CDM_EXTRACTION.md](../../docs/CDM_EXTRACTION.md) |
| Build instructions | [docs/BUILD.md](../../docs/BUILD.md) |
| Tools module | [docs/tools/TRIM.md](../../docs/tools/TRIM.md), [docs/tools/BURN_SUBS.md](../../docs/tools/BURN_SUBS.md) |

## Provider-Specific Documentation

| Provider | Doc | Backend | Frontend Config |
|----------|-----|---------|-----------------|
| Globoplay | [docs/providers/GLOBOPLAY.md](../../docs/providers/GLOBOPLAY.md) | [backend/providers/globoplay.py](../../backend/providers/globoplay.py) | `types.ts` → `PROVIDERS.globoplay` |
| Filmicca | [docs/providers/FILMICCA.md](../../docs/providers/FILMICCA.md) | [backend/providers/filmicca.py](../../backend/providers/filmicca.py) | `types.ts` → `PROVIDERS.filmicca` |
| Mubi | [docs/providers/MUBI.md](../../docs/providers/MUBI.md) | [backend/providers/mubi.py](../../backend/providers/mubi.py) | `types.ts` → `PROVIDERS.mubi` |
| Looke | [docs/providers/LOOKE.md](../../docs/providers/LOOKE.md) | [backend/providers/looke.py](../../backend/providers/looke.py) | `types.ts` → `PROVIDERS.looke` |

## Code Navigation

### Backend (Python)
- **Entry point**: `backend/main.py` (IPC mode) / `backend/__main__.py` (CLI)
- **Download pipeline**: `backend/downloader.py` — orchestrates auth → DRM → download → mux
- **Provider base classes**: `backend/providers/base.py` — `BaseAuth` + `BaseVideo` interfaces
- **DRM handling**: `backend/drm/widevine.py` (key retrieval), `backend/drm/pssh.py` (PSSH extraction)
- **Config**: `backend/config.py` — paths, binary resolution, global settings
- **Cache**: `backend/cache.py` — key cache, filename sanitization

### Frontend (TypeScript/React)
- **App shell**: `frontend/src/App.tsx` — state management, provider/download coordination
- **Types & providers**: `frontend/src/types.ts` — `PROVIDERS` config, `AppSettings`, interfaces
- **Embedded browser**: `frontend/src/components/BrowserPanel.tsx` — webview, URL detection, metadata scraping
- **Sidebar**: `frontend/src/components/Sidebar.tsx` — provider switching, navigation
- **Settings**: `frontend/src/components/SettingsPanel.tsx` — output, auth, WVD management
- **Downloads**: `frontend/src/components/DownloadPanel.tsx` — progress, status display

### Electron
- **Main process**: `frontend/electron/main.ts` — window, IPC handlers, settings persistence, cookie capture
- **Python bridge**: `frontend/electron/python-bridge.ts` — subprocess management, IPC protocol
- **Preload**: `frontend/electron/preload.cts` — context bridge API

### External Binaries (`app-data/bin/`)
- `N_m3u8DL-RE` — DASH/HLS downloader with decryption support
- `mp4decrypt` — Bento4 CENC decryption (primary decryption engine)
- `shaka-packager` — Alternative decryption (segfaults on large merged files)
- `ffmpeg` / `ffprobe` — Media processing and muxing
- `mkvmerge` — MKV container muxing

## Common Tasks

### Adding a new provider
See [docs/EXTENDING.md](../../docs/EXTENDING.md) for the full guide. Key files to modify:
1. Create `backend/providers/<name>.py` (implement `BaseAuth` + `BaseVideo`)
2. Add provider to `frontend/src/types.ts` → `PROVIDERS` and `ProviderId`
3. Add cookie capture in `frontend/electron/main.ts` (if needed)
4. Add metadata scraping in `frontend/src/components/BrowserPanel.tsx`
5. Add hidden import in CI build (`.github/workflows/build.yml`)

### Debugging download failures
1. Check `temp_data/error_log` for download errors
2. Provider docs in `docs/providers/` describe known issues per platform
3. Key cache at `~/.config/cesio-138/.keycache/keys.json` — clear if stale keys suspected
4. Common: token expired, PSSH mismatch, license headers wrong, binary not found
