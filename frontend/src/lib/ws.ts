import { io, type Socket } from 'socket.io-client';

/**
 * WebSocket client for real-time detection / event / camera status updates.
 *
 * The server should emit on the following namespaces:
 *   - `detection:created`  -> AIDetection
 *   - `event:created`      -> SurveillanceEvent
 *   - `camera:status`      -> { cameraId: string; status: CameraStatus }
 *   - `incident:updated`   -> Incident
 *   - `notification`       -> AppNotification
 */

export type WsEventName =
  | 'detection:created'
  | 'event:created'
  | 'camera:status'
  | 'incident:updated'
  | 'notification';

export interface WsClientOptions {
  url?: string;
  /** Access token provider — invoked on every connection. */
  getToken?: () => string | null;
  reconnect?: boolean;
  reconnectionAttempts?: number;
  reconnectionDelay?: number;
}

class WebSocketClient {
  private socket: Socket | null = null;
  private listeners = new Map<WsEventName, Set<(payload: unknown) => void>>();
  private options: Required<WsClientOptions>;
  private connectionListeners = new Set<(connected: boolean) => void>();

  constructor(options: WsClientOptions = {}) {
    this.options = {
      url: options.url ?? '',
      getToken: options.getToken ?? () => null,
      reconnect: options.reconnect ?? true,
      reconnectionAttempts: options.reconnectionAttempts ?? Infinity,
      reconnectionDelay: options.reconnectionDelay ?? 2000,
    };
  }

  /** Configure the client (e.g. inject a token getter after auth). */
  configure(options: Partial<WsClientOptions>): void {
    this.options = { ...this.options, ...options } as Required<WsClientOptions>;
  }

  /** Establish the socket connection. */
  connect(): void {
    if (this.socket?.connected) return;

    const token = this.options.getToken();
    this.socket = io(this.options.url, {
      path: '/ws/socket.io',
      transports: ['websocket'],
      autoConnect: true,
      reconnection: this.options.reconnect,
      reconnectionAttempts: this.options.reconnectionAttempts,
      reconnectionDelay: this.options.reconnectionDelay,
      auth: token ? { token } : undefined,
    });

    this.socket.on('connect', () => this.notifyConnection(true));
    this.socket.on('disconnect', () => this.notifyConnection(false));
    this.socket.io.on('reconnect_attempt', () => this.notifyConnection(false));

    // Re-bind all queued listeners onto the live socket.
    for (const [event, set] of this.listeners.entries()) {
      set.forEach((handler) => this.bindToSocket(event, handler));
    }
  }

  private bindToSocket(event: WsEventName, handler: (payload: unknown) => void) {
    this.socket?.on(event, handler);
  }

  /** Subscribe to a server event. Returns an unsubscribe fn. */
  on<T = unknown>(event: WsEventName, handler: (payload: T) => void): () => void {
    const set = this.listeners.get(event) ?? new Set();
    set.add(handler as (payload: unknown) => void);
    this.listeners.set(event, set);
    this.bindToSocket(event, handler as (payload: unknown) => void);

    return () => {
      set.delete(handler as (payload: unknown) => void);
      this.socket?.off(event, handler as (...args: unknown[]) => void);
    };
  }

  /** Emit a message to the server. */
  emit(event: string, payload?: unknown): void {
    this.socket?.emit(event, payload);
  }

  /** Subscribe to connection state changes. */
  onConnectionChange(handler: (connected: boolean) => void): () => void {
    this.connectionListeners.add(handler);
    return () => this.connectionListeners.delete(handler);
  }

  private notifyConnection(connected: boolean): void {
    this.connectionListeners.forEach((cb) => cb(connected));
  }

  get connected(): boolean {
    return this.socket?.connected ?? false;
  }

  /** Disconnect and tear down the socket. */
  disconnect(): void {
    this.socket?.disconnect();
    this.socket = null;
    this.listeners.clear();
  }
}

/**
 * Singleton client. The token getter is wired up in `main.tsx` once auth is
 * initialized, so we lazily connect after login.
 */
export const wsClient = new WebSocketClient({
  url: import.meta.env.VITE_WS_URL ?? '',
  getToken: () => localStorage.getItem('sv_access_token'),
});

export default wsClient;
