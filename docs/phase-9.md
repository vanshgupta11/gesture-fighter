# Phase 9: Complete Browser Frontend-Backend Integration

Phase 9 delivers the zero-install React + TypeScript + Vite + Tailwind CSS +
HTML5 Canvas + MediaPipe Tasks Vision JS web application under `web/`.

## User Journey

1. **Home Page (`web/src/pages/HomePage.tsx`)**: Guest fighter name, Quick Match
   (`Play Online`), `Create Room`, `Join Room` (6-char code), optional custom
   WebSocket URL, and gesture/keyboard controls overview.
2. **Camera Setup Page (`web/src/pages/CameraSetupPage.tsx`)**: Live mirrored
   webcam preview with 21-landmark skeleton overlay, left/right hand tracking
   status, recognized gesture readout, confidence threshold slider, neutral palm
   calibration, and keyboard fallback option.
3. **Lobby Page (`web/src/pages/LobbyPage.tsx`)**: Room ID with one-click copy,
   Player 1/2 cards, connection & latency indicator, input mode toggle
   (Gestures / Keyboard), Ready/Unready toggle, matchmaking search spinner, and
   server-owned countdown.
4. **Fighting Arena (`web/src/pages/ArenaPage.tsx`)**: Full-screen responsive
   HTML5 Canvas (60 fps `requestAnimationFrame`) with neon arcade backdrop,
   animated fighters, attack arcs, energy beams, block shields, hit sparks,
   micro screen shake, top HP/energy bars, round timer, pause/reconnect banner,
   and corner mini-cam gesture HUD.
5. **Match Result Page (`web/src/pages/ResultPage.tsx`)**: Winner banner, final
   HP, wins, match end reason, Rematch toggle, Find New Opponent, and Return Home.

## Browser-Local Vision Pipeline

- `web/src/vision/handTracker.ts`: `navigator.mediaDevices.getUserMedia()` +
  `@mediapipe/tasks-vision` `HandLandmarker` (2 hands × 21 landmarks).
- `web/src/vision/gestureRecognizer.ts`: Temporal classification for
  `PUNCH`, `HEAVY_PUNCH` (calibrated palm-size growth + z-depth velocity),
  `UPPERCUT`, `DODGE`, `BLOCK`, `SPECIAL`, and `IDLE`, with dwell smoothing,
  release hysteresis, and confidence gating.
- `web/src/vision/gestureCooldown.ts`: Global + per-action cooldown gate.
- Webcam frames **never** leave the browser.

## Keyboard Fallback Controls

| Action | Key |
| --- | --- |
| Move Left / Right | `A` / `D` (or Arrow keys) |
| Block | `S` (or Down Arrow) |
| Normal Punch | `F` |
| Heavy Punch | `G` |
| Uppercut | `H` |
| Dodge | `J` |
| Special Attack | `K` |

## Run Locally

Terminal 1 (Backend):
```powershell
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096
```

Set `GF_WS_ALLOWED_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]`
and `GF_CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]` in `.env`
so the browser origin is allowed.

Terminal 2 (Frontend):
```powershell
cd web
npm run dev
```
Open `http://localhost:5173` in two browser tabs (or two devices on the same LAN).
