#!/usr/bin/env python3
"""
gdown backend — CLI and IPC entry point.

CLI mode (backward compatible):
    python -m backend.main <globoplay_video_url>

IPC mode (for Electron frontend):
    python -m backend.main --ipc
    Reads JSON commands from stdin (one per line), writes JSON events to stdout.
"""

import json
import os
import sys
import threading
from typing import Optional

from backend.config import PROVIDER_PATTERNS, INCLUDE_SUBS, MULTI_THREAD
from backend.downloader import download
from backend.providers.globoplay import GloboAuth, GloboplayVideo
from backend.providers.mubi import MubiAuth, MubiVideo
from backend.providers.filmicca import FilmiccaAuth, FilmiccaVideo
from backend.providers.looke import LookeAuth, LookeVideo
from backend.providers.spcine import SpcineAuth, SpcineVideo


# ─── Provider Detection ──────────────────────────────────────────────────────


def detect_provider(url: str) -> Optional[str]:
    """Return provider name if URL matches a known pattern, else None."""
    for name, pattern in PROVIDER_PATTERNS.items():
        if pattern.search(url):
            return name
    return None


# ─── Provider Factory ────────────────────────────────────────────────────────


def create_auth(provider: str, token: str = "", email: str = "", password: str = "", **kwargs):
    if provider == "globoplay":
        auth = GloboAuth(email, password)
        if token:
            auth.glbid = token
        else:
            auth.login()
        return auth
    if provider == "mubi":
        auth = MubiAuth(token)
        if not token:
            auth.login()  # will raise if no token
        return auth
    if provider == "filmicca":
        auth = FilmiccaAuth(token=token, email=email, password=password)
        if not token:
            auth.login()
        return auth
    if provider == "looke":
        looke_cookie = kwargs.get("looke_cookie", "")
        dv_cookie = kwargs.get("dv_cookie", "")
        auth = LookeAuth(token=token, looke_cookie=looke_cookie, dv_cookie=dv_cookie)
        if not token:
            auth.login()
        return auth
    if provider == "spcine":
        auth = SpcineAuth(token=token)
        if not token:
            auth.login()
        return auth
    raise ValueError(f"Unknown provider: {provider}")


def create_video(provider: str, url: str, auth):
    if provider == "globoplay":
        return GloboplayVideo(url, auth)
    if provider == "mubi":
        return MubiVideo(url, auth)
    if provider == "filmicca":
        return FilmiccaVideo(url, auth)
    if provider == "looke":
        return LookeVideo(url, auth)
    if provider == "spcine":
        return SpcineVideo(url, auth)
    raise ValueError(f"Unknown provider: {provider}")


# ─── CLI Mode ─────────────────────────────────────────────────────────────────


def run_cli(video_url: str):
    token = os.environ.get("GLOBO_TOKEN", "") or os.environ.get("MUBI_TOKEN", "")
    email = os.environ.get("GLOBO_EMAIL", "")
    password = os.environ.get("GLOBO_PASSWORD", "")

    provider = detect_provider(video_url)
    if not provider:
        print(f"[!] Cannot detect provider for URL: {video_url}")
        sys.exit(1)

    print(f"[+] Detected provider: {provider}")

    # Use provider-specific token env var
    if provider == "mubi":
        token = os.environ.get("MUBI_TOKEN", "") or token
    elif provider == "globoplay":
        token = os.environ.get("GLOBO_TOKEN", "") or token
    elif provider == "filmicca":
        token = os.environ.get("FILMICCA_TOKEN", "") or token
    elif provider == "looke":
        token = os.environ.get("LOOKE_TOKEN", "") or token
    elif provider == "spcine":
        token = os.environ.get("SPCINE_TOKEN", "") or token

    extra = {}
    if provider == "looke":
        extra["looke_cookie"] = os.environ.get("LOOKE_COOKIE", "")
        extra["dv_cookie"] = os.environ.get("LOOKE_DV", "")

    auth = create_auth(provider, token=token, email=email, password=password, **extra)
    if token:
        print("[+] Using provided GLOBO_TOKEN")

    video = create_video(provider, video_url, auth)
    download(auth, video)


# ─── IPC Mode ─────────────────────────────────────────────────────────────────


def ipc_send(data: dict):
    """Write a JSON line to stdout for the Electron frontend."""
    sys.stdout.write(json.dumps(data) + "\n")
    sys.stdout.flush()


def ipc_handle(command: dict):
    """Process a single IPC command."""
    cmd = command.get("cmd")

    if cmd == "ping":
        ipc_send({"event": "pong"})

    elif cmd == "detect_provider":
        url = command.get("url", "")
        result = detect_provider(url)
        ipc_send({"event": "provider_detected", "provider": result, "url": url})

    elif cmd == "get_video_info":
        url = command.get("url", "")
        token = command.get("token", "")
        provider = command.get("provider") or detect_provider(url)
        if not provider:
            ipc_send({"event": "error", "message": f"Unknown provider for URL: {url}"})
            return
        try:
            extra = {}
            if provider == "looke":
                extra["looke_cookie"] = command.get("looke_cookie", "")
                extra["dv_cookie"] = command.get("dv_cookie", "")
            auth = create_auth(provider, token=token, **extra)
            video = create_video(provider, url, auth)
            info = {
                "event": "video_info",
                "title": video.get_title(),
                "mpd_url": video.get_mpd_url(),
                "license_url": video.get_license_url(),
            }
            ipc_send(info)
        except Exception as e:
            ipc_send({"event": "error", "message": str(e)})

    elif cmd == "download":
        url = command.get("url", "")
        token = command.get("token", "")
        provider = command.get("provider") or detect_provider(url)
        output_dir = command.get("output_dir", "")
        output_format = command.get("output_format", "")
        include_subs = command.get("include_subs", INCLUDE_SUBS)
        multi_thread = command.get("multi_thread", MULTI_THREAD)
        download_id = command.get("id", "")
        frontend_metadata = command.get("metadata")

        if not provider:
            ipc_send({"event": "error", "message": f"Unknown provider for URL: {url}", "id": download_id})
            return

        def emit(data: dict):
            data["id"] = download_id
            ipc_send(data)

        try:
            extra = {}
            if provider == "looke":
                extra["looke_cookie"] = command.get("looke_cookie", "")
                extra["dv_cookie"] = command.get("dv_cookie", "")
            auth = create_auth(provider, token=token, **extra)
            video = create_video(provider, url, auth)
            if frontend_metadata and hasattr(video, 'set_frontend_metadata'):
                video.set_frontend_metadata(frontend_metadata)
            download(
                auth,
                video,
                output_dir=output_dir,
                output_format=output_format,
                include_subs=include_subs,
                multi_thread=multi_thread,
                emit=emit,
            )
        except Exception as e:
            ipc_send({"event": "error", "message": str(e), "id": download_id})

    else:
        ipc_send({"event": "error", "message": f"Unknown command: {cmd}"})


def run_ipc():
    """Main IPC loop — read JSON commands from stdin."""
    ipc_send({"event": "ready"})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            command = json.loads(line)
        except json.JSONDecodeError as e:
            ipc_send({"event": "error", "message": f"Invalid JSON: {e}"})
            continue

        # Run downloads in a thread so IPC loop stays responsive
        if command.get("cmd") == "download":
            t = threading.Thread(target=ipc_handle, args=(command,), daemon=True)
            t.start()
        else:
            ipc_handle(command)


# ─── Entry Point ──────────────────────────────────────────────────────────────


def main():
    if "--ipc" in sys.argv:
        run_ipc()
    elif len(sys.argv) >= 2 and sys.argv[1] != "--ipc":
        run_cli(sys.argv[1])
    else:
        print("Usage:")
        print("  python -m backend.main <video_url>       # CLI mode")
        print("  python -m backend.main --ipc              # IPC mode (for frontend)")
        sys.exit(1)


if __name__ == "__main__":
    main()
