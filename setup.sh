#!/bin/bash
# setup.sh — Run this once to install system-level dependencies
# Usage: bash setup.sh

set -e

echo "[*] Installing system packages (requires sudo)..."
sudo apt-get update
sudo apt-get install -y ffmpeg mkvtoolnix python3-pip python3-venv android-tools-adb xz-utils

echo ""
echo "[*] Setting up Python backend..."
if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
source venv/bin/activate
pip install -r backend/requirements.txt
deactivate

echo ""
echo "[*] Setting up frontend (requires Node.js >= 18)..."
if command -v node &> /dev/null; then
  cd frontend && npm install && cd ..
  echo "[+] Frontend dependencies installed."
else
  echo "[!] Node.js not found. Install Node.js >= 18 and run: cd frontend && npm install"
fi

echo ""
echo "[*] All system packages installed."
echo ""
echo "Next steps:"
echo "  1. Run: source venv/bin/activate"
echo "  2. Follow CDM_EXTRACTION.md to get your device.wvd"
echo "  3. CLI mode:  python -m backend.main <globoplay_video_url>"
echo "  4. GUI mode:  cd frontend && npm run electron:dev"
