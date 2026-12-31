"""Geometry invariants, motion trajectories and temporal anti-repeat behavior."""

from dataclasses import replace
from math import exp, pi

import pytest

from client.vision.gesture_detector import GestureDetector, GestureObservation, HandGesture
from client.vision.gesture_smoother import GestureSmoother
from client.vision.hand_tracker import Landmark
from shared.actions import Action
from shared.config import Settings
from tests.gesture_fixtures import hand


@pytest.fixture
def settings():
    return Settings(_env_file=None)


@pytest.mark.parametrize(
    "pose,expected", [("fist", Action.PUNCH), ("palm", Action.BLOCK), ("unknown", Action.IDLE)]
)
@pytest.mark.parametrize("rotation", [0.0, pi / 2, pi, -pi / 3])
@pytest.mark.parametrize("world", [True, False])
def test_static_geometry_is_rotation_invariant(settings, pose, expected, rotation, world):
    detector = GestureDetector(settings)
    result = detector.detect(
        (hand(pose, rotation=rotation, world=world),), 0, image_size=(640, 480)
    )
    assert result.action == expected


@pytest.mark.parametrize("aspect", [4 / 3, 16 / 9, 1.0])
def test_normalization_preserves_pose_across_scale_position_and_aspect(settings, aspect):
    detector = GestureDetector(settings)
    for timestamp, scale in enumerate((0.05, 0.1, 0.2)):
        result = detector.detect(
            (hand("palm", x=0.3, y=0.6, scale=scale, aspect=aspect),),
            timestamp * 300,
            image_size=(round(900 * aspect), 900),
        )
        assert result.action == Action.BLOCK


@pytest.mark.parametrize("action", [Action.HEAVY_PUNCH, Action.UPPERCUT, Action.DODGE])
def test_motion_uses_multiple_frames_and_produces_one_event(settings, action):
    detector, smoother = GestureDetector(settings), GestureSmoother(settings)
    events = []
    for timestamp in range(0, 199, 33):
        seconds = timestamp / 1000
        scale = 0.09 * exp((2.5 if action == Action.HEAVY_PUNCH else -2.5) * seconds)
        if action == Action.UPPERCUT:
            sample = hand(y=0.8 - seconds * 0.8)
        else:
            sample = hand(scale=scale)
        observation = detector.detect((sample,), timestamp, image_size=(640, 480))
        if timestamp < 60:
            assert not observation.hands[0].motion_ready
            assert observation.action == Action.PUNCH
        state = smoother.update(observation)
        if state.event:
            events.append(state.event)
    assert [event.action for event in events] == [action]


def test_slow_size_changes_and_position_jitter_do_not_trigger_motion(settings):
    detector = GestureDetector(settings)
    for index in range(12):
        observation = detector.detect(
            (hand(scale=0.10 + index * 0.0001, y=0.70 + (index % 2) * 0.001),),
            index * 33,
            image_size=(640, 480),
        )
        assert observation.action == Action.PUNCH


def test_upward_palm_does_not_uppercut(settings):
    detector = GestureDetector(settings)
    for index in range(6):
        observation = detector.detect(
            (hand("palm", y=0.8 - index * 0.04),), index * 33, image_size=(640, 480)
        )
        assert observation.action == Action.BLOCK


def test_two_raised_hands_require_two_distinct_detections(settings):
    detector = GestureDetector(settings)
    raised = hand("palm", x=0.3, y=0.25)
    duplicate = detector.detect((raised, raised), 0, image_size=(640, 480))
    assert duplicate.action == Action.BLOCK
    assert len(duplicate.hands) == 1
    special = detector.detect((raised, hand("palm", x=0.75, y=0.25)), 33, image_size=(640, 480))
    assert special.action == Action.SPECIAL


def test_reordering_hands_keeps_tracks_and_does_not_invent_motion(settings):
    detector = GestureDetector(settings)
    hands = (hand("palm", x=0.25, label="Left"), hand("palm", x=0.75, label="Right"))
    first = detector.detect(hands, 0, image_size=(640, 480))
    ids = {item.handedness: item.track_id for item in first.hands}
    for timestamp in (33, 66, 99):
        result = detector.detect(hands[::-1], timestamp, image_size=(640, 480))
        assert {item.handedness: item.track_id for item in result.hands} == ids
        assert result.action == Action.BLOCK
        assert all(abs(item.velocity_y) < 0.01 for item in result.hands)


def test_missing_hand_resets_velocity_before_reacquisition(settings):
    detector = GestureDetector(settings)
    for timestamp in (0, 33, 66):
        detector.detect((hand(scale=0.07),), timestamp, image_size=(640, 480))
    missing = detector.detect((), 99, image_size=(640, 480))
    assert not missing.hands
    returned = detector.detect((hand(scale=0.14),), 132, image_size=(640, 480))
    assert returned.action == Action.PUNCH
    assert not returned.hands[0].motion_ready


def test_large_spatial_jump_starts_new_track_without_uppercut(settings):
    detector = GestureDetector(settings)
    for timestamp in (0, 33, 66):
        detector.detect((hand(y=0.8),), timestamp, image_size=(640, 480))
    result = detector.detect((hand(y=0.2),), 99, image_size=(640, 480))
    assert result.action == Action.PUNCH
    assert not result.hands[0].motion_ready


def test_invalid_and_collapsed_landmarks_are_idle(settings):
    detector = GestureDetector(settings)
    sample = hand()
    invalid = replace(sample, landmarks=(Landmark(float("nan"), 0.5, 0),) * 21)
    assert detector.detect((invalid,), 0, image_size=(640, 480)).action == Action.IDLE
    collapsed = replace(sample, landmarks=(Landmark(0.5, 0.5, 0),) * 21)
    assert detector.detect((collapsed,), 33, image_size=(640, 480)).action == Action.IDLE


def observe(timestamp, action, *, visible=True, confidence=1.0, active=None):
    debug = (HandGesture(1, "Left", "closed fist", 1.0),) if visible else ()
    return GestureObservation(
        timestamp,
        action,
        confidence,
        debug,
        frozenset(active if active is not None else (() if action == Action.IDLE else (action,))),
    )


def test_held_fist_emits_once_even_after_cooldown(settings):
    smoother = GestureSmoother(settings)
    events = []
    for timestamp in range(0, 2001, 25):
        state = smoother.update(observe(timestamp, Action.PUNCH))
        if state.event:
            events.append(state.event)
    assert len(events) == 1
    assert state.action == Action.PUNCH
    assert state.status == "Held; release to repeat"


def test_short_jitter_does_not_confirm_or_rearm_attack(settings):
    smoother = GestureSmoother(settings)
    for timestamp in range(0, 300, 33):
        action = Action.PUNCH if timestamp % 2 else Action.BLOCK
        assert smoother.update(observe(timestamp, action)).event is None


def test_cooldown_rejects_new_attack_and_does_not_queue_it(settings):
    smoother = GestureSmoother(settings)
    events = []

    def update(timestamp, action):
        state = smoother.update(observe(timestamp, action))
        if state.event:
            events.append(state.event)
        return state

    for timestamp in (0, 50, 100):
        update(timestamp, Action.PUNCH)
    for timestamp in (125, 175, 225, 275):
        update(timestamp, Action.BLOCK)
    for timestamp in (300, 350, 400):
        state = update(timestamp, Action.PUNCH)
    assert state.status == "Cooldown; release and retry"
    assert state.cooldown_remaining_ms == 150
    for timestamp in (450, 500, 550, 600, 700, 800):
        update(timestamp, Action.PUNCH)
    assert len(events) == 1
    for timestamp in (850, 900, 950, 1000):
        update(timestamp, Action.BLOCK)
    for timestamp in (1050, 1100, 1150):
        update(timestamp, Action.PUNCH)
    assert [event.sequence for event in events] == [1, 2]


def test_hand_disappearance_cancels_block_and_does_not_rearm_fist(settings):
    smoother = GestureSmoother(settings)
    events = []
    for timestamp in (0, 50, 100):
        state = smoother.update(observe(timestamp, Action.PUNCH))
        if state.event:
            events.append(state.event)
    lost = smoother.update(observe(150, Action.IDLE, visible=False))
    assert lost.action == Action.IDLE
    for timestamp in (500, 550, 600):
        assert smoother.update(observe(timestamp, Action.PUNCH)).event is None
    for timestamp in (650, 700, 750, 800):
        state = smoother.update(observe(timestamp, Action.BLOCK))
    assert state.action == Action.BLOCK
    assert smoother.update(observe(850, Action.IDLE, visible=False)).action == Action.IDLE
    for timestamp in (900, 950, 1000):
        state = smoother.update(observe(timestamp, Action.PUNCH))
        if state.event:
            events.append(state.event)
    assert len(events) == 2


def test_motion_attack_does_not_emit_trailing_normal_punch(settings):
    smoother = GestureSmoother(settings)
    for timestamp in (0, 33, 66):
        state = smoother.update(
            observe(timestamp, Action.HEAVY_PUNCH, active=(Action.PUNCH, Action.HEAVY_PUNCH))
        )
    assert state.last_event.action == Action.HEAVY_PUNCH
    for timestamp in (100, 150, 200, 250, 300, 400, 500, 600):
        state = smoother.update(observe(timestamp, Action.PUNCH))
        assert state.event is None


def test_special_needs_longer_confirmation_and_global_cooldown_applies(settings):
    smoother = GestureSmoother(settings)
    for timestamp in (0, 60, 120):
        assert smoother.update(observe(timestamp, Action.SPECIAL)).event is None
    state = smoother.update(observe(180, Action.SPECIAL))
    assert state.event.action == Action.SPECIAL
    for timestamp in (200, 230):
        state = smoother.update(observe(timestamp, Action.DODGE))
    assert state.event is None
    assert state.status == "Cooldown; release and retry"


def test_low_confidence_and_single_samples_do_not_fire(settings):
    smoother = GestureSmoother(settings)
    for timestamp in (0, 50, 100, 150):
        state = smoother.update(observe(timestamp, Action.PUNCH, confidence=0.5))
        assert state.event is None
        assert state.action == Action.IDLE
    state = smoother.update(observe(200, Action.PUNCH))
    assert state.event is None


def test_detector_and_smoother_reject_duplicate_timestamps(settings):
    detector = GestureDetector(settings)
    detector.detect((), 10, image_size=(640, 480))
    with pytest.raises(ValueError, match="strictly increasing"):
        detector.detect((), 10, image_size=(640, 480))
    smoother = GestureSmoother(settings)
    smoother.update(observe(10, Action.IDLE))
    with pytest.raises(ValueError, match="strictly increasing"):
        smoother.update(observe(10, Action.IDLE))
