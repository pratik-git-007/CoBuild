'use client';

// WebSocket hook: receives {type: 'message' | 'notification', ...} events.

import { useEffect, useRef } from 'react';
import { getToken, WS_URL } from './api';

type Handler = (data: Record<string, unknown>) => void;

export function useRealtime(handler: Handler, sessionKey?: string | number | null) {
  const ref = useRef(handler);

  useEffect(() => {
    ref.current = handler;
  }, [handler]);

  useEffect(() => {
    // Re-open the socket whenever the signed-in account changes so events from
    // a previous session can never leak into the new one. No user, no socket.
    if (sessionKey == null) return;
    const token = getToken();
    if (!token) return;

    let ws: WebSocket | null = null;
    let stopped = false;
    let retry: ReturnType<typeof setTimeout> | undefined;

    const connect = () => {
      if (stopped) return;
      try {
        ws = new WebSocket(`${WS_URL}/ws?token=${token}`);
      } catch {
        return;
      }
      ws.onmessage = (event) => {
        try {
          ref.current(JSON.parse(event.data));
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => {
        if (!stopped) retry = setTimeout(connect, 3000);
      };
      ws.onerror = () => ws?.close();
    };

    connect();
    return () => {
      stopped = true;
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, [sessionKey]);
}

/** Emit a window event so any mounted page can react (e.g. new message). */
export function broadcast(name: string, detail?: unknown) {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(name, { detail }));
  }
}
