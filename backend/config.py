"""
Global configuration for Cesio-138 backend.
"""

import re
import os
import sys
from pathlib import Path

# ─── Paths ────────────────────────────────────────────────────────────────────

# When frozen with PyInstaller, sys._MEIPASS is the temp extract dir, but
# PROJECT_ROOT should still be the directory containing the executable.
if getattr(sys, 'frozen', False):
    PROJECT_ROOT = Path(sys.executable).parent.parent  # bin/cesio-backend → project root
else:
    PROJECT_ROOT = Path(__file__).parent.parent

WVD_PATH = PROJECT_ROOT / "device.wvd"
OUTPUT_DIR = PROJECT_ROOT / "output"
TMP_DIR = PROJECT_ROOT / "tmp"
KEY_CACHE = PROJECT_ROOT / ".keycache" / "keys.json"

# ─── Defaults ─────────────────────────────────────────────────────────────────

OUTPUT_FORMAT = "mp4"   # "mp4" or "mkv"
INCLUDE_SUBS = True
MULTI_THREAD = True

# ─── External Binaries ───────────────────────────────────────────────────────


def _find_bin(name: str) -> str:
    """Locate a binary: bundled bin/ dir first, then ~/.local/bin, then PATH."""
    is_win = sys.platform == "win32"
    # On Windows, append .exe if not already present
    candidates = [name]
    if is_win and not name.endswith(".exe"):
        candidates.insert(0, name + ".exe")

    for candidate in candidates:
        bundled = PROJECT_ROOT / "bin" / candidate
        if bundled.exists():
            return str(bundled)
        local = Path.home() / ".local" / "bin" / candidate
        if local.exists():
            return str(local)

    return name  # rely on PATH


N_M3U8DL_RE = _find_bin("N_m3u8DL-RE")
SHAKA_PACKAGER = _find_bin("shaka-packager")

# Prepend bundled bin dir to PATH so child processes (N_m3u8DL-RE) find ffmpeg, mkvmerge, etc.
_bundled_bin = str(PROJECT_ROOT / "bin")
if os.path.isdir(_bundled_bin) and _bundled_bin not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _bundled_bin + os.pathsep + os.environ.get("PATH", "")

# ─── HTTP ─────────────────────────────────────────────────────────────────────

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:148.0) "
    "Gecko/20100101 Firefox/148.0"
)

# ─── Provider URL Patterns ────────────────────────────────────────────────────

PROVIDER_PATTERNS = {
    "globoplay": re.compile(r"globoplay\.globo\.com/v/(\d+)"),
    "mubi": re.compile(r"mubi\.com/(?:\w{2}/)?films/([^/\s?]+)"),
}
