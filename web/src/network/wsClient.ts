import { APP_CONFIG } from '../config';
import type {
  Action,
  ClientMessage,
  ConnectionState,
  MatchSnapshot,
  PendingRoomIntent,
  ServerMessage,
  SessionInfo,
} from '../types/game';

export interface WsClientCallbacks {
  onConnectionChange?: (state: ConnectionState) => void;
  onSessionChange?: (session: SessionInfo | null) => void;
  onSnapshot?: (snapshot: MatchSnapshot) => void;
  onSearching?: (searching: boolean, message?: string) => void;
  onLatency?: (rttMs: number) => void;
  onError?: (code: string, message: string) => void;
  onEvent?: (type: ServerMessage['type'], message: ServerMessage) => void;
}

/**
 * Native browser WebSocket client for Gesture Fighter's authoritative FastAPI server.
 * Handles sequence numbering, server-clock sync, latency pings, reconnect tokens,
 * and clean room switching without ever sending client-calculated HP or damage.
 */
export class GestureFighterWsClient {
  private ws: WebSocket | null = null;
  private url: string;
  private callbacks: WsClientCallbacks;

  private connectionState: ConnectionState = 'disconnected';
  private session: SessionInfo | null = null;
  private seq = 1;
  private serverOffsetMs = 0;
  private lastServerTimeMs = 0;
  private pingTimer: number | null = null;
  private reconnectTimer: number | null = null;
  private pendingPings = new Map<number, number>();
  private pingNonce = 1;
  private intent: PendingRoomIntent | null = null;
  private manualClose = false;
  private reconnectAttempts = 0;
  private readonly maxReconnectAttempts = 6;

  constructor(callbacks: WsClientCallbacks, url = APP_CONFIG.wsUrl) {
    this.callbacks = callbacks;
    this.url = url;
  }

  setUrl(url: string): void {
    this.url = url;
  }

  getConnectionState(): ConnectionState {
    return this.connectionState;
  }

  getSession(): SessionInfo | null {
    return this.session;
  }

  connect(intent?: PendingRoomIntent): void {
    if (intent) this.intent = intent;
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      if (this.ws.readyState === WebSocket.OPEN && intent) {
        this.sendIntent(intent);
      }
      return;
    }

    this.manualClose = false;
    this.clearReconnectTimer();
    this.setConnectionState(this.reconnectAttempts > 0 ? 'reconnecting' : 'connecting');

    let socket: WebSocket;
    try {
      socket = new WebSocket(this.url);
    } catch {
      this.setConnectionState('error');
      this.callbacks.onError?.('INVALID_URL', 'Could not open WebSocket URL.');
      return;
    }
    this.ws = socket;

    socket.onopen = () => {
      this.reconnectAttempts = 0;
      this.setConnectionState('connected');
      this.startHeartbeat();
      if (this.session) {
        this.sendRaw({
          type: 'RECONNECT',
          room_id: this.session.roomId,
          resume_token: this.session.resumeToken,
        });
      } else if (this.intent) {
        this.sendIntent(this.intent);
      }
    };

    socket.onmessage = (event) => {
      if (typeof event.data !== 'string') return;
      let msg: ServerMessage;
      try {
        msg = JSON.parse(event.data) as ServerMessage;
      } catch {
        return;
      }
      this.handleMessage(msg);
    };

    socket.onerror = () => {
      // onclose handles retry / state transition
    };

    socket.onclose = () => {
      this.stopHeartbeat();
      this.ws = null;
      if (this.manualClose) {
        this.setConnectionState('disconnected');
        return;
      }
      if (this.session && this.reconnectAttempts < this.maxReconnectAttempts) {
        const delay = Math.min(4000, 600 * 2 ** this.reconnectAttempts);
        this.reconnectAttempts++;
        this.setConnectionState('reconnecting');
        this.reconnectTimer = window.setTimeout(() => this.connect(), delay);
      } else {
        this.setConnectionState('disconnected');
      }
    };
  }

  disconnect(): void {
    this.manualClose = true;
    this.clearReconnectTimer();
    this.stopHeartbeat();
    if (this.ws && this.ws.readyState === WebSocket.OPEN && this.session) {
      this.sendRaw({ type: 'LEAVE_ROOM' });
    }
    this.session = null;
    this.intent = null;
    this.callbacks.onSessionChange?.(null);
    this.ws?.close(1000, 'Client closed');
    this.ws = null;
    this.setConnectionState('disconnected');
  }

  createRoom(name: string): void {
    const clean = name.trim() || 'Player';
    this.connect({ kind: 'create', name: clean });
  }

  joinRoom(name: string, roomId: string): void {
    const clean = name.trim() || 'Player';
    this.connect({ kind: 'join', name: clean, roomId: roomId.trim().toUpperCase() });
  }

  findMatch(name: string): void {
    const clean = name.trim() || 'Player';
    this.connect({ kind: 'matchmake', name: clean });
  }

  cancelMatch(): void {
    this.intent = null;
    this.sendRaw({ type: 'CANCEL_MATCH' });
  }

  leaveRoom(): void {
    this.intent = null;
    this.sendRaw({ type: 'LEAVE_ROOM' });
    this.session = null;
    this.callbacks.onSessionChange?.(null);
  }

  setReady(ready: boolean): void {
    this.sendRaw({ type: 'PLAYER_READY', ready });
  }

  sendAction(action: Action, move: -1 | 0 | 1 = 0): void {
    if (!this.session || !this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const estimatedServerNow = Math.max(
      this.lastServerTimeMs,
      Math.round(performance.now() + this.serverOffsetMs),
    );
    this.sendRaw({
      type: 'PLAYER_ACTION',
      seq: this.seq++,
      action,
      move,
      server_time_ms: estimatedServerNow,
    });
  }

  private sendIntent(intent: PendingRoomIntent): void {
    if (intent.kind === 'create') {
      this.sendRaw({ type: 'CREATE_ROOM', name: intent.name });
    } else if (intent.kind === 'join' && intent.roomId) {
      this.sendRaw({ type: 'JOIN_ROOM', name: intent.name, room_id: intent.roomId });
    } else if (intent.kind === 'matchmake') {
      this.sendRaw({ type: 'FIND_MATCH', name: intent.name });
    }
    this.intent = null;
  }

  private sendRaw(msg: ClientMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(msg));
    }
  }

  private syncClock(serverTimeMs: number): void {
    this.lastServerTimeMs = serverTimeMs;
    this.serverOffsetMs = serverTimeMs - performance.now();
  }

  private handleMessage(msg: ServerMessage): void {
    if ('server_time_ms' in msg && typeof msg.server_time_ms === 'number') {
      this.syncClock(msg.server_time_ms);
    }

    switch (msg.type) {
      case 'WELCOME':
        this.callbacks.onEvent?.(msg.type, msg);
        break;
      case 'ROOM_CREATED':
      case 'ROOM_JOINED':
      case 'MATCH_FOUND':
      case 'RECONNECTED':
        this.session = {
          roomId: msg.room_id,
          slot: msg.slot,
          resumeToken: msg.resume_token,
          matchmade: msg.type === 'MATCH_FOUND' || (this.session?.matchmade ?? false),
        };
        this.seq = Math.max(1, msg.last_seq + 1);
        this.callbacks.onSearching?.(false);
        this.callbacks.onSessionChange?.(this.session);
        this.callbacks.onEvent?.(msg.type, msg);
        break;
      case 'SEARCHING':
        this.callbacks.onSearching?.(true, msg.message);
        break;
      case 'SEARCH_CANCELLED':
        this.callbacks.onSearching?.(false, msg.message);
        break;
      case 'ROOM_LEFT':
        this.session = null;
        this.callbacks.onSearching?.(false);
        this.callbacks.onSessionChange?.(null);
        this.callbacks.onEvent?.(msg.type, msg);
        break;
      case 'GAME_STATE':
      case 'MATCH_COUNTDOWN':
      case 'MATCH_STARTED':
      case 'MATCH_RESUMED':
      case 'MATCH_ENDED':
      case 'PLAYER_LEFT':
      case 'PLAYER_DISCONNECTED':
        if (!this.session || msg.state.match_id === this.session.roomId) {
          this.callbacks.onSnapshot?.(msg.state);
        }
        this.callbacks.onEvent?.(msg.type, msg);
        break;
      case 'PONG': {
        const sentAt = this.pendingPings.get(msg.nonce);
        if (sentAt !== undefined) {
          this.pendingPings.delete(msg.nonce);
          this.callbacks.onLatency?.(Math.round(performance.now() - sentAt));
        }
        break;
      }
      case 'ERROR':
        this.callbacks.onError?.(msg.code, msg.message);
        break;
    }
  }

  private setConnectionState(state: ConnectionState): void {
    this.connectionState = state;
    this.callbacks.onConnectionChange?.(state);
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.pingTimer = window.setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        const nonce = this.pingNonce++;
        this.pendingPings.set(nonce, performance.now());
        this.sendRaw({ type: 'PING', nonce });
        if (this.pendingPings.size > 12) {
          const oldest = this.pendingPings.keys().next().value;
          if (oldest !== undefined) this.pendingPings.delete(oldest);
        }
      }
    }, 2500);
  }

  private stopHeartbeat(): void {
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
    this.pendingPings.clear();
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}
