"""
Run KeyDive to extract the Widevine CDM from the device.
"""

import glob
import os
import subprocess
import sys
import shutil
from pathlib import Path
from typing import Optional

from .ui import info, error, warn, success, fatal


DEFAULT_TIMEOUT = 180  # 3 minutes — CDM init can be slow


def _find_keydive_bin() -> str:
    """Locate the keydive binary inside the local venv or PATH."""
    # 1. Our own venv
    here = Path(__file__).resolve().parent.parent
    venv_bin = here / "venv-wvd" / ("Scripts" if sys.platform == "win32" else "bin") / "keydive"
    if venv_bin.exists():
        return str(venv_bin)
    # On Windows try .exe
    if sys.platform == "win32" and venv_bin.with_suffix(".exe").exists():
        return str(venv_bin.with_suffix(".exe"))
    # 2. PATH
    found = shutil.which("keydive")
    if found:
        return found
    fatal("'keydive' command not found. Did you run setup first?")
    sys.exit(1)


def run_keydive(serial: str, output_dir: Path, timeout: int = DEFAULT_TIMEOUT) -> Optional[Path]:
    """
    Run keydive against the device, streaming output to the user.
    Returns the path to the extracted .wvd file, or None on failure.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    keydive = _find_keydive_bin()

    cmd = [
        keydive,
        "-s", serial,
        "-o", str(output_dir),
        "-w",           # export as .wvd
        "-a", "web",    # auto-launch DRM test in browser
    ]

    info(f"Running: {' '.join(cmd)}")
    info(f"Timeout: {timeout}s — waiting for CDM extraction...")
    print()

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        # Stream output with prefix
        for line in proc.stdout:
            print(f"  [keydive] {line}", end="")

        proc.wait(timeout=timeout)
        print()

        if proc.returncode == 0:
            success("KeyDive finished successfully.")
        else:
            warn(f"KeyDive exited with code {proc.returncode}.")

    except subprocess.TimeoutExpired:
        proc.kill()
        error(f"KeyDive timed out after {timeout}s.")
        info("The CDM might not have been triggered. Try again or increase timeout.")
        return None

    # Find the .wvd file
    return find_wvd(output_dir)


def find_wvd(output_dir: Path) -> Optional[Path]:
    """Locate any .wvd file in the output directory."""
    wvd_files = sorted(output_dir.glob("**/*.wvd"), key=os.path.getmtime, reverse=True)
    if wvd_files:
        success(f"Found WVD file: {wvd_files[0].name}")
        return wvd_files[0]
    error("No .wvd file found in output directory.")
    info(f"Check the contents of: {output_dir}")
    return None
