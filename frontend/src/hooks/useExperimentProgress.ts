/**
 * WebSocket hook for real-time experiment progress streaming.
 * Returns null when experiment_id is undefined (no connection made).
 *
 * Connects to ws://<host>:<port>/api/v1/ws/experiments/{id}/progress?token=<TOKEN>
 * and closes automatically when a terminal message (is_terminal=true) arrives.
 */
import { useState, useEffect, useRef } from 'react';

export interface ProgressMessage {
  experiment_id: string;
  status: string;
  is_terminal: boolean;
  progress_pct: number;
  completed_representations: number;
  total_representations: number;
  current_stage: string | null;
  stage_label: string | null;
  elapsed_seconds: number;
  message: string;
  timestamp_utc: string;
}

export interface UseProgressResult {
  progress: ProgressMessage | null;
  connected: boolean;
  error: string | null;
}

export function useExperimentProgress(
  experimentId: string | undefined,
  token: string | undefined
): UseProgressResult {
  const [progress, setProgress] = useState<ProgressMessage | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!experimentId || !token) {
      return;
    }

    // Determine WebSocket URL — same host, port defaults to 8000 when running in dev
    const hostname = window.location.hostname;
    // In production the frontend is served by the same server as the API; in dev
    // Vite runs on a different port so we fall back to 8000 (the FastAPI port).
    const port = window.location.port && window.location.port !== '5173' && window.location.port !== '3000'
      ? window.location.port
      : '8000';
    const wsUrl = `ws://${hostname}:${port}/api/v1/ws/experiments/${encodeURIComponent(experimentId)}/progress?token=${encodeURIComponent(token)}`;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setError(null);
      setConnected(true);
    };

    ws.onmessage = (e: MessageEvent) => {
      try {
        const msg = JSON.parse(e.data as string) as ProgressMessage;
        setProgress(msg);
        if (msg.is_terminal) {
          ws.close(1000, 'terminal');
        }
      } catch {
        // Ignore malformed JSON frames
      }
    };

    ws.onerror = () => {
      setError('WebSocket connection failed');
      setConnected(false);
    };

    ws.onclose = () => setConnected(false);

    return () => {
      ws.close(1000, 'cleanup');
      wsRef.current = null;
    };
  }, [experimentId, token]);

  return { progress, connected, error };
}
