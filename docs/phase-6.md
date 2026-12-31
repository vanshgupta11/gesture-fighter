# Phase 6: authoritative WebSocket matches

Phase 6 implements a running FastAPI match server, desktop transport and a basic
two-player online arena. Room-code create/join and ready/rematch controls provide
a usable session boundary for this phase. [Phase 7](phase-7.md) now extends this
baseline with matchmaking, setup/lobby screens, a start countdown, explicit
leave/cancel messages and recoverable session errors. Deployment/load validation
remains Phase 8.

## Architecture and authority

```text
Keyboard or local VisionWorker
             |
   held input + accepted pulses
             |
 WebSocketClient background asyncio loop
             |   JSON actions, sequence, echoed server timestamp
             v
 FastAPI /ws -> strict message validation -> room/session ownership
             |
     shared CombatEngine at 60 Hz
             |
 snapshots at 20 Hz + lifecycle events
             v
 interpolated Pygame arena / lobby / result display
```

The server is the sole owner of online health, energy, action acceptance,
positions, damage, results, round timing and win counts. It uses the same
deterministic combat code verified in local play. The online client renders
snapshots and submits only actions/movement. Neither video nor landmarks are
included in the protocol.

One asyncio event loop owns rooms and simulation. Short state mutations have no
await points, and per-connection writer tasks own socket writes. A slow sender
has a two-second send deadline. Critical messages have a bounded 32-item queue;
periodic game state uses one coalesced latest snapshot, avoiding a backlog of
obsolete snapshots. Client render reads are protected by a thread lock.

The server advances at 60 Hz and broadcasts at approximately 20 Hz. Long server
stalls have bounded catch-up (250 ms), so overloaded servers may slow simulation
rather than spending unbounded time catching up. The desktop refreshes held
movement/block inputs at 10 Hz; their combat lease expires after 350 ms. It sends
attack pulses once. Movement positions interpolate between consecutive server
snapshots over a 50 ms render interval, without extrapolation or local health
prediction. Round/tick ordering rejects older snapshots.

## Protocol

All client messages are JSON text, at most 4096 UTF-8 bytes, validated with
Pydantic discriminated message types and forbidden extra fields. Numeric
sequences/timestamps/movement use strict integer fields; booleans and floats
cannot masquerade as sequence numbers.

| Client message | Fields |
| --- | --- |
| `CREATE_ROOM` | `name` |
| `JOIN_ROOM` | `room_id`, `name` |
| `FIND_MATCH` | `name` (Phase 7 FIFO matchmaking) |
| `CANCEL_MATCH` | no extra fields |
| `LEAVE_ROOM` | no extra fields; release the current seat |
| `RECONNECT` | `room_id`, private `resume_token` |
| `PLAYER_READY` | `ready` boolean, default true |
| `PLAYER_ACTION` | `seq`, `action`, `move` (-1/0/1), `server_time_ms` |
| `PING` | `nonce` |

`PLAYER_ACTION.server_time_ms` echoes a recent timestamp received from the
server, rather than trusting a client's wall clock. The server requires it to
be no more than one second old and not in the future. Each session's sequence
must increase; rejected/stale actions also consume a received new sequence.
Cooldown/recovery/energy/range are then enforced by combat. Duplicate, stale,
invalid or health/damage/winner-injecting messages cannot modify state.

Example input:

```json
{"type":"PLAYER_ACTION","seq":12,"action":"PUNCH","move":0,"server_time_ms":123456789}
```

Server messages include `WELCOME`, `ROOM_CREATED`, `ROOM_JOINED`, `RECONNECTED`,
`GAME_STATE`, `MATCH_STARTED`, `MATCH_ENDED`, `PLAYER_DISCONNECTED`, `PONG` and
`ERROR`. Game/lifecycle messages carry a state snapshot and server timestamp.
Room assignment includes only that player's slot and private resume token.
Tokens are never included in shared game state or log messages. Errors return
short codes/messages without echoing submitted secrets or raw validation data.

## Rooms, readiness, reconnect and limits

Rooms have six-character server-generated codes and two reserved player seats.
Both players must ready before a round begins. Phase 7 adds a configurable
three-second countdown which unready cancels. After an ended round, both must
ready again to restart; combat resets and win counts persist for the same pair.

An unexpected disconnect clears held input and pending attacks, pauses simulation and
reserves the seat for 15 seconds after disconnect detection. The same in-memory
client can resume with its private token and continue its sequence. When both
players are connected again, simulation resumes from the paused clock. If the
deadline expires while the opponent remains connected, the opponent wins by
forfeit. Empty rooms are removed after reservations expire. A completely closed
desktop process does not persist its token; reopening starts a new session.

Phase 7 distinguishes intentional leave from temporary loss: `LEAVE_ROOM`
immediately releases the seat and forfeits an active round. Expired seats can
be filled by a new opponent; that replacement starts a fresh match. Normal
rematches with the same opponent retain win counts.

The transport retries connections with bounded exponential waits, discards
queued attacks across reconnects and starts with neutral held input. It stops
sending action input when snapshots are older than 750 ms. Application ping/pong
provides round-trip latency; WebSocket ping frames also maintain the connection.
Loss detection can take until a socket/heartbeat timeout on a broken network.

Defaults: 100 rooms, three created rooms per address, eight connections per
address, a global connection cap of three times room capacity, 40 incoming
messages per second per connection and five-minute idle lobby expiry. These
are basic process limits; internet-facing infrastructure still needs its own
connection/rate limits. Room codes and resume tokens supply invitation/session
behavior; account login, durable storage and multi-process coordination are not
implemented in this phase.

## Files

- `shared/messages.py`: strict action-only protocol schemas.
- `shared/models.py`, `shared/combat.py`: authoritative simulation data/rules.
- `shared/config.py`, `.env.example`: combat and server limits.
- `server/main.py`: lifespan task, health, HTTP CORS and `/ws` registration.
- `server/room_manager.py`: bounded rooms, seats and private resume tokens.
- `server/game_manager.py`: authority, sequencing, clocks, match ticks and lifecycle.
- `server/combat_engine.py`: shared combat entry point.
- `server/websocket_handler.py`: origin checks, rate limits, reading and writing.
- `client/network/websocket_client.py`: background async transport, retries,
  held refresh, sequence numbers, snapshot ordering/interpolation and RTT.
- `client/game/online.py`: online input, arena and basic lobby/result controls.
- `client/ui/lobby.py`, `client/ui/menu.py`, `client/main.py`: room entry/mode UI.
- `tests/test_messages.py`, `tests/test_multiplayer.py`: validation and live transport.

No new dependency is needed beyond the existing server/client extras.

## Run on one machine

Start the server in its own terminal:

```powershell
Set-Location 'E:\3d folder\python game'
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096
```

Open the first client:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --name Alice
```

The banner shows its room code. Open another terminal and substitute that code:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --room ABC234 --name Bob
```

Both press R to ready. Each keyboard player uses A/D, S, F/G/H, J and K,
regardless of assigned slot. R on the result screen votes for a rematch.
Escape intentionally leaves the room and returns to the menu; an active opponent
wins immediately. The main menu's Play online entry opens the setup form with
quick match, create and join choices.

For gesture-controlled online play:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --gestures --name Alice
.\.venv\Scripts\python.exe -m client.main --online --room ABC234 --gestures --name Bob
```

Each computer uses its own webcam. In the lobby, G changes keyboard/gesture mode.
Gesture mode requires a fresh detected hand before R can ready. C retries the
camera. Camera loss releases input and does not pause the opponent. Use the
Phase 3 debugger to tune gesture accuracy before a match.

## Two computers and production baseline

For a LAN, bind the server to `0.0.0.0` instead of localhost, permit the chosen
TCP port in the host firewall, and give both clients its LAN address:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --server ws://192.168.1.10:8000/ws --name Alice
```

The second client adds `--room CODE`. `GF_SERVER_URL` in `.env` provides the same
configuration without a CLI argument. No firewall or router setting was changed
automatically during development.

Deploy the server with the server dependency extra, one worker, persistent
WebSocket support and TLS termination at a trusted reverse proxy. Set
`GF_ENVIRONMENT=production` and use a `wss://.../ws` URL for remote clients. Pass
WebSocket Upgrade/Connection headers through the proxy and keep its read timeout
longer than the heartbeat intervals. Configure trusted proxy addresses in the
hosting environment; do not trust arbitrary forwarded client-IP headers.

```text
python -m pip install '.[server]'
uvicorn server.main:app --host 0.0.0.0 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096
```

Desktop clients omit the browser Origin header. Any present WebSocket Origin
must match `GF_WS_ALLOWED_ORIGINS` exactly; its default empty array rejects
browser connections. HTTP CORS remains separately controlled by
`GF_CORS_ORIGINS` and does not authorize WebSocket sessions. Resume credentials
are sent inside WebSocket messages; use WSS to protect them in transit. Keep
one worker because rooms/tokens are process memory. Server restarts lose them;
multiple workers require shared coordination before deployment scaling.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m client.main --online --smoke-test
```

The Phase 6 checkpoint passed 94 tests; the current Phase 7 suite passes 115.
Tests start a real ephemeral
Uvicorn server on loopback and use actual WebSocket connections. They verify
create/join/readiness, server-owned damage observed by the opponent, duplicate
and stale rejection, state injection rejection, origin rejection, pause/resume,
forfeit, room capacity and two instances of the actual desktop transport class.
Local combat/gesture integration and the previous vision tests remain passing.
Smoke mode renders without connecting or opening a camera.

Manual checks remain: two physical laptops/webcams, varied real network latency
and loss, live gesture tuning, proxy/TLS deployment and load testing. Those were
not inferred from the loopback/headless checks. The server and desktop clients
are left stopped after verification.

Transport references: [websockets asyncio client](https://websockets.readthedocs.io/en/stable/reference/asyncio/client.html)
and [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/).
