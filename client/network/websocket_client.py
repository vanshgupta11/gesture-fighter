"""Background asyncio transport with reusable rooms, matchmaking and reconnect."""

import asyncio
import copy
import json
import queue
import threading
from time import monotonic

from websockets.asyncio.client import connect

from shared.actions import PULSE_ACTIONS, Action
from shared.constants import PROTOCOL_VERSION
from shared.messages import CreateRoom, FindMatch, JoinRoom, parse_message


class WebSocketClient:
    def __init__(self, url: str, *, name="Player", room_id: str | None = None, matchmaking=False):
        if matchmaking and room_id:
            raise ValueError("Choose matchmaking or a room code")
        model = (
            FindMatch(type="FIND_MATCH", name=name)
            if matchmaking
            else JoinRoom(type="JOIN_ROOM", name=name, room_id=room_id)
            if room_id
            else CreateRoom(type="CREATE_ROOM", name=name)
        )
        self.url, self.name, self.room_id, self.slot = url, model.name, None, None
        self._initial_request = model.model_dump(mode="json")
        self._last_request = self._initial_request
        self._token = None
        self._sequence = 0
        self._outgoing: queue.Queue = queue.Queue(maxsize=32)
        self._stop, self._graceful, self._retry_now, self._left_ack = (
            threading.Event() for _ in range(4)
        )
        self._lock = threading.Lock()
        self._thread = None
        self._state = self._previous = None
        self._received_at = 0.0
        self._server_time = 0
        self._connected = self._fatal = self._searching = False
        self._pending = True
        self._status, self._error, self._error_code = "Connecting...", "", ""
        self._error_at = self._latency_ms = self._retry_at = self._search_started = 0.0
        self._attempt = 0
        self._reconnects = 0
        self._held = (Action.IDLE, 0)

    def start(self):
        if self._thread is not None:
            raise RuntimeError("Network clients are single-use")
        self._thread = threading.Thread(
            target=lambda: asyncio.run(self._run()), name="multiplayer-transport", daemon=True
        )
        self._thread.start()

    def stop(self, timeout=3.0, *, graceful=False):
        if graceful:
            self._graceful.set()
        self._stop.set()
        self._retry_now.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def set_held(self, action: Action, move: int = 0):
        if action not in (Action.IDLE, Action.BLOCK) or move not in (-1, 0, 1):
            raise ValueError("Invalid held input")
        with self._lock:
            self._held = (action, move)

    def send_action(self, action: Action) -> bool:
        if action not in PULSE_ACTIONS:
            return False
        with self._lock:
            available = (
                self._connected
                and not self._pending
                and self._token
                and self._state is not None
                and self._state["status"] == "ACTIVE"
            )
        return bool(available) and self._queue(("action", action, monotonic()))

    def ready(self, value=True) -> bool:
        return self._command({"type": "PLAYER_READY", "ready": value})

    def find_match(self):
        return self._command({"type": "FIND_MATCH", "name": self.name})

    def create_room(self):
        return self._command({"type": "CREATE_ROOM", "name": self.name})

    def join_room(self, room_id):
        return self._command({"type": "JOIN_ROOM", "room_id": room_id.upper(), "name": self.name})

    def cancel_match(self):
        return self._command({"type": "CANCEL_MATCH"})

    def leave_room(self):
        return self._command({"type": "LEAVE_ROOM"})

    def retry(self):
        with self._lock:
            connected, request = self._connected, self._last_request
        if connected and request:
            return self._command(request)
        self._retry_now.set()
        return True

    def _command(self, payload):
        validated = parse_message(json.dumps(payload)).model_dump(mode="json")
        assigning = validated["type"] in {"CREATE_ROOM", "JOIN_ROOM", "FIND_MATCH"}
        with self._lock:
            if not self._connected or (
                assigning and (self._token or self._pending or self._searching)
            ):
                return False
            if assigning:
                self._last_request = validated
            ok = self._queue(("command", validated, monotonic()))
            if ok:
                if assigning or validated["type"] in {"LEAVE_ROOM", "CANCEL_MATCH"}:
                    self._pending = True
                    self._held = (Action.IDLE, 0)
                self._error = self._error_code = ""
            return ok

    def _queue(self, item):
        try:
            self._outgoing.put_nowait(item)
            return True
        except queue.Full:
            return False

    def snapshot(self, *, interpolate=True) -> dict:
        with self._lock:
            state, previous = copy.deepcopy(self._state), self._previous
            now = monotonic()
            age = now - self._received_at
            if (
                interpolate
                and state
                and previous
                and state["round_number"] == previous["round_number"]
            ):
                alpha = min(1.0, max(0.0, age / 0.05))
                for index, fighter in enumerate(state["fighters"]):
                    old_x = previous["fighters"][index]["x"]
                    fighter["x"] = old_x + (fighter["x"] - old_x) * alpha
            transient = self._error_code in {"ACTION_REJECTED", "STALE_ACTION", "NOT_IN_LOBBY"}
            error = self._error if not transient or now - self._error_at < 3 else ""
            return {
                "state": state,
                "connected": self._connected,
                "room_id": self.room_id,
                "slot": self.slot,
                "status": self._status,
                "error": error,
                "error_code": self._error_code if error else "",
                "latency_ms": self._latency_ms,
                "state_age": age,
                "searching": self._searching,
                "pending": self._pending,
                "search_seconds": max(0, now - self._search_started) if self._searching else 0,
                "retry_in": max(0, self._retry_at - now),
                "attempt": self._attempt,
                "reconnects": self._reconnects,
            }

    def _clear_room(self):
        self.room_id = self.slot = self._token = None
        self._state = self._previous = None
        self._sequence, self._received_at = 0, 0.0
        self._held = (Action.IDLE, 0)

    async def _receive(self, websocket):
        async for raw in websocket:
            message = json.loads(raw)
            kind, now = message.get("type"), monotonic()
            with self._lock:
                if kind == "WELCOME":
                    if message["protocol_version"] != PROTOCOL_VERSION:
                        self._fatal, self._error = True, "Server protocol is incompatible"
                        return
                    self._server_time = message["server_time_ms"]
                    self._connected, self._attempt, self._retry_at = True, 0, 0.0
                    self._status = "Connected"
                elif kind in {"ROOM_CREATED", "ROOM_JOINED", "RECONNECTED", "MATCH_FOUND"}:
                    if kind == "RECONNECTED":
                        self._reconnects += 1
                    if kind != "RECONNECTED":
                        self._clear_room()
                    self.room_id, self.slot = message["room_id"], message["slot"]
                    self._token, self._sequence = message["resume_token"], message["last_seq"]
                    self._pending = self._searching = False
                    self._initial_request = None
                    self._error = self._error_code = ""
                    self._status = "Connected"
                    self._held = (Action.IDLE, 0)
                elif kind == "SEARCHING":
                    self._searching, self._pending = True, False
                    self._initial_request = None
                    self._search_started = now
                    self._status = "Finding an opponent..."
                elif kind == "SEARCH_CANCELLED":
                    self._searching = self._pending = False
                    self._initial_request = None
                    self._status = message["message"]
                elif kind == "ROOM_LEFT":
                    self._clear_room()
                    self._searching = self._pending = False
                    self._initial_request = None
                    self._status = "Room left"
                    self._left_ack.set()
                elif kind == "PONG":
                    self._latency_ms = max(0, now * 1000 - message["nonce"])
                elif kind == "ERROR":
                    self._error, self._error_code, self._error_at = (
                        message["message"],
                        message["code"],
                        now,
                    )
                    self._pending = False
                    if self._error_code == "SESSION_IN_USE":
                        return
                    if self._error_code not in {
                        "ACTION_REJECTED",
                        "STALE_ACTION",
                        "STALE_SEQUENCE",
                        "NOT_IN_LOBBY",
                    }:
                        self._initial_request = None
                        self._searching = False
                        if self._token and self._error_code in {
                            "SESSION_EXPIRED",
                            "ROOM_NOT_FOUND",
                            "ROOM_EXPIRED",
                        }:
                            self._clear_room()
                        self._status = "Choose another room or try again"
                if "state" in message:
                    state = message["state"]
                    if state["match_id"] == self.room_id and (
                        self._state is None
                        or (state["round_number"], state["tick"])
                        >= (self._state["round_number"], self._state["tick"])
                    ):
                        self._previous, self._state = self._state, state
                        self._received_at = now
                self._server_time = max(self._server_time, message.get("server_time_ms", 0))

    async def _send(self, websocket):
        last_held = last_ping = 0.0
        while not self._stop.is_set() and not self._fatal:
            now = monotonic()
            with self._lock:
                connected, stamp, pending = self._connected, self._server_time, self._pending
                state, (held, move) = self._state, self._held
                fresh = now - self._received_at <= 0.75
            if connected:
                for _ in range(8):
                    try:
                        kind, value, created_at = self._outgoing.get_nowait()
                    except queue.Empty:
                        break
                    if kind == "command":
                        await websocket.send(json.dumps(value))
                        if value["type"] in {
                            "LEAVE_ROOM",
                            "CANCEL_MATCH",
                            "FIND_MATCH",
                            "CREATE_ROOM",
                            "JOIN_ROOM",
                        }:
                            pending = True
                    elif (
                        not pending
                        and now - created_at <= 0.5
                        and fresh
                        and state
                        and state["status"] == "ACTIVE"
                    ):
                        self._sequence += 1
                        await websocket.send(
                            json.dumps(
                                {
                                    "type": "PLAYER_ACTION",
                                    "seq": self._sequence,
                                    "action": value,
                                    "move": move,
                                    "server_time_ms": stamp,
                                }
                            )
                        )
                if (
                    not pending
                    and now - last_held >= 0.1
                    and fresh
                    and state
                    and state["status"] == "ACTIVE"
                ):
                    self._sequence += 1
                    await websocket.send(
                        json.dumps(
                            {
                                "type": "PLAYER_ACTION",
                                "seq": self._sequence,
                                "action": held,
                                "move": move,
                                "server_time_ms": stamp,
                            }
                        )
                    )
                    last_held = now
            if now - last_ping >= 2:
                await websocket.send(json.dumps({"type": "PING", "nonce": int(now * 1000)}))
                last_ping = now
            await asyncio.sleep(0.02)
        if self._graceful.is_set() and self._connected:
            self._left_ack.clear()
            await websocket.send('{"type":"LEAVE_ROOM"}')
            deadline = monotonic() + 0.7
            while not self._left_ack.is_set() and monotonic() < deadline:
                await asyncio.sleep(0.02)

    async def _run(self):
        failures = 0
        while not self._stop.is_set() and not self._fatal:
            try:
                async with connect(
                    self.url,
                    open_timeout=3,
                    close_timeout=0.5,
                    ping_interval=10,
                    ping_timeout=10,
                    max_size=131072,
                    max_queue=16,
                    proxy=None,
                ) as websocket:
                    while not self._outgoing.empty():
                        try:
                            self._outgoing.get_nowait()
                        except queue.Empty:
                            break
                    with self._lock:
                        hello = (
                            {
                                "type": "RECONNECT",
                                "room_id": self.room_id,
                                "resume_token": self._token,
                            }
                            if self._token
                            else {"type": "FIND_MATCH", "name": self.name}
                            if self._searching
                            else self._initial_request
                        )
                        self._pending = hello is not None
                    if hello:
                        await websocket.send(json.dumps(hello))
                    tasks = [
                        asyncio.create_task(self._receive(websocket)),
                        asyncio.create_task(self._send(websocket)),
                    ]
                    try:
                        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                        for task in done:
                            task.result()
                    finally:
                        for task in tasks:
                            task.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)
                    failures = 0
            except Exception:
                pass
            finally:
                with self._lock:
                    self._connected = False
                    self._held = (Action.IDLE, 0)
            if self._stop.is_set() or self._fatal:
                break
            failures += 1
            delay = min(4.0, 0.25 * 2 ** min(failures - 1, 4))
            with self._lock:
                self._attempt += 1
                self._retry_at = monotonic() + delay
                self._status = (
                    "Reconnecting..." if self._token else "Cannot reach server; retrying..."
                )
            self._retry_now.clear()
            while (
                not self._stop.is_set()
                and not self._retry_now.is_set()
                and monotonic() < self._retry_at
            ):
                await asyncio.sleep(0.05)
        with self._lock:
            self._connected = False
            self._status = self._error if self._fatal else "Disconnected"
