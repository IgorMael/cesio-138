import { app, BrowserWindow, dialog, ipcMain, net, session, shell } from 'electron';
import * as path from 'path';
import * as fs from 'fs';
import { fileURLToPath } from 'url';
import { PythonBridge } from './python-bridge.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

let mainWindow: BrowserWindow | null = null;
let pythonBridge: PythonBridge | null = null;
let filmiccaToken: string | null = null;

const isDev = !app.isPackaged;

// ─── Settings Persistence ────────────────────────────────────────────────────

const SETTINGS_DEFAULTS = {
  outputDir: '',
  outputFormat: 'mp4',
  includeSubs: true,
  multiThread: true,
  manualToken: '',
  lastProvider: 'globoplay',
};

function getSettingsPath(): string {
  return path.join(app.getPath('userData'), 'settings.json');
}

function loadSettings(): Record<string, unknown> {
  try {
    const data = fs.readFileSync(getSettingsPath(), 'utf-8');
    return { ...SETTINGS_DEFAULTS, ...JSON.parse(data) };
  } catch {
    return { ...SETTINGS_DEFAULTS };
  }
}

function saveSettings(settings: Record<string, unknown>): void {
  const settingsPath = getSettingsPath();
  fs.mkdirSync(path.dirname(settingsPath), { recursive: true });
  fs.writeFileSync(settingsPath, JSON.stringify(settings, null, 2));
}

function getDataDir(): string {
  return app.getPath('userData');
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1000,
    minHeight: 700,
    frame: false,
    backgroundColor: '#121212',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: true,
    },
  });

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173');
  } else {
    mainWindow.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));

    // Block DevTools in production to hinder code inspection
    mainWindow.webContents.on('devtools-opened', () => {
      mainWindow?.webContents.closeDevTools();
    });
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

// ─── Python Bridge ───────────────────────────────────────────────────────────

function getProjectRoot(): string {
  if (app.isPackaged) {
    // In production: resources are at process.resourcesPath/app-data/
    return path.join(process.resourcesPath, 'app-data');
  }
  // In dev: __dirname is frontend/dist-electron, go up twice to workspace root
  return path.resolve(__dirname, '..', '..');
}

function startPythonBridge() {
  const projectRoot = getProjectRoot();
  const dataDir = getDataDir();
  pythonBridge = new PythonBridge(projectRoot, dataDir);

  pythonBridge.on('event', (data: Record<string, unknown>) => {
    mainWindow?.webContents.send('python:event', data);
  });

  pythonBridge.on('error', (err: string) => {
    mainWindow?.webContents.send('python:event', { event: 'error', message: err });
  });

  pythonBridge.on('status', (status: string) => {
    mainWindow?.webContents.send('python:status', status);
  });

  pythonBridge.start();
}

// ─── IPC Handlers ────────────────────────────────────────────────────────────

ipcMain.handle('python:send', (_event, command: Record<string, unknown>) => {
  pythonBridge?.send(command);
});

ipcMain.handle('window:minimize', () => mainWindow?.minimize());
ipcMain.handle('window:maximize', () => {
  if (mainWindow?.isMaximized()) {
    mainWindow.unmaximize();
  } else {
    mainWindow?.maximize();
  }
});
ipcMain.handle('window:close', () => mainWindow?.close());
ipcMain.handle('window:isMaximized', () => mainWindow?.isMaximized());

// Get cookies from a webview's session
ipcMain.handle('cookies:get', async (_event, partitionName: string, url: string) => {
  try {
    const ses = session.fromPartition(partitionName);
    const cookies = await ses.cookies.get({ url });
    return cookies;
  } catch {
    return [];
  }
});

// Get specific GLBID cookie
ipcMain.handle('cookies:getGLBID', async (_event, partitionName: string) => {
  try {
    const ses = session.fromPartition(partitionName);

    // Try multiple domain patterns — Globo sets GLBID on different domains
    const urls = [
      'https://globoplay.globo.com',
      'https://login.globo.com',
      'https://globo.com',
    ];

    for (const url of urls) {
      const cookies = await ses.cookies.get({ url, name: 'GLBID' });
      if (cookies.length > 0) return cookies[0].value;
    }

    // Fallback: search ALL cookies in the partition for GLBID
    const allCookies = await ses.cookies.get({});
    const glbid = allCookies.find((c) => c.name === 'GLBID');
    if (glbid) return glbid.value;

    return null;
  } catch {
    return null;
  }
});

// Get auth token for a specific provider
ipcMain.handle('cookies:getProviderToken', async (_event, partitionName: string, provider: string) => {
  try {
    const ses = session.fromPartition(partitionName);

    if (provider === 'globoplay') {
      const urls = [
        'https://globoplay.globo.com',
        'https://login.globo.com',
        'https://globo.com',
      ];
      for (const url of urls) {
        const cookies = await ses.cookies.get({ url, name: 'GLBID' });
        if (cookies.length > 0) return cookies[0].value;
      }
      const allCookies = await ses.cookies.get({});
      const glbid = allCookies.find((c) => c.name === 'GLBID');
      if (glbid) return glbid.value;
    }

    if (provider === 'mubi') {
      // Mubi uses 'lt' (login token) cookie for API auth
      const urls = ['https://mubi.com', 'https://api.mubi.com'];
      for (const url of urls) {
        const cookies = await ses.cookies.get({ url, name: 'lt' });
        if (cookies.length > 0) return cookies[0].value;
      }
      // Fallback: search all cookies
      const allCookies = await ses.cookies.get({});
      const lt = allCookies.find((c) => c.name === 'lt');
      if (lt) return lt.value;
    }

    if (provider === 'filmicca') {
      // Filmicca uses JWT from Magine API, captured via webRequest interception
      return filmiccaToken;
    }

    if (provider === 'looke') {
      // Looke uses cookie-based auth: .AspNetCore.Cookies + _X_LOOKE
      const urls = ['https://looke.com.br'];
      for (const url of urls) {
        const aspCookies = await ses.cookies.get({ url, name: '.AspNetCore.Cookies' });
        if (aspCookies.length > 0) return aspCookies[0].value;
      }
      // Fallback: search all cookies
      const allCookies = await ses.cookies.get({});
      const aspCookie = allCookies.find((c) => c.name === '.AspNetCore.Cookies' && c.domain?.includes('looke'));
      if (aspCookie) return aspCookie.value;
    }

    if (provider === 'spcine') {
      // Spcine needs all cookies for the domain (session, tid, device_id, etc.)
      const urls = ['https://www.spcineplay.com.br', 'https://spcineplay.com.br'];
      for (const url of urls) {
        const cookies = await ses.cookies.get({ url });
        if (cookies.length > 0) {
          return cookies.map((c) => `${c.name}=${c.value}`).join('; ');
        }
      }
      // Fallback: search all cookies for the domain
      const allCookies = await ses.cookies.get({});
      const spcineCookies = allCookies.filter((c) => c.domain?.includes('spcineplay'));
      if (spcineCookies.length > 0) {
        return spcineCookies.map((c) => `${c.name}=${c.value}`).join('; ');
      }
    }

    if (provider === 'criterionchannel') {
      // Criterion Channel uses _session cookie
      const urls = ['https://www.criterionchannel.com', 'criterionchannel.com'];
      for (const url of urls) {
        const cookies = await ses.cookies.get({ url, name: '_session' });
        if (cookies.length > 0) return cookies[0].value;
      }
      const allCookies = await ses.cookies.get({});
      const sess = allCookies.find(
        (c) => c.name === '_session' && c.domain?.includes('criterionchannel'),
      );
      if (sess) return sess.value;
    }

    return null;
  } catch {
    return null;
  }
});

// Debug: list all cookies in a partition
ipcMain.handle('cookies:getAll', async (_event, partitionName: string) => {
  try {
    const ses = session.fromPartition(partitionName);
    const cookies = await ses.cookies.get({});
    return cookies.map((c) => ({ name: c.name, domain: c.domain, value: c.value.substring(0, 20) + '...' }));
  } catch {
    return [];
  }
});

// Get a specific cookie value by name and URL
ipcMain.handle('cookies:getCookieValue', async (_event, partitionName: string, url: string, name: string) => {
  try {
    const ses = session.fromPartition(partitionName);
    const cookies = await ses.cookies.get({ url, name });
    if (cookies.length > 0) return cookies[0].value;
    // Fallback: search all cookies by name
    const allCookies = await ses.cookies.get({});
    const found = allCookies.find((c) => c.name === name);
    return found ? found.value : null;
  } catch {
    return null;
  }
});

ipcMain.handle('shell:openPath', async (_event, filePath: string) => {
  try {
    shell.showItemInFolder(filePath);
  } catch {
    // Fallback: open the parent directory
    const dir = path.dirname(filePath);
    shell.openPath(dir);
  }
});

ipcMain.handle('dialog:chooseDir', async () => {
  if (!mainWindow) return null;
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openDirectory', 'createDirectory'],
    title: 'Choose download folder',
  });
  if (result.canceled || result.filePaths.length === 0) return null;
  return result.filePaths[0];
});

ipcMain.handle('dialog:chooseFile', async (_event, filters?: Array<{ name: string; extensions: string[] }>) => {
  if (!mainWindow) return null;
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openFile'],
    title: 'Choose file',
    filters: filters ?? [{ name: 'All files', extensions: ['*'] }],
  });
  if (result.canceled || result.filePaths.length === 0) return null;
  return result.filePaths[0];
});

ipcMain.handle('app:getDownloadsPath', () => {
  return app.getPath('downloads');
});

ipcMain.handle('settings:load', () => loadSettings());
ipcMain.handle('settings:save', (_event, settings: Record<string, unknown>) => {
  saveSettings(settings);
});

// ─── Download History Persistence ───────────────────────────────────────────

function getDownloadHistoryPath(): string {
  return path.join(app.getPath('userData'), 'download-history.json');
}

ipcMain.handle('downloads:load', (): unknown[] => {
  try {
    const raw = fs.readFileSync(getDownloadHistoryPath(), 'utf-8');
    return JSON.parse(raw);
  } catch {
    return [];
  }
});

ipcMain.handle('downloads:save', (_event, downloads: unknown[]) => {
  try {
    fs.writeFileSync(getDownloadHistoryPath(), JSON.stringify(downloads), 'utf-8');
  } catch {
    // Ignore write errors
  }
});

// ─── Device WVD Management ───────────────────────────────────────────────────

function getWvdPath(): string {
  return path.join(getDataDir(), 'device.wvd');
}

ipcMain.handle('wvd:check', () => {
  const wvdPath = getWvdPath();
  return fs.existsSync(wvdPath);
});

ipcMain.handle('wvd:import', async () => {
  if (!mainWindow) return { success: false, error: 'No window' };
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openFile'],
    title: 'Select device.wvd file',
    filters: [{ name: 'Widevine Device', extensions: ['wvd'] }],
  });
  if (result.canceled || result.filePaths.length === 0) {
    return { success: false, error: 'Cancelled' };
  }
  const sourcePath = result.filePaths[0];
  const destPath = getWvdPath();
  try {
    // Ensure parent directory exists
    const destDir = path.dirname(destPath);
    if (!fs.existsSync(destDir)) {
      fs.mkdirSync(destDir, { recursive: true });
    }
    fs.copyFileSync(sourcePath, destPath);
    return { success: true };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return { success: false, error: message };
  }
});

ipcMain.handle('wvd:remove', () => {
  const wvdPath = getWvdPath();
  try {
    if (fs.existsSync(wvdPath)) {
      fs.unlinkSync(wvdPath);
    }
    return { success: true };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return { success: false, error: message };
  }
});

ipcMain.handle('cover:download', async (_event, url: string, outputDir: string, filename: string) => {
  try {
    const response = await net.fetch(url);
    if (!response.ok) {
      return { success: false, error: `HTTP ${response.status}` };
    }
    const buffer = Buffer.from(await response.arrayBuffer());
    fs.mkdirSync(outputDir, { recursive: true });
    const filePath = path.join(outputDir, filename);
    fs.writeFileSync(filePath, buffer);
    return { success: true, filePath };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return { success: false, error: message };
  }
});

// ─── Webview Session Setup ───────────────────────────────────────────────────

const CHROME_UA =
  'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36';

function setupWebviewSession() {
  const ses = session.fromPartition('persist:gdown');

  // Use a standard Chrome user-agent so sites don't block Electron
  ses.setUserAgent(CHROME_UA);

  // Allow common permission requests (geolocation, notifications, etc.)
  ses.setPermissionRequestHandler((_webContents, permission, callback) => {
    const allowed = ['media', 'fullscreen', 'pointerLock', 'clipboard-read', 'clipboard-sanitized-write'];
    callback(allowed.includes(permission));
  });

  // Intercept Filmicca/Magine API requests to capture the JWT auth token
  ses.webRequest.onBeforeSendHeaders(
    { urls: ['https://client-api.magine.com/*'] },
    (details, callback) => {
      const auth = details.requestHeaders['Authorization'] || details.requestHeaders['authorization'];
      if (auth && typeof auth === 'string' && auth.startsWith('Bearer ') && auth.length > 50) {
        filmiccaToken = auth.slice(7);
      }
      callback({ requestHeaders: details.requestHeaders });
    },
  );
}

// ─── App Lifecycle ───────────────────────────────────────────────────────────

app.whenReady().then(() => {
  setupWebviewSession();
  createWindow();
  startPythonBridge();
});

app.on('window-all-closed', () => {
  pythonBridge?.stop();
  app.quit();
});

app.on('activate', () => {
  if (mainWindow === null) {
    createWindow();
  }
});
