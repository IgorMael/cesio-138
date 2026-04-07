"""
Platform and environment detection utilities.
"""

import os
import sys
import subprocess
from pathlib import Path
from typing import Optional


def is_windows() -> bool:
    return sys.platform == "win32"


def is_wsl2() -> bool:
    """Detect if running inside WSL2 (Linux under Windows)."""
    if is_windows():
        return False
    try:
        with open("/proc/version", "r") as f:
            return "microsoft" in f.read().lower()
    except FileNotFoundError:
        return False


def get_windows_ip_from_wsl() -> Optional[str]:
    """Parse the Windows host IP from /etc/resolv.conf (WSL2 only)."""
    try:
        with open("/etc/resolv.conf", "r") as f:
            for line in f:
                if line.strip().startswith("nameserver"):
                    return line.split()[1]
    except (FileNotFoundError, IndexError):
        pass
    return None


def configure_adb_env_for_wsl2() -> Optional[str]:
    """
    If running in WSL2, set environment variables so adb reaches the
    Windows-side ADB server.  Returns the Windows IP used, or None if
    not applicable.
    """
    if not is_wsl2():
        return None

    ip = get_windows_ip_from_wsl()
    if ip:
        os.environ["ANDROID_ADB_SERVER_ADDRESS"] = ip
        os.environ["ANDROID_ADB_SERVER_PORT"] = "5037"
    return ip


def get_platform_label() -> str:
    if is_windows():
        return "Windows"
    if is_wsl2():
        return "WSL2 (Linux under Windows)"
    return "Linux"


def get_cesio_data_dir() -> Path:
    """Return the Cesio-138 data directory (mirrors backend/config.py logic)."""
    env_dir = os.environ.get("CESIO_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if is_windows():
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "Cesio-138"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        return base / "cesio-138"
