import { contextBridge, ipcRenderer } from 'electron';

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
    get: (partition: string, url: string) => Promise<unknown[]>;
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
    load: () => Promise<Record<string, unknown>>;
    save: (settings: Record<string, unknown>) => Promise<void>;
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

contextBridge.exposeInMainWorld('electronAPI', {
  python: {
    send: (command: Record<string, unknown>) => ipcRenderer.invoke('python:send', command),
    onEvent: (callback: (data: Record<string, unknown>) => void) => {
      const handler = (_event: unknown, data: Record<string, unknown>) => callback(data);
      ipcRenderer.on('python:event', handler);
      return () => ipcRenderer.removeListener('python:event', handler);
    },
    onStatus: (callback: (status: string) => void) => {
      const handler = (_event: unknown, status: string) => callback(status);
      ipcRenderer.on('python:status', handler);
      return () => ipcRenderer.removeListener('python:status', handler);
    },
  },
  window: {
    minimize: () => ipcRenderer.invoke('window:minimize'),
    maximize: () => ipcRenderer.invoke('window:maximize'),
    close: () => ipcRenderer.invoke('window:close'),
    isMaximized: () => ipcRenderer.invoke('window:isMaximized'),
  },
  cookies: {
    get: (partition: string, url: string) => ipcRenderer.invoke('cookies:get', partition, url),
    getGLBID: (partition: string) => ipcRenderer.invoke('cookies:getGLBID', partition),
    getProviderToken: (partition: string, provider: string) => ipcRenderer.invoke('cookies:getProviderToken', partition, provider),
    getAll: (partition: string) => ipcRenderer.invoke('cookies:getAll', partition),
    getCookieValue: (partition: string, url: string, name: string) => ipcRenderer.invoke('cookies:getCookieValue', partition, url, name),
  },
  shell: {
    openPath: (filePath: string) => ipcRenderer.invoke('shell:openPath', filePath),
  },
  dialog: {
    chooseDir: () => ipcRenderer.invoke('dialog:chooseDir'),
    chooseFile: (filters?: Array<{ name: string; extensions: string[] }>) => ipcRenderer.invoke('dialog:chooseFile', filters),
  },
  app: {
    getDownloadsPath: () => ipcRenderer.invoke('app:getDownloadsPath'),
  },
  settings: {
    load: () => ipcRenderer.invoke('settings:load'),
    save: (settings: Record<string, unknown>) => ipcRenderer.invoke('settings:save', settings),
  },
  downloads: {
    load: () => ipcRenderer.invoke('downloads:load'),
    save: (downloads: unknown[]) => ipcRenderer.invoke('downloads:save', downloads),
  },
  wvd: {
    check: () => ipcRenderer.invoke('wvd:check'),
    import: () => ipcRenderer.invoke('wvd:import'),
    remove: () => ipcRenderer.invoke('wvd:remove'),
  },
  cover: {
    download: (url: string, outputDir: string, filename: string) =>
      ipcRenderer.invoke('cover:download', url, outputDir, filename),
  },
} satisfies ElectronAPI);
