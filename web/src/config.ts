/** Runtime configuration driven strictly by Vite environment variables. */

const defaultWsUrl =
  typeof window !== 'undefined' && window.location.protocol === 'https:'
    ? `wss://${window.location.host}/ws`
    : 'ws://127.0.0.1:8000/ws';

export const APP_CONFIG = {
  wsUrl: (import.meta.env.VITE_WS_URL as string | undefined)?.trim() || defaultWsUrl,
  apiUrl:
    (import.meta.env.VITE_API_URL as string | undefined)?.trim() || 'http://127.0.0.1:8000',
  mediapipeWasmCdn:
    (import.meta.env.VITE_MEDIAPIPE_WASM_URL as string | undefined)?.trim() ||
    'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.22-rc.20250304/wasm',
  handModelUrl:
    (import.meta.env.VITE_HAND_MODEL_URL as string | undefined)?.trim() ||
    'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
  protocolVersion: 1,
} as const;

export const COMBAT_PREVIEW = {
  PUNCH: { label: 'Normal Punch', damage: 10, key: 'F', gesture: 'Closed fist' },
  BLOCK: { label: 'Block', damage: 0, key: 'S', gesture: 'Open palm' },
  HEAVY_PUNCH: { label: 'Heavy Punch', damage: 20, key: 'G', gesture: 'Rapid forward thrust' },
  UPPERCUT: { label: 'Uppercut', damage: 15, key: 'H', gesture: 'Upward hand movement' },
  DODGE: { label: 'Dodge', damage: 0, key: 'J', gesture: 'Sideways / backward sweep' },
  SPECIAL: { label: 'Special Attack', damage: 30, key: 'K', gesture: 'Both hands raised' },
} as const;
