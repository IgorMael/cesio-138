import { useState } from 'react';
import type { Download, ToolJob } from '../types';

interface DownloadPanelProps {
  downloads: Download[];
  toolJobs: ToolJob[];
  onClearCompleted: () => void;
  onRemove: (id: string) => void;
  onRemoveToolJob: (id: string) => void;
  onClearCompletedToolJobs: () => void;
  expanded: boolean;
  onClose?: () => void;
}

function formatTime(ts: number): string {
  const d = new Date(ts);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatElapsed(startMs: number, endMs?: number): string {
  const elapsed = Math.floor(((endMs || Date.now()) - startMs) / 1000);
  if (elapsed < 60) return `${elapsed}s`;
  const m = Math.floor(elapsed / 60);
  const s = elapsed % 60;
  return `${m}m ${s}s`;
}

export function DownloadPanel({ downloads, toolJobs, onClearCompleted, onRemove, onRemoveToolJob, onClearCompletedToolJobs, expanded, onClose }: DownloadPanelProps) {
  const hasCompleted = downloads.some((d) => d.status === 'done' || d.status === 'error');
  const hasCompletedToolJobs = toolJobs.some((j) => j.status === 'done' || j.status === 'error');
  const totalItems = downloads.length + toolJobs.length;

  const clearAll = () => {
    onClearCompleted();
    onClearCompletedToolJobs();
  };

  return (
    <div
      className={`bg-surface-100 border-l border-surface-200 flex flex-col panel-slide ${
        expanded ? 'w-96' : 'w-0 overflow-hidden'
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-surface-200">
        <h2 className="text-sm font-semibold text-text-primary">
          {toolJobs.length > 0 ? 'Activity' : 'Downloads'}
        </h2>
        <div className="flex items-center gap-2">
          {(hasCompleted || hasCompletedToolJobs) && (
            <button
              onClick={clearAll}
              className="text-[11px] text-text-muted hover:text-text-primary transition-colors"
            >
              Clear finished
            </button>
          )}
          {onClose && (
            <button
              onClick={onClose}
              className="w-6 h-6 flex items-center justify-center rounded hover:bg-surface-200 transition-colors"
            >
              <svg width="12" height="12" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5">
                <line x1="1" y1="1" x2="9" y2="9" />
                <line x1="9" y1="1" x2="1" y2="9" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {/* Combined list */}
      <div className="flex-1 overflow-y-auto">
        {totalItems === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-text-muted">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="opacity-30 mb-2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="7 10 12 15 17 10" />
              <line x1="12" y1="15" x2="12" y2="3" />
            </svg>
            <p className="text-xs">No activity yet</p>
          </div>
        ) : (
          <div className="p-2 space-y-2">
            {toolJobs.map((job) => (
              <ToolJobCard key={job.id} job={job} onRemove={onRemoveToolJob} />
            ))}
            {toolJobs.length > 0 && downloads.length > 0 && (
              <div className="flex items-center gap-2 px-1 py-1">
                <div className="flex-1 h-px bg-surface-300" />
                <span className="text-[10px] text-text-muted uppercase tracking-wider">Downloads</span>
                <div className="flex-1 h-px bg-surface-300" />
              </div>
            )}
            {downloads.map((dl) => (
              <DownloadCard key={dl.id} download={dl} onRemove={onRemove} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function DownloadCard({ download: dl, onRemove }: { download: Download; onRemove: (id: string) => void }) {
  const [showLogs, setShowLogs] = useState(false);

  const statusConfig: Record<Download['status'], { label: string; color: string; barColor: string; icon: string }> = {
    queued: { label: 'Queued', color: 'text-text-muted', barColor: 'bg-surface-300', icon: '⏳' },
    fetching_info: { label: 'Fetching info', color: 'text-yellow-400', barColor: 'bg-yellow-400', icon: '🔍' },
    drm_keys: { label: 'Getting keys', color: 'text-yellow-400', barColor: 'bg-yellow-400', icon: '🔑' },
    downloading: { label: 'Downloading', color: 'text-accent', barColor: 'bg-accent', icon: '⬇️' },
    muxing: { label: 'Muxing', color: 'text-blue-400', barColor: 'bg-blue-400', icon: '🎬' },
    done: { label: 'Completed', color: 'text-accent', barColor: 'bg-accent', icon: '✅' },
    error: { label: 'Failed', color: 'text-red-400', barColor: 'bg-red-400', icon: '❌' },
  };

  const { label, color, barColor, icon } = statusConfig[dl.status];
  const isActive = dl.status !== 'done' && dl.status !== 'error' && dl.status !== 'queued';

  return (
    <div className="bg-surface-200 rounded-lg p-3 space-y-2 group">
      {/* Title row + remove button */}
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0">
          {dl.metadata?.show_name ? (
            <>
              <p className="text-[10px] text-accent font-medium uppercase tracking-wide truncate" title={dl.metadata.show_name}>
                {dl.metadata.show_name}
              </p>
              <p className="text-xs font-medium text-text-primary truncate mt-0.5" title={dl.title}>
                {dl.metadata.season_number && dl.metadata.episode_number
                  ? `S${dl.metadata.season_number.padStart(2, '0')}E${dl.metadata.episode_number.padStart(2, '0')}`
                  : ''}
                {dl.metadata.episode_title
                  ? `${dl.metadata.season_number ? ' — ' : ''}${dl.metadata.episode_title}`
                  : dl.title}
              </p>
            </>
          ) : (
            <p className="text-xs font-medium text-text-primary truncate" title={dl.title}>
              {dl.title}
            </p>
          )}
          {dl.metadata?.duration && (
            <p className="text-[10px] text-text-muted mt-0.5">
              {Math.floor(Number(dl.metadata.duration) / 60)}min
            </p>
          )}
          {!dl.metadata?.show_name && (
            <p className="text-[10px] text-text-muted truncate mt-0.5" title={dl.url}>
              {dl.url}
            </p>
          )}
        </div>
        <button
          onClick={() => onRemove(dl.id)}
          className="w-5 h-5 flex-shrink-0 flex items-center justify-center rounded opacity-0 group-hover:opacity-100 hover:bg-surface-300 transition-all"
          title="Remove"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5">
            <line x1="1" y1="1" x2="9" y2="9" />
            <line x1="9" y1="1" x2="1" y2="9" />
          </svg>
        </button>
      </div>

      {/* Status row */}
      <div className="flex items-center justify-between">
        <span className={`text-[11px] ${color} flex items-center gap-1`}>
          <span>{icon}</span> {label}
        </span>
        <div className="flex items-center gap-2">
          {dl.status === 'downloading' && dl.progress > 0 && (
            <span className="text-[11px] text-text-muted font-mono">{dl.progress}%</span>
          )}
          <span className="text-[10px] text-text-muted">{formatTime(dl.startedAt)}</span>
        </div>
      </div>

      {/* Progress bar */}
      {isActive && (
        <div className="h-1 bg-surface-300 rounded-full overflow-hidden">
          {dl.progress > 0 ? (
            <div
              className={`h-full ${barColor} rounded-full transition-all duration-300`}
              style={{ width: `${dl.progress}%` }}
            />
          ) : (
            <div className={`h-full w-1/4 ${barColor} rounded-full progress-indeterminate`} />
          )}
        </div>
      )}

      {/* Elapsed time for active/completed */}
      {(isActive || dl.status === 'done') && (
        <p className="text-[10px] text-text-muted">
          {dl.status === 'done' ? 'Took' : 'Elapsed'}: {formatElapsed(dl.startedAt, dl.completedAt)}
        </p>
      )}

      {/* Error message */}
      {dl.status === 'error' && dl.error && (
        <p className="text-[11px] text-red-300 break-words" title={dl.error}>
          {dl.error}
        </p>
      )}

      {/* Actions row */}
      <div className="flex items-center gap-3">
        {dl.status === 'done' && dl.outputPath && (
          <button
            onClick={() => window.electronAPI?.shell.openPath(dl.outputPath!)}
            className="text-[11px] text-accent hover:text-accent-hover transition-colors"
          >
            Open folder
          </button>
        )}
        {dl.logs.length > 0 && (
          <button
            onClick={() => setShowLogs(!showLogs)}
            className="text-[11px] text-text-muted hover:text-text-primary transition-colors"
          >
            {showLogs ? 'Hide logs' : `Logs (${dl.logs.length})`}
          </button>
        )}
      </div>

      {/* Log viewer */}
      {showLogs && dl.logs.length > 0 && (
        <div className="bg-surface rounded p-2 max-h-32 overflow-y-auto">
          {dl.logs.slice(-50).map((line, i) => (
            <p key={i} className="text-[10px] font-mono text-text-muted leading-relaxed break-all">
              {line}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Tool Job Card ───────────────────────────────────────────────────────────

function ToolJobCard({ job, onRemove }: { job: ToolJob; onRemove: (id: string) => void }) {
  const [showLogs, setShowLogs] = useState(false);

  const statusConfig: Record<ToolJob['status'], { label: string; color: string; barColor: string; icon: string }> = {
    running: { label: 'Running',   color: 'text-accent',   barColor: 'bg-accent',   icon: '⚙️' },
    done:    { label: 'Completed', color: 'text-accent',   barColor: 'bg-accent',   icon: '✅' },
    error:   { label: 'Failed',    color: 'text-red-400',  barColor: 'bg-red-400',  icon: '❌' },
  };

  const { label, color, barColor, icon } = statusConfig[job.status];
  const isRunning = job.status === 'running';

  return (
    <div className="bg-surface-200 rounded-lg p-3 space-y-2 group">
      {/* Header row */}
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-[10px] text-accent font-medium uppercase tracking-wide">
            {job.label}
          </p>
          <p className="text-xs font-medium text-text-primary truncate mt-0.5" title={job.params}>
            {job.params}
          </p>
        </div>
        <button
          onClick={() => onRemove(job.id)}
          className="w-5 h-5 flex-shrink-0 flex items-center justify-center rounded opacity-0 group-hover:opacity-100 hover:bg-surface-300 transition-all"
          title="Remove"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5">
            <line x1="1" y1="1" x2="9" y2="9" />
            <line x1="9" y1="1" x2="1" y2="9" />
          </svg>
        </button>
      </div>

      {/* Status row */}
      <div className="flex items-center justify-between">
        <span className={`text-[11px] ${color} flex items-center gap-1`}>
          <span>{icon}</span> {label}
          {isRunning && job.progress > 0 && ` — ${job.progress}%`}
        </span>
        <span className="text-[10px] text-text-muted">{formatTime(job.startedAt)}</span>
      </div>

      {/* Progress bar */}
      {isRunning && (
        <div className="h-1 bg-surface-300 rounded-full overflow-hidden">
          {job.progress > 0 ? (
            <div
              className={`h-full ${barColor} rounded-full transition-all duration-300`}
              style={{ width: `${job.progress}%` }}
            />
          ) : (
            <div className={`h-full w-1/4 ${barColor} rounded-full progress-indeterminate`} />
          )}
        </div>
      )}

      {/* Elapsed */}
      {(isRunning || job.status === 'done') && (
        <p className="text-[10px] text-text-muted">
          {job.status === 'done' ? 'Took' : 'Elapsed'}: {formatElapsed(job.startedAt, job.completedAt)}
        </p>
      )}

      {/* Error */}
      {job.status === 'error' && job.error && (
        <p className="text-[11px] text-red-300 break-words">{job.error}</p>
      )}

      {/* Actions */}
      <div className="flex items-center gap-3">
        {job.status === 'done' && job.outputPath && (
          <button
            onClick={() => window.electronAPI?.shell.openPath(job.outputPath!)}
            className="text-[11px] text-accent hover:text-accent-hover transition-colors"
          >
            Open folder
          </button>
        )}
        {job.logs.length > 0 && (
          <button
            onClick={() => setShowLogs(!showLogs)}
            className="text-[11px] text-text-muted hover:text-text-primary transition-colors"
          >
            {showLogs ? 'Hide logs' : `Logs (${job.logs.length})`}
          </button>
        )}
      </div>

      {showLogs && job.logs.length > 0 && (
        <div className="bg-surface rounded p-2 max-h-32 overflow-y-auto">
          {job.logs.slice(-50).map((line, i) => (
            <p key={i} className="text-[10px] font-mono text-text-muted leading-relaxed break-all">
              {line}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
