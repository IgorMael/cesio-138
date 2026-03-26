/**
 * Debug logging utility.
 * Enable by default in development; toggle via window.__GDOWN_DEBUG.
 */

const isDev = import.meta.env.DEV;

// Allow runtime toggle
declare global {
  interface Window {
    __GDOWN_DEBUG?: boolean;
  }
}

function isEnabled(): boolean {
  return window.__GDOWN_DEBUG ?? isDev;
}

const STYLE_PREFIX = 'color: #00ED64; font-weight: bold;';
const STYLE_MUTED = 'color: #999;';

export const debug = {
  log(tag: string, message: string, ...data: unknown[]) {
    if (!isEnabled()) return;
    console.log(`%c[gdown]%c ${tag}: ${message}`, STYLE_PREFIX, STYLE_MUTED, ...data);
  },
  warn(tag: string, message: string, ...data: unknown[]) {
    if (!isEnabled()) return;
    console.warn(`%c[gdown]%c ${tag}: ${message}`, STYLE_PREFIX, STYLE_MUTED, ...data);
  },
  error(tag: string, message: string, ...data: unknown[]) {
    if (!isEnabled()) return;
    console.error(`%c[gdown]%c ${tag}: ${message}`, STYLE_PREFIX, STYLE_MUTED, ...data);
  },
};
