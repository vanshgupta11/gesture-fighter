"""Headless preview rendering and readiness gating with synthetic frames."""

import os
from time import monotonic

import numpy as np
import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from client.ui.camera_setup import CameraSetupScreen  # noqa: E402
from client.vision.gesture_detector import HandGesture  # noqa: E402
from client.vision.gesture_smoother import ActionEvent, GestureState  # noqa: E402
from client.vision.hand_tracker import Landmark, TrackedHand  # noqa: E402
from client.vision.pipeline import VisionSnapshot  # noqa: E402
from shared.actions import Action  # noqa: E402


@pytest.fixture
def pygame_ready():
    pygame.display.init()
    pygame.font.init()
    yield
    pygame.quit()


@pytest.mark.parametrize("size", [(640, 360), (1280, 720)])
@pytest.mark.parametrize("mirror", [False, True])
def test_preview_renders_hands_errors_and_continue(size, mirror, pygame_ready):
    surface = pygame.display.set_mode(size)
    screen = CameraSetupScreen(surface, mirror=mirror)
    points = tuple(Landmark(0.2 + i * 0.02, 0.4, 0.0) for i in range(21))
    hands = (TrackedHand("Left", 0.99, points, points), TrackedHand("Right", 0.98, points, points))
    snapshot = VisionSnapshot(
        status="live",
        rgb=np.zeros((480, 640, 3), np.uint8),
        hands=hands,
        captured_at=monotonic(),
        message="Tracking hands",
    )
    screen.draw(snapshot)
    enter = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)
    assert screen.handle_event(enter, snapshot) == "continue"
    assert not screen.can_continue(snapshot, now=snapshot.captured_at + 2)
    empty = VisionSnapshot()
    assert screen.handle_event(enter, empty) is None
    click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=screen.retry_button.center)
    assert screen.handle_event(click, empty) == "retry"
    screen.draw(VisionSnapshot(status="error", message="Camera permission denied. " * 8))
    screen.draw(snapshot, restarting=True)
    screen.draw_ready(stopping=False)
    assert surface.get_size() == size


@pytest.mark.parametrize("size", [(640, 360), (1280, 720)])
def test_gesture_debug_renders_events_and_hides_stale_input(size, pygame_ready):
    surface = pygame.display.set_mode(size)
    screen = CameraSetupScreen(surface, mirror=True, gesture_debug=True)
    now = monotonic()
    event = ActionEvent(1, Action.HEAVY_PUNCH, int(now * 1000), 0.95)
    debug = (
        HandGesture(1, "Left", "closed fist", 0.95, 0.0, -4.1, 1.8, True),
        HandGesture(2, "Right", "open palm", 0.99),
    )
    snapshot = VisionSnapshot(
        status="live",
        rgb=np.zeros((480, 640, 3), np.uint8),
        captured_at=now,
        gesture=GestureState(
            action=Action.HEAVY_PUNCH,
            confidence=0.95,
            raw_action=Action.HEAVY_PUNCH,
            raw_confidence=0.95,
            progress=1.0,
            status="Action accepted",
            event=event,
            last_event=event,
        ),
        hand_gestures=debug,
    )
    screen.draw(snapshot, now=now)
    screen.draw(snapshot, now=now + 2)
    screen.draw_ready(stopping=False)
    assert screen.preview.right < size[0] - 250
