"""Checks for the executable setup delivered in Phase 1."""

import asyncio

import httpx
import pytest
from pydantic import ValidationError

from server.main import create_app
from shared.config import PROJECT_ROOT, Settings


@pytest.fixture
def clean_environment(monkeypatch):
    import os

    for key in os.environ:
        if key.startswith("GF_"):
            monkeypatch.delenv(key)


def test_environment_overrides_defaults(monkeypatch, clean_environment):
    monkeypatch.setenv("GF_RENDER_FPS", "90")
    settings = Settings(_env_file=None)
    assert settings.render_fps == 90
    assert settings.hand_model_path == PROJECT_ROOT / "assets/models/hand_landmarker.task"


@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_rejects_invalid_confidence(value, clean_environment):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, detection_confidence=value)


@pytest.mark.parametrize("value", ["https://localhost/ws", "ws:///ws", "ws://localhost:99999"])
def test_rejects_invalid_websocket_url(value, clean_environment):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, server_url=value)


def test_server_health_and_http_cors(clean_environment):
    settings = Settings(_env_file=None, cors_origins=["https://example.com"])

    async def check():
        transport = httpx.ASGITransport(app=create_app(settings))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health", headers={"Origin": "https://example.com"})
            assert response.status_code == 200
            assert response.json() == {"status": "ok", "version": "0.1.0", "protocol_version": 1}
            assert response.headers["access-control-allow-origin"] == "https://example.com"
            denied = await client.get("/health", headers={"Origin": "https://untrusted.example"})
            assert "access-control-allow-origin" not in denied.headers

    asyncio.run(check())
