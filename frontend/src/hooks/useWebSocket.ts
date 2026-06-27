import { useEffect, useState } from 'react';

import { wsClient, type WsEventName } from '@/lib/ws';

interface UseWebSocketResult {
  connected: boolean;
}

/**
 * Root-level realtime hook. Subscribes to the socket connection state and
 * keeps React components re-rendering when the transport drops/reconnects.
 *
 * Use the typed `subscribe` helper below to bind handlers to specific events:
 *
 *   useWebSocketEffect('detection:created', (d) => {...});
 */
export function useWebSocket(): UseWebSocketResult {
  const [connected, setConnected] = useState(wsClient.connected);

  useEffect(() => {
    if (!wsClient.connected) wsClient.connect();
    const off = wsClient.onConnectionChange(setConnected);
    return off;
  }, []);

  return { connected };
}

/**
 * Bind a handler to a single WebSocket event for the lifetime of the
 * consuming component.
 */
export function useWebSocketEffect<T = unknown>(
  event: WsEventName,
  handler: (payload: T) => void,
  deps: unknown[] = [],
): void {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => wsClient.on<T>(event, handler), [event, ...deps]);
}

export default useWebSocket;
