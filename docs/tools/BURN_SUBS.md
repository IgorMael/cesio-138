# Burn Subtitles

Hardcode a subtitle track directly into the video frames, producing a video
that renders subtitles without any player-side subtitle support.

---

## What it does

The Burn Subtitles tool overlays subtitle text onto video frames using
ffmpeg's `subtitles` / `ass` video filter. Because this modifies pixel data,
the video must be re-encoded:

| Setting | Value |
|---------|-------|
| Video codec | libx264 |
| CRF | 18 (high quality, near-lossless) |
| Preset | fast |
| Audio | stream-copy (no quality loss) |

The output file is placed alongside the source file with `_hardcoded`appended
before the extension:

```
Meu_Filme.mkv  →  Meu_Filme_hardcoded.mkv
```

---

## Usage (UI)

1. Open the **Tools** section from the sidebar.
2. Select **Burn Subtitles**.
3. Click **Browse** and select your video file (MKV, MP4, etc.).
   - The app immediately probes the file and lists its audio and subtitle tracks.
4. Choose the **audio track** to keep in the output.
5. Choose the **subtitle source**:
   - **Embedded track** — select one of the subtitle streams found inside the file.
   - **External file** — load an SRT, ASS, VTT, or SUB file from disk.
6. Click **Burn subtitles**.

A real-time progress bar and log show encoding status. When done, a
banner displays the output path.

---

## Usage (API / scripting)

### Probing tracks

```python
from backend.tools.burn_subs import probe_tracks

info = probe_tracks("/path/to/video.mkv")
# Returns:
# {
#   "audio": [
#     {"index": 1, "codec": "aac", "language": "por", "title": "Português",
#      "channels": 2, "channel_layout": "stereo"},
#     ...
#   ],
#   "subtitles": [
#     {"index": 2, "codec": "subrip", "language": "por", "title": "Português"},
#     ...
#   ]
# }
```

### Burning subtitles

```python
from backend.tools.burn_subs import burn_subtitle

# External subtitle file
out = burn_subtitle(
    input_path="/path/to/video.mkv",
    audio_stream_index=1,          # absolute stream index from probe_tracks
    subtitle_source={"type": "external", "path": "/path/to/sub.srt"},
    output_path=None,              # auto: video_hardcoded.mkv
)

# Embedded subtitle track
out = burn_subtitle(
    input_path="/path/to/video.mkv",
    audio_stream_index=1,
    subtitle_source={"type": "internal", "index": 2},
)
```

### Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `input_path` | `str` | Path to the source video file |
| `audio_stream_index` | `int` | Absolute stream index of the audio track to keep |
| `subtitle_source` | `dict` | `{"type": "external", "path": "…"}` or `{"type": "internal", "index": N}` |
| `output_path` | `str \| None` | Override output path; auto-generates if None |
| `emit` | `Callable \| None` | IPC event callback |

---

## IPC protocol

### `tool:probe_tracks` — probe audio/subtitle streams

**Request**

```json
{
  "cmd": "tool:probe_tracks",
  "id": "probe-1714000000",
  "input_path": "/abs/path/to/video.mkv"
}
```

**Response events**

| Event | Fields | Description |
|-------|--------|-------------|
| `tool_tracks` | `audio`, `subtitles` | Probe succeeded; lists audio and subtitle track objects |
| `tool_error` | `message` | Probe failed |

**`audio` track object**

```json
{
  "index": 1,
  "codec": "aac",
  "language": "por",
  "title": "Português",
  "channels": 2,
  "channel_layout": "stereo"
}
```

**`subtitles` track object**

```json
{
  "index": 2,
  "codec": "subrip",
  "language": "por",
  "title": "Português"
}
```

---

### `tool:burn_subs` — burn subtitle into video

**Request**

```json
{
  "cmd": "tool:burn_subs",
  "id": "burn-1714000000",
  "input_path": "/abs/path/to/video.mkv",
  "audio_stream_index": 1,
  "subtitle_source": {
    "type": "external",
    "path": "/abs/path/to/subtitle.srt"
  }
}
```

For an internal (embedded) subtitle:

```json
{
  "subtitle_source": {
    "type": "internal",
    "index": 2
  }
}
```

**Response events**

| Event | Fields | Description |
|-------|--------|-------------|
| `tool_log` | `message` | Human-readable progress message |
| `tool_progress` | `percent` | 0–100 encoding progress |
| `tool_done` | `output_path` | Encoding completed; output file path |
| `tool_error` | `message` | Error; job terminated |

All events include the `id` field from the request.

---

## Extending the Tools module

See [TRIM.md](TRIM.md) for the full guide on adding new tools. In short:

1. Add a Python function in `backend/tools/<tool>.py`.
2. Add an IPC handler in `backend/main.py → ipc_handle()`.
3. Create `frontend/src/components/tools/<Tool>Tool.tsx`.
4. Register in `ToolsPanel.tsx` → `TOOLS` array and `TOOL_COMPONENTS` map.

---

## Limitations

- **Re-encoding time**: Unlike Trim (stream-copy), subtitle burning requires
  full video re-encoding. Expect roughly 30–60 fps encoding speed on a modern
  CPU (multiples of real-time for most content).
- **Subtitle codec support**: The embedded subtitle extraction works for
  text-based codecs (SRT, ASS, SSA, WebVTT). Image-based codecs (PGS, DVDSUB)
  cannot be extracted to a text subtitle format and must be loaded as an
  externally converted file.
- **Font rendering**: ASS/SSA subtitles with custom fonts will fall back to the
  system default font if the specified font is not installed.
