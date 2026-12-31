"""Accepted vision pulses reach combat once and stale tracking releases input."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from client.game.gesture_input import GestureInputAdapter
from client.vision.gesture_smoother import ActionEvent, GestureState
from client.vision.pipeline import VisionSnapshot
from shared.actions import Action
from shared.combat import CombatEngine


def test_accepted_gesture_punch_changes_health_once_and_auto_approaches():
    engine = CombatEngine()
    engine.start()
    event = ActionEvent(1, Action.PUNCH, 10000, 1.0)
    snapshot = VisionSnapshot(
        status="live",
        captured_at=10.0,
        rgb=np.zeros((10, 10, 3), np.uint8),
        hands=(object(),),
        gesture=GestureState(action=Action.PUNCH, event=event),
    )
    worker = SimpleNamespace(snapshot=lambda: snapshot, drain_actions=lambda **_: (event,))
    adapter = GestureInputAdapter()
    first = adapter.sample(worker, engine.snapshot(), now_ms=10000)
    assert first.pulses == (Action.PUNCH,)
    assert first.move == 1
    assert adapter.sample(worker, engine.snapshot(), now_ms=10000).pulses == ()
    for action in first.pulses:
        engine.submit(0, action)
    engine.advance(150)
    assert engine.state.fighters[1].hp == 90
    snapshot = replace(snapshot, gesture=GestureState(action=Action.BLOCK))
    blocking = adapter.sample(worker, engine.snapshot(), now_ms=10000)
    assert blocking.held_action == Action.BLOCK
    assert blocking.move == 0
    stale = adapter.sample(worker, engine.snapshot(), now_ms=12000)
    assert stale.held_action == Action.IDLE and not stale.pulses


def test_no_hands_cannot_hold_block_or_replay_attacks():
    snapshot = VisionSnapshot(
        status="live",
        captured_at=10.0,
        rgb=np.zeros((10, 10, 3), np.uint8),
        gesture=GestureState(action=Action.BLOCK),
    )
    worker = SimpleNamespace(snapshot=lambda: snapshot, drain_actions=lambda **_: ())
    result = GestureInputAdapter().sample(worker, CombatEngine().snapshot(), now_ms=10000)
    assert not result.ready
    assert result.held_action == Action.IDLE
