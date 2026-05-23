import { useCallback, useEffect, useRef, useState } from 'react';
import { debug } from '../debug';
import type { ProviderId, VideoMetadata } from '../types';
import { PROVIDERS } from '../types';

interface BrowserPanelProps {
  partition: string;
  activeProvider: ProviderId;
  onDownload: (url: string, metadata?: VideoMetadata) => void;
  hasToken: boolean;
  onNavigate?: () => void;
}

// Metadata scraper for Globoplay pages
async function scrapeGloboplayMetadata(wv: HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> }): Promise<VideoMetadata | undefined> {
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
        var coverUrl = '';
        var ogImage = document.querySelector('meta[property="og:image"]');
        if (ogImage) coverUrl = ogImage.content || '';
        if (!coverUrl) {
          var posterImg = document.querySelector('.video-poster img, .player-poster img, img[class*="poster"]');
          if (posterImg) coverUrl = posterImg.src || '';
        }
        return { headline: headline.trim(), subtitle: subtitle.trim(), duration: duration.trim(), year: year.trim(), description: desc.trim(), genres: genres.trim(), cover_url: coverUrl.trim() };
      })()
    `);
    if (!result || typeof result !== 'object') return undefined;
    const r = result as Record<string, string>;
    debug.log('browser', 'Scraped Globoplay metadata:', r);

    const meta: VideoMetadata = {
      show_name: r.headline || null,
      episode_title: r.subtitle || null,
      duration: r.duration || null,
      year: r.year || null,
      description: r.description || null,
      genres: r.genres || null,
      cover_url: r.cover_url || null,
    };

    const seMatch = r.subtitle?.match(/T(\d+)\s*E(\d+)/i)
      || r.subtitle?.match(/Temporada\s*(\d+).*?Ep(?:is[oó]dio)?\s*(\d+)/i);
    if (seMatch) {
      meta.season_number = seMatch[1];
      meta.episode_number = seMatch[2];
    }

    return meta;
  } catch (e) {
    debug.log('browser', 'Failed to scrape Globoplay metadata:', e);
    return undefined;
  }
}

// Metadata scraper for Mubi pages
async function scrapeMubiMetadata(wv: HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> }): Promise<VideoMetadata | undefined> {
  try {
    const result = await wv.executeJavaScript(`
      (function() {
        var title = '';
        var year = '';
        var duration = '';
        var description = '';
        var director = '';

        // Title from h1 or og:title
        var h1 = document.querySelector('h1');
        if (h1) title = h1.textContent.trim();
        if (!title) {
          var og = document.querySelector('meta[property="og:title"]');
          if (og) title = og.content || '';
        }

        // Year and duration from the film info area
        var metas = document.querySelectorAll('[class*="film-show"] span, [class*="FilmInfo"] span, [class*="film-meta"] span');
        for (var i = 0; i < metas.length; i++) {
          var txt = metas[i].textContent.trim();
          if (/^\\d{4}$/.test(txt)) year = txt;
          if (/\\d+\\s*min/.test(txt)) duration = txt;
        }

        // Description from og:description or first film synopsis element
        var ogDesc = document.querySelector('meta[property="og:description"]');
        if (ogDesc) description = ogDesc.content || '';

        // Director
        var dirEl = document.querySelector('[class*="director"] a, [class*="Director"] a');
        if (dirEl) director = dirEl.textContent.trim();

        // Cover from og:image
        var coverUrl = '';
        var ogImage = document.querySelector('meta[property="og:image"]');
        if (ogImage) coverUrl = ogImage.content || '';

        return { title: title, year: year, duration: duration, description: description, director: director, cover_url: coverUrl };
      })()
    `);
    if (!result || typeof result !== 'object') return undefined;
    const r = result as Record<string, string>;
    debug.log('browser', 'Scraped Mubi metadata:', r);

    const durMatch = r.duration?.match(/(\d+)\s*min/);
    const durSec = durMatch ? String(parseInt(durMatch[1]) * 60) : null;

    return {
      title: r.title || null,
      show_name: null,
      episode_title: null,
      duration: durSec,
      year: r.year || null,
      description: r.description || null,
      genres: null,
      cover_url: r.cover_url || null,
    };
  } catch (e) {
    debug.log('browser', 'Failed to scrape Mubi metadata:', e);
    return undefined;
  }
}

// Metadata scraper for Filmicca pages
async function scrapeFilmiccaMetadata(wv: HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> }): Promise<VideoMetadata | undefined> {
  try {
    const result = await wv.executeJavaScript(`
      (function() {
        var title = '';
        var year = '';
        var duration = '';
        var description = '';
        var genres = '';

        // Title from h1
        var h1 = document.querySelector('h1');
        if (h1) title = h1.textContent.trim();

        // Info line: "14 | 2023 | 1h 49min | Drama"
        var infoSpans = document.querySelectorAll('span');
        for (var i = 0; i < infoSpans.length; i++) {
          var txt = infoSpans[i].textContent.trim();
          // Match pattern like "14 | 2023 | 1h 49min | Drama" or "2023 | 1h 49min | Drama"
          var yearMatch = txt.match(/\\b((?:19|20)\\d{2})\\b/);
          var durMatch = txt.match(/(\\d+h\\s*\\d+min|\\d+\\s*min|\\d+h)/);
          if (yearMatch && durMatch) {
            year = yearMatch[1];
            duration = durMatch[1];
            // Genre is typically the last segment after the last |
            var parts = txt.split('|').map(function(s) { return s.trim(); });
            var last = parts[parts.length - 1];
            if (last && !/\\d/.test(last) && !last.includes('min') && !last.includes('h')) {
              genres = last;
            }
            break;
          }
        }

        // Description from the synopsis span
        var descEl = document.querySelector('span._ms, span._jh');
        if (descEl) description = descEl.textContent.trim();
        if (!description) {
          // Fallback: look for a long text span in the details section
          var spans = document.querySelectorAll('span');
          for (var j = 0; j < spans.length; j++) {
            var t = spans[j].textContent.trim();
            if (t.length > 100 && !t.includes('|')) {
              description = t;
              break;
            }
          }
        }

        // Cover from og:image
        var coverUrl = '';
        var ogImage = document.querySelector('meta[property="og:image"]');
        if (ogImage) coverUrl = ogImage.content || '';
        if (!coverUrl) {
          var posterImg = document.querySelector('img[class*="poster"], img[class*="cover"], img[class*="thumbnail"]');
          if (posterImg) coverUrl = posterImg.src || '';
        }

        return { title: title, year: year, duration: duration, description: description, genres: genres, cover_url: coverUrl };
      })()
    `);
    if (!result || typeof result !== 'object') return undefined;
    const r = result as Record<string, string>;
    debug.log('browser', 'Scraped Filmicca metadata:', r);

    return {
      title: r.title || null,
      show_name: null,
      episode_title: null,
      duration: r.duration || null,
      year: r.year || null,
      description: r.description || null,
      genres: r.genres || null,
      cover_url: r.cover_url || null,
    };
  } catch (e) {
    debug.log('browser', 'Failed to scrape Filmicca metadata:', e);
    return undefined;
  }
}

// Metadata scraper for Looke pages
async function scrapeLoookeMetadata(wv: HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> }): Promise<VideoMetadata | undefined> {
  try {
    const result = await wv.executeJavaScript(`
      (function() {
        var title = '';
        var year = '';
        var duration = '';
        var description = '';
        var genres = '';

        // Title from og:title
        var ogTitle = document.querySelector('meta[property="og:title"]');
        if (ogTitle) title = ogTitle.content || '';
        if (!title) {
          var h1 = document.querySelector('h1');
          if (h1) title = h1.textContent.trim();
        }

        // Extract year from title like "Cheios de Graça (2022)"
        var yearMatch = title.match(/\\((\\d{4})\\)/);
        if (yearMatch) {
          year = yearMatch[1];
          title = title.replace(/\\s*\\(\\d{4}\\)\\s*$/, '').trim();
        }

        // Description from og:description or meta description
        var ogDesc = document.querySelector('meta[property="og:description"]');
        if (ogDesc) description = ogDesc.content || '';
        if (!description) {
          var metaDesc = document.querySelector('meta[name="description"]');
          if (metaDesc) description = metaDesc.content || '';
        }

        // Keywords for genres
        var keywords = document.querySelector('meta[name="keywords"]');
        if (keywords) {
          var kw = keywords.content || '';
          // extract genres if present
        }

        // Cover from og:image
        var coverUrl = '';
        var ogImage = document.querySelector('meta[property="og:image"]');
        if (ogImage) coverUrl = ogImage.content || '';

        return { title: title, year: year, duration: duration, description: description, genres: genres, cover_url: coverUrl };
      })()
    `);
    if (!result || typeof result !== 'object') return undefined;
    const r = result as Record<string, string>;
    debug.log('browser', 'Scraped Looke metadata:', r);

    return {
      title: r.title || null,
      show_name: null,
      episode_title: null,
      duration: r.duration || null,
      year: r.year || null,
      description: r.description || null,
      genres: r.genres || null,
      cover_url: r.cover_url || null,
    };
  } catch (e) {
    debug.log('browser', 'Failed to scrape Looke metadata:', e);
    return undefined;
  }
}

// Metadata scraper for Criterion Channel pages
async function scrapeCriterionMetadata(wv: HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> }): Promise<VideoMetadata | undefined> {
  try {
    const result = await wv.executeJavaScript(`
      (function() {
        var title = '';
        var year = '';
        var description = '';

        // Title from h1.video-title or og:title
        var h1 = document.querySelector('h1.video-title strong, h1.collection-title strong');
        if (h1) title = h1.textContent.trim();
        if (!title) {
          var og = document.querySelector('meta[property="og:title"]');
          if (og) {
            title = og.content || '';
            title = title.replace(/\\s*[-\\u2013]\\s*The Criterion Channel\\s*$/i, '').trim();
          }
        }

        // Year from description paragraph: "Directed by ... • YYYY •"
        var descEl = document.querySelector('.read-more-wrap p');
        if (descEl) {
          var m = descEl.textContent.match(/•\\s*(\\d{4})\\s*•/);
          if (m) year = m[1];
        }

        // Description from og:description
        var ogDesc = document.querySelector('meta[property="og:description"]');
        if (ogDesc) description = ogDesc.content || '';

        // Cover from og:image
        var coverUrl = '';
        var ogImage = document.querySelector('meta[property="og:image"]');
        if (ogImage) coverUrl = ogImage.content || '';

        return { title: title, year: year, description: description, cover_url: coverUrl };
      })()
    `);
    if (!result || typeof result !== 'object') return undefined;
    const r = result as Record<string, string>;
    debug.log('browser', 'Scraped Criterion Channel metadata:', r);

    return {
      title: r.title || null,
      show_name: null,
      episode_title: null,
      duration: null,
      year: r.year || null,
      description: r.description || null,
      genres: null,
      cover_url: r.cover_url || null,
    };
  } catch (e) {
    debug.log('browser', 'Failed to scrape Criterion Channel metadata:', e);
    return undefined;
  }
}

export function BrowserPanel({ partition, activeProvider, onDownload, hasToken, onNavigate }: BrowserPanelProps) {
  const webviewRef = useRef<HTMLWebViewElement>(null);
  const providerConfig = PROVIDERS[activeProvider];
  const [inputUrl, setInputUrl] = useState(providerConfig.homeUrl);
  const [canGoBack, setCanGoBack] = useState(false);
  const [canGoForward, setCanGoForward] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [detectedVideoUrl, setDetectedVideoUrl] = useState<string | null>(null);
  const [coverUrl, setCoverUrl] = useState<string | null>(null);
  const prevProviderRef = useRef<ProviderId>(activeProvider);

  // When provider changes, navigate to the new provider's home
  useEffect(() => {
    if (prevProviderRef.current !== activeProvider) {
      prevProviderRef.current = activeProvider;
      const wv = webviewRef.current;
      if (wv) {
        const config = PROVIDERS[activeProvider];
        wv.loadURL(config.homeUrl);
        setInputUrl(config.homeUrl);
        setDetectedVideoUrl(null);
        setCoverUrl(null);
      }
    }
  }, [activeProvider]);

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
      onNavigate?.();
      // Auto-scrape cover URL after page loads
      const currentUrl = (wv as { getURL?: () => string }).getURL?.() || '';
      const isVideoPage = Object.values(PROVIDERS).some(p => p.videoUrlRegex.test(currentUrl));
      if (isVideoPage) {
        setTimeout(async () => {
          const wvTyped = wv as HTMLWebViewElement & { executeJavaScript: (code: string) => Promise<unknown> };
          let meta: VideoMetadata | undefined;
          if (PROVIDERS.globoplay.videoUrlRegex.test(currentUrl)) meta = await scrapeGloboplayMetadata(wvTyped).catch(() => undefined);
          else if (PROVIDERS.mubi.videoUrlRegex.test(currentUrl)) meta = await scrapeMubiMetadata(wvTyped).catch(() => undefined);
          else if (PROVIDERS.filmicca.videoUrlRegex.test(currentUrl)) meta = await scrapeFilmiccaMetadata(wvTyped).catch(() => undefined);
          else if (PROVIDERS.looke.videoUrlRegex.test(currentUrl)) meta = await scrapeLoookeMetadata(wvTyped).catch(() => undefined);
          else if (PROVIDERS.criterionchannel.videoUrlRegex.test(currentUrl)) meta = await scrapeCriterionMetadata(wvTyped).catch(() => undefined);
          if (meta?.cover_url) setCoverUrl(meta.cover_url);
        }, 1500);
      }
    };
    const onUrlChange = (e: { url: string }) => {
      setInputUrl(e.url);
      // Check against all providers' regex to detect videos
      let matched = false;
      for (const p of Object.values(PROVIDERS)) {
        if (p.videoUrlRegex.test(e.url)) {
          debug.log('browser', `${p.name} video detected: ${e.url}`);
          setDetectedVideoUrl(e.url);
          matched = true;
          break;
        }
      }
      if (!matched) setDetectedVideoUrl(null);
      if (!matched) setCoverUrl(null);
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

    // Detect which provider the current URL belongs to
    const currentUrl = inputUrl;
    if (PROVIDERS.globoplay.videoUrlRegex.test(currentUrl)) {
      return scrapeGloboplayMetadata(wv);
    }
    if (PROVIDERS.mubi.videoUrlRegex.test(currentUrl)) {
      return scrapeMubiMetadata(wv);
    }
    if (PROVIDERS.filmicca.videoUrlRegex.test(currentUrl)) {
      return scrapeFilmiccaMetadata(wv);
    }
    if (PROVIDERS.looke.videoUrlRegex.test(currentUrl)) {
      return scrapeLoookeMetadata(wv);
    }
    if (PROVIDERS.criterionchannel.videoUrlRegex.test(currentUrl)) {
      return scrapeCriterionMetadata(wv);
    }
    return undefined;
  }, [inputUrl]);

  const handleDownloadClick = async () => {
    if (detectedVideoUrl) {
      const metadata = await scrapeMetadata();
      if (metadata?.cover_url) setCoverUrl(metadata.cover_url);
      onDownload(detectedVideoUrl, metadata);
    }
  };

  const handleCoverClick = async () => {
    if (!coverUrl || !window.electronAPI) return;
    const settings = await window.electronAPI.settings.load();
    const outputDir = (settings.outputDir as string) || (await window.electronAPI.app.getDownloadsPath());
    // Build filename from page title or fallback
    const metadata = await scrapeMetadata();
    const titleRaw = metadata?.title || metadata?.show_name || 'cover';
    const cleanTitle = titleRaw.replace(/[/\\:*?"<>|]/g, '_').replace(/\s+/g, '_').slice(0, 80);
    const filename = `${cleanTitle}_cover.jpg`;
    const result = await window.electronAPI.cover.download(coverUrl, outputDir, filename);
    if (result.success && result.filePath) {
      window.electronAPI.shell.openPath(result.filePath);
    }
  };

  const providerName = (() => {
    if (!detectedVideoUrl) return activeProvider;
    for (const p of Object.values(PROVIDERS)) {
      if (p.videoUrlRegex.test(detectedVideoUrl)) return p.id;
    }
    return activeProvider;
  })();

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
          src={providerConfig.homeUrl}
          partition={partition}
          useragent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
          style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%' }}
          allowpopups="true"
        />

        {/* Download overlay */}
        {detectedVideoUrl && (
          <div className="absolute bottom-6 right-6 panel-slide flex flex-col items-end gap-2">
            <div className="flex items-center gap-2">
              {coverUrl && (
                <button
                  onClick={handleCoverClick}
                  className="flex items-center gap-2 px-4 py-3 rounded-xl shadow-2xl font-medium text-sm transition-all duration-200 bg-surface-100 text-text-primary hover:bg-surface-200 hover:scale-105 active:scale-95 border border-surface-300"
                  title="Download cover image"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                    <circle cx="8.5" cy="8.5" r="1.5" />
                    <polyline points="21 15 16 10 5 21" />
                  </svg>
                  Cover
                </button>
              )}
              <button
                onClick={handleDownloadClick}
                disabled={!hasToken}
                className={`flex items-center gap-2 px-5 py-3 rounded-xl shadow-2xl font-medium text-sm transition-all duration-200 ${
                  hasToken
                    ? 'bg-accent text-surface hover:bg-accent-hover hover:scale-105 active:scale-95'
                    : 'bg-surface-300 text-text-muted cursor-not-allowed'
                }`}
                title={hasToken ? 'Download this video' : `Login to ${PROVIDERS[providerName].name} first`}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                  <polyline points="7 10 12 15 17 10" />
                  <line x1="12" y1="15" x2="12" y2="3" />
                </svg>
                {hasToken ? 'Download' : 'Login first'}
              </button>
            </div>
            {!hasToken && (
              <p className="text-xs text-text-muted text-center">
                Login in the browser or add token in Settings
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
