"""Translate accepted vision input into combat commands without camera ownership."""

from dataclasses import dataclass

from shared.actions import PULSE_ACTIONS, Action


@dataclass(frozen=True, slots=True)
class GestureInput:
    held_action: Action = Action.IDLE
    move: int = 0
    pulses: tuple[Action, ...] = ()
    ready: bool = False
    status: str = "Waiting for camera"


class GestureInputAdapter:
    def __init__(self):
        self._last_sequence = 0

    def sample(self, worker, state: dict, *, slot=0, now_ms: int | None = None) -> GestureInput:
        snapshot = worker.snapshot()
        events = worker.drain_actions(now_ms=now_ms)
        fresh = snapshot.is_fresh(None if now_ms is None else now_ms / 1000)
        if not fresh or not snapshot.hands:
            return GestureInput(status=snapshot.message if not fresh else "No hands: input idle")
        held = Action.BLOCK if snapshot.gesture.action == Action.BLOCK else Action.IDLE
        accepted = []
        for event in events:
            if event.sequence > self._last_sequence:
                self._last_sequence = event.sequence
                if event.action in PULSE_ACTIONS:
                    accepted.append(event.action)
        me, opponent = state["fighters"][slot], state["fighters"][1 - slot]
        distance = opponent["x"] - me["x"]
        move = (1 if distance > 0 else -1) if abs(distance) > 155 and held != Action.BLOCK else 0
        return GestureInput(held, move, tuple(accepted), True, snapshot.gesture.status)
