# Phase 7: matchmaking, lobbies and session lifecycle

Phase 7 extends the working Phase 6 authoritative server and desktop transport.
It adds a complete online setup/lobby flow, FIFO quick matching, a cancellable
start countdown, recoverable room errors, intentional leave and seat reuse.
The combat rules and local gesture pipeline remain compatible.

## Architecture and module communication

```text
Main menu -> OnlineSetupScreen
               | name / server / room / input mode
               v
         WebSocketClient background thread
               | CREATE_ROOM / JOIN_ROOM / FIND_MATCH
               v
     GameManager -> RoomManager / waiting connection queue
               | private assignment + shared lobby snapshot
               v
     OnlineLobbyScreen -> PLAYER_READY / cancel / leave
               |
        server-owned countdown
               v
     authoritative combat -> result/rematch lobby
```

The server retains a single event-loop owner for match state and a bounded
per-connection transport. Matchmaking allocates a room only after two waiting
players are available. It uses arrival order and never inserts searchers into
private invitation rooms. There is no rating/rank filter in this phase.

`RoomManager` owns seats, private resume tokens and room capacity. `GameManager`
owns the waiting queue, countdown deadlines, readiness, leave/disconnect policy
and broadcasts. `CombatEngine` still owns every online combat value. The Pygame
screens render snapshots and request changes through the transport; they do not
start a round or change a result themselves.

## Setup and lobby experience

Choose **Play online** from the main menu. The form accepts player name, server
WebSocket URL, optional room code and keyboard/gesture input. Quick match,
Create private room and Join room have separate buttons. Names and addresses
are validated before a transport is started, with inline feedback on errors.
Tab switches fields; Ctrl+A selects a value; Ctrl+V pastes if the platform
clipboard is available. The form supports keyboard and scaled mouse hit testing.

The lobby shows both player names, your assigned side, connection/ready states,
win counts, health, room code and round-trip latency. Copy room code uses the
clipboard only when explicitly clicked (or Ctrl+C); failures show the code for
manual copying. Both 1280x720 and 640x360 layouts are supported.

| Screen/state | Available behavior |
| --- | --- |
| Connecting/retrying | Show connection/retry status, retry a backoff, change setup or leave |
| Finding an opponent | Show elapsed wait, cancel search or leave |
| Room lobby | Invite by code, change input, ready/unready, retry camera or leave |
| Countdown | Show server time remaining; unready cancels the start |
| Active round | Send bounded input and render authoritative combat |
| Reconnecting/paused | Show the missing seat's grace time and paused round |
| Round complete | Winner/reason, ready for rematch, find another opponent or leave |
| Invalid/full/expired room | Show an error and allow retry, quick match, create or setup changes |

The desktop connection remains usable after a bad room code or full room. A new
room/search does not require restarting the application. Returning to setup
retains the previously chosen form values. Server address/room/name can also
be supplied with the preserved Phase 6 CLI options.

## Matchmaking and cancellation

`FIND_MATCH` carries a validated player name. The server stores one waiting
entry per connection, acknowledges `SEARCHING`, and pairs the oldest two into
a new two-seat room. `MATCH_FOUND` privately assigns each player's slot and
resume token. Shared snapshots contain player/lobby data and never those tokens.
Private-room capacity and IP/connection limits still apply to matchmaking.

`CANCEL_MATCH` removes a waiting entry. Searching disconnects also remove it;
no empty room is left behind. A configurable 120-second deadline cancels an
unmatched search. If room creation fails for a pair, both receive the capacity
error and neither remains silently queued.

If pairing wins the race against cancellation, the server returns
`ALREADY_MATCHED` and preserves both seats. The client shows the assignment and
the user can explicitly leave. This avoids cancelling a different/new session
through an old search request. A reconnecting searcher receives a new FIFO
position because its previous socket's entry was removed.

## Readiness and server countdown

Both ready votes begin a three-second server-controlled countdown. Its remaining
time is included in snapshots; the client displays it without advancing combat.
Input submitted during the countdown cannot modify health or positions.
Unready cancels the countdown, and disconnect clears both votes. Changing input
mode also unreadies the local player.

Gesture mode requires a fresh detected hand before readying. If tracking becomes
unavailable before start, the desktop withdraws its vote at a bounded rate.
R/Enter and the Ready button toggle readiness; G changes input in the lobby;
C retries capture. Active camera problems release input without pausing an
opponent's game.

Rematches use the same countdown. Cancelling a rematch restores the result
screen and does not revive fighters. Combat resets only when the server starts
the next round; scores persist for the same two players.

## Leave, disconnect and reconnect

`LEAVE_ROOM` is an explicit withdrawal. It removes the player immediately,
invalidates that seat's resume token, and awards an active/paused round to the
remaining opponent. Lobby withdrawal cancels any countdown and frees the seat
without a forfeit. Empty rooms disappear immediately when no reservations remain.
Normal menu/window exits send leave and briefly wait for acknowledgement.

An unexpected socket loss keeps the prior 15-second reconnect policy: active
combat pauses, pending actions/held input clear, and the seat remains reserved.
The desktop retries with its in-memory token and resumes its slot/sequence.
The peer sees the server's reconnect deadline. If the deadline expires, an
active opponent wins by forfeit and the reserved seat is released. A reconnect
during a pre-match countdown returns to an unready lobby.

A new opponent may join a vacant lobby or completed room by code. Replacing an
opponent creates fresh combat state and scores, increments the round generation,
and requires fresh ready votes. A rematch with the same pair retains scores.
The result screen's Find new opponent control leaves the old room, waits for
acknowledgement, then begins another search on the same connection.

The client clears old-room state, interpolation history, queued attacks and
transport sequence appropriately when changing sessions. It accepts state only
for the current room and orders it by round/tick. Server timestamps reset on a
new WebSocket welcome, so an older server clock cannot poison future input after
a connection change. Tokens remain private and are not written to disk; closing
the process loses its token. Server restart still loses all in-memory rooms.

## Phase 6 gaps addressed

- Explicit exit now frees a seat rather than consuming its reconnect grace.
- Expired completed-match seats can accept a replacement player.
- Malformed/full/missing room errors can be corrected on a live transport.
- Old room snapshots cannot replace a new room's state after leave/rejoin.
- Queued attacks are suppressed while changing sessions and across reconnects.
- Automatic reconnect has been tested through the actual desktop transport by
  forcing a server-side WebSocket close, in addition to raw protocol tests.
- The 60 Hz authority, 20 Hz coalesced snapshots, strict action validation,
  stale/duplicate rejection, input leases, origin checks and rate limits remain.

## Exact files created or modified

| File | Responsibility |
| --- | --- |
| `shared/messages.py` | `FIND_MATCH`, `CANCEL_MATCH`, `LEAVE_ROOM` schemas |
| `shared/models.py` | `COUNTDOWN` match state |
| `shared/config.py`, `.env.example` | Countdown/search deadline configuration |
| `server/room_manager.py` | Matchmaking metadata, countdown fields, reusable seats |
| `server/game_manager.py` | FIFO pairing, countdown, leave/expiry, lobby broadcasts |
| `client/network/websocket_client.py` | Reusable session commands, recovery, graceful stop |
| `client/ui/online_widgets.py` | Scaled canvas/buttons, hit testing, explicit room-code copy |
| `client/ui/lobby.py` | Setup form and lobby/search/reconnect/result screens |
| `client/game/online.py` | Screen flow, input-mode switching and preflight readiness |
| `client/ui/menu.py`, `client/main.py` | Play online and new CLI modes |
| `tests/test_matchmaking.py` | Deterministic matchmaking/countdown/session policy tests |
| `tests/test_online_ui.py` | Input validation, scaling and control availability |
| `tests/test_multiplayer.py` | Live quick match, room reuse, error recovery, auto-resume |
| `README.md`, `docs/phase-6.md`, `docs/phase-7.md` | Current instructions and architecture |

No new package or model is required. The existing dependency lock remains valid.

## Install and run

For an already configured workspace, use the existing `.venv`. A fresh checkout
can run `.\scripts\bootstrap.ps1` as described in the main README. Then start
the backend in one terminal:

```powershell
Set-Location 'E:\3d folder\python game'
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets-sansio --ws-max-size 4096
```

Open the full online setup form:

```powershell
.\.venv\Scripts\python.exe -m client.main --online-setup
```

Or start two quick-match clients from separate terminals:

```powershell
.\.venv\Scripts\python.exe -m client.main --matchmake --name Alice
.\.venv\Scripts\python.exe -m client.main --matchmake --name Bob
```

Add `--gestures` for webcam controls, or choose gestures in the form/lobby.
Each player readies when comfortable; the server starts after the countdown.

Private invitations remain compatible:

```powershell
.\.venv\Scripts\python.exe -m client.main --online --name Alice
.\.venv\Scripts\python.exe -m client.main --online --room ABC234 --name Bob
```

Replace the example code with the one displayed by the creator. For two
computers, use the same reachable server URL in both forms or with `--server`.
Bind the host to `0.0.0.0` for a LAN and permit the selected TCP port in its
firewall. Public hosting needs WSS and persistent WebSocket proxy support;
the Phase 6 deployment baseline still applies. No firewall/cloud settings were
changed automatically.

New configuration defaults:

```dotenv
GF_MATCH_START_SECONDS=3
GF_MATCHMAKING_TIMEOUT_SECONDS=120
```

Countdown can be configured from 0 to 10 seconds; zero provides immediate start
for test/development scenarios. Search timeout accepts 10 to 600 seconds.
Existing `.env` files are preserved and use defaults for absent values. Other
room, reconnect, origin and abuse limits remain in `.env.example`.

## Verification and remaining checks

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m client.main --online-setup --smoke-test
.\.venv\Scripts\python.exe -m client.main --matchmake --smoke-test
.\.venv\Scripts\python.exe -m client.main --online --gestures --smoke-test
```

The suite passed **115 tests**. New tests cover FIFO/dedup/cancel behavior,
private-room isolation, capacity failure without orphan rooms, ready/countdown
cancellation, early-action rejection, leave/token invalidation, expired seat
reuse, rematch reset timing, form validation and scaled UI controls. Live
loopback Uvicorn/WebSocket tests cover the actual desktop transport's quick
match, cancel, room reuse, recoverable join error and automatic reconnect.
Earlier combat/gesture/vision tests remain passing.

Setup, searching and countdown screens were rendered and visually checked at
1280x720 and 640x360. Smoke modes open neither a webcam nor a server connection.
The live transport tests shut down their ephemeral servers and clients.

Still requiring manual checks: physical webcam accuracy/permissions, gesture
readiness during a real camera interruption, OS clipboard behavior, two physical
laptops, real internet loss/latency, load and a deployed TLS/proxy path. Phase 8
will address broader integration/performance/deployment work. The project is
left stopped after verification.
