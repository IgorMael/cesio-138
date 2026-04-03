import { useCallback, useEffect, useState } from 'react';
import type { Download, VideoMetadata } from '../types';
import { debug } from '../debug';

let downloadCounter = 0;

export function useDownloads(
  pythonSend: (cmd: Record<string, unknown>) => void,
  pythonSubscribe: (cb: (data: Record<string, unknown>) => void) => () => void,
) {
  const [downloads, setDownloads] = useState<Download[]>([]);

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
        return updated;
      });
    });

    return unsub;
  }, [pythonSubscribe]);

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

      setDownloads((prev) => [newDownload, ...prev]);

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
    [pythonSend],
  );

  const removeDownload = useCallback((id: string) => {
    setDownloads((prev) => prev.filter((d) => d.id !== id));
  }, []);

  const clearCompleted = useCallback(() => {
    setDownloads((prev) => prev.filter((d) => d.status !== 'done' && d.status !== 'error'));
  }, []);

  return { downloads, startDownload, removeDownload, clearCompleted };
}
