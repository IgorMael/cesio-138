export interface ElectronAPI {
  python: {
    send: (command: Record<string, unknown>) => Promise<void>;
    onEvent: (callback: (data: Record<string, unknown>) => void) => () => void;
    onStatus: (callback: (status: string) => void) => () => void;
  };
  window: {
    minimize: () => Promise<void>;
    maximize: () => Promise<void>;
    close: () => Promise<void>;
    isMaximized: () => Promise<boolean>;
  };
  cookies: {
    get: (partition: string, url: string) => Promise<CookieData[]>;
    getGLBID: (partition: string) => Promise<string | null>;
    getAll: (partition: string) => Promise<Array<{ name: string; domain: string; value: string }>>;
  };
  shell: {
    openPath: (filePath: string) => Promise<void>;
  };
  dialog: {
    chooseDir: () => Promise<string | null>;
  };
  app: {
    getDownloadsPath: () => Promise<string>;
  };
}

export interface CookieData {
  name: string;
  value: string;
  domain: string;
  path: string;
}

export interface VideoMetadata {
  title?: string | null;
  show_name?: string | null;
  season_number?: string | null;
  episode_number?: string | null;
  episode_title?: string | null;
  duration?: string | null;
  description?: string | null;
  year?: string | null;
  genres?: string | null;
}

export interface Download {
  id: string;
  url: string;
  title: string;
  status: 'queued' | 'fetching_info' | 'drm_keys' | 'downloading' | 'muxing' | 'done' | 'error';
  progress: number;
  error?: string;
  outputPath?: string;
  logs: string[];
  startedAt: number;
  completedAt?: number;
  metadata?: VideoMetadata;
}

export interface AppSettings {
  outputDir: string;
  outputFormat: 'mp4' | 'mkv';
  includeSubs: boolean;
  multiThread: boolean;
  manualToken: string;
}

declare global {
  interface Window {
    electronAPI: ElectronAPI;
  }
}
