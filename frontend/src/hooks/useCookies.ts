import { useCallback, useEffect, useRef, useState } from 'react';
import { debug } from '../debug';
import type { ProviderId } from '../types';

const WEBVIEW_PARTITION = 'persist:gdown';
const COOKIE_POLL_INTERVAL = 3000;

export function useCookies() {
  const [glbid, setGlbid] = useState<string | null>(null);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [providerTokens, setProviderTokens] = useState<Record<string, string | null>>({});
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const checkCookie = useCallback(async () => {
    const api = window.electronAPI;
    if (!api) return;

    // Legacy GLBID check
    const token = await api.cookies.getGLBID(WEBVIEW_PARTITION);
    setGlbid(token);

    // Check all providers
    const providers: ProviderId[] = ['globoplay', 'mubi', 'filmicca', 'looke', 'spcine', 'criterionchannel'];
    const tokens: Record<string, string | null> = {};
    for (const p of providers) {
      tokens[p] = await api.cookies.getProviderToken(WEBVIEW_PARTITION, p);
    }
    setProviderTokens(tokens);

    const anyLoggedIn = Object.values(tokens).some(Boolean);
    setIsLoggedIn(anyLoggedIn);

    if (token) {
      debug.log('cookies', `GLBID found: ${token.substring(0, 12)}...`);
    }
    for (const [p, t] of Object.entries(tokens)) {
      if (t) {
        debug.log('cookies', `${p} token found: ${t.substring(0, 12)}...`);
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

  const getTokenForProvider = useCallback((provider: ProviderId): string | null => {
    return providerTokens[provider] ?? null;
  }, [providerTokens]);

  const isProviderLoggedIn = useCallback((provider: ProviderId): boolean => {
    return !!providerTokens[provider];
  }, [providerTokens]);

  return { glbid, isLoggedIn, partition: WEBVIEW_PARTITION, refreshCookies: checkCookie, getTokenForProvider, isProviderLoggedIn, providerTokens };
}
