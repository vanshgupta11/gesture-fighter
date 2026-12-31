/** Shared TypeScript types mirroring backend Pydantic models and CombatEngine snapshots. */

export type Action =
  | 'IDLE'
  | 'PUNCH'
  | 'BLOCK'
  | 'HEAVY_PUNCH'
  | 'UPPERCUT'
  | 'DODGE'
  | 'SPECIAL';

export type MatchStatus = 'LOBBY' | 'COUNTDOWN' | 'ACTIVE' | 'PAUSED' | 'ENDED';

export type InputMode = 'GESTURE' | 'KEYBOARD';

export type PageRoute = 'home' | 'camera' | 'lobby' | 'arena' | 'result';

export interface FighterSnapshot {
  slot: number;
  name: string;
  x: number;
  hp: number;
  energy: number;
  facing: number;
  action: Action;
  action_started_ms: number;
  action_until_ms: number;
  dodge_until_ms: number;
  block_until_ms: number;
  hit_until_ms: number;
  move: number;
  connected: boolean;
  ready: boolean;
  wins: number;
}

export interface LobbySnapshot {
  matchmade: boolean;
  countdown_ms: number;
  present: [boolean, boolean];
  reconnect_ms: [number, number];
}

export interface RulesSnapshot {
  max_hp: number;
  max_energy: number;
  world_width: number;
  floor_y: number;
  fighter_width: number;
  fighter_height: number;
}

export interface MatchSnapshot {
  match_id: string;
  fighters: [FighterSnapshot, FighterSnapshot];
  status: MatchStatus;
  round_number: number;
  tick: number;
  time_ms: number;
  round_started_ms: number;
  winner: number | null;
  reason: string;
  remaining_ms: number;
  rules: RulesSnapshot;
  lobby?: LobbySnapshot;
}

/** Outbound client WebSocket messages (strictly matching shared/messages.py). */
export type ClientMessage =
  | { type: 'CREATE_ROOM'; name: string }
  | { type: 'JOIN_ROOM'; name: string; room_id: string }
  | { type: 'FIND_MATCH'; name: string }
  | { type: 'CANCEL_MATCH' }
  | { type: 'LEAVE_ROOM' }
  | { type: 'RECONNECT'; room_id: string; resume_token: string }
  | { type: 'PLAYER_READY'; ready: boolean }
  | {
      type: 'PLAYER_ACTION';
      seq: number;
      action: Action;
      move: -1 | 0 | 1;
      server_time_ms: number;
    }
  | { type: 'PING'; nonce: number };

/** Inbound server WebSocket messages. */
export type ServerMessage =
  | { type: 'WELCOME'; protocol_version: number; server_time_ms: number }
  | {
      type: 'ROOM_CREATED' | 'ROOM_JOINED' | 'MATCH_FOUND' | 'RECONNECTED';
      room_id: string;
      slot: number;
      resume_token: string;
      last_seq: number;
      server_time_ms: number;
    }
  | { type: 'SEARCHING' | 'SEARCH_CANCELLED'; message?: string; server_time_ms: number }
  | { type: 'ROOM_LEFT'; server_time_ms: number }
  | {
      type:
        | 'GAME_STATE'
        | 'MATCH_COUNTDOWN'
        | 'MATCH_STARTED'
        | 'MATCH_RESUMED'
        | 'MATCH_ENDED'
        | 'PLAYER_LEFT'
        | 'PLAYER_DISCONNECTED';
      state: MatchSnapshot;
      server_time_ms: number;
    }
  | { type: 'PONG'; nonce: number; server_time_ms: number }
  | { type: 'ERROR'; code: string; message: string; server_time_ms: number };

export type ConnectionState =
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'error';

export interface SessionInfo {
  roomId: string;
  slot: number;
  resumeToken: string;
  matchmade: boolean;
}

export interface PendingRoomIntent {
  kind: 'create' | 'join' | 'matchmake';
  name: string;
  roomId?: string;
}

/** 21 MediaPipe hand landmarks normalized in [0..1] (z is relative depth). */
export interface NormalizedLandmark {
  x: number;
  y: number;
  z: number;
}

export interface TrackedHand {
  handedness: 'Left' | 'Right';
  score: number;
  landmarks: NormalizedLandmark[];
}

export interface GestureOutput {
  action: Action;
  confidence: number;
  emitted: boolean;
  reason: string;
  handsDetected: number;
  leftDetected: boolean;
  rightDetected: boolean;
  palmSize: number;
  velocityX: number;
  velocityY: number;
  velocityForward: number;
  cooldownRemainingMs: number;
}
