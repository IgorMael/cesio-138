import { useCallback, useState } from 'react';
import type { ToolJob, ToolId, HardsubRunOptions } from '../types';

/** Cross-platform basename — works on both / and \\ paths */
function basename(filePath: string): string {
  return filePath.replace(/^.*[\\/]/, '');
}

export function useToolJobs(
  pythonSend: (cmd: Record<string, unknown>) => void,
  pythonSubscribe: (cb: (data: Record<string, unknown>) => void) => () => void,
) {
  const [toolJobs, setToolJobs] = useState<ToolJob[]>([]);

  // ── Shared update helper ─────────────────────────────────────────────────
  const updateJob = useCallback((id: string, updater: (job: ToolJob) => ToolJob) => {
    setToolJobs(prev => prev.map(j => j.id === id ? updater(j) : j));
  }, []);

  // ── Subscribe to events for a single job ────────────────────────────────
  const listenForJob = useCallback((id: string) => {
    const unsub = pythonSubscribe((data) => {
      if (data.id !== id) return;
      const evt = data.event as string;

      if (evt === 'tool_log') {
        updateJob(id, j => ({ ...j, logs: [...j.logs, data.message as string] }));
      } else if (evt === 'tool_progress') {
        updateJob(id, j => ({ ...j, progress: data.percent as number }));
      } else if (evt === 'tool_done') {
        updateJob(id, j => ({
          ...j,
          status: 'done',
          progress: 100,
          outputPath: data.output_path as string,
          completedAt: Date.now(),
          logs: [...j.logs, `[+] Output: ${data.output_path}`],
        }));
        unsub();
      } else if (evt === 'tool_error') {
        updateJob(id, j => ({
          ...j,
          status: 'error',
          error: data.message as string,
          completedAt: Date.now(),
          logs: [...j.logs, `[!] ${data.message}`],
        }));
        unsub();
      }
    });
    return unsub;
  }, [pythonSubscribe, updateJob]);

  // ── Create job skeleton ──────────────────────────────────────────────────
  const createJob = useCallback((tool: ToolId, label: string, params: string): ToolJob => ({
    id: `${tool}-${Date.now()}`,
    tool,
    label,
    params,
    status: 'running',
    progress: 0,
    logs: [],
    startedAt: Date.now(),
  }), []);

  // ── Trim ─────────────────────────────────────────────────────────────────
  const startTrimJob = useCallback((inputFile: string, trimStart: number, trimEnd: number) => {
    const parts: string[] = [];
    if (trimStart > 0) parts.push(`inicio: ${trimStart}s`);
    if (trimEnd > 0) parts.push(`fim: ${trimEnd}s`);

    const job = createJob('trim', 'Trim Video', `${basename(inputFile)} — ${parts.join(', ')}`);
    setToolJobs(prev => [job, ...prev]);
    listenForJob(job.id);
    pythonSend({ cmd: 'tool:trim', id: job.id, input_path: inputFile, trim_start: trimStart, trim_end: trimEnd });
    return job.id;
  }, [createJob, listenForJob, pythonSend]);

  // ── Burn Subtitles ────────────────────────────────────────────────────────
  const startBurnSubsJob = useCallback((
    inputFile: string,
    audioStreamIndex: number,
    subtitleSource: { type: 'internal'; index: number } | { type: 'external'; path: string },
  ) => {
    const subDesc = subtitleSource.type === 'external'
      ? `legenda: ${basename(subtitleSource.path)}`
      : `legenda interna #${subtitleSource.index}`;

    const job = createJob(
      'burn_subs',
      'Burn Subtitles',
      `${basename(inputFile)} — áudio #${audioStreamIndex}, ${subDesc}`,
    );
    setToolJobs(prev => [job, ...prev]);
    listenForJob(job.id);
    pythonSend({
      cmd: 'tool:burn_subs',
      id: job.id,
      input_path: inputFile,
      audio_stream_index: audioStreamIndex,
      subtitle_source: subtitleSource,
    });
    return job.id;
  }, [createJob, listenForJob, pythonSend]);

  // ── Hardsub Remove ───────────────────────────────────────────────────────
  const startHardsubRemoveJob = useCallback((
    inputFile: string,
    options: HardsubRunOptions,
  ) => {
    const modeLabel = options.inpaintMode;
    const ocrLabel = options.extractSrt ? ', +OCR' : '';
    const job = createJob(
      'hardsub_remove',
      'Remove Hardsub',
      `${basename(inputFile)} — ${modeLabel}, ${options.chunkMinutes}min chunks${ocrLabel}`,
    );
    setToolJobs(prev => [job, ...prev]);
    listenForJob(job.id);
    pythonSend({
      cmd: 'tool:hardsub_run',
      id: job.id,
      input_path: inputFile,
      sub_area: options.subArea,
      inpaint_mode: options.inpaintMode,
      chunk_minutes: options.chunkMinutes,
      extract_srt: options.extractSrt ?? false,
      srt_language: options.srtLanguage ?? 'pt',
      output_path: options.outputPath ?? null,
    });
    return job.id;
  }, [createJob, listenForJob, pythonSend]);

  // ── Management ───────────────────────────────────────────────────────────
  const removeToolJob = useCallback((id: string) => {
    setToolJobs(prev => prev.filter(j => j.id !== id));
  }, []);

  const clearCompletedToolJobs = useCallback(() => {
    setToolJobs(prev => prev.filter(j => j.status === 'running'));
  }, []);

  return { toolJobs, startTrimJob, startBurnSubsJob, startHardsubRemoveJob, removeToolJob, clearCompletedToolJobs };
}
