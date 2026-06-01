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
from backend.tools.trim import trim_video
from backend.tools.burn_subs import probe_tracks, burn_subtitle
from backend.tools.hardsub_remove import (
    check_installation,
    detect_gpu,
    install_vsr_suite,
    extract_srt_with_vse,
    remove_hardsub,
)
from backend.providers.globoplay import GloboAuth, GloboplayVideo
from backend.providers.mubi import MubiAuth, MubiVideo
from backend.providers.filmicca import FilmiccaAuth, FilmiccaVideo
from backend.providers.looke import LookeAuth, LookeVideo
from backend.providers.spcine import SpcineAuth, SpcineVideo
from backend.providers.criterion import CriterionAuth, CriterionVideo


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
    if provider == "criterionchannel":
        auth = CriterionAuth(token=token)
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
    if provider == "criterionchannel":
        return CriterionVideo(url, auth)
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
    elif provider == "criterionchannel":
        token = os.environ.get("CRITERION_TOKEN", "") or token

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

    elif cmd == "tool:trim":
        tool_id = command.get("id", "trim")
        input_path = command.get("input_path", "")
        trim_start = float(command.get("trim_start", 0))
        trim_end = float(command.get("trim_end", 0))
        output_path = command.get("output_path") or None

        def emit(data: dict):
            ipc_send({**data, "id": tool_id})

        try:
            result = trim_video(
                input_path=input_path,
                trim_start=trim_start,
                trim_end=trim_end,
                output_path=output_path,
                emit=emit,
            )
            ipc_send({"event": "tool_done", "id": tool_id, "output_path": result})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

    elif cmd == "tool:probe_tracks":
        tool_id = command.get("id", "probe")
        input_path = command.get("input_path", "")
        try:
            tracks = probe_tracks(input_path)
            ipc_send({"event": "tool_tracks", "id": tool_id, **tracks})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

    elif cmd == "tool:burn_subs":
        tool_id = command.get("id", "burn")
        input_path = command.get("input_path", "")
        audio_stream_index = int(command.get("audio_stream_index", 0))
        subtitle_source = command.get("subtitle_source", {})
        output_path = command.get("output_path") or None

        def emit(data: dict):
            ipc_send({**data, "id": tool_id})

        try:
            result = burn_subtitle(
                input_path=input_path,
                audio_stream_index=audio_stream_index,
                subtitle_source=subtitle_source,
                output_path=output_path,
                emit=emit,
            )
            ipc_send({"event": "tool_done", "id": tool_id, "output_path": result})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

    elif cmd == "tool:hardsub_check":
        tool_id = command.get("id", "hardsub_check")
        data_dir = command.get("data_dir") or None
        try:
            status = check_installation(data_dir)
            ipc_send({"event": "tool_hardsub_status", "id": tool_id, **status})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

    elif cmd == "tool:hardsub_install":
        tool_id = command.get("id", "hardsub_install")
        gpu_type = command.get("gpu_type", "") or detect_gpu()
        data_dir = command.get("data_dir") or None

        def emit(data: dict):
            ipc_send({**data, "id": tool_id})

        try:
            install_vsr_suite(gpu_type=gpu_type, emit=emit, data_dir=data_dir)
            ipc_send({"event": "tool_done", "id": tool_id})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

    elif cmd == "tool:hardsub_run":
        tool_id = command.get("id", "hardsub_run")
        input_path = command.get("input_path", "")
        sub_area = command.get("sub_area", [0.75, 0.92, 0.05, 0.95])
        inpaint_mode = command.get("inpaint_mode", "sttn-auto")
        chunk_minutes = int(command.get("chunk_minutes", 30))
        do_extract_srt = bool(command.get("extract_srt", False))
        srt_language = command.get("srt_language", "pt")
        output_path = command.get("output_path") or None
        data_dir = command.get("data_dir") or None

        def emit(data: dict):
            ipc_send({**data, "id": tool_id})

        def _remapped(base_emit, offset_pct: int, range_pct: int):
            def inner(data):
                if data.get("event") == "tool_progress":
                    pct = int(data.get("percent", 0))
                    data = {**data, "percent": offset_pct + int(pct * range_pct / 100)}
                base_emit(data)
            return inner

        try:
            from pathlib import Path as _Path
            status = check_installation(data_dir)
            if not status.get("installed"):
                raise RuntimeError("VSR is not installed. Please run the setup first.")

            venv_python = status["venv_python"]
            vsr_path = status["vsr_path"]
            vse_path = status.get("vse_path")

            if not output_path:
                inp = _Path(input_path)
                output_path = str(inp.parent / f"{inp.stem}_no_hardsub{inp.suffix}")

            srt_path = str(_Path(output_path).with_suffix(".srt"))

            if do_extract_srt:
                if not status.get("vse_available"):
                    emit({"event": "tool_log",
                          "message": "[!] VSE not available — skipping OCR extraction."})
                    vsr_emit = emit
                else:
                    ocr_emit = _remapped(emit, 0, 25)
                    vsr_emit = _remapped(emit, 25, 75)
                    extract_srt_with_vse(
                        venv_python=venv_python,
                        vse_path=vse_path,
                        input_path=input_path,
                        language=srt_language,
                        sub_area_fractions=tuple(sub_area),
                        output_srt=srt_path,
                        emit=ocr_emit,
                    )
            else:
                vsr_emit = emit

            result = remove_hardsub(
                venv_python=venv_python,
                vsr_path=vsr_path,
                input_path=input_path,
                output_path=output_path,
                sub_area_fractions=tuple(sub_area),
                inpaint_mode=inpaint_mode,
                chunk_minutes=chunk_minutes,
                emit=vsr_emit,
            )

            extra = {}
            if do_extract_srt and _Path(srt_path).exists():
                extra["srt_path"] = srt_path
            ipc_send({"event": "tool_done", "id": tool_id, "output_path": result, **extra})
        except Exception as e:
            ipc_send({"event": "tool_error", "id": tool_id, "message": str(e)})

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

        # Run downloads and tools in a thread so IPC loop stays responsive
        if command.get("cmd") in ("download", "tool:trim", "tool:probe_tracks", "tool:burn_subs",
                                    "tool:hardsub_install", "tool:hardsub_run"):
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
