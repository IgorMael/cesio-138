# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development commands

```bash
# Python backend (from repo root)
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# CLI mode — test a single URL directly
python -m backend.main <video_url>

# Frontend (from frontend/)
cd frontend && npm install
npm run dev                    # Vite dev server only (no Electron, no obfuscation)
npm run electron:dev           # Full Electron app in dev mode
npm run build                  # Production build: tsc + Vite + Electron obfuscation
npm run electron:build         # Full build + electron-builder packaging

# Distribution build (from repo root)
./build-dist.sh                # Self-contained release for current platform
./build-dist.sh --skip-bins    # Skip downloading external binaries
```

## Architecture

**Cesio-138** is an Electron + React + Python desktop app for downloading DRM-protected streaming video. The Electron main process spawns a Python backend as a child process; they communicate via newline-delimited JSON over stdin/stdout.

### Python venvs

There are two virtual environments due to a dependency conflict:
- **`venv/`** — Runtime backend. Uses `protobuf~=4.25` and `construct==2.8.8` (pywidevine requires these exact ranges).
- **`venv-keydive/`** — One-time CDM extraction only. Uses `protobuf>=5.29` and `construct>=2.10` (keydive requires newer versions). Not needed for normal development — only when extracting a new `device.wvd`.

### IPC protocol (Python backend)

The Python backend (`backend/main.py`) runs in IPC mode with `--ipc`. It reads JSON commands from stdin and writes JSON events to stdout. Each command has a `"cmd"` field:

| Command | Purpose |
|---------|---------|
| `ping` | Health check → `{"event": "pong"}` |
| `detect_provider` | Match URL against known provider patterns |
| `get_video_info` | Fetch title, MPD URL, license URL |
| `download` | Full pipeline: auth → DRM → download → mux |
| `tool:trim` | Lossless trim of video/audio files |
| `tool:probe_tracks` | Inspect subtitle/audio tracks in a file |
| `tool:burn_subs` | Hardcode subtitles into video (re-encode) |

Events sent back include: `ready`, `pong`, `provider_detected`, `video_info`, `progress`, `download_output`, `log`, `done`, `error`, `tool_done`, `tool_tracks`, `tool_error`.

Long-running commands (`download`, `tool:*`) are dispatched in a daemon thread so the IPC loop stays responsive. Never block the main IPC thread on long operations.

### Download pipeline (`backend/downloader.py`)

1. Fetch video info (MPD URL, license URL, metadata)
2. Check key cache — if cached by MPD URL, skip DRM request
3. If DRM: extract PSSH from MPD → request Widevine keys via pywidevine → cache keys
4. Download subtitles (external + MPD-embedded) in a sub-only pass
5. Run N_m3u8DL-RE with `--key` args and `--decryption-engine MP4DECRYPT`
6. Move subtitles to final output directory

Directory layout: series go to `{output_dir}/{show_name}/Season {NN}/`, movies with subs to `{output_dir}/{title}/`, single videos flat in output dir.

### Provider architecture

Providers live in `backend/providers/` and implement two ABCs from `backend/providers/base.py`:

- **`BaseAuth`** — `login()`, `get_video_session()`, `request_headers()`, `get_download_headers()` (return `['--header', 'Name: Value']` args for N_m3u8DL-RE)
- **`BaseVideo`** — `get_mpd_url()`, `get_license_url()`, `get_title()`, `get_filename()`, `get_metadata()`

Optional overrides: `get_license_headers()` (custom Widevine license headers), `get_external_subtitles()` (subtitles not in MPD), `set_frontend_metadata()` (accept scraped metadata from the browser).

The factory functions in `main.py` (`create_auth`, `create_video`) dispatch to provider implementations.

**When adding a new provider, you must update ALL of these files:**
1. Create `backend/providers/<name>.py` implementing `BaseAuth` + `BaseVideo`
2. Add to `frontend/src/types.ts` — `ProviderId` union type and `PROVIDERS` record
3. Add to `backend/main.py` — import, `create_auth`, `create_video`, and `detect_provider`/`run_cli` if needed
4. Add cookie capture in `frontend/electron/main.ts` — `cookies:getProviderToken` handler
5. Add metadata scraping in `frontend/src/components/BrowserPanel.tsx`
6. **Critically: add `--include-module=backend.providers.<name>` to BOTH `build-dist.sh` AND `.github/workflows/build.yml`** — Nuitka's onefile build only includes modules listed explicitly; missing this means the provider silently fails in production builds.

### Electron process architecture

- **Main process** (`frontend/electron/main.ts`): Creates BrowserWindow (frameless, dark theme), manages the Python bridge, handles all IPC handlers. Uses `session.fromPartition('persist:gdown')` for a persistent webview session with Chrome UA spoofing. Intercepts `client-api.magine.com` requests via `webRequest.onBeforeSendHeaders` to capture Filmicca JWT tokens. Persists settings to `settings.json` and download history to `download-history.json` in the user data directory. Blocks DevTools in production builds.
- **Preload** (`frontend/electron/preload.cts`): Exposes `window.electronAPI` via contextBridge. This API is only available inside Electron — it is `undefined` in a regular browser. All renderer code must null-check `window.electronAPI` before use.
- **Python bridge** (`frontend/electron/python-bridge.ts`): Spawns Python as child process, parses JSONL stdout lines with readline, emits events. Auto-restarts after 2s delay on unexpected exit. Resolves Python binary: bundled `cesio-backend` (production) → venv Python (dev) → system `python3`. Sets `CESIO_DATA_DIR` env var so the backend uses Electron's user data directory.
- **Renderer** (`frontend/src/`): React + TypeScript + Vite + Tailwind. App.tsx is the main state coordinator. The renderer always renders inside Electron, but during development `npm run dev` (Vite-only) the `electronAPI` will be unavailable — this is normal.

### Frontend hooks

- **`usePython`** — Singleton IPC bridge. Exposes `send(command)` and `subscribe(callback)`. Callbacks receive all Python events; each hook filters by `data.id`.
- **`useCookies`** — Polls cookie state every 3 seconds via `cookies:getProviderToken` IPC. Returns per-provider token state and `partition` string (`'persist:gdown'`).
- **`useDownloads`** — Manages download queue state. Subscribes to Python events filtered by download ID. Persists to `download-history.json` (debounced 500ms). On app restart, in-progress downloads are marked as `error`.
- **`useToolJobs`** — Same pattern for tool jobs (trim, burn_subs).

### Debug logging

`frontend/src/debug.ts` provides structured console logging. Enabled by default in dev mode (`import.meta.env.DEV`). Toggle at runtime via `window.__GDOWN_DEBUG = true/false` in DevTools console. All hooks use `debug.log(tag, message, ...data)` with tags like `'python'`, `'cookies'`, `'download'`, `'browser'`.

### Auth flow (Electron → backend)

1. User logs in via embedded `<webview>` — cookies persist in `persist:gdown` partition
2. `useCookies` polls every 3s, calls `cookies:getProviderToken` IPC handler
3. Main process reads cookies from the webview session (provider-specific: GLBID for Globoplay, `lt` for Mubi, `.AspNetCore.Cookies` for Looke, all cookies for Spcine)
4. Filmicca is special: JWT token is captured via `webRequest.onBeforeSendHeaders` intercepting `client-api.magine.com` requests in real-time
5. Token is passed to Python backend via the `download` IPC command
6. Backend's `create_auth()` uses the token to authenticate API calls

### Build and obfuscation

Production builds apply three layers of obfuscation:
- **Renderer JS**: Vite plugin (`vite.config.ts`) runs `javascript-obfuscator` on output chunks
- **Electron main process**: `frontend/scripts/obfuscate-electron.mjs` obfuscates `main.js`, `python-bridge.js`, `preload.cjs`
- **Python backend**: Nuitka compiles to native machine code (`--onefile`). All provider and DRM modules must be listed with `--include-module` — Nuitka only includes modules it can statically trace, and dynamic imports or factory patterns may be missed.

Dev mode (`npm run dev`, `npm run electron:dev`) runs unobfuscated. The obfuscation plugins only activate in production Vite mode.

### Binary resolution (`backend/config.py`)

External binaries (N_m3u8DL-RE, mp4decrypt, shaka-packager, ffmpeg, mkvmerge) are discovered in order: `$CWD/bin/` → bundled `bin/` → `app-data/bin/` → `~/.local/bin/` → `PATH`. The `bin/` directory is prepended to PATH so child processes (N_m3u8DL-RE calling ffmpeg/mkvmerge) find the bundled copies. The `CWD`-based search exists because Electron spawns Python with `cwd=projectRoot`.

### Configuration and data directories

- `~/.config/cesio-138/` (Linux), `%APPDATA%/Cesio-138/` (Windows) — user data, settings, WVD, key cache, download history
- `device.wvd` is auto-migrated from legacy project root to the data dir on first run
- Key cache at `.keycache/keys.json` caches KID:KEY pairs by MPD URL
- Settings at `settings.json`, download history at `download-history.json`
- The `CESIO_DATA_DIR` env var overrides the data directory (set by Electron's Python bridge)

### CesiumWVD (`CesiumWVD/`)

Separate project for Widevine CDM management. Not part of the main build. Contains its own README.

## External binaries

Bundled in `app-data/bin/` during build:
- **N_m3u8DL-RE** — DASH/HLS downloader (primary download engine)
- **mp4decrypt** (Bento4) — CENC decryption (primary engine; the code explicitly uses `--decryption-engine MP4DECRYPT`)
- **shaka-packager** — Alternative decryption (not used by default; segfaults on large merged files)
- **ffmpeg / ffprobe** — Media processing and muxing
- **mkvmerge** — MKV container muxing (from mkvtoolnix)

## Key files

| File | Role |
|------|------|
| `backend/main.py` | CLI/IPC entry, provider factory, all IPC command handlers |
| `backend/downloader.py` | Download pipeline orchestration |
| `backend/config.py` | Global config, paths, binary resolution, provider URL patterns |
| `backend/providers/base.py` | Abstract base classes for providers |
| `backend/drm/widevine.py` | Widevine license key retrieval via pywidevine |
| `backend/drm/pssh.py` | PSSH extraction from MPD manifests and init segments |
| `frontend/electron/main.ts` | Electron main process, all IPC handlers, cookie capture, webRequest interception |
| `frontend/electron/python-bridge.ts` | Python subprocess management, auto-restart, binary resolution |
| `frontend/electron/preload.cts` | Context bridge — `window.electronAPI` definition |
| `frontend/src/App.tsx` | React root — state management, provider/download/tool coordination |
| `frontend/src/types.ts` | All shared TypeScript types, `PROVIDERS` config, `ProviderId` type |
| `frontend/src/components/BrowserPanel.tsx` | Embedded `<webview>` with per-provider metadata scraping |
| `frontend/src/debug.ts` | Structured console logging, gated by `window.__GDOWN_DEBUG` |
| `frontend/src/hooks/usePython.ts` | IPC bridge hook — `send`/`subscribe` |
| `frontend/src/hooks/useCookies.ts` | Cookie polling hook (3s interval) |
| `frontend/src/hooks/useDownloads.ts` | Download queue state + history persistence |
| `build-dist.sh` | Full distribution build (Nuitka + external binaries + Electron) |
| `.github/workflows/build.yml` | CI: multi-platform build on push to version tags |

## Documentation

- `docs/PROJECT.md` — Architecture and design decisions (note: section 4 claims shaka-packager is preferred over mp4decrypt, which is stale — the code actually uses mp4decrypt as primary)
- `docs/EXTENDING.md` — Step-by-step guide for adding new streaming providers
- `docs/REFERENCE.md` — DRM/Widevine technical reference (note: code patterns here reference the old single-file architecture, not current `backend/` package)
- `docs/CDM_EXTRACTION.md` — How to extract a Widevine CDM from Android
- `docs/BUILD.md` — Windows build procedure (PowerShell); note: contains duplicated sections
- `docs/providers/` — Per-provider reference docs (Globoplay, Filmicca, Mubi, Looke, Spcine)
- `docs/tools/` — Trim Video and Burn Subtitles tool documentation
