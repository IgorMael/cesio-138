import { useCallback, useEffect, useRef, useState } from 'react';
import type { Download, VideoMetadata } from '../types';
import { debug } from '../debug';

// Statuses that are "in progress" and should be marked as failed on load
const IN_PROGRESS_STATUSES: Download['status'][] = [
  'queued', 'fetching_info', 'drm_keys', 'downloading', 'muxing',
];

let downloadCounter = 0;

export function useDownloads(
  pythonSend: (cmd: Record<string, unknown>) => void,
  pythonSubscribe: (cb: (data: Record<string, unknown>) => void) => () => void,
) {
  const [downloads, setDownloads] = useState<Download[]>([]);
  const persistTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);

  // ── Persist on change (debounced) ────────────────────────────────────────
  const persist = useCallback((list: Download[]) => {
    if (persistTimeout.current) clearTimeout(persistTimeout.current);
    persistTimeout.current = setTimeout(() => {
      window.electronAPI?.downloads.save(list as unknown[]);
    }, 500);
  }, []);

  // ── Load history on mount ────────────────────────────────────────────────
  useEffect(() => {
    window.electronAPI?.downloads.load().then((raw) => {
      if (!Array.isArray(raw) || raw.length === 0) return;
      const restored = (raw as Download[]).map((d) => {
        if (IN_PROGRESS_STATUSES.includes(d.status)) {
          return { ...d, status: 'error' as const, error: 'Interrompido (app fechado)' };
        }
        return d;
      });
      setDownloads(restored);
    });
  }, []);

  // ── Python event subscription ────────────────────────────────────────────
  useEffect(() => {
    const unsub = pythonSubscribe((data) => {
      const id = data.id as string | undefined;
      if (!id) return;

      setDownloads((prev) => {
        const idx = prev.findIndex((d) => d.id === id);
        if (idx === -1) return prev;

        const updated = [...prev];
        const dl = { ...updated[idx] };

        switch (data.event) {
          case 'progress': {
            const stage = data.stage as string;
            const percent = data.percent as number;
            dl.status = stage as Download['status'];
            dl.progress = percent;
            debug.log('download', `[${id}] progress: ${stage} ${percent}%`);
            break;
          }
          case 'video_info':
            dl.title = (data.title as string) || dl.title;
            dl.status = 'fetching_info';
            if (data.metadata) {
              dl.metadata = data.metadata as Download['metadata'];
            }
            debug.log('download', `[${id}] video info: ${dl.title}`, data.metadata);
            break;
          case 'download_output':
            dl.logs = [...dl.logs, data.line as string];
            break;
          case 'done':
            dl.status = 'done';
            dl.progress = 100;
            dl.outputPath = data.path as string;
            dl.completedAt = Date.now();
            debug.log('download', `[${id}] completed: ${dl.outputPath}`);
            break;
          case 'error':
            dl.status = 'error';
            dl.error = data.message as string;
            dl.completedAt = Date.now();
            debug.error('download', `[${id}] error: ${dl.error}`);
            break;
          case 'log':
            dl.logs = [...dl.logs, data.message as string];
            break;
        }

        updated[idx] = dl;
        persist(updated);
        return updated;
      });
    });

    return unsub;
  }, [pythonSubscribe, persist]);

  const startDownload = useCallback(
    (url: string, token: string, settings?: { outputDir?: string; outputFormat?: string; includeSubs?: boolean; multiThread?: boolean }, metadata?: VideoMetadata, extra?: Record<string, string>) => {
      const id = `dl_${++downloadCounter}_${Date.now()}`;
      const newDownload: Download = {
        id,
        url,
        title: metadata?.show_name && metadata?.episode_title
          ? `${metadata.show_name} — ${metadata.episode_title}`
          : metadata?.show_name || 'Downloading...',
        status: 'queued',
        progress: 0,
        logs: [],
        startedAt: Date.now(),
        metadata: metadata || undefined,
      };

      setDownloads((prev) => {
        const next = [newDownload, ...prev];
        persist(next);
        return next;
      });

      debug.log('download', `queued [${id}]: ${url}`, { token: token.substring(0, 12) + '...', metadata });

      pythonSend({
        cmd: 'download',
        id,
        url,
        token,
        output_dir: settings?.outputDir || '',
        output_format: settings?.outputFormat || '',
        include_subs: settings?.includeSubs ?? true,
        multi_thread: settings?.multiThread ?? true,
        metadata: metadata || null,
        ...(extra || {}),
      });

      return id;
    },
    [pythonSend, persist],
  );

  const removeDownload = useCallback((id: string) => {
    setDownloads((prev) => {
      const next = prev.filter((d) => d.id !== id);
      persist(next);
      return next;
    });
  }, [persist]);

  const clearCompleted = useCallback(() => {
    setDownloads((prev) => {
      const next = prev.filter((d) => d.status !== 'done' && d.status !== 'error');
      persist(next);
      return next;
    });
  }, [persist]);

  return { downloads, startDownload, removeDownload, clearCompleted };
}
