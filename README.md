# Cesio-138

Desktop app for downloading DRM-protected video content from streaming platforms. Built with Electron, React, and a Python backend.

> **For personal use only.** Only use content you have the right to access.

---

## Features

- Embedded browser with persistent session (auto-login, cookies)
- Automatic detection of video pages and download triggering
- Widevine CDM integration for DRM decryption
- Smart filenames with show name, season/episode, and title
- Rich download panel with status, logs, and progress
- **Tools** — built-in video/audio manipulation utilities:
  - **Trim Video** — remove seconds from start and/or end of any video file (stream-copy, lossless)
  - **Burn Subtitles** — hardcode an embedded or external subtitle into the video frames (libx264 re-encode)
- Native directory chooser for output folder
- Dark theme with neon blue accent
- **Obfuscated distribution** — Python backend compiled to native machine code via Nuitka; frontend JS obfuscated with string encryption and control flow flattening

## Architecture

```
cesio-138/
├── backend/              # Python backend (pywidevine, httpx, lxml)
│   ├── providers/        # Platform-specific download logic
│   ├── drm/              # PSSH parsing and Widevine license handling
│   ├── tools/            # Standalone video/audio manipulation tools
│   └── main.py           # JSONL IPC server
├── frontend/             # Electron + React + TypeScript
│   ├── electron/         # Main process, preload, Python bridge
│   ├── scripts/          # Post-build scripts (Electron obfuscation)
│   └── src/              # React UI (components, hooks)
├── .github/workflows/    # CI: builds for Linux and Windows
└── build-dist.sh         # Local distribution build script
```

The Electron main process spawns the Python backend as a child process and communicates via JSONL over stdin/stdout.

## Requirements

| Tool | Version |
|------|---------|
| Node.js | ≥ 18 |
| Python | ≥ 3.8 |
| npm | ≥ 9 |
| gcc / g++ | any recent (Linux — required by Nuitka) |

External binaries (downloaded automatically during build):
- **N_m3u8DL-RE** — DASH/HLS downloader
- **shaka-packager** — DRM decryption
- **ffmpeg** — muxing

A `device.wvd` (Widevine Device file) is required for DRM content. It is **not** included in the repo.

## Development

```bash
# 1. Install Python deps
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. Install frontend deps
cd frontend && npm install

# 3. Place your device.wvd in the project root

# 4. Start dev mode (no obfuscation in dev)
npm run dev       # from frontend/
```

## Distribution Build

### Linux / Windows (local, from matching OS)

```bash
# Linux (bash)
./build-dist.sh

# Windows (Git Bash / MSYS2)
./build-dist.sh
```

Produces a self-contained package in `release/`:
- **Linux**: `Cesio-138-x.x.x.AppImage` + `cesio-138-x.x.x.tar.gz`
- **Windows**: `Cesio-138-Setup-x.x.x.exe` + portable `.exe`

Artifacts are attached to a draft GitHub Release automatically.

> **Note:** Production builds apply full code obfuscation. Dev mode (`npm run dev`) and TypeScript compilation are unaffected — obfuscation is production-only.

## Configuration

| File | Purpose |
|------|---------|
| `device.wvd` | Widevine CDM — required, not committed |
| `backend/config.py` | Binary paths, output format, user-agent |
| `frontend/electron-builder.yml` | Packaging targets and extra resources |
| `frontend/vite.config.ts` | Vite build config (includes obfuscator plugin) |

## License

MIT
