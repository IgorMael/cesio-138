# Build Guide — Cesio-138

This document describes the exact steps to produce a working Windows production build on this machine (Windows 11 + MSYS2/UCRT64). It exists because `build-dist.sh` is intended for CI (Linux or Git Bash) and is **not reliable on PowerShell**.

---

## Environment

| Component | Path / Version |
|-----------|---------------|
| Python    | `C:\msys64\ucrt64\bin\python.exe` (3.12, MSYS2) |
| Node.js   | `C:\msys64\ucrt64\bin\node.exe` (v23.5.0, MSYS2) |
| npm       | `C:\msys64\ucrt64\bin\npm.cmd` |
| npx       | `C:\msys64\ucrt64\bin\npx.cmd` |
| venv      | `gdown/venv/` — created with `--system-site-packages` |
| SSL certs | `C:\msys64\ucrt64\etc\ssl\certs\ca-bundle.crt` |

> **Important:** Always set PATH and SSL_CERT_FILE at the start of every PowerShell build session:
> ```powershell
> $env:PATH = "C:\msys64\ucrt64\bin;C:\msys64\usr\bin;" + $env:PATH
> $env:SSL_CERT_FILE = "C:\msys64\ucrt64\etc\ssl\certs\ca-bundle.crt"
> ```

---

## Project Structure

```
gdown/
  app-data/           ← bundled as extraResources in the Electron package
    bin/
      cesio-backend.exe   ← Python backend frozen by PyInstaller
      N_m3u8DL-RE.exe     ← HLS/DASH downloader
      shaka-packager.exe  ← DRM decryption
      ffmpeg.exe          ← muxing
      ffprobe.exe         ← muxing
    device.wvd            ← Widevine CDM (optional at build time; importable via UI)
  backend/            ← Python source
  frontend/           ← Electron + React + TypeScript
  venv/               ← Python virtualenv
  release/            ← build output (installers)
```

---

## Full Build Procedure (PowerShell)

### Step 1 — Set environment variables

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;C:\msys64\usr\bin;" + $env:PATH
$env:SSL_CERT_FILE = "C:\msys64\ucrt64\etc\ssl\certs\ca-bundle.crt"
cd c:\Users\igorm\Desktop\gdown
```

### Step 2 — Prepare app-data directory

```powershell
# Wipe and recreate (run build-dist.sh does this too)
if (Test-Path app-data) { Remove-Item -Recurse -Force app-data }
New-Item -ItemType Directory -Force -Path app-data\bin | Out-Null

# Copy device.wvd if present
if (Test-Path device.wvd) { Copy-Item device.wvd app-data\ }
```

### Step 3 — Install PyInstaller (only needed once, or after venv is recreated)

```powershell
& venv\bin\pip.exe install pyinstaller
```

### Step 4 — Freeze the Python backend

Create a temporary entry point and freeze with PyInstaller:

```powershell
# Create entry point
@"
import sys
sys.argv.append('--ipc')
from backend.main import main
main()
"@ | Set-Content backend\_frozen_entry.py

# Freeze
# IMPORTANT: Use --collect-all (not just --hidden-import) for third-party
# libraries that have transitive dependencies. Using --hidden-import alone
# for httpx, requests, etc. will NOT bundle their sub-dependencies, causing
# "ModuleNotFoundError" at runtime.
& venv\bin\pyinstaller.exe `
  --noconfirm --onefile `
  --name "cesio-backend" `
  --distpath "app-data\bin" `
  --workpath "tmp\pyinstaller-build" `
  --specpath "tmp" `
  --hidden-import backend.providers.globoplay `
  --hidden-import backend.providers.mubi `
  --hidden-import backend.drm.widevine `
  --hidden-import backend.drm.pssh `
  --hidden-import backend.cache `
  --hidden-import backend.config `
  --collect-all pywidevine `
  --collect-all httpx `
  --collect-all construct `
  --collect-all requests `
  --collect-all selectolax `
  --collect-all lxml `
  --collect-all google.protobuf `
  "backend\_frozen_entry.py"

# Clean up
Remove-Item backend\_frozen_entry.py
```

Output: `app-data\bin\cesio-backend.exe` (~17 MB)

### Step 5 — Download external binaries (only on first build or after app-data is wiped)

If `app-data\bin` already has the binaries from a previous build, **skip this step** (copy from `release\win-unpacked\resources\app-data\bin\` instead):

```powershell
$bin = "c:\Users\igorm\Desktop\gdown\app-data\bin"

# N_m3u8DL-RE
Invoke-WebRequest "https://github.com/nilaoda/N_m3u8DL-RE/releases/download/v0.5.1-beta/N_m3u8DL-RE_v0.5.1-beta_win-x64_20251029.zip" -OutFile "$env:TEMP\nm3u8.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\nm3u8.zip" -DestinationPath "$env:TEMP\nm3u8" -Force
Get-ChildItem "$env:TEMP\nm3u8" -Recurse -Filter "N_m3u8DL-RE.exe" | Copy-Item -Destination "$bin\N_m3u8DL-RE.exe"
Remove-Item "$env:TEMP\nm3u8.zip", "$env:TEMP\nm3u8" -Recurse -Force

# shaka-packager
Invoke-WebRequest "https://github.com/shaka-project/shaka-packager/releases/latest/download/packager-win-x64.exe" -OutFile "$bin\shaka-packager.exe" -UseBasicParsing

# mp4decrypt (Bento4)
$bento4Ver = "1-6-0-641"
Invoke-WebRequest "https://www.bok.net/Bento4/binaries/Bento4-SDK-$bento4Ver.x86_64-microsoft-win32.zip" -OutFile "$env:TEMP\bento4.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\bento4.zip" -DestinationPath "$env:TEMP\bento4" -Force
Get-ChildItem "$env:TEMP\bento4" -Recurse -Filter "mp4decrypt.exe" | Select-Object -First 1 | Copy-Item -Destination "$bin\mp4decrypt.exe"
Remove-Item "$env:TEMP\bento4.zip", "$env:TEMP\bento4" -Recurse -Force

# ffmpeg
Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile "$env:TEMP\ffmpeg.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\ffmpeg.zip" -DestinationPath "$env:TEMP\ffmpeg-win" -Force
Get-ChildItem "$env:TEMP\ffmpeg-win" -Recurse -Filter "ffmpeg.exe"  | Where-Object { $_.DirectoryName -like "*\bin" } | Select-Object -First 1 | Copy-Item -Destination "$bin\ffmpeg.exe"
Get-ChildItem "$env:TEMP\ffmpeg-win" -Recurse -Filter "ffprobe.exe" | Where-Object { $_.DirectoryName -like "*\bin" } | Select-Object -First 1 | Copy-Item -Destination "$bin\ffprobe.exe"
Remove-Item "$env:TEMP\ffmpeg.zip", "$env:TEMP\ffmpeg-win" -Recurse -Force
```

**Shortcut — reuse binaries from previous release (much faster):**

```powershell
$src = "c:\Users\igorm\Desktop\gdown\release\win-unpacked\resources\app-data\bin"
$dst = "c:\Users\igorm\Desktop\gdown\app-data\bin"
Copy-Item "$src\N_m3u8DL-RE.exe", "$src\shaka-packager.exe", "$src\mp4decrypt.exe", "$src\ffmpeg.exe", "$src\ffprobe.exe" $dst
```

### Step 6 — Build the Electron app

```powershell
cd c:\Users\igorm\Desktop\gdown\frontend
C:\msys64\ucrt64\bin\npm.cmd run electron:build
```

Output in `release/`:
- `Cesio-138 Setup X.Y.Z.exe` — installer (NSIS)
- `Cesio-138 X.Y.Z.exe` — portable executable

---

## Iterative Builds (code changes only)

When only frontend or backend code changes, skip Steps 2–5 and reuse existing binaries:

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;C:\msys64\usr\bin;" + $env:PATH
$env:SSL_CERT_FILE = "C:\msys64\ucrt64\etc\ssl\certs\ca-bundle.crt"

# If Python backend changed — refreeze (Step 4 above)
# If only frontend changed — just rebuild Electron:
cd c:\Users\igorm\Desktop\gdown\frontend
C:\msys64\ucrt64\bin\npm.cmd run electron:build
```

---

## Dev Mode (no build required)

To run with hot reload for frontend development:

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;C:\msys64\usr\bin;" + $env:PATH
$env:SSL_CERT_FILE = "C:\msys64\ucrt64\etc\ssl\certs\ca-bundle.crt"
cd c:\Users\igorm\Desktop\gdown\frontend
C:\msys64\ucrt64\bin\npm.cmd run electron:dev
```

This starts Vite on `http://localhost:5173` and opens Electron pointing to it. The Python backend is loaded from `venv/bin/python3` running `backend.main --ipc` in this mode.

---

## Known Caveats

- **`frida`** is not installed — requires Visual Studio MSVC. Only needed for CDM extraction (generating `device.wvd`), not for runtime downloads.
- **No code signing** — installers will show Windows SmartScreen warnings. Expected behavior without a certificate.
- **`build-dist.sh`** is designed for Linux CI or Git Bash. On PowerShell it may fail due to venv recreation (`rm -rf app-data` wipes binaries) and path issues. Use the manual PowerShell steps above instead.
- **`winCodeSign` symlink issue** — If electron-builder fails extracting `winCodeSign-*.7z`, the cache at `%LOCALAPPDATA%\electron-builder\Cache\winCodeSign\` may need to be extracted manually (without `-snld` flag) and dummy files created for the macOS symlinks (`libcrypto.dylib`, `libssl.dylib`).

---

## Package Versions (as of last successful build)

| Package | Version |
|---------|---------|
| Electron | 33.4.11 |
| electron-builder | 25.1.8 |
| Vite | 6.4.1 |
| React | 18 |
| PyInstaller | 6.19.0 |
| Python | 3.12.11 |
| Node.js | 23.5.0 |
