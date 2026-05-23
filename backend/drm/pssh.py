"""
PSSH extraction and derivation from DASH MPD manifests.
"""

import struct
import xml.etree.ElementTree as ET
from base64 import b64encode
from typing import Optional

import httpx

from backend.config import SSL_VERIFY

_WIDEVINE_SYSTEM_ID = bytes.fromhex("edef8ba979d64acea3c827dcd51d21ed")


def pssh_from_kid(kid: str) -> str:
    """Generate a Widevine PSSH blob from a KID (UUID string or hex)."""
    kid = kid.replace("-", "").lower()
    s = f"000000387073736800000000edef8ba979d64acea3c827dcd51d21ed000000181210{kid}48e3dc959b06"
    return b64encode(bytes.fromhex(s)).decode()


def _extract_pssh_from_init(init_url: str, headers: dict) -> Optional[str]:
    """Download an init segment and extract the Widevine PSSH box from it."""
    try:
        r = httpx.get(init_url, headers=headers, follow_redirects=True, timeout=15, verify=SSL_VERIFY)
        r.raise_for_status()
    except Exception:
        return None

    data = r.content
    # Scan top-level and moov-internal boxes for 'pssh'
    return _find_widevine_pssh_in_mp4(data)


def _find_widevine_pssh_in_mp4(data: bytes) -> Optional[str]:
    """Recursively look for a Widevine PSSH box in MP4 data."""
    _CONTAINER_TYPES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"sinf", b"schi"}
    offset = 0
    while offset < len(data) - 8:
        box_size = struct.unpack(">I", data[offset : offset + 4])[0]
        box_type = data[offset + 4 : offset + 8]
        if box_size < 8:
            break
        if box_type == b"pssh" and box_size > 28:
            system_id = data[offset + 12 : offset + 28]
            if system_id == _WIDEVINE_SYSTEM_ID:
                return b64encode(data[offset : offset + box_size]).decode()
        if box_type in _CONTAINER_TYPES:
            found = _find_widevine_pssh_in_mp4(data[offset + 8 : offset + box_size])
            if found:
                return found
        offset += box_size
    return None


def extract_pssh_from_mpd(mpd_url: str, headers: dict) -> Optional[str]:
    """Return Widevine PSSH from MPD, or None if no DRM.

    Prefers the PSSH from the init segment (which reflects actual encryption)
    over the one declared in the MPD XML.
    """
    r = httpx.get(mpd_url, headers=headers, follow_redirects=True, verify=SSL_VERIFY)
    r.raise_for_status()

    mpd_pssh = None
    init_template = None
    first_rep_id = None

    try:
        root = ET.fromstring(r.text)
        has_widevine = False
        default_kid = None

        for elem in root.iter("{urn:mpeg:dash:schema:mpd:2011}ContentProtection"):
            scheme = elem.attrib.get("schemeIdUri", "").upper()

            # Collect default_KID from CENC mp4protection element
            if "MP4PROTECTION" in scheme or scheme.endswith(":2011"):
                kid = elem.attrib.get("{urn:mpeg:cenc:2013}default_KID", "")
                if kid and not default_kid:
                    default_kid = kid
                continue

            if "EDEF8BA9" not in scheme:
                continue
            has_widevine = True

            # Prefer explicit PSSH in the Widevine element
            pssh_elem = elem.find("{urn:mpeg:cenc:2013}pssh")
            if pssh_elem is not None and pssh_elem.text:
                mpd_pssh = pssh_elem.text.strip()
                break

            # Fallback: default_KID on the Widevine element itself
            kid = elem.attrib.get("{urn:mpeg:cenc:2013}default_KID", "")
            if kid:
                mpd_pssh = pssh_from_kid(kid)
                break

        # Widevine element exists but had no PSSH/KID — use the CENC default_KID
        if not mpd_pssh and has_widevine and default_kid:
            mpd_pssh = pssh_from_kid(default_kid)

        if not mpd_pssh and not has_widevine:
            return None  # No DRM

        # Try to extract PSSH from init segment (more reliable)
        for seg_tpl in root.iter("{urn:mpeg:dash:schema:mpd:2011}SegmentTemplate"):
            init_tpl = seg_tpl.attrib.get("initialization")
            if init_tpl:
                init_template = init_tpl
                break
        for rep in root.iter("{urn:mpeg:dash:schema:mpd:2011}Representation"):
            mime = ""
            parent = None
            # Get parent AdaptationSet's mimeType
            for adapt in root.iter("{urn:mpeg:dash:schema:mpd:2011}AdaptationSet"):
                if rep in list(adapt):
                    mime = adapt.attrib.get("mimeType", "")
                    break
            if "video" in mime or not first_rep_id:
                first_rep_id = rep.attrib.get("id")
                if "video" in mime:
                    break

    except ET.ParseError:
        return mpd_pssh

    # Build init segment URL and extract PSSH from it
    if init_template and first_rep_id:
        init_path = init_template.replace("$RepresentationID$", first_rep_id)
        base_url = mpd_url.rsplit("/", 1)[0] + "/"
        init_url = base_url + init_path
        init_pssh = _extract_pssh_from_init(init_url, headers)
        if init_pssh:
            return init_pssh

    return mpd_pssh
