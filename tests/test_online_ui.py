"""Online form validation and scaled lobby controls, with no camera or network."""

import os

import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from client.ui.lobby import OnlineLobbyScreen, OnlineSetupScreen  # noqa: E402
from shared.combat import CombatEngine  # noqa: E402
from shared.config import Settings  # noqa: E402


@pytest.fixture
def display():
    pygame.display.init()
    pygame.font.init()
    yield
    pygame.quit()


def status_for(phase="LOBBY"):
    state = CombatEngine(names=("One", "Two")).snapshot()
    state["status"] = phase
    state["lobby"] = {
        "matchmade": False,
        "countdown_ms": 2000,
        "reconnect_ms": [0, 12000],
        "present": [True, True],
    }
    if phase == "PAUSED":
        state["fighters"][1]["connected"] = False
    return {
        "state": state,
        "connected": True,
        "slot": 0,
        "room_id": "ABC234",
        "pending": False,
        "status": "Connected",
        "error": "",
        "latency_ms": 12,
    }


@pytest.mark.parametrize("size", [(640, 360), (1280, 720)])
def test_setup_validates_and_supports_mouse_and_keyboard(size, display):
    screen = pygame.display.set_mode(size)
    form = OnlineSetupScreen(screen, Settings(_env_file=None))
    form.draw()
    assert form.submit("matchmaking")["mode"] == "matchmaking"
    assert form.submit("join") is None
    assert form.error
    form.values["room"] = "abc234"
    assert form.submit("join")["room_id"] == "ABC234"
    form.values["server"] = "http://invalid.example/ws"
    assert form.submit("create") is None
    form.values["server"] = "ws://127.0.0.1:8000/ws"
    form.active, form.selected = "name", True
    form.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT, unicode="", mod=0))
    assert form.selected
    form.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, unicode="A", mod=0))
    assert form.values["name"] == "A"
    form.draw()
    x, y = form.buttons["input"][0].center
    form.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=(x * size[0] / 1280, y * size[1] / 720)
        )
    )
    assert form.gestures


@pytest.mark.parametrize("size", [(640, 360), (1280, 720)])
def test_lobby_requires_camera_readiness_and_always_allows_unready(size, display):
    view = OnlineLobbyScreen(pygame.display.set_mode(size))
    status = status_for()
    view.draw(status, gestures=True, vision_ready=False)
    assert not view.enabled("ready")
    view.draw(status, gestures=True, vision_ready=True)
    assert view.enabled("ready")
    event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, mod=0)
    assert view.handle_event(event) == "ready"
    status["state"]["status"] = "COUNTDOWN"
    status["state"]["fighters"][0]["ready"] = True
    view.draw(status, gestures=True, vision_ready=False)
    assert view.enabled("ready")
    assert not view.enabled("input")


@pytest.mark.parametrize("phase", ["LOBBY", "COUNTDOWN", "PAUSED", "ENDED"])
def test_lobby_renders_match_lifecycle(phase, display):
    view = OnlineLobbyScreen(pygame.display.set_mode((1280, 720)))
    view.draw(status_for(phase))
    assert view.enabled("menu")
    assert view.enabled("copy")
    assert view.enabled("ready") == (phase != "PAUSED")


def test_search_cancel_and_recoverable_error_controls(display):
    view = OnlineLobbyScreen(pygame.display.set_mode((640, 360)))
    status = {
        "state": None,
        "connected": True,
        "pending": False,
        "searching": True,
        "status": "Finding an opponent",
        "search_seconds": 4,
    }
    view.draw(status)
    assert view.enabled("cancel")
    status.update(searching=False, error="Room is full")
    view.draw(status)
    assert view.enabled("retry") and view.enabled("find") and view.enabled("setup")
