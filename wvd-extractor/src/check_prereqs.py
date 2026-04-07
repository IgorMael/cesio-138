"""
Prerequisite checks: Python version, ADB availability, WSL2 bridge.
"""

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from . import env_detect
from .ui import step, info, warn, error, fatal, success


# Well-known SDK platform-tools locations per OS
_ADB_SEARCH_PATHS = []
if env_detect.is_windows():
    _local = Path(
        __import__("os").environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    )
    _ADB_SEARCH_PATHS = [
        _local / "Android" / "Sdk" / "platform-tools" / "adb.exe",
    ]
else:
    _ADB_SEARCH_PATHS = [
        Path.home() / "Android" / "Sdk" / "platform-tools" / "adb",
        Path("/usr/lib/android-sdk/platform-tools/adb"),
    ]


def find_adb() -> Optional[str]:
    """Locate the adb binary. Returns the path string or None."""
    # 1. PATH
    found = shutil.which("adb")
    if found:
        return found
    # 2. Well-known locations
    for p in _ADB_SEARCH_PATHS:
        if p.exists():
            return str(p)
    return None


def check_python_version():
    v = sys.version_info
    if v < (3, 8):
        fatal(f"Python >= 3.8 is required (you have {v.major}.{v.minor}.{v.micro}).")
        sys.exit(1)


def check_adb() -> str:
    """Find adb or exit with clear guidance."""
    adb = find_adb()
    if adb:
        info(f"ADB found: {adb}")
        return adb

    error("ADB (Android Debug Bridge) not found.")
    if env_detect.is_windows():
        info("Install Android Studio or download Platform Tools from:")
        info("  https://developer.android.com/tools/releases/platform-tools")
    elif env_detect.is_wsl2():
        info("ADB must be available inside WSL2. Two options:")
        info("  a) Install adb in WSL2: sudo apt install adb")
        info("  b) Or install Android Studio on Windows (ADB bridge setup will follow)")
    else:
        info("Install adb: sudo apt install adb  (or install Android Studio)")
    sys.exit(1)


def check_wsl2_bridge(adb: str):
    """
    If in WSL2, configure the ADB env and test connectivity.
    Prints the netsh portproxy command if the bridge is not working.
    """
    if not env_detect.is_wsl2():
        return

    win_ip = env_detect.configure_adb_env_for_wsl2()
    if not win_ip:
        warn("Could not determine Windows host IP from /etc/resolv.conf.")
        warn("ADB bridge to Windows emulator may not work.")
        return

    info(f"WSL2 detected. Configured ADB to reach Windows at {win_ip}:5037")

    # Test connectivity
    try:
        result = subprocess.run(
            [adb, "devices"],
            capture_output=True, text=True, timeout=5,
        )
        lines = [l for l in result.stdout.strip().splitlines() if "\tdevice" in l]
        if lines:
            success("ADB bridge working — device(s) visible from WSL2.")
            return
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    warn("ADB bridge to Windows appears to be down.")
    print()
    info("Run this command in a Windows PowerShell (as Administrator):")
    print()
    print(
        '  netsh interface portproxy add v4tov4 '
        'listenport=5037 listenaddress=0.0.0.0 '
        'connectport=5037 connectaddress=127.0.0.1'
    )
    print()
    info("Then make sure the Android emulator is running on Windows")
    info("and 'adb devices' shows it in a Windows terminal.")
    print()
    info("After that, re-run this script.")
    sys.exit(1)


def run_all_checks() -> str:
    """Run all prerequisite checks. Returns the adb path."""
    check_python_version()
    adb = check_adb()
    check_wsl2_bridge(adb)
    return adb
