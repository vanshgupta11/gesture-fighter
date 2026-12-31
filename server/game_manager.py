"""Authoritative matches, FIFO matchmaking and explicit room/session lifecycles."""

import asyncio
from collections import Counter, deque
from dataclasses import dataclass, field
from time import monotonic

from server.room_manager import RoomError, RoomManager
from shared.config import Settings
from shared.messages import (
    CancelMatch,
    CreateRoom,
    FindMatch,
    JoinRoom,
    LeaveRoom,
    Ping,
    PlayerAction,
    PlayerReady,
    Reconnect,
)
from shared.models import MatchStatus


def server_time_ms() -> int:
    return int(monotonic() * 1000)


@dataclass(eq=False)
class Connection:
    websocket: object
    ip: str
    outbox: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=32))
    room: object | None = None
    session: object | None = None
    overflow: bool = False
    latest_state: dict | None = None
    available: asyncio.Event = field(default_factory=asyncio.Event)

    def send(self, message: dict):
        if message["type"] == "GAME_STATE":
            self.latest_state = message
        else:
            try:
                self.outbox.put_nowait(message)
            except asyncio.QueueFull:
                self.overflow = True
        self.available.set()

    async def next_message(self):
        while True:
            if not self.outbox.empty():
                return self.outbox.get_nowait()
            if self.latest_state is not None:
                message, self.latest_state = self.latest_state, None
                return message
            self.available.clear()
            await self.available.wait()


class GameManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.room_manager = RoomManager(settings)
        self.connections: set[Connection] = set()
        self.waiting: dict[Connection, tuple[str, int]] = {}
        self.started_ms = server_time_ms()
        self.last_loop_ms = 0
        self.loop_work_ms = deque(maxlen=1024)
        self.counters = Counter()
        self.draining = False

    def statistics(self):
        work = sorted(self.loop_work_ms)
        return {
            "uptime_seconds": round((server_time_ms() - self.started_ms) / 1000, 2),
            "rooms": len(self.room_manager.rooms),
            "connections": len(self.connections),
            "waiting": len(self.waiting),
            "active_matches": sum(
                room.engine.state.status == MatchStatus.ACTIVE
                for room in self.room_manager.rooms.values()
            ),
            "loop_work_p95_ms": round(work[min(len(work) - 1, int(len(work) * 0.95))], 3)
            if work
            else 0,
            "loop_work_max_ms": round(max(work), 3) if work else 0,
            "counters": dict(self.counters),
        }

    def notify(self, connection, kind, **fields):
        connection.send({"type": kind, "server_time_ms": server_time_ms(), **fields})

    def error(self, connection, code, message):
        self.counters[f"error_{code}"] += 1
        self.notify(connection, "ERROR", code=code, message=message)

    def broadcast(self, room, kind="GAME_STATE"):
        now = server_time_ms()
        state = room.engine.snapshot()
        state["lobby"] = {
            "matchmade": room.matchmade,
            "countdown_ms": max(0, (room.countdown_until_ms or now) - now),
            "present": [session is not None for session in room.sessions],
            "reconnect_ms": [
                max(
                    0,
                    round(
                        self.settings.reconnect_grace_seconds * 1000
                        - (now - session.disconnected_ms)
                    ),
                )
                if session and session.disconnected_ms is not None
                else 0
                for session in room.sessions
            ],
        }
        payload = {"type": kind, "state": state, "server_time_ms": now}
        for session in room.sessions:
            if session and session.connection is not None:
                session.connection.send(payload)

    def _attach(self, connection, room, session, kind):
        self.waiting.pop(connection, None)
        connection.latest_state = None
        connection.room, connection.session = room, session
        session.connection, session.disconnected_ms = connection, None
        room.engine.state.fighters[session.slot].connected = True
        self.notify(
            connection,
            kind,
            room_id=room.room_id,
            slot=session.slot,
            resume_token=session.token,
            last_seq=session.last_seq,
        )

    def _cancel_countdown(self, room, *, clear_ready=False):
        if room.engine.state.status == MatchStatus.COUNTDOWN:
            room.engine.state.status = room.countdown_from or MatchStatus.LOBBY
        room.countdown_until_ms = room.countdown_from = None
        if clear_ready:
            for fighter in room.engine.state.fighters:
                fighter.ready = False

    def _start_round(self, room):
        rematch = room.countdown_from == MatchStatus.ENDED
        room.countdown_until_ms = room.countdown_from = None
        if rematch:
            room.engine.restart()
        else:
            room.engine.start()
        for fighter in room.engine.state.fighters:
            fighter.ready = False
        self.broadcast(room, "MATCH_STARTED")

    def _release_seat(self, room, session, reason):
        self._cancel_countdown(room, clear_ready=True)
        other = room.sessions[1 - session.slot]
        if room.engine.state.status in (MatchStatus.ACTIVE, MatchStatus.PAUSED):
            room.engine.finish(other.slot if other else None, reason)
            self.broadcast(room, "MATCH_ENDED")
        room.sessions[session.slot] = None
        fighter = room.engine.state.fighters[session.slot]
        fighter.connected = fighter.ready = False
        if room.engine.state.status == MatchStatus.LOBBY:
            fighter.name = "Waiting..."
        session.connection, session.disconnected_ms = None, None
        room.last_activity_ms = server_time_ms()
        self.broadcast(room, "PLAYER_LEFT")
        if not any(room.sessions):
            self.room_manager.rooms.pop(room.room_id, None)

    def _leave(self, connection):
        self.waiting.pop(connection, None)
        room, session = connection.room, connection.session
        connection.room = connection.session = connection.latest_state = None
        if room is not None and session is not None:
            # Remove the leaving socket before broadcasts so it cannot receive stale room state.
            session.connection = None
            self._release_seat(room, session, "Opponent left the room")
        self.notify(connection, "ROOM_LEFT")

    def _match_waiters(self):
        while len(self.waiting) >= 2:
            first, second = tuple(self.waiting)[:2]
            first_name, _ = self.waiting[first]
            second_name, _ = self.waiting[second]
            try:
                room, host = self.room_manager.create(first_name, first.ip, server_time_ms())
                room.matchmade = True
                _, guest = self.room_manager.join(room.room_id, second_name, server_time_ms())
            except RoomError as exc:
                for connection in (first, second):
                    self.waiting.pop(connection, None)
                    self.error(connection, exc.code, str(exc))
                continue
            self._attach(first, room, host, "MATCH_FOUND")
            self._attach(second, room, guest, "MATCH_FOUND")
            self.broadcast(room)

    def handle(self, connection: Connection, message):
        now = server_time_ms()
        try:
            if isinstance(message, Ping):
                self.notify(connection, "PONG", nonce=message.nonce)
                return
            if isinstance(message, LeaveRoom):
                self._leave(connection)
                return
            if isinstance(message, CancelMatch):
                if connection.session is not None:
                    raise RoomError("ALREADY_MATCHED", "Match found; leave the room to cancel it")
                self.waiting.pop(connection, None)
                self.notify(connection, "SEARCH_CANCELLED", message="Search cancelled")
                return
            if isinstance(message, (CreateRoom, JoinRoom, Reconnect, FindMatch)):
                if connection.session is not None:
                    raise RoomError("ALREADY_JOINED", "Leave the current room first")
                if isinstance(message, FindMatch):
                    if connection not in self.waiting:
                        self.waiting[connection] = (message.name, now)
                    self.notify(connection, "SEARCHING", message="Waiting for another player")
                    self._match_waiters()
                    return
                self.waiting.pop(connection, None)
                if isinstance(message, CreateRoom):
                    room, session = self.room_manager.create(message.name, connection.ip, now)
                    kind = "ROOM_CREATED"
                elif isinstance(message, JoinRoom):
                    room, session = self.room_manager.join(message.room_id, message.name, now)
                    kind = "ROOM_JOINED"
                else:
                    room, session = self.room_manager.resume(
                        message.room_id, message.resume_token, now
                    )
                    kind = "RECONNECTED"
                self._attach(connection, room, session, kind)
                if room.engine.state.status == MatchStatus.PAUSED and all(
                    item and item.connection is not None for item in room.sessions
                ):
                    room.engine.state.status = MatchStatus.ACTIVE
                    self.broadcast(room, "MATCH_RESUMED")
                self.broadcast(room)
                return
            if connection.session is None:
                raise RoomError("NOT_JOINED", "Create, join or find a room first")
            room, session = connection.room, connection.session
            room.last_activity_ms = now
            if isinstance(message, PlayerReady):
                if room.engine.state.status not in (
                    MatchStatus.LOBBY,
                    MatchStatus.ENDED,
                    MatchStatus.COUNTDOWN,
                ):
                    raise RoomError("NOT_IN_LOBBY", "Ready is only accepted before a round")
                room.engine.state.fighters[session.slot].ready = message.ready
                if not message.ready:
                    self._cancel_countdown(room)
                elif (
                    room.engine.state.status != MatchStatus.COUNTDOWN
                    and all(item and item.connection is not None for item in room.sessions)
                    and all(fighter.ready for fighter in room.engine.state.fighters)
                ):
                    room.countdown_from = room.engine.state.status
                    room.countdown_until_ms = now + round(self.settings.match_start_seconds * 1000)
                    room.engine.state.status = MatchStatus.COUNTDOWN
                    if self.settings.match_start_seconds == 0:
                        self._start_round(room)
                    else:
                        self.broadcast(room, "MATCH_COUNTDOWN")
                self.broadcast(room)
            elif isinstance(message, PlayerAction):
                if message.seq <= session.last_seq:
                    raise RoomError("STALE_SEQUENCE", "Duplicate or out-of-order action")
                session.last_seq = message.seq
                if not 0 <= now - message.server_time_ms <= 1000:
                    raise RoomError(
                        "STALE_ACTION", "Action does not reference a recent server timestamp"
                    )
                ok, reason = room.engine.submit(session.slot, message.action, move=message.move)
                if not ok:
                    raise RoomError("ACTION_REJECTED", reason)
                self.counters["accepted_inputs"] += 1
        except RoomError as exc:
            self.error(connection, exc.code, str(exc))

    def disconnect(self, connection):
        self.connections.discard(connection)
        self.waiting.pop(connection, None)
        if connection.session is None or connection.session.connection is not connection:
            return
        room, session = connection.room, connection.session
        session.connection, session.disconnected_ms = None, server_time_ms()
        fighter = room.engine.state.fighters[session.slot]
        fighter.connected = False
        self._cancel_countdown(room, clear_ready=True)
        room.engine.pause()
        self.broadcast(room, "PLAYER_DISCONNECTED")

    def maintenance(self, now):
        for connection, (_name, entered) in tuple(self.waiting.items()):
            if now - entered >= self.settings.matchmaking_timeout_seconds * 1000:
                self.waiting.pop(connection, None)
                self.notify(connection, "SEARCH_CANCELLED", message="Search timed out; try again")
        for room_id, room in list(self.room_manager.rooms.items()):
            for session in tuple(room.sessions):
                if (
                    session
                    and session.connection is None
                    and session.disconnected_ms is not None
                    and (
                        now - session.disconnected_ms > self.settings.reconnect_grace_seconds * 1000
                    )
                ):
                    self._release_seat(room, session, "Opponent disconnected")
            if room_id not in self.room_manager.rooms:
                continue
            if room.countdown_until_ms is not None and now >= room.countdown_until_ms:
                self._start_round(room)
            if room.engine.state.status in (MatchStatus.LOBBY, MatchStatus.ENDED) and (
                now - room.last_activity_ms > self.settings.room_idle_seconds * 1000
            ):
                for session in room.sessions:
                    if session and session.connection is not None:
                        connection = session.connection
                        connection.room = connection.session = connection.latest_state = None
                        self.error(
                            connection, "ROOM_EXPIRED", "Idle room expired; create or find another"
                        )
                del self.room_manager.rooms[room_id]

    async def run(self):
        previous, accumulator, broadcast_at = monotonic(), 0.0, 0.0
        while True:
            now = monotonic()
            self.last_loop_ms = int(now * 1000)
            accumulator += min(now - previous, 0.25)
            previous = now
            self.maintenance(int(now * 1000))
            while accumulator >= 1 / 60:
                for room in self.room_manager.rooms.values():
                    before = room.engine.state.status
                    room.engine.advance(1000 / 60)
                    if (
                        before != MatchStatus.ENDED
                        and room.engine.state.status == MatchStatus.ENDED
                    ):
                        self.broadcast(room, "MATCH_ENDED")
                accumulator -= 1 / 60
            if now >= broadcast_at:
                for room in self.room_manager.rooms.values():
                    self.broadcast(room)
                broadcast_at = now + 1 / 20
                self.counters["broadcast_cycles"] += 1
            self.loop_work_ms.append((monotonic() - now) * 1000)
            await asyncio.sleep(0.004)
