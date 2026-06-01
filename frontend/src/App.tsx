import { useState, useEffect, useCallback } from 'react'
import { usePython } from './hooks/usePython'
import { useDownloads } from './hooks/useDownloads'
import { useToolJobs } from './hooks/useToolJobs'
import { useCookies } from './hooks/useCookies'
import { TitleBar } from './components/TitleBar'
import { Sidebar } from './components/Sidebar'
import { BrowserPanel } from './components/BrowserPanel'
import { DownloadPanel } from './components/DownloadPanel'
import { SettingsPanel } from './components/SettingsPanel'
import { ToolsPanel } from './components/ToolsPanel'
import type { AppSettings, ProviderId, VideoMetadata } from './types'
import { PROVIDERS } from './types'

type View = 'browse' | 'downloads' | 'settings' | 'tools';

const DEFAULT_SETTINGS: AppSettings = {
  outputDir: '',
  outputFormat: 'mp4',
  includeSubs: true,
  multiThread: true,
  manualToken: '',
  lastProvider: 'globoplay',
};

export default function App() {
  const [activeView, setActiveView] = useState<View>('browse');
  const [activeProvider, setActiveProvider] = useState<ProviderId>('globoplay');

  // Persist provider selection
  const handleProviderChange = useCallback((provider: ProviderId) => {
    setActiveProvider(provider);
    setSettings(prev => {
      const updated = { ...prev, lastProvider: provider };
      window.electronAPI?.settings.save(updated);
      return updated;
    });
  }, []);
  const [showDownloads, setShowDownloads] = useState(false);
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);

  // Load persisted settings on mount
  useEffect(() => {
    window.electronAPI?.settings.load().then(async (saved) => {
      const merged = { ...DEFAULT_SETTINGS, ...(saved || {}) } as AppSettings;
      if (!merged.outputDir) {
        const downloadsPath = await window.electronAPI?.app.getDownloadsPath();
        if (downloadsPath) merged.outputDir = downloadsPath;
      }
      setSettings(merged);
      if (merged.lastProvider) setActiveProvider(merged.lastProvider);
    });
  }, []);

  // Save settings on change
  const handleSettingsChange = useCallback((newSettings: AppSettings) => {
    setSettings(newSettings);
    window.electronAPI?.settings.save(newSettings);
  }, []);

  const { send: pythonSend, subscribe: pythonSubscribe } = usePython();
  const { downloads, startDownload, removeDownload, clearCompleted } = useDownloads(pythonSend, pythonSubscribe);
  const { toolJobs, startTrimJob, startBurnSubsJob, startHardsubRemoveJob, removeToolJob, clearCompletedToolJobs } = useToolJobs(pythonSend, pythonSubscribe);
  const { glbid, partition, refreshCookies, getTokenForProvider, isProviderLoggedIn } = useCookies();

  const handleDownload = async (url: string, metadata?: VideoMetadata) => {
    // Detect which provider owns this URL
    let provider: ProviderId = activeProvider;
    for (const p of Object.values(PROVIDERS)) {
      if (p.videoUrlRegex.test(url)) {
        provider = p.id;
        break;
      }
    }

    const token = settings.manualToken || getTokenForProvider(provider) || glbid || '';
    if (!token) return;

    // Build extra params for provider-specific cookies
    const extra: Record<string, string> = {};
    if (provider === 'looke') {
      const lookeCookie = await window.electronAPI?.cookies.getCookieValue(
        partition, 'https://looke.com.br', '_X_LOOKE'
      );
      if (lookeCookie) extra.looke_cookie = lookeCookie;
      const dvCookie = await window.electronAPI?.cookies.getCookieValue(
        partition, 'https://looke.com.br', 'dv'
      );
      if (dvCookie) extra.dv_cookie = dvCookie;
    }

    startDownload(url, token, {
      outputDir: settings.outputDir,
      outputFormat: settings.outputFormat,
      includeSubs: settings.includeSubs,
      multiThread: settings.multiThread,
    }, metadata, extra);
    setShowDownloads(true);
  };

  const activeDownloads = downloads.filter(
    (d) => d.status !== 'done' && d.status !== 'error'
  ).length;
  const activeToolJobs = toolJobs.filter((j) => j.status === 'running').length;

  const hasToken = !!(settings.manualToken || getTokenForProvider(activeProvider) || glbid);

  return (
    <div className="h-screen flex flex-col bg-surface overflow-hidden">
      <TitleBar />

      <div className="flex flex-1 overflow-hidden">
        <Sidebar
          activeView={activeView}
          onViewChange={setActiveView}
          activeProvider={activeProvider}
          onProviderChange={handleProviderChange}
          isProviderLoggedIn={isProviderLoggedIn}
          activeDownloads={activeDownloads + activeToolJobs}
          onToggleDownloads={() => setShowDownloads(!showDownloads)}
        />

        <main className="flex-1 flex overflow-hidden">
          {/* BrowserPanel always mounted — hidden via CSS to preserve webview state */}
          <div className={`flex-1 flex ${activeView === 'browse' ? '' : 'hidden'}`}>
            <BrowserPanel
              partition={partition}
              activeProvider={activeProvider}
              onDownload={handleDownload}
              hasToken={hasToken}
              onNavigate={refreshCookies}
            />
          </div>

          {activeView === 'settings' && (
            <SettingsPanel settings={settings} onSettingsChange={handleSettingsChange} />
          )}

          {activeView === 'tools' && (
            <ToolsPanel
              onStartTrim={(f, s, e) => { startTrimJob(f, s, e); setShowDownloads(true); }}
              onStartBurnSubs={(f, a, sub) => { startBurnSubsJob(f, a, sub); setShowDownloads(true); }}
              onStartHardsubRemove={(f, opts) => { startHardsubRemoveJob(f, opts); setShowDownloads(true); }}
            />
          )}

          {activeView === 'downloads' && (
            <DownloadPanel
              downloads={downloads}
              toolJobs={toolJobs}
              onClearCompleted={clearCompleted}
              onClearCompletedToolJobs={clearCompletedToolJobs}
              onRemove={removeDownload}
              onRemoveToolJob={removeToolJob}
              expanded={true}
            />
          )}
        </main>

        {showDownloads && (activeView === 'browse' || activeView === 'tools') && (
          <DownloadPanel
            downloads={downloads}
            toolJobs={toolJobs}
            onClearCompleted={clearCompleted}
            onClearCompletedToolJobs={clearCompletedToolJobs}
            onRemove={removeDownload}
            onRemoveToolJob={removeToolJob}
            expanded={showDownloads}
            onClose={() => setShowDownloads(false)}
          />
        )}
      </div>
    </div>
  );
}
