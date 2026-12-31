"""Readiness observes the match task, and operational data requires a token."""

import asyncio

import httpx

from server.main import create_app
from shared.config import Settings


def test_readiness_metrics_and_production_routes():
    app = create_app(
        Settings(_env_file=None, environment="production", metrics_token="test-only-token")
    )

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            assert (await client.get("/ready")).status_code == 503
            async with app.router.lifespan_context(app):
                await asyncio.sleep(0.02)
                assert (await client.get("/ready")).status_code == 200
                assert (await client.get("/metrics")).status_code == 403
                response = await client.get(
                    "/metrics", headers={"Authorization": "Bearer test-only-token"}
                )
                assert response.status_code == 200
                assert response.json()["rooms"] == 0
                assert "resume_token" not in response.text
                assert (await client.get("/openapi.json")).status_code == 404
                app.state.game_manager.draining = True
                assert (await client.get("/ready")).status_code == 503
                app.state.game_manager.draining = False
                app.state.match_task.cancel()
                await asyncio.sleep(0.01)
                assert (await client.get("/ready")).status_code == 503

    asyncio.run(check())


def test_metrics_disabled_and_host_allowlist():
    app = create_app(Settings(_env_file=None, allowed_hosts=["localhost"], metrics_token=""))

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            assert (await client.get("/metrics")).status_code == 404
            assert (
                await client.get("/health", headers={"Host": "untrusted.example"})
            ).status_code == 400

    asyncio.run(check())
