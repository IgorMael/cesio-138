# gdown — Globoplay Video Downloader

## Purpose

`gdown` downloads video content from **Globoplay** (globoplay.globo.com), Brazil's largest streaming platform operated by Grupo Globo. It handles both unencrypted and Widevine DRM-encrypted content, producing MP4 files with video, audio, and subtitles.

It provides two interfaces:
- **CLI** — `python -m backend.main <url>` for terminal use
- **GUI** — Electron app with embedded browser, auto-auth, and download management

---

## Architecture Overview

```
┌───────────────────────────────────────────────────────────────────┐
│              Electron App (frontend/)                              │
│  ┌────────────┐  ┌────────────────┐  ┌──────────────────────┐    │
│  │ TitleBar   │  │ BrowserPanel   │  │ DownloadPanel        │    │
│  │            │  │ (webview)      │  │                      │    │
│  │ Sidebar    │  │ • Globoplay    │  │ • Queue & progress   │    │
│  │ Settings   │  │ • Auto-detect  │  │ • Status per video   │    │
│  │            │  │   video URLs   │  │                      │    │
│  └────────────┘  │ • Cookie grab  │  └──────────────────────┘    │
│                  └───────┬────────┘                               │
│                          │ GLBID + video URL                      │
│              ┌───────────▼────────────┐                           │
│              │ Python Bridge (IPC)    │                           │
│              │ stdin/stdout JSONL     │                           │
│              └───────────┬────────────┘                           │
└──────────────────────────┼────────────────────────────────────────┘
                           │
┌──────────────────────────▼────────────────────────────────────────┐
│              Python Backend (backend/)                             │
│                                                                   │
│  ┌──────────────┐  ┌───────────────────┐  ┌────────────────────┐ │
│  │ providers/   │  │ drm/              │  │ downloader.py      │ │
│  │  base.py     │  │  pssh.py          │  │                    │ │
│  │  globoplay.py│  │  widevine.py      │  │ Orchestrates:      │ │
│  │              │  │                   │  │ auth → keys →      │ │
│  │ GloboAuth    │  │ PSSH extraction   │  │ N_m3u8DL-RE        │ │
│  │ GloboVideo   │  │ Key retrieval     │  │                    │ │
│  └──────────────┘  └───────────────────┘  └────────────────────┘ │
│                                                                   │
│  ┌──────────────┐  ┌───────────────────┐                         │
│  │ config.py    │  │ cache.py          │                         │
│  │ paths, URLs  │  │ key cache         │                         │
│  └──────────────┘  └───────────────────┘                         │
│                                                                   │
│  main.py — dual entry: CLI mode | IPC mode (--ipc)               │
└───────────────────────────────────────────────────────────────────┘
        │                │                      │
        ▼                ▼                      ▼
┌──────────────┐ ┌──────────────┐  ┌──────────────────────────┐
│ Globo Auth   │ │ Playback API │  │ External Binaries        │
│ API          │ │              │  │                          │
│ authx-api.   │ │ playback.    │  │ • N_m3u8DL-RE (download) │
│ globoid.     │ │ video.       │  │ • shaka-packager (decrypt)│
│ globo.com    │ │ globo.com    │  │ • ffmpeg (mux)           │
└──────────────┘ └──────────────┘  └──────────────────────────┘
                       │
                       ▼
              ┌──────────────┐
              │ DRM License  │
              │ Server       │
              │ drm.globo    │
              │ videos.com   │
              │ /wvs         │
              └──────────────┘
```

---

## Project Structure

```
gdown/
├── backend/                   # Python backend (modular provider architecture)
│   ├── __init__.py
│   ├── __main__.py            # python -m backend.main
│   ├── main.py                # CLI + IPC entry point
│   ├── config.py              # Paths, URLs, constants
│   ├── cache.py               # Key cache + filename utils
│   ├── downloader.py          # Download pipeline orchestrator
│   ├── requirements.txt       # Python dependencies
│   ├── drm/
│   │   ├── __init__.py
│   │   ├── pssh.py            # PSSH extraction from MPD
│   │   └── widevine.py        # Widevine key retrieval
│   └── providers/
│       ├── __init__.py
│       ├── base.py            # Abstract BaseAuth / BaseVideo interfaces
│       └── globoplay.py       # Globoplay provider implementation
├── frontend/                  # Electron + React + TypeScript GUI
│   ├── package.json
│   ├── tsconfig.json          # React/renderer TS config
│   ├── tsconfig.electron.json # Electron main process TS config
│   ├── vite.config.ts         # Vite bundler config
│   ├── tailwind.config.js     # Tailwind CSS theme
│   ├── index.html             # HTML entry point
│   ├── electron/
│   │   ├── main.ts            # Electron main process
│   │   ├── preload.ts         # Context bridge (IPC exposure)
│   │   └── python-bridge.ts   # Python child process manager
│   └── src/
│       ├── main.tsx           # React entry point
│       ├── App.tsx            # App shell (layout + state)
│       ├── types.ts           # Shared TypeScript types
│       ├── styles/global.css  # Tailwind + dark theme
│       ├── components/
│       │   ├── TitleBar.tsx   # Custom frameless title bar
│       │   ├── Sidebar.tsx    # Navigation sidebar
│       │   ├── BrowserPanel.tsx  # Embedded Globoplay browser
│       │   ├── DownloadPanel.tsx # Download queue + progress
│       │   └── SettingsPanel.tsx # User settings
│       └── hooks/
│           ├── usePython.ts   # Python IPC communication
│           ├── useDownloads.ts # Download queue state
│           └── useCookies.ts  # Webview cookie extraction
├── src/
│   └── gdown.py               # Legacy single-file script (deprecated)
├── docs/
│   ├── PROJECT.md             # This file — architecture and decisions
│   ├── REFERENCE.md           # Technical DRM reference
│   ├── CDM_EXTRACTION.md      # CDM extraction guide
│   ├── EXTENDING.md           # Adding new streaming services
│   └── tools/
│       ├── TRIM.md            # Trim Video tool documentation
│       └── BURN_SUBS.md       # Burn Subtitles tool documentation
├── output/                    # Downloaded videos (gitignored)
├── tmp/                       # Temporary segments (gitignored)
├── .keycache/keys.json        # Cached keys (gitignored)
├── device.wvd                 # Widevine CDM (gitignored, secret)
├── venv/                      # Python venv (gitignored)
├── venv-keydive/              # Keydive venv (gitignored)
├── setup.sh                   # System + project dependency installer
└── .gitignore
```

---

## Key Design Decisions

### 1. Modular Provider Architecture

**Decision**: Backend split into `backend/` package with abstract provider interfaces (`BaseAuth`, `BaseVideo`) and a Globoplay implementation.

**Rationale**: Enables adding new streaming services (e.g., other Brazilian platforms) by implementing new provider modules without touching the download pipeline. Follows the template described in [EXTENDING.md](EXTENDING.md).

### 2. Dual Entry Point (CLI + IPC)

**Decision**: `backend/main.py` supports both CLI mode (`python -m backend.main <url>`) and IPC mode (`--ipc` flag) for Electron.

**Rationale**: CLI mode preserves backward compatibility. IPC mode reads JSON commands from stdin and writes JSON events to stdout (JSONL protocol), enabling seamless communication with the Electron frontend.

### 3. Electron GUI with Embedded Browser

**Decision**: Electron app with a `<webview>` embedding Globoplay's website.

**Rationale**: Users log in naturally in the embedded browser, and the app auto-captures the GLBID cookie from the webview session. This eliminates the manual "copy cookie from DevTools" step, which was the primary UX friction. The app also auto-detects when the user navigates to a video page.

### 4. Two Python Virtual Environments

**Decision**: `venv/` for the main tool, `venv-keydive/` for CDM extraction.

**Rationale**: `pywidevine` requires `protobuf>=4.25,<5.0` and `construct==2.8.8`. `keydive` requires `protobuf>=5.29` and `construct>=2.10`. These are incompatible. Since keydive is only needed once (to extract `device.wvd`), it lives in a separate, disposable venv.

### 5. Token-Based Auth as Primary

**Decision**: Auto-capture GLBID from embedded browser; manual token paste as fallback.

**Rationale**: Globo's login uses ArkoseLabs captcha, making automated login unreliable. The embedded browser lets users complete login naturally (including captcha), and the app captures the resulting GLBID cookie automatically.

### 4. mp4decrypt over shaka-packager

**Decision**: Use `mp4decrypt` (Bento4) as the primary Widevine decryption engine, with `shaka-packager` bundled as a fallback.

**Rationale**: shaka-packager segfaults on large binary-merged files from N_m3u8DL-RE. mp4decrypt handles these reliably. Both binaries are bundled in production builds so the user can switch via a config change if needed.

### 5. N_m3u8DL-RE as Download Engine

**Decision**: Delegate DASH downloading, segment merging, and muxing to N_m3u8DL-RE.

**Rationale**: N_m3u8DL-RE handles DASH/HLS parsing, parallel segment download, binary merging, and ffmpeg muxing in a single call. Writing this from scratch in Python would be 1000+ lines of code for inferior performance. The tool accepts `--key KID:KEY` and `--decryption-engine MP4DECRYPT` to integrate decryption seamlessly.

### 6. .m3u8 → .mpd URL Transformation

**Decision**: Convert HLS manifest URLs to DASH by replacing `.m3u8` with `.mpd`.

**Rationale**: Globoplay uses Azure Media Services (ISM endpoints) which serve both HLS and DASH from the same origin. DASH manifests contain `<ContentProtection>` elements with PSSH/KID data needed for Widevine key retrieval. HLS manifests do not expose this information directly.

### 7. Key Caching

**Decision**: Cache `KID:KEY` pairs per MPD URL in `.keycache/keys.json`.

**Rationale**: License server requests are slow and rate-limited. The same video always uses the same key. Caching avoids redundant license requests when re-downloading or resuming.

---

## API Endpoints (Verified)

| Endpoint | Method | Auth Required | Purpose |
|---|---|---|---|
| `authx-api.globoid.globo.com/v1/auth/authenticate` | POST | No (but needs captcha) | Email/password login |
| `playback.video.globo.com/v5/video-session` | POST | Yes (`Authorization: Bearer {GLBID}`) | Get signed CDN URL for a video |
| `drm.globovideos.com/wvs` | POST | No | Widevine license server |
| `drm.globovideos.com/prs` | POST | No | PlayReady license server (unused) |

### Playback API Request Body

```json
{
  "player_type": "desktop",
  "video_id": "13383362",
  "quality": "max",
  "content_protection": "widevine",
  "vsid": "<uuid4>",
  "tz": "-03:00",
  "capabilities": {
    "low_latency": true,
    "smart_mosaic": true,
    "max_frame_rate": "60",
    "dvr": true
  },
  "consumption": "streaming",
  "metadata": {
    "name": "web",
    "device": {"type": "desktop", "os": {}}
  },
  "version": 2,
  "ts": 1774461894491
}
```

### Playback API Response

Returns a JSON object containing the signed CDN URL. The URL is a JWT-signed path on `vod-*.edge-*.video.globo.com` pointing to an ISM manifest. The JWT has a `exp` field (expires ~6 hours after `iat`).

### License Server

The Widevine license server at `drm.globovideos.com/wvs` accepts:
- **Method**: POST
- **Body**: Raw Widevine challenge bytes (from `cdm.get_license_challenge()`)
- **Headers**: Standard browser headers only (`User-Agent`, `Origin`, `Referer`). No Authorization needed.
- **Query param**: `deviceId=<base64-encoded-uuid>` (optional, may be ignored)
- **Response**: Raw Widevine license bytes

---

## Content Protection Status

Globoplay uses **mixed encryption**:

| Content Type | DRM | Example |
|---|---|---|
| Some movies/series episodes | Widevine CENC (AES-CTR) | Video ID 10262349 |
| Free/unprotected content | None | Video ID 13383362 |

The tool detects this automatically by parsing the MPD manifest for `<ContentProtection>` elements.

---

## External Dependencies

### System packages (installed via `setup.sh`)
- `ffmpeg` — Audio/video muxing
- `mkvtoolnix` — MKV muxing (if OUTPUT_FORMAT="mkv")
- `android-tools-adb` — ADB for CDM extraction (one-time use)

### Pre-built binaries (in `~/.local/bin/`)
- `N_m3u8DL-RE` v0.5.1 — DASH/HLS downloader
- `shaka-packager` v3.7.0 — Widevine decryption

### Python packages (`venv/`, from `requirements.txt`)
- `pywidevine` 1.8.0 — Widevine CDM implementation
- `httpx` 0.28.1 — HTTP client
- `protobuf` 4.25.8 — Protocol Buffers (pywidevine dependency)
- `construct` 2.8.8 — Binary struct parsing (pywidevine dependency)

### Python packages (`venv-keydive/`, one-time use)
- `keydive` 3.0.5 — CDM extractor via Frida
- `frida` 17.8.3 — Runtime instrumentation framework

---

## Security Considerations

- `device.wvd` is a **secret file** — it contains the Widevine private key. Never commit to git.
- `GLBID` tokens are session credentials — treat as passwords.
- `.keycache/keys.json` contains decryption keys — gitignored.
- The tool is for **personal backup of content you have a valid subscription to**.

---

## Download Pipeline (Step by Step)

```
1. AUTH
   ├── GLOBO_TOKEN set? → use it directly as GLBID
   └── else → POST to authx-api with email/password (captcha may block)

2. VIDEO SESSION
   └── POST to playback.video.globo.com/v5/video-session
       ├── Input: video_id (from URL regex /v/(\d+)/)
       ├── Output: signed CDN URL (.m3u8) → convert to .mpd

3. DRM CHECK
   └── GET the .mpd manifest
       ├── Contains <ContentProtection schemeIdUri="...edef8ba9...">?
       │   ├── YES → extract PSSH (from <cenc:pssh> or derive from cenc:default_KID)
       │   └── NO  → skip decryption (content is clear)
       │
       └── If PSSH found:
           └── POST PSSH challenge to drm.globovideos.com/wvs
               └── Parse license → extract CONTENT keys as KID:KEY

4. DOWNLOAD
   └── N_m3u8DL-RE <mpd_url>
       ├── --select-video best
       ├── --select-audio best
       ├── --select-subtitle all
       ├── --key KID:KEY (if encrypted)
       ├── --decryption-engine MP4DECRYPT
       └── --mux-after-done format=mp4

5. OUTPUT
   └── output/<title>.mp4
```

---

## Verified Working Configuration

| Component | Version | Location |
|---|---|---|
| Python | 3.8.10 | /usr/bin/python3 |
| Ubuntu (WSL2) | 20.04.6 LTS | x86_64 |
| pywidevine | 1.8.0 | venv/ |
| keydive | 3.0.5 | venv-keydive/ |
| N_m3u8DL-RE | 0.5.1 | ~/.local/bin/ |
| shaka-packager | 3.7.0 | ~/.local/bin/ |
| ffmpeg | 4.2.7 | /usr/bin/ffmpeg |
| device.wvd | L3, ANDROID | project root |

---

## Known Limitations

1. **Captcha blocks automated login** — The ArkoseLabs captcha on `authx-api.globoid.globo.com` cannot be bypassed programmatically. Use `GLOBO_TOKEN` instead.
2. **JWT URL expiration** — The signed CDN URLs expire ~6 hours after creation. For long videos or batch downloads, the session may need to be refreshed.
3. **L3 only** — The extracted CDM is Security Level 3 (software). Some premium content may be restricted to L1 (hardware). This is not observed on Globoplay currently.
4. **Single video only** — No batch/playlist support yet. See [EXTENDING.md](EXTENDING.md) for planned expansion.
5. **Audio language selection** — The tool selects "best" audio, which may pick English over Portuguese for dubbed content. Manual `--select-audio` override may be needed.
