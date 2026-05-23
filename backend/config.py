"""
Global configuration for Cesio-138 backend.
"""

import re
import os
import shutil
import sys
from pathlib import Path

import certifi
import ssl as _ssl

# ─── Paths ────────────────────────────────────────────────────────────────────

# Detect frozen / compiled build:
#   • PyInstaller  → sys.frozen = True
#   • Nuitka onefile → __compiled__ = True (module-level), sys.frozen is NOT set
# In both cases sys.executable points to the original binary (not a temp dir).
# PROJECT_ROOT is two levels up: bin/cesio-backend(.exe) → app-data/ → root
_is_compiled = getattr(sys, 'frozen', False) or bool(globals().get('__compiled__', False))

# ─── SSL ──────────────────────────────────────────────────────────────────────

# Use certifi's CA bundle so SSL works in compiled builds and on systems with
# missing/outdated system certificates.  Don't override if already set.
os.environ.setdefault('SSL_CERT_FILE', certifi.where())
os.environ.setdefault('REQUESTS_CA_BUNDLE', certifi.where())

# GlobalSign GCC R6 AlphaSSL CA 2025 — intermediate CA used by looke.com.br.
# The looke.com.br server does NOT send this intermediate in its TLS handshake,
# causing "unable to get local issuer certificate" on all platforms regardless
# of whether we use the system cert store or certifi.  We bundle it here so
# we can inject it into the SSL context without any network requests.
# Cert expires: 2027-05-21.  Update by fetching:
#   http://secure.globalsign.com/cacert/gsgccr6alphasslca2025.crt
_GLOBALSIGN_GCC_R6_ALPHASSL_2025 = """\
-----BEGIN CERTIFICATE-----
MIIFjTCCA3WgAwIBAgIRAIN9TriekS/nLK07x2kt3CAwDQYJKoZIhvcNAQELBQAw
TDEgMB4GA1UECxMXR2xvYmFsU2lnbiBSb290IENBIC0gUjYxEzARBgNVBAoTCkds
b2JhbFNpZ24xEzARBgNVBAMTCkdsb2JhbFNpZ24wHhcNMjUwNTIxMDIzNjUyWhcN
MjcwNTIxMDAwMDAwWjBVMQswCQYDVQQGEwJCRTEZMBcGA1UEChMQR2xvYmFsU2ln
biBudi1zYTErMCkGA1UEAxMiR2xvYmFsU2lnbiBHQ0MgUjYgQWxwaGFTU0wgQ0Eg
MjAyNTCCASIwDQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBAJ/oiu0Bviq52UUE
ADbFWmgu3rC7KDSMoorLN1Wd03McG3Z1aP71DlPCE33838r72Dfuj5M9LXfiQLJp
Au6MwNExmKOzothw4x0zGf5oBYyrCMGm3fBpLPafwYQ3MchBOWMTbf83rKUPLH48
KCJ0MnU8GUl8oA/J81wIvbbKPuNrFf6hvJDccjzc4NyxLz3A89zjV2g5whCg5O0u
9YX4Zxk9JHuc/LvllOJO4waAYLjbWBJkz3rV3ts1SmSYnJqmyRTIjXwQgRvhEYqt
DbRskt0W7M6cPwCze3GTBN2UHNpHkMs3YmVxku68I0aOQn5+uz//fDROP3z1Z/7I
APteRtECAwEAAaOCAV8wggFbMA4GA1UdDwEB/wQEAwIBhjAdBgNVHSUEFjAUBggr
BgEFBQcDAQYIKwYBBQUHAwIwEgYDVR0TAQH/BAgwBgEB/wIBADAdBgNVHQ4EFgQU
xbSTj28r3B5Iv7cQMIXO0bK7SC0wHwYDVR0jBBgwFoAUrmwFo5MT4qLn4tcc1sfw
f8hnU6AwewYIKwYBBQUHAQEEbzBtMC4GCCsGAQUFBzABhiJodHRwOi8vb2NzcDIu
Z2xvYmFsc2lnbi5jb20vcm9vdHI2MDsGCCsGAQUFBzAChi9odHRwOi8vc2VjdXJl
Lmdsb2JhbHNpZ24uY29tL2NhY2VydC9yb290LXI2LmNydDA2BgNVHR8ELzAtMCug
KaAnhiVodHRwOi8vY3JsLmdsb2JhbHNpZ24uY29tL3Jvb3QtcjYuY3JsMCEGA1Ud
IAQaMBgwCAYGZ4EMAQIBMAwGCisGAQQBoDIKAQMwDQYJKoZIhvcNAQELBQADggIB
AB/uvBuZf4CiuSahwiXn4geF52roAH+6jxsEPTXTfb7bbeMDXsYgRRsOTNA70ruZ
Tnz5DfFMuBhNoFhIFb0qR1izdy6VkdKOqFPNF2dOFI1EcnY9l2ory9mrzHqVbrL4
vzUd17FLUVyjTVU7PAv4nxyhnO1GTeT83YlrdRF31NyR6bvZVTEERHmpbWSgeveJ
LRtaMzlGWiLZ8IwkH7o6GH3jp/KPtDW4Npu8w64HrRZdN2pqQhi7+YKwfHM7H+2U
dM1BGN0sjOWMVbMSB9MtCsleS2Mb7TRZEbOHxECJLLIluQypZr7Pol3+hAqrhyKI
k+6y+Da0NeDuWxW59Ku4NvClqW1UFX1SpfNGhzVfp/CH+vPM1tySomx2jE0EnYZu
GwVucXPBsp5nUWqUV9+143glVuS7GTg9hFPjNBInn17HbCoIIQIOzj5Vd9bK3A9U
GxXNpwenDHEalCsD/4eQYDHPhFE7sNe0D/OXu+FAM02VZkARx37Jp4bDdujvgL9P
vZPR3wThvDN1CTU8Bc3xea3yKFAraKcPZLkhReQUAm2VpR+HSJRPlUpYizlF9WkL
h3KcAVCBJWvnOkVwxyU5QJMcnwW95JlOtx+9100GL99jHE5rs3gXp7F4bg8H01QT
9jVOhBBmQ7nQoXuwI0tqal2QUqZz3eeu62CU7xBwtfYR
-----END CERTIFICATE-----
"""


def _build_ssl_context() -> _ssl.SSLContext:
    """Build an SSLContext with certifi roots plus any bundled intermediate CAs.

    Some servers (e.g. looke.com.br) omit intermediate certificates from their
    TLS handshake.  Python's ssl module does not perform AIA chasing, so
    verification fails even when the root CA is trusted.  We pre-load the known
    missing intermediates here so all httpx clients work out of the box.
    """
    ctx = _ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cadata=_GLOBALSIGN_GCC_R6_ALPHASSL_2025)
    return ctx


# All httpx.Client() / httpx.get() / httpx.post() calls pass verify=SSL_VERIFY.
# Using an SSLContext directly is more robust than a file path because it
# persists the loaded intermediate CA across all connections in the process.
SSL_VERIFY: _ssl.SSLContext = _build_ssl_context()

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
