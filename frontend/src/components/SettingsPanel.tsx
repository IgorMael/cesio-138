import { useEffect, useState, useCallback } from 'react';
import type { AppSettings } from '../types';

interface SettingsPanelProps {
  settings: AppSettings;
  onSettingsChange: (settings: AppSettings) => void;
}

export function SettingsPanel({ settings, onSettingsChange }: SettingsPanelProps) {
  const update = <K extends keyof AppSettings>(key: K, value: AppSettings[K]) => {
    onSettingsChange({ ...settings, [key]: value });
  };

  const [wvdLoaded, setWvdLoaded] = useState<boolean | null>(null);
  const [wvdBusy, setWvdBusy] = useState(false);

  const checkWvd = useCallback(async () => {
    const loaded = await window.electronAPI?.wvd.check();
    setWvdLoaded(loaded ?? false);
  }, []);

  useEffect(() => {
    checkWvd();
  }, [checkWvd]);

  // Set default output dir to system Downloads if empty
  useEffect(() => {
    if (!settings.outputDir) {
      window.electronAPI?.app.getDownloadsPath().then((p) => {
        if (p) update('outputDir', p);
      });
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const chooseDir = async () => {
    const dir = await window.electronAPI?.dialog.chooseDir();
    if (dir) update('outputDir', dir);
  };

  const importWvd = async () => {
    setWvdBusy(true);
    try {
      const result = await window.electronAPI?.wvd.import();
      if (result?.success) {
        setWvdLoaded(true);
      }
    } finally {
      setWvdBusy(false);
    }
  };

  const removeWvd = async () => {
    setWvdBusy(true);
    try {
      const result = await window.electronAPI?.wvd.remove();
      if (result?.success) {
        setWvdLoaded(false);
      }
    } finally {
      setWvdBusy(false);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="max-w-lg mx-auto py-8 px-6 space-y-8">
        <h1 className="text-lg font-semibold text-text-primary">Settings</h1>

        {/* Authentication */}
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-text-primary">Authentication</h2>
          <p className="text-xs text-text-muted">
            Login through the embedded browser for automatic cookie capture, or paste a token manually below.
            For Globoplay, use your GLBID cookie. For Mubi, use your login token.
          </p>
          <div>
            <label className="block text-xs text-text-secondary mb-1">
              Manual Token (fallback)
            </label>
            <input
              type="text"
              value={settings.manualToken}
              onChange={(e) => update('manualToken', e.target.value)}
              placeholder="Paste GLBID or Mubi token here..."
              className="w-full h-9 px-3 rounded-lg bg-surface-200 text-text-primary text-sm outline-none focus:ring-1 focus:ring-accent/50 placeholder-text-muted border border-surface-300"
            />
          </div>
        </section>

        {/* Widevine CDM */}
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-text-primary">Widevine CDM</h2>
          <p className="text-xs text-text-muted">
            A <code className="text-text-secondary">device.wvd</code> file is required to decrypt DRM-protected content.
            Import your file below — it will be stored within the app data.
          </p>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <div
                className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${
                  wvdLoaded === null
                    ? 'bg-surface-300 animate-pulse'
                    : wvdLoaded
                      ? 'bg-green-500'
                      : 'bg-red-500'
                }`}
              />
              <span className="text-sm text-text-secondary truncate">
                {wvdLoaded === null
                  ? 'Checking...'
                  : wvdLoaded
                    ? 'device.wvd loaded'
                    : 'device.wvd not found'}
              </span>
            </div>
            <div className="flex gap-2 flex-shrink-0">
              <button
                onClick={importWvd}
                disabled={wvdBusy}
                className="h-8 px-3 rounded-lg bg-accent/15 text-accent text-xs font-medium border border-accent/30 hover:bg-accent/25 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {wvdBusy ? 'Importing...' : wvdLoaded ? 'Replace' : 'Import'}
              </button>
              {wvdLoaded && (
                <button
                  onClick={removeWvd}
                  disabled={wvdBusy}
                  className="h-8 px-3 rounded-lg bg-red-500/10 text-red-400 text-xs font-medium border border-red-500/20 hover:bg-red-500/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Remove
                </button>
              )}
            </div>
          </div>
        </section>

        {/* Output */}
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-text-primary">Output</h2>
          <div>
            <label className="block text-xs text-text-secondary mb-1">
              Output Directory
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={settings.outputDir}
                onChange={(e) => update('outputDir', e.target.value)}
                placeholder="Default: ~/Downloads"
                className="flex-1 h-9 px-3 rounded-lg bg-surface-200 text-text-primary text-sm outline-none focus:ring-1 focus:ring-accent/50 placeholder-text-muted border border-surface-300"
              />
              <button
                onClick={chooseDir}
                className="h-9 px-3 rounded-lg bg-surface-200 text-text-secondary text-sm border border-surface-300 hover:border-accent/50 hover:text-text-primary transition-all flex items-center gap-1.5"
                title="Browse..."
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
                </svg>
                Browse
              </button>
            </div>
          </div>
          <div>
            <label className="block text-xs text-text-secondary mb-1">
              Output Format
            </label>
            <div className="flex gap-2">
              <FormatButton
                label="MP4"
                active={settings.outputFormat === 'mp4'}
                onClick={() => update('outputFormat', 'mp4')}
              />
              <FormatButton
                label="MKV"
                active={settings.outputFormat === 'mkv'}
                onClick={() => update('outputFormat', 'mkv')}
              />
            </div>
          </div>
        </section>

        {/* Download Options */}
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-text-primary">Download Options</h2>
          <ToggleOption
            label="Include Subtitles"
            description="Download all available subtitle tracks"
            value={settings.includeSubs}
            onChange={(v) => update('includeSubs', v)}
          />
          <ToggleOption
            label="Multi-threaded Download"
            description="Use multiple connections for faster downloads"
            value={settings.multiThread}
            onChange={(v) => update('multiThread', v)}
          />
        </section>

        {/* About */}
        <section className="space-y-2 pt-4 border-t border-surface-200">
          <p className="text-xs text-text-muted">
            Cesio-138 v{__APP_VERSION__} — Streaming Video Downloader
          </p>
          <p className="text-xs text-text-muted">
            Supported: Globoplay, Mubi, Filmicca, Looke, Spcine Play, Criterion Channel
          </p>
          <p className="text-xs text-text-muted">
            Requires: N_m3u8DL-RE, mp4decrypt, ffmpeg
          </p>
        </section>
      </div>
    </div>
  );
}

function FormatButton({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-all duration-150 ${
        active
          ? 'bg-accent/15 text-accent border border-accent/30'
          : 'bg-surface-200 text-text-secondary border border-surface-300 hover:border-surface-400'
      }`}
    >
      {label}
    </button>
  );
}

function ToggleOption({
  label,
  description,
  value,
  onChange,
}: {
  label: string;
  description: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div
      className="flex items-center justify-between py-2 cursor-pointer"
      onClick={() => onChange(!value)}
    >
      <div>
        <p className="text-sm text-text-primary">{label}</p>
        <p className="text-xs text-text-muted">{description}</p>
      </div>
      <div
        className={`w-10 h-5 rounded-full transition-colors duration-200 relative ${
          value ? 'bg-accent' : 'bg-surface-300'
        }`}
      >
        <div
          className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform duration-200 ${
            value ? 'translate-x-5' : 'translate-x-0.5'
          }`}
        />
      </div>
    </div>
  );
}
