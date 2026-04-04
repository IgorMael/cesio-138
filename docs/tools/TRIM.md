# Trim Video

Remove seconds from the start and/or end of a video file without re-encoding.

---

## What it does

The Trim Video tool crops a video to a new time range using **ffmpeg stream-copy** (`-c copy`), which means:

- **No transcoding** — bitrate, codec, quality are untouched.
- **Lossless** — identical bytes for the kept portion.
- **Fast** — runs in seconds regardless of file size.

It is ideal for removing intros, outros, or dead air added by providers.

---

## Usage (UI)

1. Open the **Tools** section from the sidebar (scissors icon).
2. Click **Browse** and select your video file (MKV, MP4, TS, etc.).
3. Enter how many seconds to remove from the **start** and/or **end**.
4. Click **Trim**.

The output file is saved in the same folder as the input, with `_trimmed` appended before the extension:

```
Meu_Filme.mkv  →  Meu_Filme_trimmed.mkv
```

---

## Usage (CLI / scripting)

```python
from backend.tools.trim import trim_video

out = trim_video(
    input_path="Meu_Filme.mkv",
    trim_start=90,      # remove first 90 s
    trim_end=30,        # remove last 30 s
    output_path=None,   # auto: Meu_Filme_trimmed.mkv
)
print(out)
```

### Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `input_path` | `str` | — | Path to the source video file |
| `trim_start` | `float` | `0.0` | Seconds to remove from the beginning |
| `trim_end` | `float` | `0.0` | Seconds to remove from the end |
| `output_path` | `str \| None` | `None` | Override output path; auto-generates `_trimmed` suffix if omitted |
| `emit` | `Callable \| None` | `None` | IPC event callback (used by the frontend) |

At least one of `trim_start` or `trim_end` must be ≥ 0.1 s.

---

## IPC protocol

The frontend communicates with the Python backend via the standard JSONL IPC channel.

### Request

```json
{
  "cmd": "tool:trim",
  "id": "trim-1714000000000",
  "input_path": "/home/user/Meu_Filme.mkv",
  "trim_start": 90,
  "trim_end": 30
}
```

| Field | Type | Description |
|-------|------|-------------|
| `cmd` | `"tool:trim"` | Command identifier |
| `id` | `string` | Unique job ID (echoed in all response events) |
| `input_path` | `string` | Absolute path to the input file |
| `trim_start` | `number` | Seconds to remove from start (0 = no trim) |
| `trim_end` | `number` | Seconds to remove from end (0 = no trim) |
| `output_path` | `string?` | Optional absolute output path |

### Response events

| Event | Fields | Description |
|-------|--------|-------------|
| `tool_log` | `message` | Human-readable progress message |
| `tool_progress` | `percent` | 0–100 progress indicator |
| `tool_done` | `output_path` | Trim completed; output file path |
| `tool_error` | `message` | Error message; job terminated |

All events include the `id` field from the request.

---

## Extending the Tools module

To add a new tool:

1. Create `backend/tools/<toolname>.py` with a processing function that accepts an `emit` callback.
2. Add a new `elif cmd == "tool:<toolname>":` branch in `backend/main.py → ipc_handle()`.
   - Run it in a thread (add it to the set in `run_ipc()`).
3. Create `frontend/src/components/tools/<ToolName>Tool.tsx` as a React component.
4. Register it in `ToolsPanel.tsx`:
   - Add an entry to the `TOOLS` array (id, name, description, icon).
   - Add to `TOOL_COMPONENTS` map.

No changes to the Sidebar or App are required for additional tools.

---

## Limitations

- **Stream-copy accuracy**: ffmpeg can only seek to the nearest keyframe. Frames between the requested cut point and the previous keyframe are discarded. For content with large GOP sizes (common in streaming encodes), the actual cut point may be up to several seconds later than requested. Use ffmpeg `-re-encode` mode if frame-accurate trimming is required (not currently exposed in the UI).
- Maximum supported video length: limited by ffprobe's ability to read duration (effectively unlimited for standard containers).
