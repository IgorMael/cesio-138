"""
Burn subtitles (hardcode) tool — overlays a subtitle track directly onto the
video frames, producing a video that does not require a player-side subtitle
renderer.

Subtitle source can be:
  - An **internal** track extracted from the input file (MKV, MP4, …)
  - An **external** file (SRT, ASS/SSA, VTT, SUB, …)

This operation always re-encodes the video (libx264, CRF 18) because ffmpeg's
subtitles filter works at the frame level. Audio is stream-copied from the
selected audio track.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional


# ─── ffmpeg / ffprobe helpers ─────────────────────────────────────────────────

def _find_binary(name: str) -> str:
    try:
        from backend.config import _find_bin  # type: ignore[attr-defined]
        path = _find_bin(name)
        if shutil.which(path):
            return path
    except Exception:
        pass
    if shutil.which(name):
        return name
    raise RuntimeError(f"{name} not found. Install it or add it to app-data/bin/.")


# ─── Track probing ────────────────────────────────────────────────────────────

def probe_tracks(input_path: str) -> Dict:
    """
    Return audio and subtitle stream metadata for a video file.

    Returns:
        {
            "audio": [{"index": int, "codec": str, "language": str, "title": str,
                       "channels": int, "channel_layout": str}, ...],
            "subtitles": [{"index": int, "codec": str, "language": str, "title": str}, ...],
        }
    """
    ffprobe = _find_binary("ffprobe")
    inp = Path(input_path)
    if not inp.exists():
        raise ValueError(f"File not found: {input_path}")

    result = subprocess.run(
        [
            ffprobe, "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            str(inp),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.strip()[-300:]}")

    data = json.loads(result.stdout)
    audio: List[Dict] = []
    subtitles: List[Dict] = []

    for s in data.get("streams", []):
        codec_type = s.get("codec_type", "")
        tags = s.get("tags", {})
        base = {
            "index": s["index"],
            "codec": s.get("codec_name", ""),
            "language": tags.get("language", ""),
            "title": tags.get("title", ""),
        }
        if codec_type == "audio":
            audio.append({
                **base,
                "channels": s.get("channels", 0),
                "channel_layout": s.get("channel_layout", ""),
            })
        elif codec_type == "subtitle":
            subtitles.append(base)

    return {"audio": audio, "subtitles": subtitles}


# ─── Progress parsing ─────────────────────────────────────────────────────────

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+\.?\d*)")


def _parse_ffmpeg_time(line: str) -> Optional[float]:
    m = _TIME_RE.search(line)
    if not m:
        return None
    h, mn, s = m.groups()
    return int(h) * 3600 + int(mn) * 60 + float(s)


# ─── Subtitle burning ─────────────────────────────────────────────────────────

def burn_subtitle(
    input_path: str,
    audio_stream_index: int,
    subtitle_source: Dict,
    output_path: Optional[str] = None,
    emit: Optional[Callable[[Dict], None]] = None,
) -> str:
    """
    Burn a subtitle into a video file.

    Args:
        input_path: Path to the source video file.
        audio_stream_index: Absolute ffprobe stream index of the audio track to keep.
        subtitle_source: One of:
            - {"type": "external", "path": "/abs/path/to/subtitle.srt"}
            - {"type": "internal", "index": <stream_index>}
        output_path: Override output path. Auto-generates ``_hardcoded`` suffix if None.
        emit: IPC event callback.

    Returns:
        Path to the output file.
    """

    def log(msg: str) -> None:
        if emit:
            emit({"event": "tool_log", "message": msg})
        else:
            print(msg)

    ffmpeg = _find_binary("ffmpeg")

    inp = Path(input_path)
    if not inp.exists():
        raise ValueError(f"Input file not found: {input_path}")

    if output_path:
        out = Path(output_path)
    else:
        out = inp.parent / f"{inp.stem}_hardcoded{inp.suffix}"

    log(f"[*] Analysing {inp.name}…")

    # Get duration for progress reporting
    from backend.tools.trim import get_video_duration
    duration = get_video_duration(str(inp)) or 0
    if duration:
        log(f"[+] Duration: {duration:.2f}s")

    tmp_dir: Optional[str] = None

    try:
        # ── Resolve subtitle file ──────────────────────────────────────────────
        if subtitle_source["type"] == "external":
            sub_file = str(Path(subtitle_source["path"]).resolve())
            log(f"[+] Using external subtitle: {Path(sub_file).name}")

        else:
            # Internal track — extract to temp SRT/ASS
            sub_index = int(subtitle_source["index"])
            log(f"[*] Extracting internal subtitle (stream {sub_index})…")
            tmp_dir = tempfile.mkdtemp(prefix="cesio_subs_")
            if emit:
                emit({"event": "tool_progress", "percent": 5})

            # Try SRT first; fall back to ASS (better for styled subtitles).
            # -vn -an: skip video/audio demuxing entirely — much faster on large files.
            # No timeout: extraction time depends on container size and cannot be bounded.
            for ext in ("srt", "ass"):
                candidate = os.path.join(tmp_dir, f"subtitle.{ext}")
                r = subprocess.run(
                    [
                        ffmpeg, "-y",
                        "-i", str(inp),
                        "-vn", "-an",
                        "-map", f"0:{sub_index}",
                        candidate,
                    ],
                    capture_output=True, text=True,
                )
                if r.returncode == 0 and Path(candidate).stat().st_size > 0:
                    sub_file = candidate
                    log(f"[+] Subtitle extracted as {ext.upper()}.")
                    if emit:
                        emit({"event": "tool_progress", "percent": 20})
                    break
            else:
                raise RuntimeError(
                    "Failed to extract internal subtitle track. "
                    "The codec may not be supported for extraction."
                )

        # ── Build ffmpeg subtitle filter ───────────────────────────────────────
        # Convert to forward slashes (ffmpeg accepts these on all platforms,
        # including Windows where Path.resolve() returns backslashes).
        # Then escape the colon — required for Windows drive letters (C: → C\:).
        sub_path_fwd = Path(sub_file).as_posix()
        sub_escaped = sub_path_fwd.replace(":", "\\:")

        # Use 'ass' filter for .ass files (better style support),
        # 'subtitles' for everything else.
        if sub_file.endswith(".ass"):
            vf = f"ass={sub_escaped}"
        else:
            vf = f"subtitles={sub_escaped}"

        # ── Run ffmpeg ─────────────────────────────────────────────────────────
        log("[*] Burning subtitles (re-encoding video)…")
        if emit:
            emit({"event": "tool_progress", "percent": 22})

        cmd = [
            ffmpeg, "-y",
            "-i", str(inp),
            "-vf", vf,
            "-map", "0:v:0",
            "-map", f"0:{audio_stream_index}",
            "-c:v", "libx264",
            "-crf", "18",
            "-preset", "fast",
            "-c:a", "copy",
            str(out),
        ]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        last_pct = 22
        while True:
            line = proc.stderr.readline()
            if not line and proc.poll() is not None:
                break
            if line and duration > 0:
                t = _parse_ffmpeg_time(line)
                if t is not None:
                    # Map ffmpeg's 0→duration range into 22→98% UI range
                    pct = 22 + min(76, int(t / duration * 78))
                    if pct > last_pct:
                        last_pct = pct
                        if emit:
                            emit({"event": "tool_progress", "percent": pct})

        if proc.returncode != 0:
            raise RuntimeError("ffmpeg failed during subtitle burn. Check subtitle file format.")

        if emit:
            emit({"event": "tool_progress", "percent": 100})

        log(f"[+] Done: {out}")
        return str(out)

    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
