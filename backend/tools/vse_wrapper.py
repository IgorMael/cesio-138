"""
Standalone wrapper script for video-subtitle-extractor (VSE).
Runs inside the hardsub venv; outputs JSONL events to stdout.

Usage:
  python vse_wrapper.py \
    --vse-path /path/to/vse \
    --input /path/to/video.mkv \
    --language pt \
    --ymin 0.75 --ymax 0.92 --xmin 0.05 --xmax 0.95 \
    --output-srt /path/to/output.srt

Sub-area fractions are converted to pixel coordinates internally
using the video dimensions detected via cv2.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path


def _emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


def _emit_log(message: str) -> None:
    _emit({"event": "tool_log", "message": message})


def _emit_progress(percent: int) -> None:
    _emit({"event": "tool_progress", "percent": percent})


def main() -> None:
    parser = argparse.ArgumentParser(description="VSE wrapper")
    parser.add_argument("--vse-path", required=True, help="Path to VSE root directory")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--language", required=True, help="PaddleOCR language code")
    parser.add_argument("--ymin", type=float, required=True)
    parser.add_argument("--ymax", type=float, required=True)
    parser.add_argument("--xmin", type=float, required=True)
    parser.add_argument("--xmax", type=float, required=True)
    parser.add_argument("--output-srt", required=True, help="Output SRT path")
    args = parser.parse_args()

    vse_path = Path(args.vse_path)
    input_path = Path(args.input)
    output_srt = Path(args.output_srt)

    # ── Add VSE to sys.path ───────────────────────────────────────────────────
    for candidate in [str(vse_path), str(vse_path / "backend")]:
        if candidate not in sys.path:
            sys.path.insert(0, candidate)

    # ── Detect video dimensions to convert fractions → pixels ─────────────────
    _emit_log(f"[VSE] Opening video: {input_path.name}")
    try:
        import cv2  # type: ignore[import]
    except ImportError:
        _emit_log("[VSE] ERROR: cv2 (opencv-python) not found in venv.")
        sys.exit(1)

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        _emit_log(f"[VSE] ERROR: Could not open video: {input_path}")
        sys.exit(1)

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    _emit_log(f"[VSE] Video dimensions: {width}x{height}")

    # Convert fraction sub_area to pixel coordinates.
    # VSE's SubtitleArea constructor order: (ymin, ymax, xmin, xmax) in pixels.
    ymin_px = int(args.ymin * height)
    ymax_px = int(args.ymax * height)
    xmin_px = int(args.xmin * width)
    xmax_px = int(args.xmax * width)
    _emit_log(
        f"[VSE] Sub area (pixels): x={xmin_px}–{xmax_px}, y={ymin_px}–{ymax_px}"
    )

    # ── Import VSE ────────────────────────────────────────────────────────────
    _emit_log("[VSE] Loading subtitle extractor...")
    try:
        from backend.main import SubtitleExtractor  # type: ignore[import]
        from backend.config import config as vse_config  # type: ignore[import]
        from backend.tools.constant import SubtitleArea  # type: ignore[import]
    except Exception as e:
        _emit_log(f"[VSE] ERROR: Could not import VSE modules: {e}")
        sys.exit(1)

    # ── Set language on VSE's global config ───────────────────────────────────
    # Language is NOT passed to run(); it is read from config.language.value
    # by the OCR sub-process. Setting it here propagates to all OCR workers.
    try:
        vse_config.language.value = args.language
        _emit_log(f"[VSE] Language set to: {args.language}")
    except Exception as e:
        _emit_log(f"[VSE] WARNING: Could not set language ({e}); using default.")

    # ── Build SubtitleArea (ymin, ymax, xmin, xmax) ───────────────────────────
    sub_area = SubtitleArea(ymin_px, ymax_px, xmin_px, xmax_px)

    # ── Set up progress listener ──────────────────────────────────────────────
    def on_progress(ocr: int, frame_extract: int, total: int = 300,
                    isFinished: bool = False, post: bool = False) -> None:
        if total > 0:
            pct = min(99, int((ocr + frame_extract) / (total * 2) * 100))
        else:
            pct = 0
        if isFinished:
            pct = 100
        _emit_progress(pct)

    # ── Run VSE ───────────────────────────────────────────────────────────────
    _emit_log(f"[VSE] Starting OCR (language: {args.language})...")
    try:
        se = SubtitleExtractor(str(input_path))
        se.sub_area = sub_area
        se.add_progress_listener(on_progress)

        # Redirect VSE's append_output to emit log events
        original_append = getattr(se, "append_output", None)

        def patched_append(text: str) -> None:
            _emit_log(f"[VSE] {text}")
            if original_append:
                original_append(text)

        se.append_output = patched_append  # type: ignore[method-assign]
        se.run()  # language is already set on vse_config above
    except Exception as e:
        _emit_log(f"[VSE] ERROR: {e}")
        _emit_log(traceback.format_exc())
        sys.exit(1)

    # ── Locate generated SRT and move to output_srt ───────────────────────────
    # VSE typically outputs {input_stem}.srt next to the video or in VSE's output dir
    generated_candidates = [
        input_path.parent / f"{input_path.stem}.srt",
        vse_path / "output" / f"{input_path.stem}.srt",
        Path(os.getcwd()) / f"{input_path.stem}.srt",
    ]
    # Also check any .srt file produced near the input
    for srt in input_path.parent.glob("*.srt"):
        if srt not in generated_candidates:
            generated_candidates.append(srt)

    found_srt: Path | None = None
    for candidate in generated_candidates:
        if candidate.exists():
            found_srt = candidate
            break

    if found_srt is None:
        _emit_log("[VSE] WARNING: Could not locate generated SRT file.")
        _emit_log(f"[VSE] Expected at: {generated_candidates[0]}")
        sys.exit(1)

    if found_srt != output_srt:
        import shutil
        output_srt.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(found_srt), str(output_srt))

    _emit_progress(100)
    _emit_log(f"[VSE] SRT saved: {output_srt}")


if __name__ == "__main__":
    main()
