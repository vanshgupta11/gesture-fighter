"""Real loopback WebSockets exercise the ASGI lifecycle and authoritative matches."""

import asyncio
import json
import socket
import threading
import time

import pytest
import uvicorn
from websockets.asyncio.client import connect

from server.main import create_app
from server.room_manager import RoomError, RoomManager
from shared.config import Settings


@pytest.fixture
def live_server(request):
    settings = Settings(
        _env_file=None,
        max_rooms=10,
        reconnect_grace_seconds=1,
        match_start_seconds=getattr(request, "param", 0),
    )
    app = create_app(settings)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="websockets-sansio"))
    loops = []

    async def serve():
        loops.append(asyncio.get_running_loop())
        await server.serve(sockets=[listener])

    thread = threading.Thread(target=lambda: asyncio.run(serve()), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    app.state.game_manager.test_loop = loops[0]
    yield f"ws://127.0.0.1:{listener.getsockname()[1]}/ws", app.state.game_manager
    server.should_exit = True
    thread.join(timeout=5)
    listener.close()
    assert not thread.is_alive()


async def receive(websocket, kind, predicate=lambda _: True):
    async with asyncio.timeout(4):
        while True:
            packet = json.loads(await websocket.recv())
            if packet["type"] == kind and predicate(packet):
                return packet


async def send(websocket, **message):
    await websocket.send(json.dumps(message))


def await_condition(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.01)
    raise AssertionError("Timed out waiting for multiplayer state")


def test_rooms_capacity_and_session_tokens():
    manager = RoomManager(Settings(_env_file=None, max_rooms=1))
    room, first = manager.create("One", "127.0.0.1", 0)
    _, second = manager.join(room.room_id, "Two", 0)
    assert first.token != second.token
    with pytest.raises(RoomError, match="two players"):
        manager.join(room.room_id, "Three", 0)
    with pytest.raises(RoomError, match="capacity"):
        manager.create("Other", "elsewhere", 0)


def test_two_clients_authority_duplicate_rejection_and_reconnect(live_server):
    url, _manager = live_server

    async def scenario():
        async with connect(url, proxy=None) as one, connect(url, proxy=None) as two:
            await send(one, type="CREATE_ROOM", name="One")
            assigned = await receive(one, "ROOM_CREATED")
            await send(two, type="JOIN_ROOM", room_id=assigned["room_id"], name="Two")
            await receive(two, "ROOM_JOINED")
            await send(one, type="PLAYER_READY")
            await send(two, type="PLAYER_READY")
            started = await receive(one, "MATCH_STARTED")
            await receive(two, "MATCH_STARTED")
            action = dict(
                type="PLAYER_ACTION",
                seq=1,
                action="PUNCH",
                server_time_ms=started["server_time_ms"],
            )
            await send(one, **action)
            damaged = await receive(
                two, "GAME_STATE", lambda packet: packet["state"]["fighters"][1]["hp"] < 100
            )
            assert damaged["state"]["fighters"][1]["hp"] == 90
            await send(one, **action)
            error = await receive(one, "ERROR")
            assert error["code"] == "STALE_SEQUENCE"
            await send(one, type="PLAYER_ACTION", seq=2, action="PUNCH", server_time_ms=0)
            assert (await receive(one, "ERROR"))["code"] == "STALE_ACTION"
            await send(one, type="PLAYER_ACTION", seq=3, action="PUNCH", server_time_ms=0, hp=0)
            assert (await receive(one, "ERROR"))["code"] == "INVALID_MESSAGE"
            await one.close()
            paused = await receive(two, "PLAYER_DISCONNECTED")
            assert paused["state"]["status"] == "PAUSED"
            async with connect(url, proxy=None) as resumed:
                await send(
                    resumed,
                    type="RECONNECT",
                    room_id=assigned["room_id"],
                    resume_token=assigned["resume_token"],
                )
                session = await receive(resumed, "RECONNECTED")
                assert session["last_seq"] == 2
                assert (await receive(resumed, "GAME_STATE"))["state"]["status"] == "ACTIVE"
            ended = await receive(two, "MATCH_ENDED")
            assert ended["state"]["winner"] == 1

    asyncio.run(scenario())


def test_desktop_transport_two_clients_deliver_server_owned_damage(live_server):
    from client.network.websocket_client import WebSocketClient
    from shared.actions import Action

    url, _manager = live_server
    one, two = WebSocketClient(url, name="Desktop One"), None

    def wait_for(predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            value = predicate()
            if value:
                return value
            time.sleep(0.02)
        raise AssertionError("Desktop transport did not reach the expected state")

    try:
        one.start()
        wait_for(lambda: one.snapshot()["connected"] and one.snapshot()["state"])
        two = WebSocketClient(url, name="Desktop Two", room_id=one.snapshot()["room_id"])
        two.start()
        wait_for(lambda: two.snapshot()["connected"] and two.snapshot()["state"])
        one.ready()
        two.ready()
        wait_for(lambda: one.snapshot()["state"]["status"] == "ACTIVE")
        assert one.send_action(Action.PUNCH)
        wait_for(lambda: two.snapshot()["state"]["fighters"][1]["hp"] == 90)
        assert one.snapshot()["state"]["fighters"][0]["hp"] == 100
        one.stop()
        wait_for(lambda: two.snapshot()["state"]["status"] == "PAUSED")
    finally:
        one.stop()
        if two is not None:
            two.stop()


def test_websocket_origins_are_distinct_from_http_cors(live_server):
    url, _manager = live_server

    async def scenario():
        with pytest.raises(Exception) as caught:
            async with connect(url, origin="https://untrusted.example", proxy=None):
                pass
        assert "403" in str(caught.value)

    asyncio.run(scenario())


@pytest.mark.parametrize("live_server", [0.2], indirect=True)
def test_desktop_quick_match_cancel_countdown_and_room_reuse(live_server):
    from client.network.websocket_client import WebSocketClient
    from shared.actions import Action

    url, manager = live_server
    one = WebSocketClient(url, name="Quick One", matchmaking=True)
    two = None
    try:
        one.start()
        await_condition(lambda: one.snapshot()["searching"])
        assert not manager.room_manager.rooms
        assert one.cancel_match()
        await_condition(lambda: not one.snapshot()["searching"] and not one.snapshot()["pending"])
        assert one.find_match()
        await_condition(lambda: one.snapshot()["searching"])
        two = WebSocketClient(url, name="Quick Two", matchmaking=True)
        two.start()
        await_condition(lambda: one.snapshot()["state"] and two.snapshot()["state"])
        code = one.snapshot()["room_id"]
        assert code == two.snapshot()["room_id"]
        assert {one.snapshot()["slot"], two.snapshot()["slot"]} == {0, 1}
        one.ready()
        two.ready()
        await_condition(lambda: one.snapshot()["state"]["status"] == "COUNTDOWN")
        assert not one.send_action(Action.PUNCH)
        one.ready(False)
        await_condition(lambda: one.snapshot()["state"]["status"] == "LOBBY")
        one.ready()
        await_condition(lambda: one.snapshot()["state"]["status"] == "ACTIVE")
        one.send_action(Action.PUNCH)
        await_condition(lambda: two.snapshot()["state"]["fighters"][1]["hp"] == 90)
        assert one.leave_room()
        await_condition(lambda: one.snapshot()["state"] is None and not one.snapshot()["pending"])
        await_condition(lambda: two.snapshot()["state"]["status"] == "ENDED")
        assert two.snapshot()["state"]["winner"] == 1
        assert one.join_room(code)
        await_condition(
            lambda: one.snapshot()["state"] and one.snapshot()["state"]["status"] == "LOBBY"
        )
        await_condition(lambda: two.snapshot()["state"]["round_number"] == 2)
        assert all(fighter["hp"] == 100 for fighter in one.snapshot()["state"]["fighters"])
    finally:
        one.stop(graceful=True)
        if two is not None:
            two.stop(graceful=True)


def test_desktop_automatically_resumes_after_server_closes_socket(live_server):
    from client.network.websocket_client import WebSocketClient

    url, manager = live_server
    one, two = WebSocketClient(url, name="Resume One"), None
    try:
        one.start()
        await_condition(lambda: one.snapshot()["state"])
        code = one.snapshot()["room_id"]
        two = WebSocketClient(url, room_id=code, name="Resume Two")
        two.start()
        await_condition(lambda: two.snapshot()["state"])
        one.ready()
        two.ready()
        await_condition(lambda: one.snapshot()["state"]["status"] == "ACTIVE")

        async def drop_socket():
            connection = next(
                connection
                for connection in manager.connections
                if connection.session and connection.session.name == "Resume One"
            )
            await connection.websocket.close(code=1012)

        asyncio.run_coroutine_threadsafe(drop_socket(), manager.test_loop).result(timeout=2)
        await_condition(lambda: two.snapshot()["state"]["status"] == "PAUSED")
        await_condition(lambda: one.snapshot()["reconnects"] == 1 and not one.snapshot()["pending"])
        await_condition(lambda: two.snapshot()["state"]["status"] == "ACTIVE")
        assert one.snapshot()["room_id"] == code and one.snapshot()["slot"] == 0
        assert one.snapshot()["state"]["fighters"][0]["hp"] == 100
    finally:
        one.stop(graceful=True)
        if two is not None:
            two.stop(graceful=True)


def test_desktop_can_recover_from_bad_room_without_restarting_transport(live_server):
    from client.network.websocket_client import WebSocketClient

    url, _manager = live_server
    connection = WebSocketClient(url, name="Recovery", room_id="ZZZZZZ")
    try:
        connection.start()
        await_condition(lambda: connection.snapshot()["error_code"] == "ROOM_NOT_FOUND")
        assert connection.snapshot()["connected"]
        assert connection.create_room()
        await_condition(lambda: connection.snapshot()["state"])
        assert not connection.snapshot()["error"]
        assert connection.leave_room()
        await_condition(
            lambda: connection.snapshot()["state"] is None and not connection.snapshot()["pending"]
        )
    finally:
        connection.stop(graceful=True)
