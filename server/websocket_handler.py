"""Validated JSON transport with origin checks, bounded queues and rate limits."""

import asyncio
from collections import deque
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect

from server.game_manager import Connection, server_time_ms
from shared.constants import PROTOCOL_VERSION
from shared.messages import parse_message


async def websocket_handler(websocket: WebSocket, manager):
    origin = websocket.headers.get("origin")
    ip = websocket.client.host if websocket.client else "unknown"
    if (
        len(manager.connections) >= manager.settings.max_rooms * 3
        or (origin is not None and origin not in manager.settings.ws_allowed_origins)
        or sum(connection.ip == ip for connection in manager.connections)
        >= manager.settings.max_connections_per_ip
    ):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    connection = Connection(websocket, ip)
    manager.connections.add(connection)
    connection.send(
        {
            "type": "WELCOME",
            "protocol_version": PROTOCOL_VERSION,
            "server_time_ms": server_time_ms(),
        }
    )

    async def send():
        while not connection.overflow:
            message = await connection.next_message()
            await asyncio.wait_for(websocket.send_json(message), timeout=2)

    async def receive():
        received = deque()
        while not connection.overflow:
            packet = await asyncio.wait_for(websocket.receive(), timeout=30)
            if packet["type"] == "websocket.disconnect":
                return
            now = server_time_ms()
            while received and received[0] < now - 1000:
                received.popleft()
            received.append(now)
            if len(received) > 40:
                return
            text = packet.get("text")
            if text is None:
                manager.error(connection, "INVALID_MESSAGE", "Only JSON text messages are accepted")
                continue
            try:
                message = parse_message(text)
            except ValueError:
                manager.error(
                    connection, "INVALID_MESSAGE", "Invalid message type, fields, or size"
                )
                continue
            manager.handle(connection, message)

    tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
    try:
        done, _pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (WebSocketDisconnect, TimeoutError, RuntimeError, OSError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        manager.disconnect(connection)
        with suppress(RuntimeError, WebSocketDisconnect, OSError):
            await websocket.close(code=1000)
