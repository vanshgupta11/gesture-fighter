"""Temporal confirmation, release latches and cooldowns for local gesture input."""

from dataclasses import dataclass

from client.vision.gesture_detector import GestureObservation
from shared.actions import MOTION_ACTIONS, PULSE_ACTIONS, Action
from shared.config import Settings


@dataclass(frozen=True, slots=True)
class ActionEvent:
    sequence: int
    action: Action
    timestamp_ms: int
    confidence: float


@dataclass(frozen=True, slots=True)
class GestureState:
    action: Action = Action.IDLE
    confidence: float = 0.0
    raw_action: Action = Action.IDLE
    raw_confidence: float = 0.0
    progress: float = 0.0
    status: str = "Waiting for hands"
    event: ActionEvent | None = None
    last_event: ActionEvent | None = None
    cooldown_remaining_ms: int = 0


class GestureSmoother:
    """Attack events are pulses; a recognized/held action is not a repeated event.

    Tracking loss cancels confirmation but preserves latches and cooldowns. A held
    attack that was rejected during cooldown must be released, not queued for later.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._candidate = Action.IDLE
        self._candidate_since = 0
        self._candidate_frames = 0
        self._last_timestamp = -1
        self._consumed: set[Action] = set()
        self._release_since: dict[Action, int] = {}
        self._last_fired: dict[Action, int] = {}
        self._last_event: ActionEvent | None = None
        self._sequence = 0
        self._cooldowns = {
            Action.PUNCH: settings.gesture_punch_cooldown_ms,
            Action.HEAVY_PUNCH: settings.gesture_heavy_cooldown_ms,
            Action.UPPERCUT: settings.gesture_uppercut_cooldown_ms,
            Action.DODGE: settings.gesture_dodge_cooldown_ms,
            Action.SPECIAL: settings.gesture_special_cooldown_ms,
        }

    def interrupt(self) -> None:
        """Drop pending confirmation on camera failure while keeping anti-repeat state."""
        self._candidate = Action.IDLE
        self._candidate_frames = 0
        self._release_since.clear()

    def update(self, observation: GestureObservation) -> GestureState:
        now = observation.timestamp_ms
        if now <= self._last_timestamp or now < 0:
            raise ValueError("Smoothing timestamps must be nonnegative and strictly increasing.")
        if now - self._last_timestamp > self.settings.gesture_track_timeout_ms:
            self.interrupt()
        self._last_timestamp = now
        raw = observation.action
        visible = bool(observation.hands)
        if not visible:
            self.interrupt()
            return GestureState(
                raw_action=raw,
                status="No hands; show a neutral/open hand",
                last_event=self._last_event,
            )

        for action in tuple(self._consumed):
            if action in observation.active_actions:
                self._release_since.pop(action, None)
            else:
                since = self._release_since.setdefault(action, now)
                if now - since >= self.settings.gesture_release_ms:
                    self._consumed.discard(action)
                    self._release_since.pop(action, None)

        if raw != Action.IDLE and observation.confidence < self.settings.gesture_confidence:
            raw = Action.IDLE
        if raw != self._candidate or self._candidate_frames == 0:
            self._candidate, self._candidate_since, self._candidate_frames = raw, now, 1
        else:
            self._candidate_frames += 1

        if raw == Action.SPECIAL:
            hold = self.settings.gesture_special_stable_ms
        elif raw in MOTION_ACTIONS:
            hold = self.settings.gesture_motion_stable_ms
        else:
            hold = self.settings.gesture_stable_ms
        required_frames = 2 if raw in MOTION_ACTIONS else 3
        progress = min(1.0, (now - self._candidate_since) / hold)
        confirmed = progress >= 1 and self._candidate_frames >= required_frames
        action, confidence, event = Action.IDLE, 0.0, None
        status, remaining = "No confident gesture", 0
        if raw != Action.IDLE:
            status = f"Confirming {raw.value}"
        if raw != Action.IDLE and confirmed:
            action, confidence = raw, observation.confidence
            if raw == Action.BLOCK:
                status = "Blocking while palm stays open"
            elif raw in PULSE_ACTIONS:
                remaining = max(
                    0,
                    self._last_fired.get(raw, -100000) + self._cooldowns[raw] - now,
                    (self._last_event.timestamp_ms + self.settings.gesture_global_cooldown_ms - now)
                    if self._last_event
                    else 0,
                )
                if raw in self._consumed:
                    status = "Held; release to repeat"
                else:
                    self._consumed.add(raw)
                    # Motion/special must not create a trailing normal punch from the same fist.
                    if Action.PUNCH in observation.active_actions:
                        self._consumed.add(Action.PUNCH)
                    if remaining:
                        status = "Cooldown; release and retry"
                    else:
                        self._sequence += 1
                        event = ActionEvent(self._sequence, raw, now, confidence)
                        self._last_event = event
                        self._last_fired[raw] = now
                        status = "Action accepted"
        return GestureState(
            action,
            confidence,
            observation.action,
            observation.confidence,
            progress,
            status,
            event,
            self._last_event,
            remaining,
        )
