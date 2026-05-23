#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
# Cesio-138 — Distribution Build Script
#
# Builds a self-contained distributable for Linux or Windows (cross-compile).
# The final package includes:
#   • Electron app (frontend)
#   • Python backend (compiled with Nuitka to native code — no Python needed at runtime)
#   • External binaries (N_m3u8DL-RE, shaka-packager, ffmpeg)
#   • device.wvd (Widevine CDM)
#
# Usage:
#   ./build-dist.sh              # Build for current platform (auto-detect)
#   ./build-dist.sh --skip-bins  # Build without downloading binaries (already present)
#
# For BOTH platforms, use GitHub Actions (see .github/workflows/build.yml)
# which builds natively on Linux and Windows runners.
#
# Prerequisites:
#   • Node.js >= 18, npm
#   • Python 3.8+ with venv
#   • Internet connection (first build downloads external binaries)
#   • On Windows: run from Git Bash / MSYS2
# ──────────────────────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

SKIP_BINS=false
for arg in "$@"; do
  case "$arg" in
    --skip-bins) SKIP_BINS=true ;;
  esac
done

# Colors
R='\033[0;31m' G='\033[0;32m' Y='\033[0;33m' B='\033[0;34m' NC='\033[0m'
info()  { echo -e "${B}[INFO]${NC}  $*"; }
ok()    { echo -e "${G}[OK]${NC}    $*"; }
warn()  { echo -e "${Y}[WARN]${NC}  $*"; }
err()   { echo -e "${R}[ERR]${NC}   $*" >&2; }

# ─── 1. Detect platform ──────────────────────────────────────────────────────
PLATFORM="$(uname -s)"
ARCH="$(uname -m)"
info "Platform: $PLATFORM $ARCH"

case "$PLATFORM" in
  Linux*)  OS=linux  ;;
  MINGW*|MSYS*|CYGWIN*) OS=win ;;
  *)       err "Unsupported platform: $PLATFORM"; exit 1 ;;
esac

# ─── 2. Prepare app-data directory ───────────────────────────────────────────
# This directory is bundled as extraResources inside the Electron app.
# Structure:
#   app-data/
#     bin/           ← cesio-backend + external tools
#     backend/       ← Python source (only needed for dev; PyInstaller bundles it)
#     device.wvd
APP_DATA="$SCRIPT_DIR/app-data"
rm -rf "$APP_DATA"
mkdir -p "$APP_DATA/bin"

info "Preparing app-data..."

# Copy device.wvd
if [[ -f "$SCRIPT_DIR/device.wvd" ]]; then
  cp "$SCRIPT_DIR/device.wvd" "$APP_DATA/"
  ok "device.wvd copied"
else
  warn "device.wvd not found — DRM content won't work without it"
fi

# ─── 3. Freeze Python backend with Nuitka ────────────────────────────────────
info "Freezing Python backend with Nuitka (Python → C → native binary)..."

# On Windows we must use the native Windows CPython (not MSYS2 Python).
# MSYS2 Python tries to compile packages from source (lxml, frida) and fails;
# Windows CPython installs pre-built wheels from PyPI without issues.
if [[ "$OS" == "win" ]]; then
  # Detect MSYS2/MinGW Python contamination in an existing venv and wipe it
  if [[ -f "$SCRIPT_DIR/venv/pyvenv.cfg" ]]; then
    VENV_HOME=$(grep -i '^home' "$SCRIPT_DIR/venv/pyvenv.cfg" | cut -d= -f2 | tr -d ' \r')
    if echo "$VENV_HOME" | grep -qiE 'msys|mingw|ucrt64'; then
      warn "Existing venv was built with MSYS2 Python — recreating with Windows native Python..."
      rm -rf "$SCRIPT_DIR/venv"
    fi
  fi
fi

# Ensure venv exists
if [[ ! -d "$SCRIPT_DIR/venv" ]]; then
  info "Creating Python venv..."
  if [[ "$OS" == "win" ]]; then
    # `py` launcher always resolves to the Windows-native CPython, not MSYS2
    if command -v py &>/dev/null; then
      py -3 -m venv "$SCRIPT_DIR/venv"
    else
      python -m venv "$SCRIPT_DIR/venv"
    fi
  else
    if command -v python3 &>/dev/null; then
      python3 -m venv "$SCRIPT_DIR/venv"
    else
      python -m venv "$SCRIPT_DIR/venv"
    fi
  fi
fi

# Windows-native venv always uses Scripts/; POSIX venvs use bin/
if [[ "$OS" == "win" ]]; then
  PIP="$SCRIPT_DIR/venv/Scripts/pip.exe"
  PYTHON="$SCRIPT_DIR/venv/Scripts/python.exe"
else
  PIP="$SCRIPT_DIR/venv/bin/pip"
  PYTHON="$SCRIPT_DIR/venv/bin/python"
fi

# On Windows pip can't upgrade itself via pip.exe; must use python -m pip
"$PYTHON" -m pip install --upgrade pip
"$PYTHON" -m pip install -r "$SCRIPT_DIR/requirements.txt"

# Install Nuitka and ordered-set (build performance) into venv
"$PYTHON" -m pip install nuitka ordered-set 2>/dev/null || true

# Create a simple entry-point wrapper
cat > "$SCRIPT_DIR/backend/_frozen_entry.py" << 'PYEOF'
"""Nuitka entry point for Cesio-138 backend."""
import sys
sys.argv.append("--ipc")
from backend.main import main
main()
PYEOF

NUITKA_OUT="$SCRIPT_DIR/tmp/nuitka-build"
rm -rf "$NUITKA_OUT"
mkdir -p "$NUITKA_OUT"

if [[ "$OS" == "win" ]]; then
  BACKEND_BIN="cesio-backend.exe"
else
  BACKEND_BIN="cesio-backend"
fi

"$PYTHON" -m nuitka \
  --onefile \
  --output-filename="$BACKEND_BIN" \
  --output-dir="$NUITKA_OUT" \
  --assume-yes-for-downloads \
  --follow-imports \
  --include-module=backend.providers.globoplay \
  --include-module=backend.providers.filmicca \
  --include-module=backend.providers.mubi \
  --include-module=backend.providers.looke \
  --include-module=backend.providers.spcine \
  --include-module=backend.providers.criterion \
  --include-module=backend.tools.trim \
  --include-module=backend.tools.burn_subs \
  --include-module=backend.drm.widevine \
  --include-module=backend.drm.pssh \
  --include-module=backend.cache \
  --include-module=backend.config \
  --include-package=certifi \
  --include-package-data=certifi \
  --include-package=pywidevine \
  --include-package-data=pywidevine \
  --include-package=httpx \
  --include-package=construct \
  --include-package=requests \
  --include-package=selectolax \
  --include-package=lxml \
  --include-package=google.protobuf \
  --nofollow-import-to=tkinter \
  --nofollow-import-to=unittest \
  --nofollow-import-to=test \
  --enable-plugin=anti-bloat \
  --remove-output \
  "$SCRIPT_DIR/backend/_frozen_entry.py"

cp "$NUITKA_OUT/$BACKEND_BIN" "$APP_DATA/bin/$BACKEND_BIN"
chmod +x "$APP_DATA/bin/$BACKEND_BIN"

rm -f "$SCRIPT_DIR/backend/_frozen_entry.py"
ok "Python backend frozen with Nuitka → app-data/bin/$BACKEND_BIN"

# ─── 4. Download external binaries ──────────────────────────────────────────
if [[ "$SKIP_BINS" == "false" ]]; then
  info "Downloading external binaries..."

  BIN_DIR="$APP_DATA/bin"

  if [[ "$OS" == "linux" ]]; then
    # N_m3u8DL-RE (distributed as tar.gz)
    if [[ ! -f "$BIN_DIR/N_m3u8DL-RE" ]]; then
      info "  Downloading N_m3u8DL-RE (linux-x64)..."
      N_M3U8_VER="v0.5.1-beta"
      N_M3U8_URL="https://github.com/nilaoda/N_m3u8DL-RE/releases/download/${N_M3U8_VER}/N_m3u8DL-RE_${N_M3U8_VER}_linux-x64_20251029.tar.gz"
      curl -fSL "$N_M3U8_URL" -o "/tmp/n_m3u8dl-re.tar.gz"
      tar -xzf "/tmp/n_m3u8dl-re.tar.gz" -C /tmp/
      cp /tmp/N_m3u8DL-RE "$BIN_DIR/N_m3u8DL-RE" 2>/dev/null \
        || find /tmp -maxdepth 2 -name 'N_m3u8DL-RE' -type f -exec cp {} "$BIN_DIR/N_m3u8DL-RE" \;
      chmod +x "$BIN_DIR/N_m3u8DL-RE"
      rm -f /tmp/n_m3u8dl-re.tar.gz /tmp/N_m3u8DL-RE
      ok "  N_m3u8DL-RE downloaded"
    fi

    # shaka-packager (bare binary, named packager-linux-x64)
    if [[ ! -f "$BIN_DIR/shaka-packager" ]]; then
      info "  Downloading shaka-packager (linux-x64)..."
      SHAKA_URL="https://github.com/shaka-project/shaka-packager/releases/latest/download/packager-linux-x64"
      curl -fSL "$SHAKA_URL" -o "$BIN_DIR/shaka-packager"
      chmod +x "$BIN_DIR/shaka-packager"
      ok "  shaka-packager downloaded"
    fi

    # mp4decrypt (Bento4)
    if [[ ! -f "$BIN_DIR/mp4decrypt" ]]; then
      info "  Downloading mp4decrypt (linux-x64)..."
      BENTO4_VER="1-6-0-641"
      BENTO4_URL="https://www.bok.net/Bento4/binaries/Bento4-SDK-${BENTO4_VER}.x86_64-unknown-linux.zip"
      curl -fSL "$BENTO4_URL" -o "/tmp/bento4-linux.zip"
      unzip -o "/tmp/bento4-linux.zip" -d /tmp/bento4-linux
      find /tmp/bento4-linux -name 'mp4decrypt' -type f -exec cp {} "$BIN_DIR/mp4decrypt" \;
      chmod +x "$BIN_DIR/mp4decrypt"
      rm -rf /tmp/bento4-linux.zip /tmp/bento4-linux
      ok "  mp4decrypt downloaded"
    fi

    # ffmpeg (static build)
    if [[ ! -f "$BIN_DIR/ffmpeg" ]]; then
      info "  Downloading ffmpeg (linux-x64 static)..."
      FFMPEG_URL="https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
      curl -fSL "$FFMPEG_URL" -o "/tmp/ffmpeg-static.tar.xz"
      tar -xf "/tmp/ffmpeg-static.tar.xz" -C /tmp/
      cp /tmp/ffmpeg-*-amd64-static/ffmpeg "$BIN_DIR/ffmpeg"
      cp /tmp/ffmpeg-*-amd64-static/ffprobe "$BIN_DIR/ffprobe"
      chmod +x "$BIN_DIR/ffmpeg" "$BIN_DIR/ffprobe"
      rm -rf /tmp/ffmpeg-static.tar.xz /tmp/ffmpeg-*-amd64-static
      ok "  ffmpeg + ffprobe downloaded"
    fi

    # mkvmerge (from mkvtoolnix — needed for mkv muxing by N_m3u8DL-RE)
    if [[ ! -f "$BIN_DIR/mkvmerge" ]]; then
      if command -v mkvmerge &>/dev/null; then
        cp "$(command -v mkvmerge)" "$BIN_DIR/mkvmerge"
        ok "  mkvmerge copied from system"
      else
        warn "  mkvmerge not found — MKV output won't work. Install mkvtoolnix."
      fi
    fi

  elif [[ "$OS" == "win" ]]; then
    # N_m3u8DL-RE
    if [[ ! -f "$BIN_DIR/N_m3u8DL-RE.exe" ]]; then
      info "  Downloading N_m3u8DL-RE (win-x64)..."
      N_M3U8_VER="v0.5.1-beta"
      N_M3U8_URL="https://github.com/nilaoda/N_m3u8DL-RE/releases/download/${N_M3U8_VER}/N_m3u8DL-RE_${N_M3U8_VER}_win-x64_20251029.zip"
      curl -fSL "$N_M3U8_URL" -o "/tmp/n_m3u8dl-re.zip"
      unzip -o "/tmp/n_m3u8dl-re.zip" -d /tmp/n_m3u8
      find /tmp/n_m3u8 -name 'N_m3u8DL-RE.exe' -exec cp {} "$BIN_DIR/N_m3u8DL-RE.exe" \;
      rm -rf /tmp/n_m3u8dl-re.zip /tmp/n_m3u8
      ok "  N_m3u8DL-RE.exe downloaded"
    fi

    # shaka-packager
    if [[ ! -f "$BIN_DIR/shaka-packager.exe" ]]; then
      info "  Downloading shaka-packager (win-x64)..."
      SHAKA_URL="https://github.com/shaka-project/shaka-packager/releases/latest/download/packager-win-x64.exe"
      curl -fSL "$SHAKA_URL" -o "$BIN_DIR/shaka-packager.exe"
      ok "  shaka-packager.exe downloaded"
    fi

    # mp4decrypt (Bento4)
    if [[ ! -f "$BIN_DIR/mp4decrypt.exe" ]]; then
      info "  Downloading mp4decrypt (win-x64)..."
      BENTO4_VER="1-6-0-641"
      BENTO4_URL="https://www.bok.net/Bento4/binaries/Bento4-SDK-${BENTO4_VER}.x86_64-microsoft-win32.zip"
      curl -fSL "$BENTO4_URL" -o "/tmp/bento4-win.zip"
      unzip -o "/tmp/bento4-win.zip" -d /tmp/bento4-win
      find /tmp/bento4-win -name 'mp4decrypt.exe' -exec cp {} "$BIN_DIR/mp4decrypt.exe" \;
      rm -rf /tmp/bento4-win.zip /tmp/bento4-win
      ok "  mp4decrypt.exe downloaded"
    fi

    # ffmpeg
    if [[ ! -f "$BIN_DIR/ffmpeg.exe" ]]; then
      info "  Downloading ffmpeg (win-x64)..."
      FFMPEG_URL="https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
      curl -fSL "$FFMPEG_URL" -o "/tmp/ffmpeg-win.zip"
      unzip -o "/tmp/ffmpeg-win.zip" -d /tmp/ffmpeg-win
      find /tmp/ffmpeg-win -name 'ffmpeg.exe' -path '*/bin/*' -exec cp {} "$BIN_DIR/ffmpeg.exe" \;
      find /tmp/ffmpeg-win -name 'ffprobe.exe' -path '*/bin/*' -exec cp {} "$BIN_DIR/ffprobe.exe" \;
      rm -rf /tmp/ffmpeg-win.zip /tmp/ffmpeg-win
      ok "  ffmpeg.exe + ffprobe.exe downloaded"
    fi
  fi
else
  info "Skipping binary downloads (--skip-bins)"
fi

# ─── 5. Build Electron frontend ─────────────────────────────────────────────
info "Building Electron frontend..."
cd "$SCRIPT_DIR/frontend"

# Install/sync npm deps (npm ci uses lockfile for reproducible builds)
if [[ -f "package-lock.json" ]]; then
  npm ci
else
  npm install
fi

# Compile TypeScript + Vite + electron-builder
npm run build
ok "Frontend compiled (TypeScript + Vite)"

# ─── 6. Package with electron-builder ────────────────────────────────────────
info "Packaging with electron-builder..."
npx electron-builder --$OS
ok "electron-builder finished"

cd "$SCRIPT_DIR"

# ─── 7. Summary ─────────────────────────────────────────────────────────────
echo ""
echo -e "${G}═══════════════════════════════════════════════════════${NC}"
echo -e "${G}  Build complete!${NC}"
echo -e "${G}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Output:  release/"
ls -lh release/ 2>/dev/null || true
echo ""
echo "  The distributable includes everything needed to run."
echo "  No Python, Node.js, or external tools needed on the target machine."
echo ""
