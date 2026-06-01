"""
Download pipeline — orchestrates auth, DRM key retrieval, and N_m3u8DL-RE.
"""

import shutil
import subprocess
import sys
import json
from pathlib import Path
from typing import Callable, Optional

from backend.cache import clean_filename, clean_dirname, load_key_cache, save_key_cache
from backend.config import (
    N_M3U8DL_RE,
    OUTPUT_DIR,
    OUTPUT_FORMAT,
    INCLUDE_SUBS,
    MULTI_THREAD,
    MP4DECRYPT,
    TMP_DIR,
    USER_AGENT,
    WVD_PATH,
    SSL_VERIFY,
)
from backend.drm.pssh import extract_pssh_from_mpd
from backend.drm.widevine import get_widevine_keys
from backend.providers.base import BaseAuth, BaseVideo

# Subtitle file extensions
_SUB_EXTS = {'.srt', '.vtt', '.ass', '.ssa', '.sub', '.ttml', '.dfxp'}


def _log(msg: str, emit: Optional[Callable] = None):
    if emit:
        emit({"event": "log", "message": msg})
    else:
        print(msg)


def download(
    auth: BaseAuth,
    video: BaseVideo,
    output_dir: str = "",
    output_format: str = "",
    include_subs: bool = INCLUDE_SUBS,
    multi_thread: bool = MULTI_THREAD,
    emit: Optional[Callable] = None,
):
    """
    Full download pipeline for a single video.

    Args:
        auth: Authenticated provider auth instance.
        video: Video metadata instance.
        output_dir: Override output directory.
        output_format: Override format ("mp4" or "mkv").
        include_subs: Include subtitles.
        multi_thread: Use multi-threaded download.
        emit: Optional callback for IPC events. Called with dict like
              {"event": "progress", "stage": "...", "percent": N}.
              If None, prints to stdout (CLI mode).
    """
    out_dir = output_dir or str(OUTPUT_DIR)
    out_fmt = output_format or OUTPUT_FORMAT

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Get video info
    _log("[*] Fetching video info...", emit)
    if emit:
        emit({"event": "progress", "stage": "fetching_info", "percent": 0})

    mpd_url = video.get_mpd_url()
    license_url = video.get_license_url()
    title = video.get_title()
    filename = video.get_filename()
    metadata = video.get_metadata()

    _log(f"[+] Title:       {title}", emit)
    _log(f"[+] Filename:    {filename}", emit)
    _log(f"[+] MPD:         {mpd_url}", emit)
    _log(f"[+] License URL: {license_url or 'none (unencrypted)'}", emit)

    if emit:
        emit({
            "event": "video_info",
            "title": title,
            "filename": filename,
            "mpd_url": mpd_url,
            "encrypted": bool(license_url),
            "metadata": metadata,
        })
        emit({"event": "progress", "stage": "fetching_info", "percent": 100})

    # 2. Check for DRM
    key_args: list = []
    if license_url:
        if emit:
            emit({"event": "progress", "stage": "drm_keys", "percent": 0})

        cache = load_key_cache()
        if mpd_url in cache:
            _log("[+] Using cached decryption key(s)", emit)
            cached = cache[mpd_url]
            # Support both old (single string) and new (list) cache formats
            if isinstance(cached, list):
                for k in cached:
                    key_args += ["--key", k]
            else:
                key_args = ["--key", cached]
        else:
            req_headers = auth.request_headers()
            pssh = extract_pssh_from_mpd(mpd_url, req_headers)
            if not pssh:
                _log("[*] No DRM found in MPD — content is unencrypted", emit)
                license_url = None
            if pssh:
                if not WVD_PATH.exists():
                    msg = f"DRM content but {WVD_PATH} not found. See CDM_EXTRACTION.md."
                    if emit:
                        emit({"event": "error", "message": msg})
                    raise RuntimeError(msg)
                _log("[*] Requesting Widevine keys...", emit)
                license_headers = None
                if hasattr(video, 'get_license_headers'):
                    license_headers = video.get_license_headers()
                keys = get_widevine_keys(pssh, license_url, WVD_PATH, license_headers=license_headers)
                if not keys:
                    msg = "No content keys returned from license server"
                    if emit:
                        emit({"event": "error", "message": msg})
                    raise RuntimeError(msg)
                _log(f"[+] Keys: {keys}", emit)
                cache[mpd_url] = keys
                save_key_cache(cache)
                for k in keys:
                    key_args += ["--key", k]

        if emit:
            emit({"event": "progress", "stage": "drm_keys", "percent": 100})

    # 3. Determine content type (series vs standalone)
    is_series = bool(
        metadata.get('show_name')
        and (metadata.get('season_number') or metadata.get('episode_number'))
    )

    # 4. Download standalone subtitle files (fast sub-only pass, before main download)
    sub_files: list = []
    sub_tmp_dir = TMP_DIR / f"subs_{filename}"
    if include_subs:
        _log("[*] Downloading subtitle files...", emit)
        sub_tmp_dir.mkdir(parents=True, exist_ok=True)

        # 4a. Download external subtitles (e.g., Looke VTT files not in MPD)
        if hasattr(video, 'get_external_subtitles'):
            ext_subs = video.get_external_subtitles()
            for sub_info in ext_subs:
                lang = sub_info.get("lang", "und")
                url = sub_info.get("url", "")
                if not url:
                    continue
                ext = Path(url.split("?")[0]).suffix or ".vtt"
                sub_path = sub_tmp_dir / f"{filename}.{lang}{ext}"
                try:
                    _log(f"[*] Downloading external subtitle: {lang}", emit)
                    import httpx as _httpx
                    r = _httpx.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=60, verify=SSL_VERIFY)
                    r.raise_for_status()
                    sub_path.write_bytes(r.content)
                    sub_files.append(sub_path)
                    _log(f"[+] External subtitle saved: {sub_path.name}", emit)
                except Exception as e:
                    _log(f"[!] Failed to download {lang} subtitle: {e}", emit)

        # 4b. Try MPD-embedded subtitles via N_m3u8DL-RE
        existing_sub_names = {f.name for f in sub_files}
        sub_cmd = [
            N_M3U8DL_RE, mpd_url,
            "--save-name", filename,
            "--save-dir", str(sub_tmp_dir),
            "--tmp-dir", str(TMP_DIR),
            "--sub-only",
        ]
        sub_cmd += auth.get_download_headers()
        if multi_thread:
            sub_cmd += ["-mt"]

        try:
            subprocess.run(sub_cmd, capture_output=True, text=True, timeout=120)
            for f in sub_tmp_dir.iterdir():
                if f.is_file() and f.suffix.lower() in _SUB_EXTS and f.name not in existing_sub_names:
                    sub_files.append(f)
            if sub_files:
                _log(f"[+] Found {len(sub_files)} subtitle file(s)", emit)
            else:
                _log("[*] No subtitle files available", emit)
        except subprocess.TimeoutExpired:
            _log("[!] Subtitle download timed out", emit)
        except Exception as e:
            _log(f"[!] Subtitle download failed: {e}", emit)

    # 5. Determine final output directory
    #    - Series: {out_dir}/{show_name}/Season {NN}/
    #    - Movie with subs: {out_dir}/{title}/
    #    - Single video without subs: {out_dir}/ (flat, current behavior)
    if is_series:
        show_name = clean_dirname(metadata['show_name'])
        season = (metadata.get('season_number') or '01').zfill(2)
        final_dir = str(Path(out_dir) / show_name / f"Season {season}")
    elif sub_files:
        video_title = clean_dirname(metadata.get('title') or title or filename)
        final_dir = str(Path(out_dir) / video_title)
    else:
        final_dir = out_dir

    Path(final_dir).mkdir(parents=True, exist_ok=True)

    # 6. Build and run N_m3u8DL-RE
    if emit:
        emit({"event": "progress", "stage": "downloading", "percent": 0})

    cmd = [
        N_M3U8DL_RE,
        mpd_url,
        "--save-name", filename,
        "--save-dir", final_dir,
        "--tmp-dir", str(TMP_DIR),
        "--select-video", "best",
        "--select-audio", "all",
        "--mux-after-done", f"format={out_fmt}",
        "--decryption-engine", "MP4DECRYPT",
        "--decryption-binary-path", MP4DECRYPT,
    ]

    # Provider-specific download headers (e.g., Globoplay needs Bearer token, Mubi uses signed URLs)
    cmd += auth.get_download_headers()

    if include_subs:
        cmd += ["--select-subtitle", "all"]

    if multi_thread:
        cmd += ["-mt"]

    cmd += key_args

    _log("[*] Downloading...", emit)

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    for line in process.stdout:
        line = line.rstrip()
        if emit:
            emit({"event": "download_output", "line": line})
        else:
            print(line)

    process.wait()
    if process.returncode != 0:
        msg = f"N_m3u8DL-RE exited with code {process.returncode}"
        if emit:
            emit({"event": "error", "message": msg})
        raise RuntimeError(msg)

    # 7. Move subtitle files to final directory and clean up
    for sf in sub_files:
        dest = Path(final_dir) / sf.name
        try:
            shutil.move(str(sf), str(dest))
        except Exception:
            pass  # File might already exist
    shutil.rmtree(str(sub_tmp_dir), ignore_errors=True)

    output_path = f"{final_dir}/{filename}.{out_fmt}"
    _log(f"[+] Done! Saved to: {output_path}", emit)

    if emit:
        emit({"event": "progress", "stage": "downloading", "percent": 100})
        emit({"event": "done", "path": output_path, "title": title, "filename": filename})
