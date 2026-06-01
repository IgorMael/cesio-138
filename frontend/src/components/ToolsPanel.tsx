import { useState } from 'react';
import { BurnSubsTool } from './tools/BurnSubsTool';
import { HardsubRemoveTool } from './tools/HardsubRemoveTool';
import type { HardsubRunOptions } from '../types';

// ─── Tool registry ─────────────────────────────────────────────────────────

interface ToolDef {
  id: string;
  name: string;
  description: string;
  icon: React.ReactNode;
}

const TOOLS: ToolDef[] = [
  {
    id: 'trim',
    name: 'Trim Video',
    description: 'Remove seconds from the start and/or end of a video file',
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="6" cy="6" r="3" />
        <circle cx="6" cy="18" r="3" />
        <line x1="20" y1="4" x2="8.12" y2="15.88" />
        <line x1="14.47" y1="14.48" x2="20" y2="20" />
        <line x1="8.12" y1="8.12" x2="12" y2="12" />
      </svg>
    ),
  },
  {
    id: 'burn_subs',
    name: 'Burn Subtitles',
    description: 'Hardcode a subtitle track (embedded or external) into the video frames',
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="2" y="3" width="20" height="14" rx="2" />
        <line x1="8" y1="21" x2="16" y2="21" />
        <line x1="12" y1="17" x2="12" y2="21" />
        <line x1="6" y1="11" x2="18" y2="11" />
        <line x1="6" y1="14" x2="14" y2="14" />
      </svg>
    ),
  },
  {
    id: 'hardsub_remove',
    name: 'Remove Hardsub',
    description: 'Remove hardcoded subtitles from video using AI inpainting',
    icon: (
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="2" y="3" width="20" height="14" rx="2" />
        <line x1="4" y1="21" x2="20" y2="21" strokeDasharray="4 2" />
        <line x1="1" y1="1" x2="23" y2="23" />
      </svg>
    ),
  },
];

// ─── Trim Tool ──────────────────────────────────────────────────────────────

interface TrimToolProps {
  onStart: (inputFile: string, trimStart: number, trimEnd: number) => void;
}

function TrimTool({ onStart }: TrimToolProps) {
  const [inputFile, setInputFile] = useState('');
  const [trimStart, setTrimStart] = useState('');
  const [trimEnd, setTrimEnd] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const chooseFile = async () => {
    const file = await window.electronAPI?.dialog.chooseFile([
      { name: 'Video files', extensions: ['mp4', 'mkv', 'avi', 'mov', 'ts', 'm4v', 'webm'] },
      { name: 'All files', extensions: ['*'] },
    ]);
    if (file) setInputFile(file);
  };

  const run = () => {
    if (!inputFile) return;
    const start = parseFloat(trimStart) || 0;
    const end = parseFloat(trimEnd) || 0;
    onStart(inputFile, start, end);
    setSubmitted(true);
    setTimeout(() => setSubmitted(false), 3000);
    setTrimStart('');
    setTrimEnd('');
    setInputFile('');
  };

  return (
    <div className="flex flex-col gap-6 max-w-xl">
      {/* File picker */}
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

      {/* Trim controls */}
      <div className="flex gap-4">
        <div className="flex flex-col gap-2 flex-1">
          <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
            Remove from start (seconds)
          </label>
          <input
            type="number"
            min="0"
            step="0.1"
            value={trimStart}
            onChange={e => setTrimStart(e.target.value)}
            placeholder="0"
            className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent"
          />
        </div>
        <div className="flex flex-col gap-2 flex-1">
          <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
            Remove from end (seconds)
          </label>
          <input
            type="number"
            min="0"
            step="0.1"
            value={trimEnd}
            onChange={e => setTrimEnd(e.target.value)}
            placeholder="0"
            className="bg-surface-200 border border-surface-300 rounded px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent"
          />
        </div>
      </div>

      {/* Action */}
      <div className="flex gap-3 items-center">
        <button
          onClick={run}
          disabled={!inputFile || (!parseFloat(trimStart || '0') && !parseFloat(trimEnd || '0'))}
          className="px-5 py-2 bg-accent hover:bg-accent/80 disabled:opacity-40 disabled:cursor-not-allowed rounded text-sm font-medium text-surface transition-colors"
        >
          Trim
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

// ─── ToolsPanel ──────────────────────────────────────────────────────────────

export interface ToolsPanelProps {
  onStartTrim: (inputFile: string, trimStart: number, trimEnd: number) => void;
  onStartBurnSubs: (
    inputFile: string,
    audioStreamIndex: number,
    subtitleSource: { type: 'internal'; index: number } | { type: 'external'; path: string },
  ) => void;
  onStartHardsubRemove: (inputFile: string, options: HardsubRunOptions) => void;
}

export function ToolsPanel({ onStartTrim, onStartBurnSubs, onStartHardsubRemove }: ToolsPanelProps) {
  const [activeTool, setActiveTool] = useState<string>(TOOLS[0].id);

  return (
    <div className="flex flex-1 overflow-hidden">
      {/* Tool list sidebar */}
      <div className="w-56 bg-surface-100 border-r border-surface-200 flex flex-col py-4 gap-1 px-2 shrink-0">
        <p className="text-[10px] font-semibold uppercase tracking-widest text-text-muted px-2 mb-2">
          Tools
        </p>
        {TOOLS.map(tool => (
          <button
            key={tool.id}
            onClick={() => setActiveTool(tool.id)}
            className={`w-full flex items-start gap-3 px-3 py-2.5 rounded-lg text-left transition-colors ${
              activeTool === tool.id
                ? 'bg-accent/10 text-accent'
                : 'text-text-primary hover:bg-surface-200'
            }`}
          >
            <span className="mt-0.5 shrink-0 opacity-80">{tool.icon}</span>
            <span className="flex flex-col min-w-0">
              <span className="text-sm font-medium leading-tight">{tool.name}</span>
              <span className="text-[10px] text-text-muted leading-tight mt-0.5 line-clamp-2">
                {tool.description}
              </span>
            </span>
          </button>
        ))}
      </div>

      {/* Active tool workspace */}
      <div className="flex-1 overflow-y-auto p-8 bg-surface">
        <h2 className="text-base font-semibold text-text-primary mb-1">
          {TOOLS.find(t => t.id === activeTool)?.name}
        </h2>
        <p className="text-sm text-text-muted mb-6">
          {TOOLS.find(t => t.id === activeTool)?.description}
        </p>
        {activeTool === 'trim' && <TrimTool onStart={onStartTrim} />}
        {activeTool === 'burn_subs' && <BurnSubsTool onStart={onStartBurnSubs} />}
        {activeTool === 'hardsub_remove' && <HardsubRemoveTool onStart={onStartHardsubRemove} />}
      </div>
    </div>
  );
}
