import { useState } from 'react'
import { usePython } from './hooks/usePython'
import { useDownloads } from './hooks/useDownloads'
import { useCookies } from './hooks/useCookies'
import { TitleBar } from './components/TitleBar'
import { Sidebar } from './components/Sidebar'
import { BrowserPanel } from './components/BrowserPanel'
import { DownloadPanel } from './components/DownloadPanel'
import { SettingsPanel } from './components/SettingsPanel'
import type { AppSettings, VideoMetadata } from './types'

type View = 'browse' | 'downloads' | 'settings';

const DEFAULT_SETTINGS: AppSettings = {
  outputDir: '',
  outputFormat: 'mp4',
  includeSubs: true,
  multiThread: true,
  manualToken: '',
};

export default function App() {
  const [activeView, setActiveView] = useState<View>('browse');
  const [showDownloads, setShowDownloads] = useState(false);
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);

  const { send: pythonSend, subscribe: pythonSubscribe } = usePython();
  const { downloads, startDownload, removeDownload, clearCompleted } = useDownloads(pythonSend, pythonSubscribe);
  const { glbid, isLoggedIn, partition, refreshCookies } = useCookies();

  const handleDownload = (url: string, metadata?: VideoMetadata) => {
    const token = settings.manualToken || glbid || '';
    if (!token) return;
    startDownload(url, token, {
      outputDir: settings.outputDir,
      outputFormat: settings.outputFormat,
    }, metadata);
    setShowDownloads(true);
  };

  const activeDownloads = downloads.filter(
    (d) => d.status !== 'done' && d.status !== 'error'
  ).length;

  return (
    <div className="h-screen flex flex-col bg-surface overflow-hidden">
      <TitleBar />

      <div className="flex flex-1 overflow-hidden">
        <Sidebar
          activeView={activeView}
          onViewChange={setActiveView}
          isLoggedIn={isLoggedIn}
          activeDownloads={activeDownloads}
          onToggleDownloads={() => setShowDownloads(!showDownloads)}
        />

        <main className="flex-1 flex overflow-hidden">
          {/* BrowserPanel always mounted — hidden via CSS to preserve webview state */}
          <div className={`flex-1 flex ${activeView === 'browse' ? '' : 'hidden'}`}>
            <BrowserPanel
              partition={partition}
              onDownload={handleDownload}
              hasToken={!!(settings.manualToken || glbid)}
              onNavigate={refreshCookies}
            />
          </div>

          {activeView === 'settings' && (
            <SettingsPanel settings={settings} onSettingsChange={setSettings} />
          )}

          {activeView === 'downloads' && (
            <DownloadPanel
              downloads={downloads}
              onClearCompleted={clearCompleted}
              onRemove={removeDownload}
              expanded={true}
            />
          )}
        </main>

        {showDownloads && activeView === 'browse' && (
          <DownloadPanel
            downloads={downloads}
            onClearCompleted={clearCompleted}
            onRemove={removeDownload}
            expanded={showDownloads}
            onClose={() => setShowDownloads(false)}
          />
        )}
      </div>
    </div>
  );
}
