"""Deterministic room lifecycle and matchmaking checks without a real-time clock."""

import json

import pytest

from server import game_manager as module
from server.game_manager import Connection, GameManager
from shared.config import Settings
from shared.messages import parse_message
from shared.models import MatchStatus


@pytest.fixture
def game(monkeypatch):
    clock = [10000]
    monkeypatch.setattr(module, "server_time_ms", lambda: clock[0])
    manager = GameManager(
        Settings(
            _env_file=None,
            match_start_seconds=0.2,
            reconnect_grace_seconds=1,
            matchmaking_timeout_seconds=10,
        )
    )
    return manager, clock


def client(manager, ip="local"):
    connection = Connection(None, ip)
    manager.connections.add(connection)
    return connection


def command(manager, connection, kind, **fields):
    manager.handle(connection, parse_message(json.dumps({"type": kind, **fields})))


def messages(connection):
    result = []
    while not connection.outbox.empty():
        result.append(connection.outbox.get_nowait())
    if connection.latest_state:
        result.append(connection.latest_state)
        connection.latest_state = None
    return result


def pair(manager):
    one, two = client(manager), client(manager)
    command(manager, one, "FIND_MATCH", name="One")
    command(manager, two, "FIND_MATCH", name="Two")
    return one, two, one.room


def test_fifo_search_deduplicates_cancels_and_never_uses_private_rooms(game):
    manager, _ = game
    private = client(manager)
    command(manager, private, "CREATE_ROOM", name="Private")
    one = client(manager)
    command(manager, one, "FIND_MATCH", name="One")
    command(manager, one, "FIND_MATCH", name="One")
    assert len(manager.waiting) == 1
    assert len(manager.room_manager.rooms) == 1
    command(manager, one, "CANCEL_MATCH")
    assert not manager.waiting
    command(manager, one, "FIND_MATCH", name="One")
    two = client(manager)
    command(manager, two, "FIND_MATCH", name="Two")
    assert one.room is two.room and one.room is not private.room
    assert one.room.matchmade
    assert not manager.waiting
    assert [item["type"] for item in messages(two)].count("MATCH_FOUND") == 1


def test_server_countdown_cancels_on_unready_and_blocks_early_combat(game):
    manager, clock = game
    one, two, room = pair(manager)
    command(manager, one, "PLAYER_READY")
    assert room.engine.state.status == MatchStatus.LOBBY
    command(manager, two, "PLAYER_READY")
    assert room.engine.state.status == MatchStatus.COUNTDOWN
    command(manager, one, "PLAYER_ACTION", seq=1, action="PUNCH", server_time_ms=clock[0])
    assert any(item.get("code") == "ACTION_REJECTED" for item in messages(one))
    command(manager, one, "PLAYER_READY", ready=False)
    assert room.engine.state.status == MatchStatus.LOBBY
    clock[0] += 500
    manager.maintenance(clock[0])
    assert room.engine.state.status == MatchStatus.LOBBY
    command(manager, one, "PLAYER_READY")
    clock[0] += 201
    manager.maintenance(clock[0])
    assert room.engine.state.status == MatchStatus.ACTIVE


def test_intentional_leave_frees_seat_and_invalidates_resume_token(game):
    manager, clock = game
    one, two, room = pair(manager)
    token = one.session.token
    command(manager, one, "LEAVE_ROOM")
    assert one.session is None and one.room is None
    assert room.sessions[0] is None
    assert one.latest_state is None
    replacement = client(manager)
    command(manager, replacement, "JOIN_ROOM", room_id=room.room_id, name="New")
    assert replacement.room is room
    with pytest.raises(ValueError):
        manager.room_manager.resume(room.room_id, token, clock[0])
    command(manager, replacement, "LEAVE_ROOM")
    command(manager, two, "LEAVE_ROOM")
    assert not manager.room_manager.rooms


def test_leave_during_match_forfeits_and_new_opponent_gets_fresh_round(game):
    manager, clock = game
    one, two, room = pair(manager)
    command(manager, one, "PLAYER_READY")
    command(manager, two, "PLAYER_READY")
    clock[0] += 201
    manager.maintenance(clock[0])
    command(manager, one, "LEAVE_ROOM")
    assert room.engine.state.status == MatchStatus.ENDED
    assert room.engine.state.winner == 1
    new = client(manager)
    command(manager, new, "JOIN_ROOM", room_id=room.room_id, name="Replacement")
    assert room.engine.state.status == MatchStatus.LOBBY
    assert room.engine.state.round_number == 2
    assert all(fighter.hp == 100 and not fighter.ready for fighter in room.engine.state.fighters)


def test_disconnect_cancels_countdown_and_expiry_releases_reserved_seat(game):
    manager, clock = game
    one, two, room = pair(manager)
    command(manager, one, "PLAYER_READY")
    command(manager, two, "PLAYER_READY")
    manager.disconnect(one)
    assert room.engine.state.status == MatchStatus.LOBBY
    assert room.sessions[0] is not None
    assert not any(fighter.ready for fighter in room.engine.state.fighters)
    assert manager.room_manager.resume(room.room_id, one.session.token, clock[0])[1] is one.session
    clock[0] += 1001
    manager.maintenance(clock[0])
    assert room.sessions[0] is None


def test_search_disconnect_and_timeout_do_not_leave_orphan_rooms(game):
    manager, clock = game
    one = client(manager)
    command(manager, one, "FIND_MATCH", name="One")
    manager.disconnect(one)
    assert not manager.waiting
    two = client(manager)
    command(manager, two, "FIND_MATCH", name="Two")
    clock[0] += 10001
    manager.maintenance(clock[0])
    assert not manager.waiting and not manager.room_manager.rooms
    assert any(item["type"] == "SEARCH_CANCELLED" for item in messages(two))


def test_rematch_countdown_can_be_cancelled_without_reviving_defeated_fighters(game):
    manager, clock = game
    one, two, room = pair(manager)
    room.engine.start()
    room.engine.state.fighters[0].hp = 0
    room.engine.finish(1, "Knockout")
    command(manager, one, "PLAYER_READY")
    command(manager, two, "PLAYER_READY")
    command(manager, two, "PLAYER_READY", ready=False)
    assert room.engine.state.status == MatchStatus.ENDED
    assert room.engine.state.fighters[0].hp == 0
    command(manager, two, "PLAYER_READY")
    clock[0] += 201
    manager.maintenance(clock[0])
    assert room.engine.state.round_number == 2
    assert room.engine.state.fighters[0].hp == 100
    assert room.engine.state.fighters[1].wins == 1


def test_cancel_after_pairing_preserves_both_players_and_requires_explicit_leave(game):
    manager, _clock = game
    one, two, room = pair(manager)
    command(manager, one, "CANCEL_MATCH")
    assert one.room is room and two.room is room
    assert any(item.get("code") == "ALREADY_MATCHED" for item in messages(one))


def test_full_server_fails_matchmaking_without_leaking_waiters_or_rooms(game):
    manager, _clock = game
    manager.settings = manager.settings.model_copy(update={"max_rooms": 1})
    manager.room_manager.settings = manager.settings
    private = client(manager)
    command(manager, private, "CREATE_ROOM", name="Private")
    one, two = client(manager), client(manager)
    command(manager, one, "FIND_MATCH", name="One")
    command(manager, two, "FIND_MATCH", name="Two")
    assert not manager.waiting
    assert len(manager.room_manager.rooms) == 1
    assert any(item.get("code") == "SERVER_FULL" for item in messages(one))
    assert any(item.get("code") == "SERVER_FULL" for item in messages(two))
