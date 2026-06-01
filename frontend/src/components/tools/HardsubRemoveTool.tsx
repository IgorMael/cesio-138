import { useState, useEffect, useCallback, useRef } from 'react';
import { usePython } from '../../hooks/usePython';
import type { HardsubRunOptions, HardsubStatus } from '../../types';

// ─── Constants ────────────────────────────────────────────────────────────────

const INPAINT_MODES = [
  { id: 'sttn-auto', label: 'STTN Auto', description: 'Video completion (best quality, GPU recommended)' },
  { id: 'sttn-det', label: 'STTN Detect', description: 'Auto-detect subtitle region then apply STTN' },
  { id: 'lama', label: 'LaMa', description: 'Large mask inpainting (good for static backgrounds)' },
  { id: 'propainter', label: 'ProPainter', description: 'Video inpainting with propagation (very slow, best results)' },
  { id: 'opencv', label: 'OpenCV', description: 'Fast classical inpainting (no GPU needed, lower quality)' },
] as const;

type InpaintMode = typeof INPAINT_MODES[number]['id'];

const SUB_AREA_PRESETS = [
  { id: 'bottom', label: 'Bottom (default)', area: [0.75, 0.92, 0.05, 0.95] as [number, number, number, number] },
  { id: 'top', label: 'Top', area: [0.02, 0.15, 0.05, 0.95] as [number, number, number, number] },
  { id: 'center', label: 'Center', area: [0.42, 0.58, 0.05, 0.95] as [number, number, number, number] },
  { id: 'custom', label: 'Custom', area: null },
] as const;

const OCR_LANGUAGES = [
  { id: 'pt', label: 'Portuguese' },
  { id: 'en', label: 'English' },
  { id: 'es', label: 'Spanish' },
  { id: 'fr', label: 'French' },
  { id: 'german', label: 'German' },
  { id: 'it', label: 'Italian' },
  { id: 'japan', label: 'Japanese' },
  { id: 'korean', label: 'Korean' },
  { id: 'ch', label: 'Chinese (Simplified)' },
  { id: 'chinese_cht', label: 'Chinese (Traditional)' },
  { id: 'ar', label: 'Arabic' },
  { id: 'ru', label: 'Russian' },
];

const GPU_OVERRIDES = [
  { id: '', label: 'Auto-detect' },
  { id: 'cuda12', label: 'NVIDIA GPU (CUDA 12)' },
  { id: 'cuda11', label: 'NVIDIA GPU (CUDA 11)' },
  { id: 'directml', label: 'AMD/Intel GPU (DirectML, Windows)' },
  { id: 'cpu', label: 'CPU only' },
];

// ─── HardsubRemoveTool ────────────────────────────────────────────────────────

export interface HardsubRemoveToolProps {
  onStart: (inputFile: string, options: HardsubRunOptions) => void;
}

type InstallPhase = 'checking' | 'not_installed' | 'installing' | 'ready';

export function HardsubRemoveTool({ onStart }: HardsubRemoveToolProps) {
  const { send, subscribe } = usePython();

  // ── Install state ──────────────────────────────────────────────────────────
  const [installPhase, setInstallPhase] = useState<InstallPhase>('checking');
  const [hardsubStatus, setHardsubStatus] = useState<HardsubStatus | null>(null);
  const [installLogs, setInstallLogs] = useState<string[]>([]);
  const [installError, setInstallError] = useState('');
  const [gpuOverride, setGpuOverride] = useState('');
  const installLogsEndRef = useRef<HTMLDivElement>(null);

  // ── Run options ────────────────────────────────────────────────────────────
  const [inputFile, setInputFile] = useState('');
  const [areaPreset, setAreaPreset] = useState<string>('bottom');
  const [customArea, setCustomArea] = useState<[string, string, string, string]>(['0.75', '0.92', '0.05', '0.95']);
  const [inpaintMode, setInpaintMode] = useState<InpaintMode>('sttn-auto');
  const [chunkMinutes, setChunkMinutes] = useState(30);
  const [extractSrt, setExtractSrt] = useState(false);
  const [srtLanguage, setSrtLanguage] = useState('pt');
  const [submitted, setSubmitted] = useState(false);
  const [showAllModes, setShowAllModes] = useState(false);

  // ── Check installation on mount ────────────────────────────────────────────
  useEffect(() => {
    const id = `hardsub-check-${Date.now()}`;
    const unsub = subscribe((data) => {
      if (data.id !== id) return;
      if (data.event === 'tool_hardsub_status') {
        const status = data as unknown as HardsubStatus & { event: string; id: string };
        setHardsubStatus(status);
        setInstallPhase(status.installed ? 'ready' : 'not_installed');
        unsub();
      } else if (data.event === 'tool_error') {
        setInstallPhase('not_installed');
        unsub();
      }
    });
    send({ cmd: 'tool:hardsub_check', id });
    return unsub;
  }, [send, subscribe]);

  // Scroll install log to bottom
  useEffect(() => {
    installLogsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [installLogs]);

  // ── Install handler ────────────────────────────────────────────────────────
  const startInstall = useCallback(() => {
    const id = `hardsub-install-${Date.now()}`;
    setInstallPhase('installing');
    setInstallLogs([]);
    setInstallError('');

    const unsub = subscribe((data) => {
      if (data.id !== id) return;
      if (data.event === 'tool_log') {
        setInstallLogs(prev => [...prev, data.message as string]);
      } else if (data.event === 'tool_done') {
        // Re-check installation status
        const checkId = `hardsub-check-${Date.now()}`;
        const unsub2 = subscribe((d) => {
          if (d.id !== checkId) return;
          if (d.event === 'tool_hardsub_status') {
            const status = d as unknown as HardsubStatus & { event: string; id: string };
            setHardsubStatus(status);
            setInstallPhase(status.installed ? 'ready' : 'not_installed');
            unsub2();
          }
        });
        send({ cmd: 'tool:hardsub_check', id: checkId });
        unsub();
      } else if (data.event === 'tool_error') {
        setInstallError(data.message as string);
        setInstallPhase('not_installed');
        unsub();
      }
    });

    send({
      cmd: 'tool:hardsub_install',
      id,
      gpu_type: gpuOverride || undefined,
    });
  }, [send, subscribe, gpuOverride]);

  // ── File picker ────────────────────────────────────────────────────────────
  const chooseFile = async () => {
    const file = await window.electronAPI?.dialog.chooseFile([
      { name: 'Video files', extensions: ['mp4', 'mkv', 'avi', 'mov', 'ts', 'm4v', 'webm'] },
      { name: 'All files', extensions: ['*'] },
    ]);
    if (file) setInputFile(file);
  };

  // ── Compute sub_area from state ────────────────────────────────────────────
  const getSubArea = (): [number, number, number, number] => {
    const preset = SUB_AREA_PRESETS.find(p => p.id === areaPreset);
    if (preset?.area) return preset.area;
    const [ymin, ymax, xmin, xmax] = customArea.map(v => Math.max(0, Math.min(1, parseFloat(v) || 0)));
    return [ymin, ymax, xmin, xmax];
  };

  // ── Start job ──────────────────────────────────────────────────────────────
  const canRun = inputFile.length > 0 && installPhase === 'ready';

  const handleStart = () => {
    if (!canRun) return;
    const options: HardsubRunOptions = {
      subArea: getSubArea(),
      inpaintMode,
      chunkMinutes,
      extractSrt,
      srtLanguage,
    };
    onStart(inputFile, options);
    setSubmitted(true);
    setTimeout(() => setSubmitted(false), 3000);
    setInputFile('');
  };

  // ── Render: checking ──────────────────────────────────────────────────────
  if (installPhase === 'checking') {
    return (
      <div className="flex items-center gap-3 text-text-muted text-sm">
        <svg className="animate-spin w-4 h-4" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
        </svg>
        Checking installation…
      </div>
    );
  }

  // ── Render: not installed ─────────────────────────────────────────────────
  if (installPhase === 'not_installed' || installPhase === 'installing') {
    return (
      <div className="flex flex-col gap-6 max-w-xl">
        <div className="bg-surface-100 border border-surface-300 rounded-lg p-4 flex flex-col gap-3">
          <div className="flex items-start gap-3">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-accent mt-0.5 shrink-0">
              <circle cx="12" cy="12" r="10" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <div>
              <p className="text-sm font-medium text-text-primary">Setup required</p>
              <p className="text-xs text-text-muted mt-1">
                This tool requires <strong>video-subtitle-remover</strong> (VSR) and
                optionally <strong>video-subtitle-extractor</strong> (VSE). Both will be
                cloned from GitHub and installed into a dedicated virtual environment.
                This may take several minutes and requires an internet connection.
              </p>
            </div>
          </div>

          {hardsubStatus && (
            <div className="flex items-center gap-2 text-xs text-text-muted bg-surface-200 rounded px-3 py-2">
              <span className="font-medium">Detected GPU:</span>
              <span className="text-text-primary">{hardsubStatus.gpu_name}</span>
              <span className="text-text-muted">({hardsubStatus.gpu_type})</span>
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
              GPU override
            </label>
            <select
              value={gpuOverride}
              onChange={e => setGpuOverride(e.target.value)}
              disabled={installPhase === 'installing'}
              className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent disabled:opacity-50"
            >
              {GPU_OVERRIDES.map(g => (
                <option key={g.id} value={g.id}>{g.label}</option>
              ))}
            </select>
          </div>

          {installError && (
            <p className="text-xs text-red-400 bg-red-900/20 rounded px-3 py-2 border border-red-500/30">
              {installError}
            </p>
          )}

          <button
            onClick={startInstall}
            disabled={installPhase === 'installing'}
            className="px-5 py-2 bg-accent hover:bg-accent/80 disabled:opacity-40 disabled:cursor-not-allowed rounded text-sm font-medium text-surface transition-colors self-start"
          >
            {installPhase === 'installing' ? 'Installing…' : installError ? 'Retry installation' : 'Install now'}
          </button>
        </div>

        {installLogs.length > 0 && (
          <div className="flex flex-col gap-2">
            <p className="text-xs font-medium text-text-muted uppercase tracking-wider">Install log</p>
            <div className="bg-surface-100 border border-surface-300 rounded-lg h-64 overflow-y-auto p-3 font-mono text-xs text-text-muted">
              {installLogs.map((line, i) => (
                <div key={i} className="whitespace-pre-wrap leading-relaxed">{line}</div>
              ))}
              <div ref={installLogsEndRef} />
            </div>
          </div>
        )}
      </div>
    );
  }

  // ── Render: ready ─────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col gap-6 max-w-xl">

      {/* GPU badge */}
      {hardsubStatus && (
        <div className="flex items-center gap-2 text-xs text-text-muted">
          <span className="w-2 h-2 rounded-full bg-accent inline-block" />
          <span>{hardsubStatus.gpu_name} ({hardsubStatus.gpu_type})</span>
          {!hardsubStatus.vse_available && (
            <span className="text-yellow-400 ml-2">· VSE not available (OCR disabled)</span>
          )}
        </div>
      )}

      {/* Input file */}
      <div className="flex flex-col gap-2">
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">Input file</label>
        <div className="flex gap-2">
          <input
            type="text"
            readOnly
            value={inputFile}
            placeholder="Select a video file…"
            className="flex-1 bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent cursor-pointer"
            onClick={chooseFile}
          />
          <button
            onClick={chooseFile}
            className="px-3 py-2 bg-surface-200 hover:bg-surface-300 border border-surface-300 rounded text-sm text-text-primary transition-colors"
          >
            Browse
          </button>
        </div>
      </div>

      {/* Subtitle area */}
      <div className="flex flex-col gap-2">
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">Subtitle area</label>
        <div className="flex flex-wrap gap-2">
          {SUB_AREA_PRESETS.map(preset => (
            <button
              key={preset.id}
              onClick={() => setAreaPreset(preset.id)}
              className={`px-3 py-1.5 rounded text-xs font-medium transition-colors border ${
                areaPreset === preset.id
                  ? 'bg-accent/15 border-accent text-accent'
                  : 'bg-surface-200 border-surface-300 text-text-primary hover:bg-surface-300'
              }`}
            >
              {preset.label}
            </button>
          ))}
        </div>

        {areaPreset === 'custom' && (
          <div className="grid grid-cols-2 gap-2 mt-1">
            {(['ymin', 'ymax', 'xmin', 'xmax'] as const).map((key, i) => (
              <div key={key} className="flex flex-col gap-1">
                <label className="text-[10px] text-text-muted uppercase">{key} (0–1)</label>
                <input
                  type="number"
                  min="0" max="1" step="0.01"
                  value={customArea[i]}
                  onChange={e => {
                    const updated = [...customArea] as [string, string, string, string];
                    updated[i] = e.target.value;
                    setCustomArea(updated);
                  }}
                  className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent"
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Inpaint mode */}
      <div className="flex flex-col gap-2">
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">Inpaint mode</label>
        <div className="flex flex-col gap-1.5">
          {INPAINT_MODES
            .filter(mode => showAllModes || mode.id === 'sttn-auto' || mode.id === inpaintMode)
            .map(mode => (
              <label
                key={mode.id}
                className={`flex items-start gap-3 px-3 py-2.5 rounded-lg border cursor-pointer transition-colors ${
                  inpaintMode === mode.id
                    ? 'bg-accent/10 border-accent/50'
                    : 'bg-surface-100 border-surface-300 hover:border-surface-400'
                }`}
              >
                <input
                  type="radio"
                  name="inpaintMode"
                  value={mode.id}
                  checked={inpaintMode === mode.id}
                  onChange={() => setInpaintMode(mode.id)}
                  className="mt-1 accent-accent"
                />
                <span className="flex flex-col">
                  <span className="text-sm font-medium text-text-primary">{mode.label}</span>
                  <span className="text-xs text-text-muted mt-0.5">{mode.description}</span>
                </span>
              </label>
            ))
          }
        </div>
        <button
          type="button"
          onClick={() => setShowAllModes(v => !v)}
          className="text-xs text-accent/70 hover:text-accent self-start mt-0.5 transition-colors"
        >
          {showAllModes ? '▴ show less' : '▸ see more options'}
        </button>
      </div>

      {/* Chunk size */}
      <div className="flex flex-col gap-2">
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
          Chunk size: <span className="text-text-primary font-semibold">{chunkMinutes} min</span>
        </label>
        <input
          type="range"
          min="5" max="60" step="5"
          value={chunkMinutes}
          onChange={e => setChunkMinutes(Number(e.target.value))}
          className="accent-accent"
        />
        <p className="text-xs text-text-muted">
          The video is split into chunks before processing. Smaller chunks use less memory but add overhead.
          Completed chunks are skipped on retry (resume support).
        </p>
      </div>

      {/* OCR subtitle extraction */}
      <div className="flex flex-col gap-3">
        <label className={`flex items-center gap-3 cursor-pointer ${!hardsubStatus?.vse_available ? 'opacity-40 pointer-events-none' : ''}`}>
          <input
            type="checkbox"
            checked={extractSrt}
            onChange={e => setExtractSrt(e.target.checked)}
            disabled={!hardsubStatus?.vse_available}
            className="accent-accent w-4 h-4"
          />
          <span className="text-sm text-text-primary">Extract subtitles to SRT (via OCR)</span>
        </label>

        {extractSrt && hardsubStatus?.vse_available && (
          <div className="flex flex-col gap-1.5 ml-7">
            <label className="text-xs font-medium text-text-muted uppercase tracking-wider">Language</label>
            <select
              value={srtLanguage}
              onChange={e => setSrtLanguage(e.target.value)}
              className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent"
            >
              {OCR_LANGUAGES.map(lang => (
                <option key={lang.id} value={lang.id}>{lang.label}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Action */}
      <div className="flex gap-3 items-center">
        <button
          onClick={handleStart}
          disabled={!canRun}
          className="px-5 py-2 bg-accent hover:bg-accent/80 disabled:opacity-40 disabled:cursor-not-allowed rounded text-sm font-medium text-surface transition-colors"
        >
          Remove Hardsub
        </button>
        {submitted && (
          <span className="text-sm text-accent">
            ✓ Job started — check the activity panel
          </span>
        )}
      </div>
    </div>
  );
}
