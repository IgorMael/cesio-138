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

# 4. Start dev mode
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

### Both platforms via GitHub Actions

Push a tag to trigger the CI workflow, which builds natively on both `ubuntu-22.04` and `windows-latest`:

```bash
git tag v1.0.0
git push origin master --tags
```

Artifacts are attached to a draft GitHub Release automatically.

## Configuration

| File | Purpose |
|------|---------|
| `device.wvd` | Widevine CDM — required, not committed |
| `backend/config.py` | Binary paths, output format, user-agent |
| `frontend/electron-builder.yml` | Packaging targets and extra resources |

Output files go to the `output/` directory (gitignored).

## Gitignored (never committed)

- `device.wvd`, `cdm/` — CDM keys
- `output/`, `tmp/`, `.keycache/` — runtime artifacts
- `app-data/`, `release/` — build outputs
- `venv/`, `frontend/node_modules/` — dependencies

## License

MIT
