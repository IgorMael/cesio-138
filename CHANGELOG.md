# Changelog

All notable changes to Cesio-138 are documented here.

---

## [2.3.0] — 2026-06-01

### Added
- **Remove Hardsub tool**: AI-powered removal of hardcoded subtitles from video using [video-subtitle-remover](https://github.com/YaoFANGUK/video-subtitle-remover) (VSR) with optional OCR extraction via [video-subtitle-extractor](https://github.com/YaoFANGUK/video-subtitle-extractor) (VSE).
  - Auto-detects GPU (NVIDIA CUDA 12/11, AMD/Intel DirectML, CPU fallback) and installs the appropriate ML frameworks.
  - VSR and VSE are cloned from GitHub and share a single virtual environment (`{data_dir}/tools/hardsub/venv/`) to avoid duplicate PaddlePaddle downloads. Requires Python 3.9+.
  - Chunked processing splits the video with ffmpeg before inpainting; completed chunks are skipped on retry (resume support). Chunk size is configurable (5–60 min).
  - Five inpaint modes available: STTN Auto (default), STTN Detect, LaMa, ProPainter, OpenCV. The UI shows only the recommended mode by default with a "see more options" toggle.
  - Optional OCR subtitle extraction produces a `.srt` file alongside the cleaned video. Supports 12 languages (Portuguese, English, Spanish, French, German, Italian, Japanese, Korean, Chinese Simplified/Traditional, Arabic, Russian).
  - Sub-area presets: Bottom (default), Top, Center, or custom fraction coordinates (ymin/ymax/xmin/xmax).
- `tool:hardsub_check`, `tool:hardsub_install`, `tool:hardsub_run` IPC commands in the Python backend.
- `HardsubRemoveTool` React component, `useToolJobs.startHardsubRemoveJob`, `HardsubStatus` / `HardsubRunOptions` TypeScript types.
- `backend/tools/hardsub_remove.py`: GPU detection, install check, installer, chunked VSR pipeline.
- `backend/tools/vse_wrapper.py`: standalone script run inside the hardsub venv; handles VSE OCR and emits JSONL progress events.

---

## [2.2.0] — 2026-05-22

### Added
- **Criterion Channel provider**: Full support for downloading DRM-protected content from The Criterion Channel (VHX/Vimeo OTT). Auth is cookie-based (_session). Playback resolution uses a 4-step chain: play page → embed.vhx.tv → Vimeo config JSON → ExpressPlay license URL (self-authenticating, no custom headers needed).
- criterionchannel ProviderId and PROVIDERS entry in frontend types.
- _session cookie capture in the Electron cookies:getProviderToken IPC handler.
- Metadata scraping (title, year, description, cover) from Criterion Channel video pages in the embedded browser.

### Fixed
- **SSL certificate verification on Windows builds (looke.com.br)** — The v2.1.1 approach
  (SSL_CERT_FILE env var) only works on Linux/macOS where Python uses OpenSSL and respects that
  variable. On Windows, ssl.create_default_context() uses load_default_certs() (Windows cert
  store) and ignores SSL_CERT_FILE. Furthermore, looke.com.br does not send its intermediate CA
  (GlobalSign GCC R6 AlphaSSL CA 2025) in the TLS handshake at all, causing
  [SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate on every platform.
  Fixed by embedding the missing intermediate CA as a PEM constant in ackend/config.py and
  building an ssl.SSLContext (SSL_VERIFY) that combines certifi root bundle with this
  intermediate. All httpx.Client() / httpx.get() / httpx.post() calls pass
  erify=SSL_VERIFY. The intermediate cert expires 2027-05-21.
- **
pm run electron:dev blank screen on Windows** — The lectron:dev npm script passed
  --ozone-platform=x11 to Electron, which is a Linux-only Wayland/X11 flag. On Windows this
  caused the Chromium renderer to fail, producing a blank window. Removed the flag.
- **Settings page footer showed wrong version** — The About section in SettingsPanel was
  hardcoded as v2.0.1. It now reads __APP_VERSION__ injected by Vite at build/dev time from
  package.json, so it always matches the actual release version.

---


## [2.1.0] — 2026-05-13

### Added
- **Cover image download**: A "Cover" button now appears in the browser overlay when a video page is detected. Clicking it downloads the poster/thumbnail image to the configured output directory.
- `cover_url` field added to `VideoMetadata` interface (TypeScript) and all provider `get_metadata()` returns (Python).
- `cover:download` IPC handler in the Electron main process uses `net.fetch` to download and save the image.
- Cover URL scraping via `og:image` meta tag added to all BrowserPanel scrapers (Globoplay, Mubi, Filmicca, Looke). Spcine cover extracted server-side from the video page HTML.
- Globoplay backend also checks `cover`, `image`, `poster`, `images.landscape`, `images.poster` fields from the content API.
- Mubi backend checks `still_url`, `poster`, `image`, `stills.standard` fields from the film API.
- Auto-scrape of cover URL triggered 1.5 s after page load when a video URL is detected.

---

## [2.0.1] — 2026-04-07

### Changed
- Fixed bugs
- Progress bar tools

### Build
- `build-dist.sh`: replaced PyInstaller invocation with Nuitka; now installs
  `nuitka` and `ordered-set` into the venv and outputs to `tmp/nuitka-build/`.
- `.github/workflows/build.yml`: added `gcc/g++/patchelf` install step for Linux
  (required by Nuitka); replaced `pyinstaller` step with `python -m nuitka ...` step.
- `frontend/package.json`: added `javascript-obfuscator` dev dependency; build
  script now runs `node scripts/obfuscate-electron.mjs` after TypeScript compilation.

---

## [2.0.0] — 2026-04-06

### Changed
- **Backend compiler: PyInstaller → Nuitka** — the Python backend is now compiled
  to native machine code via Nuitka (Python → C → binary), replacing the previous
  PyInstaller freeze. This eliminates bytecode extraction attacks (pyinstxtractor,
  decompyle3) and produces a genuinely compiled binary. Build time is longer but
  the resulting binary is significantly harder to reverse engineer.
- **Frontend renderer obfuscation** — production Vite builds now apply
  `javascript-obfuscator` to all JS chunks via a custom Vite plugin: RC4 string
  encryption, control flow flattening, dead code injection, and self-defending
  code. Source maps are disabled in production.
- **Electron main process obfuscation** — `main.js`, `python-bridge.js`, and
  `preload.cjs` are obfuscated after TypeScript compilation using a new
  post-build script (`frontend/scripts/obfuscate-electron.mjs`).
- **DevTools blocked in production** — the Electron renderer DevTools panel is
  automatically closed if opened in a production build.
- **Frontend version bumped to v2.0.0** (Settings panel updated).

### Build
- `build-dist.sh`: replaced PyInstaller invocation with Nuitka; now installs
  `nuitka` and `ordered-set` into the venv and outputs to `tmp/nuitka-build/`.
- `.github/workflows/build.yml`: added `gcc/g++/patchelf` install step for Linux
  (required by Nuitka); replaced `pyinstaller` step with `python -m nuitka ...` step.
- `frontend/package.json`: added `javascript-obfuscator` dev dependency; build
  script now runs `node scripts/obfuscate-electron.mjs` after TypeScript compilation.

---

## [1.7.2] — 2026-04-04

### Fixed
- Windows: fix subtitle-burning path escaping that caused ffmpeg to reject
  subtitle file paths on Windows (convert subtitle path to POSIX and escape
  the drive-colon so ffmpeg's `subtitles`/`ass` filters accept the path).
- Burn Subtitles: improved robustness when using external SRT/ASS files and
  clearer failure reporting when ffmpeg fails during the burn step.
- UI: Activity panel now remains visible while using the Tools view and will
  automatically open when a tool job is started.

### Changed
- Frontend version bumped to **v1.7.2** (Settings panel updated).

---

## [1.7.0] — 2026-04-04

### Added
- **Burn Subtitles tool** — hardcodes a subtitle track directly into the video frames:
  - Automatically probes audio and subtitle streams after selecting a file (MKV, MP4, TS, …)
  - Two subtitle sources: **embedded track** (any codec extractable by ffmpeg: SRT, ASS, PGS…) or **external file** (SRT, ASS, SSA, VTT, SUB, …)
  - Audio track selector — choose which audio track to keep in the output
  - Re-encodes video with `libx264 -crf 18 -preset fast`; audio is stream-copied
  - Real-time progress bar driven by ffmpeg time parsing
  - Output placed alongside the source file with a `_hardcoded` suffix
- **Tools component architecture** — tool implementations now live in `frontend/src/components/tools/` (one file per tool) for better scalability
- **`tool:probe_tracks` IPC command** — probes audio/subtitle streams of any video file via ffprobe and returns metadata
- **`tool:burn_subs` IPC command** — drives the burn pipeline with streaming `tool_log` / `tool_progress` / `tool_done` / `tool_error` events

### Fixed
- Settings panel footer showing outdated version (v1.4.0) and incomplete provider list (Globoplay, Mubi, Filmicca only) — now shows v1.7.0 and all five providers

---

## [1.6.0] — 2026-05-17

### Added
- **Tools module** — new sidebar section for built-in video/audio utilities, designed to be extended with future tools:
  - **Trim Video** — remove seconds from the start and/or end of any video file using ffmpeg stream-copy (lossless, fast). Supports any container (MKV, MP4, TS, …). Output is placed alongside the source file with a `_trimmed` suffix.
  - Scalable tool registry in `frontend/src/components/ToolsPanel.tsx` — adding a new tool requires only a React component + a backend IPC handler.
- **`dialog.chooseFile` IPC** — file picker exposed to the renderer for selecting input files in tool UIs.
- **`backend/tools/`** package — hosts standalone processing tools (`trim.py`). Each tool emits `tool_log`, `tool_progress`, `tool_done`, and `tool_error` IPC events.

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
