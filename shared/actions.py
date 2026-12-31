"""Action names shared by gesture input and future combat/network adapters."""

from enum import StrEnum


class Action(StrEnum):
    IDLE = "IDLE"
    PUNCH = "PUNCH"
    BLOCK = "BLOCK"
    HEAVY_PUNCH = "HEAVY_PUNCH"
    UPPERCUT = "UPPERCUT"
    DODGE = "DODGE"
    SPECIAL = "SPECIAL"


PULSE_ACTIONS = frozenset(Action) - {Action.IDLE, Action.BLOCK}
MOTION_ACTIONS = frozenset({Action.HEAVY_PUNCH, Action.UPPERCUT, Action.DODGE})
