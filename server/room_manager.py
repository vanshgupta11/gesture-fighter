"""Bounded in-memory sessions for the Phase 6 two-client transport."""

import secrets
from dataclasses import dataclass, field

from shared.combat import CombatEngine, CombatRules
from shared.config import Settings
from shared.models import MatchStatus


class RoomError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(slots=True)
class Session:
    slot: int
    name: str
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    connection: object | None = None
    disconnected_ms: int | None = None
    last_seq: int = 0


@dataclass(slots=True)
class Room:
    room_id: str
    owner_ip: str
    engine: CombatEngine
    last_activity_ms: int
    sessions: list[Session | None] = field(default_factory=lambda: [None, None])
    matchmade: bool = False
    countdown_until_ms: int | None = None
    countdown_from: MatchStatus | None = None


class RoomManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.rooms: dict[str, Room] = {}

    def create(self, name: str, ip: str, now_ms: int) -> tuple[Room, Session]:
        if len(self.rooms) >= self.settings.max_rooms:
            raise RoomError("SERVER_FULL", "Server room capacity reached")
        if sum(room.owner_ip == ip for room in self.rooms.values()) >= 3:
            raise RoomError("ROOM_LIMIT", "This address already owns three rooms")
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        while (code := "".join(secrets.choice(alphabet) for _ in range(6))) in self.rooms:
            pass
        room = Room(
            code,
            ip,
            CombatEngine(
                CombatRules.from_settings(self.settings), match_id=code, names=(name, "Waiting...")
            ),
            now_ms,
        )
        room.engine.state.fighters[1].connected = False
        session = Session(0, name)
        room.sessions[0] = session
        self.rooms[code] = room
        return room, session

    def join(self, room_id: str, name: str, now_ms: int) -> tuple[Room, Session]:
        room = self.get(room_id)
        if all(session is not None for session in room.sessions):
            raise RoomError("ROOM_FULL", "Room already has two players")
        if room.engine.state.status not in (MatchStatus.LOBBY, MatchStatus.ENDED):
            raise RoomError("MATCH_IN_PROGRESS", "This room is not accepting new players")
        if room.engine.state.status == MatchStatus.ENDED:
            old = room.engine.state
            names = tuple(item.name if item is not None else "Waiting..." for item in room.sessions)
            room.engine = CombatEngine(room.engine.rules, match_id=room_id, names=names)
            room.engine.state.round_number = old.round_number + 1
            room.engine.state.tick = old.tick
            for index, player in enumerate(room.engine.state.fighters):
                player.connected = room.sessions[index] is not None
        slot = room.sessions.index(None)
        session = Session(slot, name)
        room.sessions[slot] = session
        fighter = room.engine.state.fighters[slot]
        fighter.name, fighter.connected = name, True
        for player in room.engine.state.fighters:
            player.ready = False
        room.last_activity_ms = now_ms
        return room, session

    def get(self, room_id: str) -> Room:
        if room_id not in self.rooms:
            raise RoomError("ROOM_NOT_FOUND", "Room does not exist")
        return self.rooms[room_id]

    def resume(self, room_id: str, token: str, now_ms: int) -> tuple[Room, Session]:
        room = self.get(room_id)
        for session in room.sessions:
            if session is not None and secrets.compare_digest(session.token, token):
                if session.connection is not None:
                    raise RoomError("SESSION_IN_USE", "The previous connection is still active")
                if (
                    session.disconnected_ms is None
                    or now_ms - session.disconnected_ms
                    > self.settings.reconnect_grace_seconds * 1000
                ):
                    break
                return room, session
        raise RoomError("SESSION_EXPIRED", "Cannot resume this player session")
