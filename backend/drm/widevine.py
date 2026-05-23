"""
Widevine license key retrieval using pywidevine.
"""

import json
from base64 import b64decode
from pathlib import Path
from typing import List, Optional

import httpx

from backend.config import USER_AGENT, SSL_VERIFY


def get_widevine_keys(
    pssh: str,
    license_url: str,
    wvd_path: Path,
    license_headers: Optional[dict] = None,
) -> List[str]:
    """Request Widevine keys. Returns list of 'KID:KEY' strings."""
    from pywidevine.cdm import Cdm
    from pywidevine.device import Device
    from pywidevine.pssh import PSSH

    if license_headers is None:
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
        # Try fetching a service certificate first (some servers require it).
        # The browser always does this exchange before the real license request.
        try:
            cert_challenge = b"\x08\x04"
            cert_resp = httpx.post(
                license_url, content=cert_challenge, headers=license_headers,
                verify=SSL_VERIFY,
            )
            cert_resp.raise_for_status()
            cert_data = cert_resp.content
            # If the response is JSON-wrapped, extract the inner data
            ct = cert_resp.headers.get("content-type", "")
            if "json" in ct:
                body = cert_resp.json()
                if "license" in body:
                    cert_data = b64decode(body["license"])
            cdm.set_service_certificate(session_id, cert_data)
        except Exception:
            pass  # Not all servers support/require service certificates

        challenge = cdm.get_license_challenge(session_id, PSSH(pssh))
        resp = httpx.post(license_url, content=challenge, headers=license_headers, verify=SSL_VERIFY)
        resp.raise_for_status()

        # DRMtoday returns JSON {"status":"OK","license":"<base64>"}
        license_data = resp.content
        content_type = resp.headers.get("content-type", "")
        if "json" in content_type:
            body = resp.json()
            license_data = b64decode(body["license"])

        cdm.parse_license(session_id, license_data)
        return [
            f"{k.kid.hex}:{k.key.hex()}"
            for k in cdm.get_keys(session_id)
            if k.type == "CONTENT"
        ]
    finally:
        cdm.close(session_id)
