import { useCallback, useEffect, useRef, useState } from 'react';
import { debug } from '../debug';
import type { VideoMetadata } from '../types';

interface BrowserPanelProps {
  partition: string;
  onDownload: (url: string, metadata?: VideoMetadata) => void;
  hasToken: boolean;
  onNavigate?: () => void;
}

const GLOBOPLAY_HOME = 'https://globoplay.globo.com';
const VIDEO_URL_RE = /globoplay\.globo\.com\/v\/(\d+)/;

export function BrowserPanel({ partition, onDownload, hasToken, onNavigate }: BrowserPanelProps) {
  const webviewRef = useRef<HTMLWebViewElement>(null);
  const [inputUrl, setInputUrl] = useState(GLOBOPLAY_HOME);
  const [canGoBack, setCanGoBack] = useState(false);
  const [canGoForward, setCanGoForward] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [detectedVideoUrl, setDetectedVideoUrl] = useState<string | null>(null);

  useEffect(() => {
    const wv = webviewRef.current;
    if (!wv) return;

    const onNavStart = () => setIsLoading(true);
    const onNavDone = () => {
      setIsLoading(false);
      try {
        setCanGoBack(wv.canGoBack());
        setCanGoForward(wv.canGoForward());
      } catch {
        // webview not ready
      }
      // Check cookies after every page load (catches already-logged-in and post-login)
      onNavigate?.();
    };
    const onUrlChange = (e: { url: string }) => {
      setInputUrl(e.url);
      const match = VIDEO_URL_RE.exec(e.url);
      if (match) {
        debug.log('browser', `Video detected: ${e.url}`);
      }
      setDetectedVideoUrl(match ? e.url : null);
    };

    wv.addEventListener('did-start-loading', onNavStart);
    wv.addEventListener('did-stop-loading', onNavDone);
    wv.addEventListener('did-navigate', onUrlChange as unknown as EventListener);
    wv.addEventListener('did-navigate-in-page', onUrlChange as unknown as EventListener);

    return () => {
      wv.removeEventListener('did-start-loading', onNavStart);
      wv.removeEventListener('did-stop-loading', onNavDone);
      wv.removeEventListener('did-navigate', onUrlChange as unknown as EventListener);
      wv.removeEventListener('did-navigate-in-page', onUrlChange as unknown as EventListener);
    };
  }, []);

  const goBack = useCallback(() => {
    webviewRef.current?.goBack();
  }, []);

  const goForward = useCallback(() => {
    webviewRef.current?.goForward();
  }, []);

  const reload = useCallback(() => {
    webviewRef.current?.reload();
  }, []);

  const navigateTo = useCallback((url: string) => {
    let finalUrl = url;
    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      finalUrl = 'https://' + url;
    }
    webviewRef.current?.loadURL(finalUrl);
  }, []);

  const scrapeMetadata = useCallback(async (): Promise<VideoMetadata | undefined> => {
    const wv = webviewRef.current as HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> };
    if (!wv?.executeJavaScript) return undefined;
    try {
      const result = await wv.executeJavaScript(`
        (function() {
          var s = document.querySelector('section[aria-labelledby="video-info-title"]');
          if (!s) return null;
          var headline = (s.querySelector('.video-info__title-headline') || {}).textContent || '';
          var subtitle = (s.querySelector('.video-info__headline') || {}).textContent || '';
          var duration = (s.querySelector('.video-info__duration') || {}).textContent || '';
          var year = (s.querySelector('.video-info__release-year') || {}).textContent || '';
          var desc = (s.querySelector('.video-info__description') || {}).textContent || '';
          var genres = (s.querySelector('.video-info__genres span') || {}).textContent || '';
          return { headline: headline.trim(), subtitle: subtitle.trim(), duration: duration.trim(), year: year.trim(), description: desc.trim(), genres: genres.trim() };
        })()
      `);
      if (!result || typeof result !== 'object') return undefined;
      const r = result as Record<string, string>;
      debug.log('browser', 'Scraped metadata from webview:', r);

      // Parse "Capítulo de 25/03/2026" or "T1 E5 - Title" patterns from subtitle
      const meta: VideoMetadata = {
        show_name: r.headline || null,
        episode_title: r.subtitle || null,
        duration: r.duration || null,
        year: r.year || null,
        description: r.description || null,
        genres: r.genres || null,
      };

      // Try to extract season/episode from subtitle like "T1 E5" or "Temporada 1, Ep 5"
      const seMatch = r.subtitle?.match(/T(\d+)\s*E(\d+)/i)
        || r.subtitle?.match(/Temporada\s*(\d+).*?Ep(?:is[oó]dio)?\s*(\d+)/i);
      if (seMatch) {
        meta.season_number = seMatch[1];
        meta.episode_number = seMatch[2];
      }

      return meta;
    } catch (e) {
      debug.log('browser', 'Failed to scrape metadata:', e);
      return undefined;
    }
  }, []);

  const handleDownloadClick = async () => {
    if (detectedVideoUrl) {
      const metadata = await scrapeMetadata();
      onDownload(detectedVideoUrl, metadata);
    }
  };

  return (
    <div className="flex-1 flex flex-col bg-surface overflow-hidden">
      {/* Navigation Bar */}
      <div className="flex items-center gap-2 px-3 py-2 bg-surface-100 border-b border-surface-200">
        {/* Nav buttons */}
        <button
          onClick={goBack}
          disabled={!canGoBack}
          className="w-7 h-7 flex items-center justify-center rounded hover:bg-surface-200 disabled:opacity-30 transition-colors"
          title="Back"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="15 18 9 12 15 6" />
          </svg>
        </button>
        <button
          onClick={goForward}
          disabled={!canGoForward}
          className="w-7 h-7 flex items-center justify-center rounded hover:bg-surface-200 disabled:opacity-30 transition-colors"
          title="Forward"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="9 18 15 12 9 6" />
          </svg>
        </button>
        <button
          onClick={reload}
          className="w-7 h-7 flex items-center justify-center rounded hover:bg-surface-200 transition-colors"
          title="Reload"
        >
          {isLoading ? (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="23 4 23 10 17 10" />
              <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
            </svg>
          )}
        </button>

        {/* URL bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            navigateTo(inputUrl);
          }}
          className="flex-1"
        >
          <input
            type="text"
            value={inputUrl}
            onChange={(e) => setInputUrl(e.target.value)}
            className="w-full h-7 px-3 rounded bg-surface-200 text-text-primary text-xs outline-none focus:ring-1 focus:ring-accent/50 placeholder-text-muted"
            placeholder="Enter URL..."
          />
        </form>
      </div>

      {/* Loading bar */}
      {isLoading && (
        <div className="h-0.5 bg-surface-200 overflow-hidden">
          <div className="h-full w-1/4 bg-accent progress-indeterminate" />
        </div>
      )}

      {/* Browser */}
      <div className="flex-1 relative">
        <webview
          ref={webviewRef}
          src={GLOBOPLAY_HOME}
          partition={partition}
          useragent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
          style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%' }}
          allowpopups="true"
        />

        {/* Download overlay */}
        {detectedVideoUrl && (
          <div className="absolute bottom-6 right-6 panel-slide">
            <button
              onClick={handleDownloadClick}
              disabled={!hasToken}
              className={`flex items-center gap-2 px-5 py-3 rounded-xl shadow-2xl font-medium text-sm transition-all duration-200 ${
                hasToken
                  ? 'bg-accent text-surface hover:bg-accent-hover hover:scale-105 active:scale-95'
                  : 'bg-surface-300 text-text-muted cursor-not-allowed'
              }`}
              title={hasToken ? 'Download this video' : 'Login to Globoplay first'}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" y1="15" x2="12" y2="3" />
              </svg>
              {hasToken ? 'Download' : 'Login first'}
            </button>
            {!hasToken && (
              <p className="text-xs text-text-muted mt-2 text-center">
                Login in the browser or add token in Settings
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
