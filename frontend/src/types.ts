export type ProviderId = 'globoplay' | 'mubi' | 'filmicca' | 'looke' | 'spcine' | 'criterionchannel';

export interface ProviderConfig {
  id: ProviderId;
  name: string;
  homeUrl: string;
  faviconUrl: string;
  videoUrlRegex: RegExp;
}

export const PROVIDERS: Record<ProviderId, ProviderConfig> = {
  globoplay: {
    id: 'globoplay',
    name: 'Globoplay',
    homeUrl: 'https://globoplay.globo.com',
    faviconUrl: 'https://globoplay.globo.com/favicon.ico',
    videoUrlRegex: /globoplay\.globo\.com\/v\/(\d+)/,
  },
  mubi: {
    id: 'mubi',
    name: 'Mubi',
    homeUrl: 'https://mubi.com',
    faviconUrl: 'https://mubi.com/favicon.ico',
    videoUrlRegex: /mubi\.com\/(?:\w{2}\/)?films\/([^/?\s]+)/,
  },
  filmicca: {
    id: 'filmicca',
    name: 'Filmicca',
    homeUrl: 'https://assista.filmicca.com.br',
    faviconUrl: 'https://images.eu-west-1.prod.magine.com/i/filmicca/l/023b249d-4b5f-4b6e-a983-5f6a35ed9a4d.png',
    videoUrlRegex: /filmicca\.com\.br\/watch\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/,
  },
  looke: {
    id: 'looke',
    name: 'Looke',
    homeUrl: 'https://looke.com.br',
    faviconUrl: 'https://looke.com.br/content/images/icon_small.png',
    videoUrlRegex: /looke\.com\.br\/detalhes\/(\d+)/,
  },
  spcine: {
    id: 'spcine',
    name: 'Spcine Play',
    homeUrl: 'https://www.spcineplay.com.br',
    faviconUrl: 'https://d14z5zgripclfw.cloudfront.net/account351-i1342/favicon-1706622797.png',
    videoUrlRegex: /spcineplay\.com\.br\/videos\/(\d+)/,
  },
  criterionchannel: {
    id: 'criterionchannel',
    name: 'Criterion Channel',
    homeUrl: 'https://www.criterionchannel.com/browse',
    faviconUrl: 'https://www.criterionchannel.com/favicon.ico',
    videoUrlRegex: /criterionchannel\.com\/(?:[^/]+\/)?videos\/([^/?\s]+)/,
  },
};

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
    getProviderToken: (partition: string, provider: string) => Promise<string | null>;
    getAll: (partition: string) => Promise<Array<{ name: string; domain: string; value: string }>>;
    getCookieValue: (partition: string, url: string, name: string) => Promise<string | null>;
  };
  shell: {
    openPath: (filePath: string) => Promise<void>;
  };
  dialog: {
    chooseDir: () => Promise<string | null>;
    chooseFile: (filters?: Array<{ name: string; extensions: string[] }>) => Promise<string | null>;
  };
  app: {
    getDownloadsPath: () => Promise<string>;
  };
  settings: {
    load: () => Promise<AppSettings>;
    save: (settings: AppSettings) => Promise<void>;
  };
  downloads: {
    load: () => Promise<unknown[]>;
    save: (downloads: unknown[]) => Promise<void>;
  };
  wvd: {
    check: () => Promise<boolean>;
    import: () => Promise<{ success: boolean; error?: string }>;
    remove: () => Promise<{ success: boolean; error?: string }>;
  };
  cover: {
    download: (url: string, outputDir: string, filename: string) => Promise<{ success: boolean; filePath?: string; error?: string }>;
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
  cover_url?: string | null;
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
  lastProvider: ProviderId;
}

export type ToolId = 'trim' | 'burn_subs' | 'hardsub_remove';

export interface HardsubStatus {
  installed: boolean;
  vse_available: boolean;
  gpu_type: string;
  gpu_name: string;
  vsr_path?: string;
  vse_path?: string;
  venv_python?: string;
}

export interface HardsubRunOptions {
  subArea: [number, number, number, number]; // ymin, ymax, xmin, xmax (0-1 fractions)
  inpaintMode: string;
  chunkMinutes: number;
  extractSrt?: boolean;
  srtLanguage?: string;
  outputPath?: string;
}

export interface ToolJob {
  id: string;
  tool: ToolId;
  label: string;    // display name, e.g. "Trim Video"
  params: string;   // human-readable params summary
  status: 'running' | 'done' | 'error';
  progress: number; // 0-100
  logs: string[];
  outputPath?: string;
  error?: string;
  startedAt: number;
  completedAt?: number;
}

declare global {
  interface Window {
    electronAPI: ElectronAPI;
  }
}
