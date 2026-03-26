import { useCallback, useEffect, useRef, useState } from 'react';
import { debug } from '../debug';

type PythonStatus = 'disconnected' | 'starting' | 'connected';
type EventCallback = (data: Record<string, unknown>) => void;

export function usePython() {
  const [status, setStatus] = useState<PythonStatus>('disconnected');
  const listenersRef = useRef<Set<EventCallback>>(new Set());

  useEffect(() => {
    const api = window.electronAPI;
    if (!api) {
      debug.warn('python', 'electronAPI not available — preload may not have loaded');
      return;
    }

    const unsubEvent = api.python.onEvent((data) => {
      debug.log('python', `event: ${data.event}`, data);
      listenersRef.current.forEach((cb) => cb(data));
    });

    const unsubStatus = api.python.onStatus((s) => {
      debug.log('python', `status: ${s}`);
      setStatus(s as PythonStatus);
    });

    return () => {
      unsubEvent();
      unsubStatus();
    };
  }, []);

  const send = useCallback((command: Record<string, unknown>) => {
    debug.log('python', `send: ${command.cmd}`, command);
    window.electronAPI?.python.send(command);
  }, []);

  const subscribe = useCallback((callback: EventCallback) => {
    listenersRef.current.add(callback);
    return () => {
      listenersRef.current.delete(callback);
    };
  }, []);

  return { status, send, subscribe };
}
