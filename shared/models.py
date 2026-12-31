"""Pure game state; independent of graphics, camera and transport libraries."""

from dataclasses import dataclass, field
from enum import StrEnum

from shared.actions import Action


class MatchStatus(StrEnum):
    LOBBY = "LOBBY"
    COUNTDOWN = "COUNTDOWN"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    ENDED = "ENDED"


@dataclass(slots=True)
class FighterState:
    slot: int
    name: str
    x: float
    hp: int = 100
    energy: float = 50.0
    facing: int = 1
    action: Action = Action.IDLE
    action_started_ms: float = 0.0
    action_until_ms: float = 0.0
    dodge_until_ms: float = 0.0
    block_until_ms: float = 0.0
    hit_until_ms: float = 0.0
    move: int = 0
    connected: bool = True
    ready: bool = False
    wins: int = 0


@dataclass(slots=True)
class MatchState:
    match_id: str
    fighters: list[FighterState] = field(default_factory=list)
    status: MatchStatus = MatchStatus.LOBBY
    round_number: int = 1
    tick: int = 0
    time_ms: float = 0.0
    round_started_ms: float = 0.0
    winner: int | None = None
    reason: str = ""
