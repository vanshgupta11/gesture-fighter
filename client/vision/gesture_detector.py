"""Rotation-invariant finger geometry and short-history camera-relative motion."""

from collections import deque
from dataclasses import dataclass, field
from itertools import product
from math import acos, degrees, log

import numpy as np

from client.vision.hand_tracker import TrackedHand
from shared.actions import Action
from shared.config import Settings


@dataclass(frozen=True, slots=True)
class HandGesture:
    track_id: int
    handedness: str
    pose: str
    confidence: float
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    expansion: float = 0.0
    motion_ready: bool = False


@dataclass(frozen=True, slots=True)
class GestureObservation:
    timestamp_ms: int
    action: Action = Action.IDLE
    confidence: float = 0.0
    hands: tuple[HandGesture, ...] = ()
    active_actions: frozenset[Action] = frozenset()
    reason: str = "No hands"


@dataclass(slots=True)
class _Geometry:
    hand: TrackedHand
    center: np.ndarray
    scale: float
    raised: bool
    pose: str
    confidence: float


@dataclass(slots=True)
class _Track:
    center: np.ndarray
    handedness: str
    last_seen_ms: int
    samples: deque = field(default_factory=lambda: deque(maxlen=32))


def _angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float | None:
    first, second = a - b, c - b
    denominator = np.linalg.norm(first) * np.linalg.norm(second)
    if denominator < 1e-8:
        return None
    return degrees(acos(float(np.clip(np.dot(first, second) / denominator, -1, 1))))


def _geometry(hand: TrackedHand, aspect: float, raised_y: float) -> _Geometry | None:
    if len(hand.landmarks) != 21:
        return None
    image = np.array([(p.x * aspect, p.y, p.z * aspect) for p in hand.landmarks])
    if not np.isfinite(image).all():
        return None
    center = image[[0, 5, 9, 13, 17], :2].mean(axis=0)
    scale = float(np.linalg.norm(image[[5, 9, 13, 17], :2] - image[0, :2], axis=1).mean())
    if scale < 0.025:
        return None
    # Pose uses world geometry where available; image coordinates are aspect corrected.
    points = np.array([(p.x, p.y, p.z) for p in hand.world_landmarks])
    if points.shape != (21, 3) or not np.isfinite(points).all():
        points = image
    palm_size = float(np.linalg.norm(points[[5, 9, 13, 17]] - points[0], axis=1).mean())
    if palm_size < 1e-8:
        return None
    points = (points - points[0]) / palm_size
    if np.linalg.norm(np.cross(points[5], points[17])) < 0.08:
        return None
    angles = []
    for mcp in (5, 9, 13, 17):
        pip_angle = _angle(points[mcp], points[mcp + 1], points[mcp + 2])
        dip_angle = _angle(points[mcp + 1], points[mcp + 2], points[mcp + 3])
        if pip_angle is None or dip_angle is None:
            return None
        angles.append(min(pip_angle, dip_angle))
    # Open fingers may retain a mild natural bend. Keep a dead zone between
    # extended and curled poses rather than forcing every hand into one class.
    open_score = min(float(np.clip((angle - 90) / 65, 0, 1)) for angle in angles)
    fist_score = min(float(np.clip((165 - angle) / 65, 0, 1)) for angle in angles)
    if open_score >= fist_score:
        pose, confidence = "open palm", open_score
    else:
        pose, confidence = "closed fist", fist_score
    if confidence < 0.5:
        pose = "unknown"
    return _Geometry(
        hand,
        center,
        scale,
        max(center[1], image[0, 1]) < raised_y,
        pose,
        confidence,
    )


class GestureDetector:
    """Return candidates, without emitting attacks or depending on rendering.

    Forward/backward use apparent palm expansion; monocular depth and fingertip z
    are unsuitable as absolute hand-to-camera distances. Hand rotation can still
    change apparent size, so these controls need individual webcam validation.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._tracks: dict[int, _Track] = {}
        self._next_id = 1
        self._last_timestamp = -1

    def reset_motion(self) -> None:
        self._tracks.clear()

    def _associate(self, geometries: list[_Geometry]) -> tuple[int | None, ...]:
        ids = tuple(self._tracks)
        assignments = []
        for assignment in product((*ids, None), repeat=len(geometries)):
            used = [key for key in assignment if key is not None]
            if len(set(used)) != len(used):
                continue
            cost = 0.0
            for geometry, key in zip(geometries, assignment, strict=True):
                if key is None:
                    cost += 0.35
                    continue
                track = self._tracks[key]
                distance = float(np.linalg.norm(geometry.center - track.center))
                if distance > 0.35:
                    cost = float("inf")
                    break
                mismatch = geometry.hand.handedness != track.handedness
                cost += distance + (0.04 if mismatch else 0)
            assignments.append((cost, assignment))
        assignments.sort(key=lambda item: item[0])
        if (
            len(geometries) == 2
            and len(assignments) > 1
            and assignments[1][0] - assignments[0][0] < 0.025
        ):
            # Crossing/ambiguous hands must warm up again instead of generating a velocity spike.
            return (None,) * len(geometries)
        return assignments[0][1]

    def detect(
        self, hands: tuple[TrackedHand, ...], timestamp_ms: int, *, image_size: tuple[int, int]
    ) -> GestureObservation:
        if timestamp_ms < 0 or timestamp_ms <= self._last_timestamp:
            raise ValueError("Gesture timestamps must be nonnegative and strictly increasing.")
        width, height = image_size
        if width <= 0 or height <= 0 or len(hands) > 2:
            raise ValueError("Expected positive image dimensions and at most two hands.")
        previous_timestamp = self._last_timestamp
        self._last_timestamp = timestamp_ms
        self._tracks = {
            key: track
            for key, track in self._tracks.items()
            if timestamp_ms - track.last_seen_ms <= self.settings.gesture_track_timeout_ms
        }
        geometries = []
        for hand in hands:
            geometry = _geometry(hand, width / height, self.settings.gesture_raised_y)
            if geometry is not None and not any(
                np.linalg.norm(geometry.center - other.center) < 0.04 for other in geometries
            ):
                geometries.append(geometry)
        assignments = self._associate(geometries)
        candidates: dict[Action, float] = {}
        debug = []

        def offer(action: Action, confidence: float):
            if confidence >= self.settings.gesture_confidence:
                candidates[action] = max(candidates.get(action, 0), confidence)

        for geometry, key in zip(geometries, assignments, strict=True):
            if key is None:
                key, self._next_id = self._next_id, self._next_id + 1
                self._tracks[key] = _Track(geometry.center, geometry.hand.handedness, timestamp_ms)
            track = self._tracks[key]
            if track.last_seen_ms != previous_timestamp:
                track.samples.clear()
            if track.samples and abs(log(geometry.scale / track.samples[-1][3])) > 0.5:
                track.samples.clear()
            track.center = geometry.center
            track.handedness = geometry.hand.handedness
            track.last_seen_ms = timestamp_ms
            track.samples.append((timestamp_ms, *geometry.center, geometry.scale))
            while (
                track.samples
                and timestamp_ms - track.samples[0][0] > self.settings.gesture_history_ms
            ):
                track.samples.popleft()
            vx = vy = expansion = 0.0
            ready = len(track.samples) >= 3 and timestamp_ms - track.samples[0][0] >= 60
            if ready:
                samples = np.array(track.samples)
                times = (samples[:, 0] - samples[-1, 0]) / 1000
                times -= times.mean()
                denominator = float(times @ times)
                palm_size = float(np.median(samples[:, 3]))
                vx, vy = (times @ samples[:, 1:3] / denominator / palm_size).tolist()
                expansion = float(times @ np.log(samples[:, 3]) / denominator)
            debug.append(
                HandGesture(
                    key,
                    geometry.hand.handedness,
                    geometry.pose,
                    geometry.confidence,
                    vx,
                    vy,
                    expansion,
                    ready,
                )
            )
            if geometry.pose == "closed fist":
                offer(Action.PUNCH, geometry.confidence)
                if ready and -vy >= self.settings.gesture_upward_speed and -vy > abs(vx) * 1.2:
                    offer(
                        Action.UPPERCUT,
                        min(
                            geometry.confidence,
                            0.8 + 0.2 * min(1, -vy / self.settings.gesture_upward_speed - 1),
                        ),
                    )
                if ready and expansion >= self.settings.gesture_forward_speed:
                    offer(
                        Action.HEAVY_PUNCH,
                        min(
                            geometry.confidence,
                            0.8 + 0.2 * min(1, expansion / self.settings.gesture_forward_speed - 1),
                        ),
                    )
            elif geometry.pose == "open palm":
                offer(Action.BLOCK, geometry.confidence)
            if ready and -expansion >= self.settings.gesture_backward_speed:
                offer(
                    Action.DODGE,
                    0.8 + 0.2 * min(1, -expansion / self.settings.gesture_backward_speed - 1),
                )
        if len(geometries) == 2 and all(geometry.raised for geometry in geometries):
            offer(Action.SPECIAL, 1.0)
        priority = (
            Action.SPECIAL,
            Action.UPPERCUT,
            Action.HEAVY_PUNCH,
            Action.DODGE,
            Action.PUNCH,
            Action.BLOCK,
        )
        chosen = next((action for action in priority if action in candidates), Action.IDLE)
        self._tracks = dict(
            sorted(self._tracks.items(), key=lambda item: item[1].last_seen_ms, reverse=True)[:4]
        )
        return GestureObservation(
            timestamp_ms,
            chosen,
            candidates.get(chosen, 0),
            tuple(debug),
            frozenset(candidates),
            "No hands"
            if not debug
            else ("No confident gesture" if chosen == Action.IDLE else chosen.value),
        )
