# Phase 10: Testing, Optimization, and Vercel + Render Deployment

## Performance & Security Summary

- **Decoupled Loops**: Canvas rendering runs at 60 fps via `requestAnimationFrame`;
  MediaPipe inference runs throttled (~20 Hz) independently; WebSocket actions
  transmit at ~20 Hz with compact JSON payloads.
- **Origin & CORS Protection**: FastAPI enforces `GF_WS_ALLOWED_ORIGINS` and
  `GF_CORS_ORIGINS`. No localhost URLs are hardcoded in production builds.
- **Server-Authoritative**: All HP, energy, damage, cooldowns, timers, and
  winner states are computed strictly on the server.
- **Browser Camera Privacy**: `Permissions-Policy: camera=(self), microphone=()`
  is configured in `web/vercel.json`. Webcam frames stay local in the browser.

## Deploy Backend on Render

1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint** and select this repo (`render.yaml`
   is preconfigured at the repository root).
3. After Render provisions `gesture-fighter-api`, note its HTTPS URL
   (e.g., `https://gesture-fighter-api.onrender.com`).
4. Set these environment variables in Render once your Vercel URL is known:
   - `GF_CORS_ORIGINS=["https://your-app.vercel.app"]`
   - `GF_WS_ALLOWED_ORIGINS=["https://your-app.vercel.app"]`
5. Verify `GET https://gesture-fighter-api.onrender.com/health` returns `{"status":"ok",...}`.

> Note: The in-memory room manager requires `--workers 1` (already configured in
> `render.yaml`). For multi-instance horizontal scaling later, move room state
> and pub/sub to Redis.

## Deploy Frontend on Vercel

1. In Vercel, import the same GitHub repository.
2. Set **Root Directory** to `web`.
3. Vercel auto-detects Vite using `web/vercel.json`.
4. Add environment variables in Vercel Project Settings:
   - `VITE_WS_URL=wss://gesture-fighter-api.onrender.com/ws`
   - `VITE_API_URL=https://gesture-fighter-api.onrender.com`
5. Deploy. HTTPS is provided automatically by Vercel, which is required for
   browser webcam access (`getUserMedia`).

## Testing Two Players on Different Computers

1. Player 1 opens `https://your-app.vercel.app` on Computer A, enters a name,
   clicks **Camera Setup** to calibrate (or uses Keyboard mode), then clicks
   **Create Room**.
2. Player 1 shares the 6-character room code with Player 2.
3. Player 2 opens `https://your-app.vercel.app` on Computer B, enters a name,
   clicks **Join Room**, and enters the room code.
4. Both players click **Ready to Fight**.
5. After the 3-second server countdown, fight in real time using hand gestures!
6. On match end, click **Rematch** (both players) or **New Opponent**.

## Test Commands

Backend:
```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

Frontend:
```powershell
npm --prefix web test
npm --prefix web run build
```
