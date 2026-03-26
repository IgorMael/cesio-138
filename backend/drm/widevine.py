"""
Widevine license key retrieval using pywidevine.
"""

from pathlib import Path
from typing import List

import httpx

from backend.config import USER_AGENT


def get_widevine_keys(pssh: str, license_url: str, wvd_path: Path) -> List[str]:
    """Request Widevine keys. Returns list of 'KID:KEY' strings."""
    from pywidevine.cdm import Cdm
    from pywidevine.device import Device
    from pywidevine.pssh import PSSH

    license_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Origin": "https://globoplay.globo.com",
        "Referer": "https://globoplay.globo.com/",
    }

    device = Device.load(wvd_path)
    cdm = Cdm.from_device(device)
    session_id = cdm.open()
    try:
        challenge = cdm.get_license_challenge(session_id, PSSH(pssh))
        resp = httpx.post(license_url, content=challenge, headers=license_headers)
        resp.raise_for_status()
        cdm.parse_license(session_id, resp.content)
        return [
            f"{k.kid.hex}:{k.key.hex()}"
            for k in cdm.get_keys(session_id)
            if k.type == "CONTENT"
        ]
    finally:
        cdm.close(session_id)
