"""
PSSH extraction and derivation from DASH MPD manifests.
"""

import xml.etree.ElementTree as ET
from base64 import b64encode
from typing import Optional

import httpx


def pssh_from_kid(kid: str) -> str:
    """Generate a Widevine PSSH blob from a KID (UUID string or hex)."""
    kid = kid.replace("-", "").lower()
    s = f"000000387073736800000000edef8ba979d64acea3c827dcd51d21ed000000181210{kid}48e3dc959b06"
    return b64encode(bytes.fromhex(s)).decode()


def extract_pssh_from_mpd(mpd_url: str, headers: dict) -> Optional[str]:
    """Return Widevine PSSH from MPD, or None if no DRM."""
    r = httpx.get(mpd_url, headers=headers, follow_redirects=True)
    r.raise_for_status()

    try:
        root = ET.fromstring(r.text)
        for elem in root.iter("{urn:mpeg:dash:schema:mpd:2011}ContentProtection"):
            scheme = elem.attrib.get("schemeIdUri", "").upper()
            if "EDEF8BA9" not in scheme:
                continue
            pssh_elem = elem.find("{urn:mpeg:cenc:2013}pssh")
            if pssh_elem is not None and pssh_elem.text:
                return pssh_elem.text.strip()
            kid = elem.attrib.get("{urn:mpeg:cenc:2013}default_KID", "")
            if kid:
                return pssh_from_kid(kid)
    except ET.ParseError:
        pass

    return None
