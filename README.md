# Gesture Fighter

A Python/Pygame fighting game with local webcam gesture recognition and an
authoritative FastAPI WebSocket server. **Phases 1-7 are implemented.**

Available now: local keyboard versus, CPU practice, gesture-controlled practice,
gesture debugging, and two-client online matches with room codes, ready/rematch
controls, quick matchmaking, a setup form and lobby, a cancellable start
countdown, server-owned combat, snapshot interpolation and in-process reconnect.
Live webcam accuracy and two-laptop internet deployment still require manual
validation. Deployment, broader integration and load work remain Phase 8.

## Setup

Use 64-bit Python 3.12. This workspace already has `.venv`, dependencies and a
verified Hand Landmarker model. To reproduce the setup with the installed uv:

```powershell
Set-Location 'E:\3d folder\python game'
.\scripts\bootstrap.ps1
```

The script keeps Python/cache/environment local, preserves an existing `.env`,
installs `uv.lock`, downloads/verifies the pinned model and checks native imports
and real model inference without opening the camera. If PowerShell script
execution is disabled, run its commands directly:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path (Get-Location) '.python'
uv sync --locked --all-extras
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m scripts.download_hand_model
.\.venv\Scripts\python.exe -m scripts.check_setup
.\.venv\Scripts\python.exe -m scripts.check_vision
```

With an existing Python 3.12 installation, the pip alternative is:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m scripts.download_hand_model
```

Install Python from [Python.org](https://www.python.org/downloads/windows/) if
needed. Use its executable's absolute path if `py` is unavailable. The pip path
resolves manifest ranges; `uv sync --locked` reproduces the exact lock resolution.
Only the contrib OpenCV distribution is installed; avoid installing another
OpenCV/headless distribution into the same environment because they share `cv2`.

## Run locally

```powershell
.\.venv\Scripts\python.exe -m client.main
```

Choose a mode using the menu's mouse buttons or numbered keys. Direct commands:

```powershell
.\.venv\Scripts\python.exe -m client.main --local
.\.venv\Scripts\python.exe -m client.main --practice
.\.venv\Scripts\python.exe -m client.main --gestures
.\.venv\Scripts\python.exe -m client.main --gesture-debug
.\.venv\Scripts\python.exe -m client.main --camera-only
```

Keyboard controls:

| Input | Player 1 / online keyboard player | Local Player 2 |
| --- | --- | --- |
| Move | A / D | Left / Right |
| Block | S | Right Shift |
| Punch | F | U |
| Heavy | G | I |
| Uppercut | H | O |
| Dodge | J | P |
| Special | K | L |

Local R restarts; online R readies/votes for rematch. Escape returns to the menu.
Gesture practice automatically approaches the opponent. Fist/palm/fast thrust/
upward fist/backward hand/both hands raised map to punch/block/heavy/uppercut/
dodge/special. Open briefly to rearm attacks. C retries a combat camera; R
retries in the standalone debugger. See [gesture details](docs/phase-3.md).

## Run online

Start the backend in one terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096
```

Start a creator client in another terminal:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --name Alice
```

Use the displayed six-character room code for the other client:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --room ABC234 --name Bob
```

Both players press R to ready. Add `--gestures` to either command for local webcam
controls, or use G in the lobby to change input mode. Each online keyboard player
uses Player 1's bindings, regardless of assigned side. Both must ready again for
a rematch. A three-second server countdown begins when both are ready; unready
cancels it. Unexpected disconnects reserve seats for 15 seconds after detection.
Leaving through the UI releases the seat immediately and forfeits an active round.

For the full setup UI, choose **Play online** from the menu, or run:

```powershell
.\.venv\Scripts\python.exe -m client.main --online-setup
```

Enter a name/server address and select keyboard or gestures. Choose Quick match,
Create private room or Join room. The lobby shows both players, ready states,
countdown and reconnection deadlines. Room-code copy, search cancellation,
unready, rematch and new-opponent controls work without restarting the client.
Incorrect/full room errors can be corrected on the same connection.

To automatically pair two clients, run this command on each computer against
the same server (add `--gestures` if desired):

```powershell
.\.venv\Scripts\python.exe -m client.main --matchmake --name Alice
```

Quick match pairs waiting players in arrival order and creates a separate room.
It never fills someone else's private room. See [Phase 7](docs/phase-7.md).

For two computers, bind the server to `0.0.0.0`, permit its TCP port in the host
firewall and use `--server ws://SERVER_LAN_IP:8000/ws` on clients. Public hosting
needs TLS/WSS and a proxy supporting persistent WebSockets. See the
[Phase 6 guide](docs/phase-6.md) for protocol, limits and production startup.
No firewall/router settings or cloud resources are changed automatically.

Health is available at `http://127.0.0.1:8000/health`, development API docs at
`http://127.0.0.1:8000/docs`. In-memory rooms require one server worker. Server
restarts lose rooms and resume tokens; a closed desktop process does not persist
its private resume token.

## Architecture and configuration

- `shared/`: action names, strict message schemas, settings, game state and the
  deterministic combat engine shared by local play and the authoritative server.
- `client/vision/`: capture, MediaPipe Tasks tracking, geometry/motion detection,
  temporal confirmation, cooldowns and accepted action events. Frames stay local.
- `client/game/`: input adapters, practice opponent, sprites, rendering and loops.
- `client/network/`: background async transport and snapshot interpolation.
- `client/ui/`: mode menu, room entry and camera/gesture debugging.
- `server/`: room/session ownership, match ticking, validation and WebSockets.
- `scripts/`, `tests/`, `assets/`, `docs/`: setup, verification, art/model provenance
  and phase-specific architecture/file maps.

Client inputs never set online health, energy, damage or winners. The server
rejects extra fields, invalid actions, duplicate sequences and actions referencing
stale server timestamps. It enforces range, energy, recovery and cooldowns before
broadcasting state. Rendering runs independently of capture and network I/O.

Copy `.env.example` to `.env` if absent. Values are validated, process environment
variables take priority, and the file is located relative to the project root.
Existing files are preserved; newly added settings have defaults. Restart the
relevant process after changes. Important groups:

- `GF_CAMERA_*`, `GF_PREVIEW_MIRROR`, model thresholds/path: local camera/tracking.
- `GF_GESTURE_*`: local recognition, dwell, release and gesture cooldowns.
- `GF_*_DAMAGE`, `GF_MAX_HP`, energy/block/round settings and
  `GF_COMBAT_*_COOLDOWN_MS`: actual combat rules, owned by the server online.
- `GF_SERVER_URL`, room/connection/reconnect limits: transport and sessions.
- `GF_CORS_ORIGINS`: HTTP browser CORS. `GF_WS_ALLOWED_ORIGINS`: separately allowed
  WebSocket browser origins. Desktop clients omit Origin; the default empty
  WebSocket allowlist rejects browser-origin connections.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m scripts.check_vision
.\.venv\Scripts\python.exe -m client.main --local --smoke-test
.\.venv\Scripts\python.exe -m client.main --gestures --smoke-test
.\.venv\Scripts\python.exe -m client.main --online --smoke-test
.\.venv\Scripts\python.exe -m client.main --online-setup --smoke-test
.\.venv\Scripts\python.exe -m client.main --matchmake --smoke-test
```

The integration suite passed **115 tests**, including real loopback Uvicorn/
WebSocket matches, quick-match/cancel/room reuse, countdown cancellation,
recoverable join errors and automatic desktop transport reconnection. Native model
checks on public palm/fist photographs confirmed block/punch. Arena/result and
debug layouts were rendered without hardware. Smoke modes never open a webcam
or connect to a server. The original `--setup-only` mode is also retained.

Physical webcam performance, gesture motion accuracy, two-laptop network behavior
and a production proxy/TLS deployment still need manual verification. In
particular, forward/backward motion estimates apparent palm size and can be
confused by hand rotation. Tests establish implementation behavior on the given
fixtures, rather than recognition accuracy across users and camera conditions.

## Phase guides

1. Project setup is described above.
2. [Webcam and hand tracking](docs/phase-2.md).
3. [Gesture recognition and debugging](docs/phase-3.md).
4. [Local fighting simulation](docs/phase-4.md).
5. [Gesture-controlled combat](docs/phase-5.md).
6. [Authoritative WebSocket matches](docs/phase-6.md).
7. [Matchmaking, lobbies and session lifecycle](docs/phase-7.md).
8. [Online multiplayer rooms & browser synchronization](docs/phase-8.md).
9. [Complete browser frontend-backend integration](docs/phase-9.md).
10. [Testing, optimization & Vercel/Render deployment](docs/phase-10.md).

Earlier phase guides describe their delivery checkpoints. Use this README and
the current CLI options for the latest entry points.

## Browser web client (zero-install)

A full React + TypeScript + Vite + Tailwind CSS + HTML5 Canvas + MediaPipe
Tasks Vision JS client lives in `web/`. It connects directly to the same
authoritative FastAPI WebSocket backend (`server/`).

```powershell
# Terminal 1: allow Vite dev origin and start FastAPI
$env:GF_WS_ALLOWED_ORIGINS = '["http://localhost:5173","http://127.0.0.1:5173"]'
$env:GF_CORS_ORIGINS = '["http://localhost:5173","http://127.0.0.1:5173"]'
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096

# Terminal 2: start browser frontend
npm --prefix web install
npm --prefix web run dev
```

Open `http://localhost:5173`. Production deployment configs are included in
`render.yaml` (Render backend) and `web/vercel.json` (Vercel frontend). See
[Phase 10](docs/phase-10.md) for deployment and two-computer testing steps.
