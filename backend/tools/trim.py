"""
Video trim tool — removes seconds from the start and/or end of a video file.

Uses ffmpeg with stream-copy (no re-encode) for lossless, fast trimming.
The output file is placed in the same directory as the input, with a
``_trimmed`` suffix appended before the extension.
"""

from __future__ import annotations

import subprocess
import shutil
from pathlib import Path
from typing import Callable, Optional


def _find_ffmpeg() -> str:
    """Return the ffmpeg binary path (bundled or system)."""
    from backend.config import _find_bin  # type: ignore[attr-defined]
    path = _find_bin("ffmpeg")
    if shutil.which(path):
        return path
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    raise RuntimeError(
        "ffmpeg not found. Install it or add it to app-data/bin/."
    )


def get_video_duration(input_path: str) -> Optional[float]:
    """Return the duration of a video file in seconds using ffprobe."""
    try:
        from backend.config import _find_bin  # type: ignore[attr-defined]
        ffprobe = _find_bin("ffprobe")
        if not shutil.which(ffprobe):
            ffprobe = "ffprobe"
        result = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                input_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return float(result.stdout.strip())
    except Exception:
        return None


def trim_video(
    input_path: str,
    trim_start: float = 0.0,
    trim_end: float = 0.0,
    output_path: Optional[str] = None,
    emit: Optional[Callable[[dict], None]] = None,
) -> str:
    """
    Trim a video file by removing seconds from start and/or end.

    Args:
        input_path: Path to the input video file.
        trim_start: Seconds to remove from the beginning (default 0).
        trim_end: Seconds to remove from the end (default 0).
        output_path: Override output file path. If None, auto-generated.
        emit: Optional IPC emit callback for progress/log events.

    Returns:
        Path to the trimmed output file.

    Raises:
        ValueError: If trim values are invalid.
        RuntimeError: If ffmpeg fails.
    """
    def log(msg: str):
        if emit:
            emit({"event": "tool_log", "message": msg})
        else:
            print(msg)

    inp = Path(input_path)
    if not inp.exists():
        raise ValueError(f"Input file not found: {input_path}")

    if trim_start < 0 or trim_end < 0:
        raise ValueError("Trim values must be non-negative.")

    if trim_start == 0 and trim_end == 0:
        raise ValueError("At least one of trim_start or trim_end must be greater than 0.")

    # Determine output path
    if output_path:
        out = Path(output_path)
    else:
        out = inp.parent / f"{inp.stem}_trimmed{inp.suffix}"

    ffmpeg = _find_ffmpeg()

    log(f"[*] Analysing {inp.name}...")

    duration = get_video_duration(str(inp))
    if duration is None:
        raise RuntimeError(f"Could not determine duration of {inp.name}")

    log(f"[+] Duration: {duration:.2f}s")

    if trim_start + trim_end >= duration:
        raise ValueError(
            f"Trim values ({trim_start}s + {trim_end}s) exceed or equal video duration ({duration:.2f}s)."
        )

    start = trim_start
    end_time = duration - trim_end

    log(f"[*] Trimming: keep {start:.2f}s → {end_time:.2f}s")

    cmd = [
        ffmpeg, "-y",
        "-ss", str(start),
        "-to", str(end_time),
        "-i", str(inp),
        "-c", "copy",          # stream-copy — fast, lossless
        "-avoid_negative_ts", "1",
        str(out),
    ]

    log(f"[*] Running ffmpeg...")
    if emit:
        emit({"event": "tool_progress", "percent": 10})

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=600,
    )

    if proc.returncode != 0:
        err = proc.stderr.strip().splitlines()
        # Show last 5 lines of ffmpeg stderr which typically contain the error
        relevant = "\n".join(err[-5:]) if err else "unknown error"
        raise RuntimeError(f"ffmpeg failed:\n{relevant}")

    if emit:
        emit({"event": "tool_progress", "percent": 100})

    log(f"[+] Done: {out}")
    return str(out)
