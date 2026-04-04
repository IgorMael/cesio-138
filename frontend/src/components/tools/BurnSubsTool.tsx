import { useState, useCallback } from 'react';
import { usePython } from '../../hooks/usePython';

// ─── Types ───────────────────────────────────────────────────────────────────

interface AudioTrack {
  index: number;
  codec: string;
  language: string;
  title: string;
  channels: number;
  channel_layout: string;
}

interface SubtitleTrack {
  index: number;
  codec: string;
  language: string;
  title: string;
}

type ProbeState =
  | { phase: 'idle' }
  | { phase: 'probing' }
  | { phase: 'ready'; audio: AudioTrack[]; subtitles: SubtitleTrack[] }
  | { phase: 'error'; message: string };

type SubtitleMode = 'internal' | 'external';

type SubtitleSource =
  | { type: 'internal'; index: number }
  | { type: 'external'; path: string };

// ─── Helpers ─────────────────────────────────────────────────────────────────

function trackLabel(t: AudioTrack | SubtitleTrack): string {
  const parts: string[] = [];
  if (t.title) parts.push(t.title);
  if (t.language && t.language !== t.title) parts.push(t.language.toUpperCase());
  if (t.codec) parts.push(`[${t.codec}]`);
  return parts.length ? parts.join(' · ') : `Stream ${t.index}`;
}

// ─── BurnSubsTool ─────────────────────────────────────────────────────────────

export interface BurnSubsToolProps {
  onStart: (inputFile: string, audioStreamIndex: number, subtitleSource: SubtitleSource) => void;
}

export function BurnSubsTool({ onStart }: BurnSubsToolProps) {
  const { send, subscribe } = usePython();

  const [inputFile, setInputFile] = useState('');
  const [probe, setProbe] = useState<ProbeState>({ phase: 'idle' });

  // Track selections
  const [selectedAudio, setSelectedAudio] = useState<number | null>(null);
  const [subtitleMode, setSubtitleMode] = useState<SubtitleMode>('internal');
  const [selectedSubtitle, setSelectedSubtitle] = useState<number | null>(null);
  const [externalSubFile, setExternalSubFile] = useState('');

  const [submitted, setSubmitted] = useState(false);

  // ── File selection + auto-probe ─────────────────────────────────────────────
  const chooseVideoFile = async () => {
    const file = await window.electronAPI?.dialog.chooseFile([
      { name: 'Video files', extensions: ['mp4', 'mkv', 'avi', 'mov', 'ts', 'm4v', 'webm'] },
      { name: 'All files', extensions: ['*'] },
    ]);
    if (!file) return;
    setInputFile(file);
    setProbe({ phase: 'probing' });
    setSelectedAudio(null);
    setSelectedSubtitle(null);
    setExternalSubFile('');
    probeFile(file);
  };

  const probeFile = useCallback((filePath: string) => {
    const id = `probe-${Date.now()}`;

    const unsub = subscribe((data) => {
      if (data.id !== id) return;
      const evt = data.event as string;

      if (evt === 'tool_tracks') {
        const audio = (data.audio as AudioTrack[]) ?? [];
        const subtitles = (data.subtitles as SubtitleTrack[]) ?? [];
        setProbe({ phase: 'ready', audio, subtitles });
        if (audio.length > 0) setSelectedAudio(audio[0].index);
        if (subtitles.length > 0) setSelectedSubtitle(subtitles[0].index);
        unsub();
      } else if (evt === 'tool_error') {
        setProbe({ phase: 'error', message: data.message as string });
        unsub();
      }
    });

    send({ cmd: 'tool:probe_tracks', id, input_path: filePath });
  }, [send, subscribe]);

  // ── External subtitle picker ────────────────────────────────────────────────
  const chooseSubFile = async () => {
    const file = await window.electronAPI?.dialog.chooseFile([
      { name: 'Subtitle files', extensions: ['srt', 'ass', 'ssa', 'vtt', 'sub', 'idx'] },
      { name: 'All files', extensions: ['*'] },
    ]);
    if (file) setExternalSubFile(file);
  };

  // ── Start burn ──────────────────────────────────────────────────────────────
  const canRun =
    probe.phase === 'ready' &&
    selectedAudio !== null &&
    (subtitleMode === 'external' ? !!externalSubFile : selectedSubtitle !== null);

  const startBurn = () => {
    if (!canRun || probe.phase !== 'ready' || selectedAudio === null) return;

    const subtitleSource: SubtitleSource =
      subtitleMode === 'external'
        ? { type: 'external', path: externalSubFile }
        : { type: 'internal', index: selectedSubtitle! };

    onStart(inputFile, selectedAudio, subtitleSource);
    setSubmitted(true);
    setTimeout(() => setSubmitted(false), 3000);
  };

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col gap-6 max-w-xl">

      {/* Step 1 — Video file */}
      <div className="flex flex-col gap-2">
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
          Video file
        </label>
        <div className="flex gap-2">
          <input
            type="text"
            readOnly
            value={inputFile}
            placeholder="Select an MKV or MP4 file…"
            className="flex-1 bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent cursor-pointer"
            onClick={chooseVideoFile}
          />
          <button
            onClick={chooseVideoFile}
            className="px-3 py-2 bg-surface-200 hover:bg-surface-300 border border-surface-300 rounded text-sm text-text-primary transition-colors"
          >
            Browse
          </button>
        </div>

        {/* Probe status */}
        {probe.phase === 'probing' && (
          <p className="text-xs text-text-muted animate-pulse">Analysing tracks…</p>
        )}
        {probe.phase === 'error' && (
          <p className="text-xs text-red-400">{probe.message}</p>
        )}
      </div>

      {/* Step 2 — Track selection (once probed) */}
      {probe.phase === 'ready' && (
        <>
          {/* Audio track */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
              Audio track
            </label>
            {probe.audio.length === 0 ? (
              <p className="text-xs text-text-muted italic">No audio tracks found.</p>
            ) : (
              <select
                value={selectedAudio ?? ''}
                onChange={e => setSelectedAudio(Number(e.target.value))}
                className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent"
              >
                {probe.audio.map(t => (
                  <option key={t.index} value={t.index}>
                    {trackLabel(t)}
                    {t.channels ? ` — ${t.channels}ch` : ''}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Subtitle source */}
          <div className="flex flex-col gap-3">
            <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
              Subtitle source
            </label>

            {/* Mode toggle */}
            <div className="flex gap-3">
              {(['internal', 'external'] as SubtitleMode[]).map(mode => (
                <button
                  key={mode}
                  onClick={() => setSubtitleMode(mode)}
                  className={`px-4 py-1.5 rounded text-xs font-medium transition-colors border ${
                    subtitleMode === mode
                      ? 'bg-accent/10 border-accent/40 text-accent'
                      : 'bg-surface-200 border-surface-300 text-text-muted hover:text-text-primary'
                  }`}
                >
                  {mode === 'internal' ? 'Embedded track' : 'External file'}
                </button>
              ))}
            </div>

            {/* Internal track selector */}
            {subtitleMode === 'internal' && (
              probe.subtitles.length === 0 ? (
                <p className="text-xs text-text-muted italic">
                  No embedded subtitle tracks found in this file.
                  Switch to "External file" to load a subtitle.
                </p>
              ) : (
                <select
                  value={selectedSubtitle ?? ''}
                  onChange={e => setSelectedSubtitle(Number(e.target.value))}
                  className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent"
                >
                  {probe.subtitles.map(t => (
                    <option key={t.index} value={t.index}>
                      {trackLabel(t)}
                    </option>
                  ))}
                </select>
              )
            )}

            {/* External subtitle picker */}
            {subtitleMode === 'external' && (
              <div className="flex gap-2">
                <input
                  type="text"
                  readOnly
                  value={externalSubFile}
                  placeholder="Select SRT, ASS, VTT…"
                  className="flex-1 bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent cursor-pointer"
                  onClick={chooseSubFile}
                />
                <button
                  onClick={chooseSubFile}
                  className="px-3 py-2 bg-surface-200 hover:bg-surface-300 border border-surface-300 rounded text-sm text-text-primary transition-colors"
                >
                  Browse
                </button>
              </div>
            )}
          </div>

          {/* Action */}
          <div className="flex gap-3 items-center">
            <button
              onClick={startBurn}
              disabled={!canRun}
              className="px-5 py-2 bg-accent hover:bg-accent/80 disabled:opacity-40 disabled:cursor-not-allowed rounded text-sm font-medium text-surface transition-colors"
            >
              Burn subtitles
            </button>
            {submitted && (
              <span className="text-sm text-accent">
                ✓ Job started — check the activity panel
              </span>
            )}
          </div>
        </>
      )}
    </div>
  );
}
