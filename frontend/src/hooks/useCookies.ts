import { useCallback, useEffect, useRef, useState } from 'react';
import { debug } from '../debug';

const WEBVIEW_PARTITION = 'persist:gdown';
const COOKIE_POLL_INTERVAL = 3000;

export function useCookies() {
  const [glbid, setGlbid] = useState<string | null>(null);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const checkCookie = useCallback(async () => {
    const api = window.electronAPI;
    if (!api) return;

    const token = await api.cookies.getGLBID(WEBVIEW_PARTITION);
    setGlbid(token);
    setIsLoggedIn(!!token);

    if (token) {
      debug.log('cookies', `GLBID found: ${token.substring(0, 12)}...`);
    } else if (api.cookies.getAll) {
      const all = await api.cookies.getAll(WEBVIEW_PARTITION);
      if (all.length > 0) {
        debug.warn('cookies', `GLBID not found. ${all.length} cookies in partition:`, all);
      }
    }
  }, []);

  useEffect(() => {
    checkCookie();
    intervalRef.current = setInterval(checkCookie, COOKIE_POLL_INTERVAL);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [checkCookie]);

  return { glbid, isLoggedIn, partition: WEBVIEW_PARTITION, refreshCookies: checkCookie };
}
