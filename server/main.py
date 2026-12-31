"""FastAPI application with an authoritative single-process match loop."""

import asyncio
import secrets
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Header, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server.game_manager import GameManager, server_time_ms
from server.websocket_handler import websocket_handler
from shared import __version__
from shared.config import Settings
from shared.constants import GAME_TITLE, PROTOCOL_VERSION


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    manager = GameManager(config)

    @asynccontextmanager
    async def lifespan(_application):
        task = asyncio.create_task(manager.run())
        _application.state.match_task = task
        try:
            yield
        finally:
            manager.draining = True

            async def close(connection):
                with suppress(RuntimeError, OSError, TimeoutError):
                    await asyncio.wait_for(connection.websocket.close(code=1012), timeout=1)

            await asyncio.gather(*(close(connection) for connection in tuple(manager.connections)))
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    application = FastAPI(
        title=f"{GAME_TITLE} Server",
        version=__version__,
        docs_url="/docs" if config.environment != "production" else None,
        openapi_url="/openapi.json" if config.environment != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.game_manager = manager
    application.state.match_task = None
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET"],
        allow_headers=[],
        allow_credentials=False,
    )

    @application.get("/health")
    async def health() -> dict[str, str | int]:
        return {"status": "ok", "version": __version__, "protocol_version": PROTOCOL_VERSION}

    @application.get("/ready")
    async def readiness():
        task = application.state.match_task
        ready = (
            task is not None
            and not task.done()
            and not manager.draining
            and 0 <= server_time_ms() - manager.last_loop_ms < 1000
        )
        return JSONResponse(
            {"status": "ready" if ready else "not_ready"}, status_code=200 if ready else 503
        )

    @application.get("/metrics", include_in_schema=False)
    async def metrics(authorization: str | None = Header(default=None)):
        token = config.metrics_token.get_secret_value()
        if not token:
            raise HTTPException(status_code=404)
        if not secrets.compare_digest((authorization or "").encode(), f"Bearer {token}".encode()):
            raise HTTPException(status_code=403)
        return manager.statistics()

    @application.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        if manager.draining:
            await websocket.close(code=1013)
            return
        await websocket_handler(websocket, manager)

    return application


app = create_app()
