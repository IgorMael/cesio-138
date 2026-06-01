"""
Hardsub Remove tool — removes hardcoded subtitles from video using AI
inpainting (video-subtitle-remover / VSR) with optional OCR extraction
(video-subtitle-extractor / VSE).

External tools are NOT bundled; this module handles:
  - GPU detection
  - VSR + VSE installation (git clone + shared venv + pip install)
  - OCR subtitle extraction (via VSE wrapper)
  - Chunked subtitle removal (via VSR CLI)
  - Chunk concatenation + cleanup

Both VSR and VSE are cloned into {DATA_DIR}/tools/hardsub/ and share a
single virtual environment to avoid duplicate downloads of PaddlePaddle.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

VSR_REPO = "https://github.com/YaoFANGUK/video-subtitle-remover.git"
VSE_REPO = "https://github.com/YaoFANGUK/video-subtitle-extractor.git"

# Matches tqdm progress: "  50%|..."
_TQDM_PCT_RE = re.compile(r"(\d+)%\|")


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _find_ffmpeg() -> str:
    try:
        from backend.config import _find_bin  # type: ignore[attr-defined]
        path = _find_bin("ffmpeg")
        if shutil.which(path):
            return path
    except Exception:
        pass
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    raise RuntimeError("ffmpeg not found. Install it or add it to app-data/bin/.")


def _venv_python(venv_dir: Path) -> Path:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _venv_pip(venv_dir: Path) -> Path:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "pip.exe"
    return venv_dir / "bin" / "pip"


def _find_python39_plus() -> str:
    """
    Find a Python 3.9+ system interpreter to create the hardsub venv.
    Avoids project venvs so PaddlePaddle 3.x (requires >=3.9) installs cleanly.
    """
    # Prefer specific version binaries
    for candidate in ["python3.13", "python3.12", "python3.11", "python3.10", "python3.9"]:
        path = shutil.which(candidate)
        if path:
            return path
    # Fall back to python3/python if they satisfy >=3.9
    for candidate in ["python3", "python"]:
        path = shutil.which(candidate)
        if path:
            try:
                r = subprocess.run(
                    [path, "-c", "import sys; v=sys.version_info; print(v.major,v.minor)"],
                    capture_output=True, text=True, timeout=5,
                )
                if r.returncode == 0:
                    major, minor = map(int, r.stdout.strip().split())
                    if (major, minor) >= (3, 9):
                        return path
            except Exception:
                pass
    # Last resort: sys.executable (may be older, pip install will fail on its own)
    return sys.executable


def _get_data_dir() -> Path:
    try:
        from backend.config import DATA_DIR  # type: ignore[attr-defined]
        return DATA_DIR
    except Exception:
        pass
    env = os.environ.get("CESIO_DATA_DIR")
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "Cesio-138"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "cesio-138"


def get_install_dir(data_dir: Optional[str] = None) -> Path:
    base = Path(data_dir) if data_dir else _get_data_dir()
    return base / "tools" / "hardsub"


# ─── GPU Detection ────────────────────────────────────────────────────────────

def detect_gpu() -> str:
    """
    Detect available GPU acceleration type.

    Returns: 'cuda12', 'cuda11', 'directml', or 'cpu'
    """
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            raw = result.stdout.strip().split("\n")[0].split(".")[0].strip()
            try:
                major = int(raw)
            except ValueError:
                major = 0
            # CUDA 12.x: driver >= 525; CUDA 11.x: driver >= 452
            if major >= 525:
                return "cuda12"
            elif major >= 452:
                return "cuda11"
    except Exception:
        pass

    # DirectML: Windows with AMD / Intel GPU
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["wmic", "path", "win32_VideoController", "get", "name"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                gpu_list = result.stdout.lower()
                if "amd" in gpu_list or "radeon" in gpu_list or "intel" in gpu_list:
                    return "directml"
        except Exception:
            pass

    return "cpu"


def detect_gpu_info() -> dict:
    """Return GPU type and display name for UI."""
    gpu_type = detect_gpu()
    gpu_name = "CPU only"
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0:
            gpu_name = r.stdout.strip().split("\n")[0].strip()
    except Exception:
        if gpu_type == "directml":
            try:
                r = subprocess.run(
                    ["wmic", "path", "win32_VideoController", "get", "name"],
                    capture_output=True, text=True, timeout=5,
                )
                if r.returncode == 0:
                    lines = [l.strip() for l in r.stdout.strip().split("\n")
                             if l.strip() and l.strip() != "Name"]
                    if lines:
                        gpu_name = lines[0]
            except Exception:
                pass
    return {"gpu_type": gpu_type, "gpu_name": gpu_name}


# ─── Installation check ───────────────────────────────────────────────────────

def check_installation(data_dir: Optional[str] = None) -> dict:
    """
    Check if VSR+VSE are installed.

    Returns dict: installed, vse_available, gpu_type, gpu_name,
                  vsr_path, vse_path, venv_python
    """
    install_dir = get_install_dir(data_dir)
    vsr_path = install_dir / "vsr"
    vse_path = install_dir / "vse"
    venv_dir = install_dir / "venv"
    python_bin = _venv_python(venv_dir)

    vsr_ok = (vsr_path / "backend" / "main.py").exists()
    vse_ok = (vse_path / "backend" / "main.py").exists()
    venv_ok = python_bin.exists()

    gpu_info = detect_gpu_info()

    return {
        "installed": vsr_ok and venv_ok,
        "vse_available": vse_ok and venv_ok,
        "gpu_type": gpu_info["gpu_type"],
        "gpu_name": gpu_info["gpu_name"],
        "vsr_path": str(vsr_path) if vsr_ok else None,
        "vse_path": str(vse_path) if vse_ok else None,
        "venv_python": str(python_bin) if venv_ok else None,
    }


# ─── Installation ─────────────────────────────────────────────────────────────

def _run_logged(
    cmd: List[str],
    cwd: Optional[str],
    emit: Callable,
    timeout: int = 3600,
) -> None:
    """Run a subprocess, streaming all output as tool_log events."""
    emit({"event": "tool_log", "message": "$ " + " ".join(str(c) for c in cmd)})
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=cwd,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            emit({"event": "tool_log", "message": line})
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(str(c) for c in cmd)}"
        )


def install_vsr_suite(
    gpu_type: str,
    emit: Callable,
    data_dir: Optional[str] = None,
) -> None:
    """
    Clone VSR + VSE repos, create a shared venv, and install ML deps.

    gpu_type: 'cuda12' | 'cuda11' | 'directml' | 'cpu'
    Streams all progress as tool_log events.
    """
    install_dir = get_install_dir(data_dir)
    install_dir.mkdir(parents=True, exist_ok=True)

    vsr_path = install_dir / "vsr"
    vse_path = install_dir / "vse"
    venv_dir = install_dir / "venv"

    # ── 1. Check git ──────────────────────────────────────────────────────────
    git = shutil.which("git")
    if not git:
        raise RuntimeError(
            "git is not installed. Please install git and try again."
        )

    # ── 2. Clone VSR ──────────────────────────────────────────────────────────
    if (vsr_path / "backend" / "main.py").exists():
        emit({"event": "tool_log", "message": "[1/6] VSR already cloned — skipping."})
    else:
        emit({"event": "tool_log", "message": "[1/6] Cloning video-subtitle-remover..."})
        if vsr_path.exists():
            shutil.rmtree(vsr_path)
        _run_logged([git, "clone", "--depth=1", VSR_REPO, str(vsr_path)], None, emit)

    # ── 3. Clone VSE ──────────────────────────────────────────────────────────
    if (vse_path / "backend" / "main.py").exists():
        emit({"event": "tool_log", "message": "[2/6] VSE already cloned — skipping."})
    else:
        emit({"event": "tool_log", "message": "[2/6] Cloning video-subtitle-extractor..."})
        if vse_path.exists():
            shutil.rmtree(vse_path)
        _run_logged([git, "clone", "--depth=1", VSE_REPO, str(vse_path)], None, emit)

    # ── 4. Create venv ────────────────────────────────────────────────────────
    python_bin = _venv_python(venv_dir)
    if python_bin.exists():
        emit({"event": "tool_log", "message": "[3/6] Venv already exists — skipping."})
    else:
        emit({"event": "tool_log", "message": "[3/6] Creating virtual environment..."})
        python_for_venv = _find_python39_plus()
        emit({"event": "tool_log", "message": f"[3/6] Using Python: {python_for_venv}"})
        _run_logged([python_for_venv, "-m", "venv", str(venv_dir)], None, emit)

    pip = str(_venv_pip(venv_dir))

    # ── 5. Install GPU-appropriate ML frameworks ──────────────────────────────
    emit({"event": "tool_log",
          "message": f"[4/6] Installing ML frameworks for: {gpu_type} (may take several minutes)..."})

    if gpu_type == "cuda12":
        _run_logged(
            [pip, "install", "paddlepaddle-gpu==3.0.0",
             "-i", "https://www.paddlepaddle.org.cn/packages/stable/cu126/"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "torch==2.7.0", "torchvision==0.22.0",
             "--index-url", "https://download.pytorch.org/whl/cu126"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "onnxruntime-gpu==1.22.0"],
            None, emit,
        )
    elif gpu_type == "cuda11":
        _run_logged(
            [pip, "install", "paddlepaddle-gpu==3.0.0",
             "-i", "https://www.paddlepaddle.org.cn/packages/stable/cu118/"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "torch==2.7.0", "torchvision==0.22.0",
             "--index-url", "https://download.pytorch.org/whl/cu118"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "onnxruntime-gpu==1.20.1",
             "--index-url",
             "https://aiinfra.pkgs.visualstudio.com/PublicPackages/_packaging/onnxruntime-cuda-11/pypi/simple/"],
            None, emit,
        )
    elif gpu_type == "directml":
        _run_logged(
            [pip, "install", "paddlepaddle==3.0.0",
             "-i", "https://www.paddlepaddle.org.cn/packages/stable/cpu/"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "torch==2.7.0", "torchvision==0.22.0"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "torch_directml==0.2.5.dev240914"],
            None, emit,
        )
    else:  # cpu
        _run_logged(
            [pip, "install", "paddlepaddle==3.0.0",
             "-i", "https://www.paddlepaddle.org.cn/packages/stable/cpu/"],
            None, emit,
        )
        _run_logged(
            [pip, "install", "torch==2.7.0", "torchvision==0.22.0"],
            None, emit,
        )

    # ── 6. Install VSR requirements ───────────────────────────────────────────
    emit({"event": "tool_log", "message": "[5/6] Installing VSR requirements..."})
    vsr_req = vsr_path / "requirements.txt"
    if vsr_req.exists():
        _run_logged([pip, "install", "-r", str(vsr_req)], str(vsr_path), emit)

    # ── 7. Install VSE requirements ───────────────────────────────────────────
    emit({"event": "tool_log", "message": "[6/6] Installing VSE requirements..."})
    vse_req = vse_path / "requirements.txt"
    if vse_req.exists():
        _run_logged([pip, "install", "-r", str(vse_req)], str(vse_path), emit)

    emit({"event": "tool_log", "message": "[✓] Installation complete!"})


# ─── OCR Extraction (VSE) ─────────────────────────────────────────────────────

def extract_srt_with_vse(
    venv_python: str,
    vse_path: str,
    input_path: str,
    language: str,
    sub_area_fractions: Tuple[float, float, float, float],  # ymin, ymax, xmin, xmax
    output_srt: str,
    emit: Callable,
) -> str:
    """
    Run VSE OCR to extract subtitles from a video as an SRT file.
    Returns the path to the generated SRT.
    """
    wrapper = Path(__file__).parent / "vse_wrapper.py"
    ymin, ymax, xmin, xmax = sub_area_fractions

    cmd = [
        venv_python, str(wrapper),
        "--vse-path", str(vse_path),
        "--input", str(input_path),
        "--language", language,
        "--ymin", str(ymin), "--ymax", str(ymax),
        "--xmin", str(xmin), "--xmax", str(xmax),
        "--output-srt", str(output_srt),
    ]

    emit({"event": "tool_log",
          "message": f"[OCR] Extracting subtitles: {Path(input_path).name}"})

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for raw_line in proc.stdout:
        raw_line = raw_line.rstrip()
        if not raw_line:
            continue
        try:
            event = json.loads(raw_line)
            emit(event)
        except json.JSONDecodeError:
            emit({"event": "tool_log", "message": f"[OCR] {raw_line}"})

    proc.wait()
    if proc.returncode != 0:
        stderr_out = proc.stderr.read() if proc.stderr else ""
        raise RuntimeError(
            f"VSE OCR failed (exit {proc.returncode}): {stderr_out[-500:]}"
        )

    return output_srt


# ─── Hardsub Removal (VSR, chunked) ──────────────────────────────────────────

def remove_hardsub(
    venv_python: str,
    vsr_path: str,
    input_path: str,
    output_path: str,
    sub_area_fractions: Tuple[float, float, float, float],  # ymin, ymax, xmin, xmax (0–1)
    inpaint_mode: str,
    chunk_minutes: int,
    emit: Callable,
) -> str:
    """
    Remove hardcoded subtitles using VSR in ffmpeg-split chunks.

    Progress is reported via tool_progress events (0–100).
    Chunks that already have an _out file are skipped (resume support).
    Returns path to the final output file.
    """
    ffmpeg = _find_ffmpeg()
    inp = Path(input_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    chunk_sec = chunk_minutes * 60
    ymin, ymax, xmin, xmax = sub_area_fractions

    chunk_dir = out.parent / f"{inp.stem}_chunks_tmp"
    chunk_dir.mkdir(parents=True, exist_ok=True)

    # ── 1. Split into chunks (or detect existing) ─────────────────────────────
    existing_in = sorted(chunk_dir.glob("chunk_*_in.mkv"))
    existing_out = sorted(chunk_dir.glob("chunk_*_out.mkv"))

    if not existing_in and not existing_out:
        emit({"event": "tool_log", "message": "[1/3] Splitting video into chunks..."})
        chunk_pattern = str(chunk_dir / "chunk_%03d_in.mkv")
        _run_logged(
            [
                ffmpeg, "-y", "-i", str(inp),
                "-c", "copy",
                "-f", "segment",
                "-segment_time", str(chunk_sec),
                "-reset_timestamps", "1",
                chunk_pattern,
            ],
            None, emit,
        )
    else:
        total_existing = len(existing_in) + len(existing_out)
        emit({"event": "tool_log",
              "message": f"[1/3] Found {total_existing} existing chunk(s) — resuming."})

    # Collect all unique chunk base names
    all_bases: set[str] = set()
    for p in chunk_dir.glob("chunk_*_in.mkv"):
        all_bases.add(p.stem[:-3])   # strip "_in"
    for p in chunk_dir.glob("chunk_*_out.mkv"):
        all_bases.add(p.stem[:-4])   # strip "_out"
    chunk_bases = sorted(all_bases)

    if not chunk_bases:
        raise RuntimeError("No chunks were created. Verify the input file is valid.")

    total_chunks = len(chunk_bases)
    emit({"event": "tool_log", "message": f"[*] {total_chunks} chunk(s) to process."})

    # ── 2. Run VSR on each chunk ──────────────────────────────────────────────
    processed: List[Path] = []
    vsr_main = str(Path(vsr_path) / "backend" / "main.py")

    for i, base in enumerate(chunk_bases):
        chunk_in = chunk_dir / f"{base}_in.mkv"
        chunk_out = chunk_dir / f"{base}_out.mkv"

        chunk_base_pct = int(i / total_chunks * 90)
        chunk_span = max(1, int(90 / total_chunks))

        if chunk_out.exists():
            emit({"event": "tool_log",
                  "message": f"[~] [{i+1}/{total_chunks}] Already done — skipping: {base}"})
            processed.append(chunk_out)
            emit({"event": "tool_progress",
                  "percent": int((i + 1) / total_chunks * 90)})
            continue

        if not chunk_in.exists():
            raise RuntimeError(
                f"Chunk input not found: {chunk_in.name}. "
                f"Delete '{chunk_dir.name}' and restart to re-split."
            )

        emit({"event": "tool_log",
              "message": f"[2/3] [{i+1}/{total_chunks}] Processing with VSR: {base}..."})

        vsr_cmd = [
            venv_python, vsr_main,
            "-i", str(chunk_in),
            "-o", str(chunk_out),
            "-c", str(ymin), str(ymax), str(xmin), str(xmax),
            "-m", inpaint_mode,
        ]

        proc = subprocess.Popen(
            vsr_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=str(vsr_path),
            bufsize=1,
        )
        assert proc.stdout is not None

        for raw in proc.stdout:
            # tqdm uses \r — split to handle multiple updates per read
            for line in raw.replace("\r", "\n").split("\n"):
                line = line.strip()
                if not line:
                    continue
                m = _TQDM_PCT_RE.search(line)
                if m:
                    chunk_pct = int(m.group(1))
                    overall = chunk_base_pct + int(chunk_pct / 100 * chunk_span)
                    emit({"event": "tool_progress", "percent": overall})
                else:
                    emit({"event": "tool_log", "message": f"[VSR] {line}"})

        proc.wait()
        if not chunk_out.exists():
            raise RuntimeError(
                f"VSR failed on chunk {base} (exit {proc.returncode}). "
                f"Check the logs above for details."
            )

        # Remove processed input to free disk space
        try:
            chunk_in.unlink()
        except Exception:
            pass

        processed.append(chunk_out)
        emit({"event": "tool_progress", "percent": int((i + 1) / total_chunks * 90)})

    # ── 3. Concatenate chunks ─────────────────────────────────────────────────
    emit({"event": "tool_log",
          "message": f"[3/3] Concatenating {len(processed)} chunk(s)..."})
    emit({"event": "tool_progress", "percent": 92})

    if len(processed) == 1:
        shutil.move(str(processed[0]), str(out))
    else:
        list_file = chunk_dir / "concat_list.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for p in processed:
                f.write(f"file '{p}'\n")
        _run_logged(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0",
             "-i", str(list_file), "-c", "copy", str(out)],
            None, emit,
        )

    emit({"event": "tool_progress", "percent": 97})

    # ── 4. Cleanup temp dir ───────────────────────────────────────────────────
    try:
        shutil.rmtree(chunk_dir)
    except Exception:
        pass

    emit({"event": "tool_log", "message": f"[✓] Done: {out}"})
    emit({"event": "tool_progress", "percent": 100})
    return str(out)
