# Globoplay Video Downloader — Project Reference

## Table of Contents

1. [Project Goal](#project-goal)
2. [Widevine DRM Overview](#widevine-drm-overview)
3. [Key Concepts & Glossary](#key-concepts--glossary)
4. [Required Tools](#required-tools)
5. [General Workflow](#general-workflow)
6. [Detailed Technical Process](#detailed-technical-process)
7. [CDM Acquisition](#cdm-acquisition)
8. [Key Retrieval Patterns](#key-retrieval-patterns)
9. [Downloading & Decrypting](#downloading--decrypting)
10. [Muxing & Output](#muxing--output)
11. [Globoplay-Specific Notes](#globoplay-specific-notes)
12. [Python Dependencies](#python-dependencies)
13. [Reference Code Patterns](#reference-code-patterns)
14. [Troubleshooting](#troubleshooting)

---

## Project Goal

Build a Python-based tool to download videos from **Globoplay** (globoplay.globo.com), a Brazilian streaming service owned by Grupo Globo. The tool must handle:

- Authentication with Globoplay
- Extracting MPD/M3U8 manifest URLs
- Extracting PSSH from manifests
- Obtaining Widevine decryption keys via license server
- Downloading encrypted DASH/HLS streams
- Decrypting streams
- Muxing audio + video + subtitles into a playable file

---

## Widevine DRM Overview

Widevine is Google's DRM system used by most streaming services. It has 3 security levels:

- **L1**: Hardware-backed, highest security (Netflix HD, Disney+, etc.)
- **L3**: Software-only, lowest security — this is what we can extract and use
- **L2**: Rarely used

The DRM flow:

```
Client                          CDN / License Server
  |                                     |
  |-- Request MPD/manifest ------------>|
  |<-- MPD with PSSH + stream URLs -----|
  |                                     |
  |-- License Request (challenge) ----->|  (contains PSSH + CDM client_id)
  |<-- License Response (encrypted) ----|  (contains content keys)
  |                                     |
  |-- Download encrypted segments ----->|
  |-- Decrypt locally with keys ------->|
```

### Key Exchange Process

1. Client obtains MPD, extracts PSSH (Protection System Specific Header)
2. Client creates a "challenge" using PSSH + CDM (Content Decryption Module)
3. Challenge is POSTed to the license server URL
4. License server responds with encrypted license
5. CDM decrypts the response using its private key → yields content decryption keys
6. Content keys are used to decrypt AES-encrypted media segments

---

## Key Concepts & Glossary

| Term | Description |
|------|-------------|
| **CDM** | Content Decryption Module — contains client_id (public) + private_key. Packaged as `.wvd` file |
| **WVD** | Widevine Device file — compact binary containing both client_id and private_key |
| **PSSH** | Protection System Specific Header — base64-encoded blob identifying the content's encryption. Found in MPD or init segments |
| **MPD** | Media Presentation Description — XML file describing DASH streams (resolutions, codecs, segment URLs) |
| **M3U8** | HLS playlist file — alternative to MPD for HLS streams |
| **DASH** | Dynamic Adaptive Streaming over HTTP — streaming protocol using MPD manifests |
| **HLS** | HTTP Live Streaming — Apple's streaming protocol using M3U8 playlists |
| **License URL** | Server endpoint where the DRM challenge is POSTed to obtain decryption keys |
| **Challenge** | Encrypted message containing PSSH + CDM info, sent to license server |
| **KID** | Key ID — identifies which key to use for decryption |
| **Content Key** | The actual AES key used to decrypt media segments |
| **default_KID** | Found in MPD's `<ContentProtection>` element, used to generate PSSH if not directly available |
| **init segment** | First segment of a DASH stream (init.m4f), contains encryption metadata |
| **cURL of license** | The browser's license request copied as cURL — provides headers, tokens, and license URL |

---

## Required Tools

### Core Python Packages

| Package | Purpose |
|---------|---------|
| `pywidevine` | Python Widevine CDM implementation for key extraction |
| `httpx` | Modern HTTP client (preferred over `requests`) |
| `xmltodict` or `lxml` / `selectolax` | MPD XML parsing |

### External Binaries (must be in PATH)

| Tool | Purpose | Source |
|------|---------|--------|
| `N_m3u8DL-RE` | Download DASH/HLS streams (replaces yt-dlp for DRM content) | https://github.com/nilaoda/N_m3u8DL-RE/releases |
| `mp4decrypt` | Decrypt Widevine-encrypted MP4/M4A files | https://www.bento4.com/downloads/ |
| `shaka-packager` | Alternative to mp4decrypt (faster) | https://github.com/shaka-project/shaka-packager/releases |
| `ffmpeg` | Audio/video processing, muxing | https://ffmpeg.org/ |
| `mkvmerge` | MKV muxing (part of MKVToolNix) | https://mkvtoolnix.download/ |

### Optional Browser Tools

| Tool | Purpose |
|------|---------|
| **The Stream Detector** | Firefox/Chrome extension to detect MPD/M3U8 URLs |
| **HttpToolKit** | HTTPS traffic interception for debugging API calls |
| Browser DevTools (F12) | Inspect network traffic, find MPDs and license URLs |

---

## General Workflow

```
1. Authenticate with Globoplay (obtain session tokens)
       ↓
2. Get video metadata (title, series info, video ID)
       ↓
3. Request MPD/manifest URL from Globoplay API
       ↓
4. Extract PSSH from MPD
   - Parse MPD XML for <cenc:pssh> element (starts with "AAAA")
   - OR extract default_KID and generate PSSH
   - OR download init.m4f segment and extract PSSH from it
       ↓
5. Obtain License URL from API or network traffic
       ↓
6. Create Widevine challenge using pywidevine
       ↓
7. POST challenge to license URL (with appropriate headers/tokens)
       ↓
8. Parse license response → extract content keys (KID:KEY pairs)
       ↓
9. Download encrypted streams with N_m3u8DL-RE
       ↓
10. Decrypt with mp4decrypt or shaka-packager using obtained keys
       ↓
11. Mux audio + video + subtitles → final playable file (.mkv or .mp4)
```

---

## Detailed Technical Process

### Step 1: PSSH Extraction from MPD

Three methods, in order of preference:

**Method A — Direct from MPD XML:**
```python
from selectolax.lexbor import LexborHTMLParser

r = httpx.get(mpd_url)
kid = (
    LexborHTMLParser(r.text)
    .css_first('ContentProtection')
    .attributes.get('cenc:default_kid')
    .replace('-', '')
)
# Generate PSSH from KID
s = f'000000387073736800000000edef8ba979d64acea3c827dcd51d21ed000000181210{kid}48e3dc959b06'
pssh = b64encode(bytes.fromhex(s)).decode()
```

**Method B — XML parsing with namespaces:**
```python
import xml.etree.ElementTree as ET

WIDEVINE_SYSTEM_ID = 'EDEF8BA9-79D6-4ACE-A3C8-27DCD51D21ED'
namespaces = {
    'cenc': 'urn:mpeg:cenc:2013',
    '': 'urn:mpeg:dash:schema:mpd:2011'
}

root = ET.fromstring(mpd_content)
# Look for Widevine PSSH directly
for elem in root.findall('.//ContentProtection', namespaces):
    scheme = elem.attrib.get('schemeIdUri', '').upper()
    if 'EDEF8BA9' in scheme:
        pssh_elem = elem.find('cenc:pssh', namespaces)
        if pssh_elem is not None:
            return pssh_elem.text.strip()

# Fallback: get default_KID and generate PSSH
for elem in root.findall('.//ContentProtection', namespaces):
    kid = elem.attrib.get('cenc:default_KID', '').replace('-', '')
    if kid:
        s = f'000000387073736800000000edef8ba979d64acea3c827dcd51d21ed000000181210{kid}48e3dc959b06'
        return b64encode(bytes.fromhex(s)).decode()
```

**Method C — From init segment (last resort):**
```python
# Download init.m4f using yt-dlp and extract PSSH from binary
subprocess.run(['yt-dlp', '-q', '--no-warning', '--test', '--allow-u',
                '-f', 'bestvideo[ext=mp4]', '-o', 'init.m4f', mpd_url])
pssh_list = extract_pssh_from_file('init.m4f')
```

### Step 2: Key Retrieval with pywidevine

```python
from pywidevine.cdm import Cdm
from pywidevine.device import Device
from pywidevine.pssh import PSSH

WVD_PATH = "./device.wvd"

def get_keys(pssh_b64, license_url, headers=None):
    device = Device.load(WVD_PATH)
    cdm = Cdm.from_device(device)
    session_id = cdm.open()

    challenge = cdm.get_license_challenge(session_id, PSSH(pssh_b64))

    # POST challenge to license server
    response = httpx.post(license_url, data=challenge, headers=headers)
    response.raise_for_status()

    cdm.parse_license(session_id, response.content)

    keys = []
    for key in cdm.get_keys(session_id):
        if key.type == 'CONTENT':
            keys.append(f"{key.kid.hex}:{key.key.hex()}")

    cdm.close(session_id)
    return keys
```

### Step 3: Download + Decrypt + Mux (all-in-one with N_m3u8DL-RE)

```python
import subprocess

key_string = "kid_hex:key_hex"  # from get_keys()

command = [
    'N_m3u8DL-RE',
    mpd_url,
    '--auto-select',       # auto-select best streams
    '--save-name', video_name,
    '--save-dir', output_dir,
    '--tmp-dir', './tmp',
    '-mt',                 # multi-threaded download
    '--key', key_string,   # decryption key
    '-M', 'format=mkv:muxer=mkvmerge',  # mux into MKV
]
subprocess.run(command)
```

### Alternative: Separate download + decrypt

```bash
# Download encrypted
N_m3u8DL-RE "$MPD_URL" --save-name encrypted

# Decrypt video
mp4decrypt --key KID:KEY encrypted.mp4 decrypted_video.mp4

# Decrypt audio
mp4decrypt --key KID:KEY encrypted.m4a decrypted_audio.m4a

# Mux
ffmpeg -i decrypted_video.mp4 -i decrypted_audio.m4a -vcodec copy -acodec copy output.mp4
# OR
mkvmerge -o output.mkv decrypted_video.mp4 decrypted_audio.m4a subtitles.srt
```

### Shaka-packager alternative to mp4decrypt (faster):

```bash
shaka-packager \
  in=encrypted.mp4,stream=video,output=decrypted.mp4 \
  --enable_raw_key_decryption \
  --keys key_id=KID_HEX:key=KEY_HEX
```

---

## CDM Acquisition

A CDM (`.wvd` file) is **required**. Options:

1. **Extract from a rooted Android device** using [KeyDive](https://github.com/hyugogirubato/KeyDive)
   - Requires: Magisk, Frida, rooted device
   - Command: `python keydive.py -a -d <deviceID> -w`
   - Produces: `device.wvd`

2. **Extract from Android Studio emulator** — see [Dumping-Your-own-L3-CDM-with-Android-Studio](https://forum.videohelp.com/threads/408031)

3. **Use a shared/community CDM** (various sources in VideoHelp forums)

4. **Create WVD manually** from client_id + private_key:
   ```bash
   pywidevine create-device -k device_private_key -c device_client_id_blob -t ANDROID -l3 -o WVD
   ```

---

## Key Retrieval Patterns

Different streaming services require different approaches. From simplest to most complex:

### Pattern 1: PSSH + License URL (basic headers)
Sites: tg4.ie, some free sites. Headers are mostly ignored.
```python
response = httpx.post(license_url, data=challenge)
```

### Pattern 2: PSSH + License URL + Required Headers
Sites: channel5.com. Specific `Referer` and `Origin` headers required.
```python
headers = {
    'Origin': 'https://www.example.com',
    'Referer': 'https://www.example.com/',
    'Content-type': 'application/octet-stream',
}
response = httpx.post(license_url, data=challenge, headers=headers)
```

### Pattern 3: PSSH + License URL + Token in x-custom-data header
Sites: npostart.nl. Token may expire quickly (45 seconds!).
```python
headers = {
    'x-custom-data': token_value,
    ...
}
```

### Pattern 4: PSSH + License URL + Certificate Exchange (two-step)
Sites: channel4.com, rte.ie. Requires initial license call to get certificate, then second call with challenge.
```python
# 1. Get service certificate
cert_challenge = cdm.get_service_certificate_challenge(session_id)
cert_response = httpx.post(license_url, data=cert_challenge, headers=headers)
cdm.set_service_certificate(session_id, cert_response.content)

# 2. Now get the actual license
challenge = cdm.get_license_challenge(session_id, PSSH(pssh))
license_response = httpx.post(license_url, data=challenge, headers=headers)
cdm.parse_license(session_id, license_response.content)
```

### Important Notes on License Requests

- **The challenge data comes from OUR CDM**, not the browser's
- We take from the browser: headers, license URL, MPD URL
- We do NOT use the browser's `data` payload — we generate our own challenge
- Some tokens expire quickly — script automation is often necessary
- The browser's license request data contains info encrypted for the browser's CDM, useless to us

---

## Muxing & Output

### MKV output (recommended, slightly smaller files):
```bash
# Using mkvmerge
mkvmerge -o output.mkv video.mp4 audio.m4a subtitles.srt

# Using N_m3u8DL-RE inline
N_m3u8DL-RE ... -M format=mkv:muxer=mkvmerge
```

### MP4 output:
```bash
# Using ffmpeg
ffmpeg -i video.mp4 -i audio.m4a -vcodec copy -acodec copy output.mp4

# Using N_m3u8DL-RE inline
N_m3u8DL-RE ... -M format=mp4:muxer=ffmpeg
```

---

## Globoplay-Specific Notes

**TODO — Research needed:**

- [ ] Globoplay API endpoints for authentication
- [ ] How Globoplay serves MPD/M3U8 manifests
- [ ] Globoplay license server URL pattern
- [ ] Required headers/tokens for Globoplay license requests
- [ ] Whether Globoplay uses certificate exchange (Pattern 4)
- [ ] Globoplay subscription tiers and content access
- [ ] Geographic restrictions (likely Brazil-only, may need VPN)
- [ ] Globoplay video ID format and URL structure
- [ ] Available resolutions and quality options

### Likely Architecture (to verify)

Globoplay is a Globo product. Based on similar Brazilian streaming services:
- Likely uses Widevine L3 for web playback
- May use a CDN like Akamai or a proprietary Globo CDN
- API likely at `api.globoplay.globo.com` or similar
- Authentication via Globo account (Conta Globo)
- Content may use DASH (MPD) or HLS (M3U8) or both

### Investigation Steps

1. Open Globoplay in browser, play a video
2. Open DevTools (F12) → Network tab
3. Filter for `mpd` or `m3u8` to find manifest
4. Filter for `license` or `widevine` to find license URL
5. Copy the license request as cURL
6. Analyze headers and request structure
7. Check if there's a public API or if we need to reverse-engineer endpoints

---

## Python Dependencies

```
# requirements.txt
pywidevine>=1.8.0
httpx>=0.27.0
selectolax
pyfiglet
termcolor
beaupy
rich
```

Extra tools that may be useful:
```
scrapy        # HTML selector/scraper
jmespath      # JSON path queries
lxml          # XML parsing
```

---

## Reference Code Patterns

### Generic L3 Key Retriever (from A_n_g_e_l_a's hellyes/L3.py)

The generic L3 script accepts:
1. MPD URL
2. cURL of the license request
3. Video name

It automatically:
- Fetches MPD, extracts PSSH (tries XML, regex, then init.m4f)
- Parses the cURL to extract license URL, headers, method
- Gets decryption keys via pywidevine
- Builds and runs N_m3u8DL-RE command

### Service-Specific Downloader Pattern (from ITV/C4 examples)

```python
class ServiceDownloader:
    def __init__(self):
        self.client = httpx.Client(headers={...})

    def get_pssh(self, mpd_url):
        # Fetch and parse MPD
        ...

    def get_key(self, pssh, license_url):
        # Use pywidevine to get keys
        ...

    def download(self, url):
        # 1. Get metadata from service API
        # 2. Extract MPD URL and license URL
        # 3. Get PSSH → get keys
        # 4. Build N_m3u8DL-RE command
        # 5. Run download
        ...

    def run(self):
        url = input("Enter video URL: ")
        self.download(url)
```

### Key Caching Pattern (from Channel 4 example)

```python
import json

KEYCACHE = "./.keycache/keydata.json"

def get_cached_key(video_id):
    try:
        with open(KEYCACHE) as f:
            cache = json.load(f)
            return cache.get(video_id)
    except FileNotFoundError:
        return None

def cache_key(video_id, key):
    os.makedirs(os.path.dirname(KEYCACHE), exist_ok=True)
    try:
        with open(KEYCACHE) as f:
            cache = json.load(f)
    except FileNotFoundError:
        cache = {}
    cache[video_id] = key
    with open(KEYCACHE, 'w') as f:
        json.dump(cache, f)
```

---

## Troubleshooting

### Common Issues

| Problem | Solution |
|---------|----------|
| `V_QUICKTIME` codec in output | shaka-packager failed to decrypt. Try mp4decrypt instead |
| N_m3u8DL-RE `--key --key` duplication | Ensure key format is `KID:KEY` not `--key KID:KEY` when passing to N_m3u8DL-RE |
| Token expired | Tokens in license/MPD URLs are time-limited. Get a fresh one |
| No PSSH found in MPD | Try extracting default_KID, or download init.m4f segment |
| `shaka-packager` not found | Must be named exactly `shaka-packager` in PATH (not `packager-win-x64.exe`) |
| SSL certificate errors on Android | Disable VPN/ad-blockers (e.g., Adguard) |
| pywidevine protobuf version conflict | Pin `protobuf>=4.x` or `protobuf==3.19.0` depending on your setup |
| CDM revoked | Your CDM was flagged. Need to dump a new one |

### N_m3u8DL-RE Key Flags

```
# Single key
--key KID:KEY

# N_m3u8DL-RE with shaka-packager for decryption (instead of mp4decrypt)
--use-shaka-packager --key KID:KEY

# Multi-threaded download
-mt

# Auto-select best streams
--auto-select

# Select specific streams manually
-sa all -sv best
```

### Testing Your CDM

Quick test with bitmovin demo (no headers needed):
```bash
pywidevine license -t STREAMING ./device.wvd \
  "AAAAVnBzc2gAAAAA7e+LqXnWSs6jyCfc1R0h7QAAADYIARIQ8hNTzeGOTayckD5Lc4sBSBoNd2lkZXZpbmVfdGVzdCIIMTIzNDU2NzgyB2RlZmF1bHQ=" \
  "https://cwip-shaka-proxy.appspot.com/no_auth"
```

---

## Sources

- [Decryption and the Temple of Doom](https://forum.videohelp.com/threads/404994) — CDM extraction, basic key retrieval, beginners guide
- [Decryption: The Dungeon of Despair](https://forum.videohelp.com/threads/407216) — Advanced patterns, header analysis, service-specific code
- [Decryption: The Last Crusade](https://forum.videohelp.com/threads/408557) — N_m3u8DL-RE, shaka-packager, mkvmerge, all-in-one downloaders
- [Downloading and decryption on Android](https://forum.videohelp.com/threads/405466) — Mobile setup, Termux
- [KeyDive](https://github.com/hyugogirubato/KeyDive) — CDM extraction tool
- [N_m3u8DL-RE](https://github.com/nilaoda/N_m3u8DL-RE) — Stream downloader
- [pywidevine](https://pypi.org/project/pywidevine/) — Python Widevine module
- [TwinVine](https://github.com/vinefeeder/TwinVine) — All-in-one downloader reference
