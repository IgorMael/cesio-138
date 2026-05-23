"""
Global configuration for Cesio-138 backend.
"""

import re
import os
import shutil
import sys
from pathlib import Path

import certifi

# ─── Paths ────────────────────────────────────────────────────────────────────

# Detect frozen / compiled build:
#   • PyInstaller  → sys.frozen = True
#   • Nuitka onefile → __compiled__ = True (module-level), sys.frozen is NOT set
# In both cases sys.executable points to the original binary (not a temp dir).
# PROJECT_ROOT is two levels up: bin/cesio-backend(.exe) → app-data/ → root
_is_compiled = getattr(sys, 'frozen', False) or bool(globals().get('__compiled__', False))

# Use certifi's CA bundle so SSL works in compiled builds (Nuitka onefile
# can't access the Windows cert store) and on systems with missing/outdated
# system certificates.  Don't override if the user already set one.
os.environ.setdefault('SSL_CERT_FILE', certifi.where())
if _is_compiled:
    PROJECT_ROOT = Path(sys.executable).parent.parent  # bin/cesio-backend → project root
else:
    PROJECT_ROOT = Path(__file__).parent.parent


def _get_data_dir() -> Path:
    """Get platform-appropriate data directory for user files."""
    env_dir = os.environ.get('CESIO_DATA_DIR')
    if env_dir:
        return Path(env_dir)
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming'))
        return base / 'Cesio-138'
    elif sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'Cesio-138'
    else:
        return Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'cesio-138'


DATA_DIR = _get_data_dir()
DATA_DIR.mkdir(parents=True, exist_ok=True)

# WVD: prefer data dir, auto-migrate from legacy project root location
_wvd_data = DATA_DIR / "device.wvd"
_wvd_legacy = PROJECT_ROOT / "device.wvd"
if not _wvd_data.exists() and _wvd_legacy.exists():
    shutil.copy2(str(_wvd_legacy), str(_wvd_data))
WVD_PATH = _wvd_data

OUTPUT_DIR = Path.home() / "Downloads"
TMP_DIR = DATA_DIR / "tmp"

# Key cache: auto-migrate from legacy location
_cache_data = DATA_DIR / ".keycache" / "keys.json"
_cache_legacy = PROJECT_ROOT / ".keycache" / "keys.json"
if not _cache_data.exists() and _cache_legacy.exists():
    _cache_data.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(_cache_legacy), str(_cache_data))
KEY_CACHE = _cache_data

# ─── Defaults ─────────────────────────────────────────────────────────────────

OUTPUT_FORMAT = "mp4"   # "mp4" or "mkv"
INCLUDE_SUBS = True
MULTI_THREAD = True

# ─── External Binaries ───────────────────────────────────────────────────────


# Capture CWD at import time — Electron spawns the backend with cwd=projectRoot,
# so this is a reliable fallback when PROJECT_ROOT resolution fails in onefile builds.
_SPAWN_CWD = Path(os.getcwd())


def _find_bin(name: str) -> str:
    """Locate a binary: CWD/bin first (Electron sets cwd=projectRoot), then bundled
    bin/ dir, then app-data/bin, ~/.local/bin, then PATH."""
    is_win = sys.platform == "win32"
    # On Windows, append .exe if not already present
    candidates = [name]
    if is_win and not name.endswith(".exe"):
        candidates.insert(0, name + ".exe")

    for candidate in candidates:
        # CWD-based: Electron sets cwd=<app-data dir> when launching the backend
        cwd_bin = _SPAWN_CWD / "bin" / candidate
        if cwd_bin.exists():
            return str(cwd_bin)
        bundled = PROJECT_ROOT / "bin" / candidate
        if bundled.exists():
            return str(bundled)
        app_data = PROJECT_ROOT / "app-data" / "bin" / candidate
        if app_data.exists():
            return str(app_data)
        local = Path.home() / ".local" / "bin" / candidate
        if local.exists():
            return str(local)

    return name  # rely on PATH


N_M3U8DL_RE = _find_bin("N_m3u8DL-RE")
SHAKA_PACKAGER = _find_bin("shaka-packager")
MP4DECRYPT = _find_bin("mp4decrypt")

# Prepend bundled bin dir to PATH so child processes (N_m3u8DL-RE) find ffmpeg, mkvmerge,
# mp4decrypt, etc.  Check both CWD-based path and PROJECT_ROOT-based path so that onefile
# Nuitka builds (where PROJECT_ROOT may resolve differently) are also covered.
for _bin_dir in [str(_SPAWN_CWD / "bin"), str(PROJECT_ROOT / "bin")]:
    if os.path.isdir(_bin_dir) and _bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _bin_dir + os.pathsep + os.environ.get("PATH", "")

# ─── HTTP ─────────────────────────────────────────────────────────────────────

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:148.0) "
    "Gecko/20100101 Firefox/148.0"
)

# ─── Provider URL Patterns ────────────────────────────────────────────────────

PROVIDER_PATTERNS = {
    "globoplay": re.compile(r"globoplay\.globo\.com/v/(\d+)"),
    "mubi": re.compile(r"mubi\.com/(?:\w{2}/)?films/([^/\s?]+)"),
    "filmicca": re.compile(r"filmicca\.com\.br/watch/([0-9a-f-]{36})"),
    "looke": re.compile(r"looke\.com\.br/detalhes/(\d+)"),
    "spcine": re.compile(r"spcineplay\.com\.br/videos/(\d+)"),
    "criterionchannel": re.compile(r"criterionchannel\.com/(?:[^/]+/)?videos/([^/?\s]+)"),
}
