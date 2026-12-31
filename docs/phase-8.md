# Phase 8: Online Multiplayer Rooms and Game Synchronization

Phase 8 delivers the full browser-side networking and synchronization layer
connected to the existing authoritative FastAPI WebSocket server (`server/`).

## Architecture

- **Authoritative Server (`server/`)**: Owns room creation (`CREATE_ROOM`), joining
  (`JOIN_ROOM`), quick matchmaking (`FIND_MATCH`/`CANCEL_MATCH`), readiness and
  3-second countdowns (`PLAYER_READY`), combat simulation at 60 Hz, snapshot
  broadcasts at 20 Hz, sequence/timestamp validation, disconnect grace windows
  (15s), and rematch/leave lifecycles.
- **Browser WebSocket Client (`web/src/network/wsClient.ts`)**: Uses the native
  browser `WebSocket` API. Tracks strictly incrementing `seq` numbers, syncs
  estimated `server_time_ms` from every server frame, monitors round-trip latency
  with periodic `PING`/`PONG` heartbeats, automatically reconnects with the
  private `resume_token` on unexpected disconnects, and never sends HP, energy,
  damage, or winner state.
- **Snapshot Interpolation (`web/src/network/interpolator.ts`)**: Buffers
  recent authoritative snapshots, drops out-of-order stale ticks, and linearly
  interpolates fighter `x` positions at a 65 ms render buffer while keeping HP,
  energy, actions, and round status strictly authoritative.

## Protocol Compatibility

Every TypeScript message type in `web/src/types/game.ts` mirrors the Pydantic
schemas in `shared/messages.py` and the snapshot format in `shared/combat.py`:

- Client → Server: `CREATE_ROOM`, `JOIN_ROOM`, `FIND_MATCH`, `CANCEL_MATCH`,
  `LEAVE_ROOM`, `RECONNECT`, `PLAYER_READY`, `PLAYER_ACTION`, `PING`.
- Server → Client: `WELCOME`, `ROOM_CREATED`, `ROOM_JOINED`, `MATCH_FOUND`,
  `RECONNECTED`, `SEARCHING`, `SEARCH_CANCELLED`, `ROOM_LEFT`,
  `MATCH_COUNTDOWN`, `MATCH_STARTED`, `MATCH_RESUMED`, `MATCH_ENDED`,
  `PLAYER_LEFT`, `PLAYER_DISCONNECTED`, `GAME_STATE`, `PONG`, `ERROR`.

## Verification

- `web/src/network/interpolator.test.ts` tests smooth position interpolation
  and out-of-order snapshot rejection.
- `tests/test_multiplayer.py` and `tests/test_matchmaking.py` test live
  loopback WebSocket rooms, countdowns, reconnects, and validation.
