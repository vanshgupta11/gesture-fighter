"""Deterministic combat used by local practice and authoritative matches."""

from dataclasses import asdict, dataclass
from math import ceil, isfinite

from shared.actions import PULSE_ACTIONS, Action
from shared.config import Settings
from shared.models import FighterState, MatchState, MatchStatus


@dataclass(frozen=True, slots=True)
class AttackSpec:
    damage: int
    reach: float
    windup_ms: int
    recovery_ms: int
    cooldown_ms: int
    cost: int = 0


@dataclass(frozen=True, slots=True)
class CombatRules:
    max_hp: int = 100
    max_energy: int = 100
    start_energy: int = 50
    energy_regen: float = 7.0
    punch_damage: int = 10
    heavy_damage: int = 20
    uppercut_damage: int = 15
    special_damage: int = 30
    block_multiplier: float = 0.25
    special_cost: int = 50
    round_seconds: int = 90
    input_timeout_ms: int = 350
    world_width: int = 1280
    floor_y: int = 585
    fighter_width: int = 76
    fighter_height: int = 164
    walk_speed: float = 245.0
    punch_cooldown_ms: int = 450
    heavy_cooldown_ms: int = 900
    uppercut_cooldown_ms: int = 750
    dodge_cooldown_ms: int = 800
    special_cooldown_ms: int = 2500

    @classmethod
    def from_settings(cls, settings: Settings) -> "CombatRules":
        names = (
            "max_hp",
            "max_energy",
            "start_energy",
            "energy_regen",
            "punch_damage",
            "heavy_damage",
            "uppercut_damage",
            "special_damage",
            "block_multiplier",
            "special_cost",
            "round_seconds",
            "input_timeout_ms",
        )
        values = {name: getattr(settings, name) for name in names}
        for name in ("punch", "heavy", "uppercut", "dodge", "special"):
            values[f"{name}_cooldown_ms"] = getattr(settings, f"combat_{name}_cooldown_ms")
        return cls(**values)

    def attacks(self) -> dict[Action, AttackSpec]:
        return {
            Action.PUNCH: AttackSpec(self.punch_damage, 112, 120, 330, self.punch_cooldown_ms),
            Action.HEAVY_PUNCH: AttackSpec(
                self.heavy_damage, 142, 260, 650, self.heavy_cooldown_ms
            ),
            Action.UPPERCUT: AttackSpec(
                self.uppercut_damage, 105, 180, 520, self.uppercut_cooldown_ms
            ),
            Action.SPECIAL: AttackSpec(
                self.special_damage, 245, 420, 900, self.special_cooldown_ms, self.special_cost
            ),
            Action.DODGE: AttackSpec(0, 0, 0, 300, self.dodge_cooldown_ms),
        }


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    def intersects(self, other: "Rect") -> bool:
        return (
            self.x < other.x + other.width
            and self.x + self.width > other.x
            and self.y < other.y + other.height
            and self.y + self.height > other.y
        )


@dataclass(slots=True)
class _Attack:
    slot: int
    action: Action
    impact_ms: float
    facing: int


class CombatEngine:
    def __init__(
        self, rules: CombatRules | None = None, *, match_id="LOCAL", names=("Player 1", "Player 2")
    ):
        self.rules = rules or CombatRules()
        self.specs = self.rules.attacks()
        self.state = MatchState(match_id)
        self._attacks: list[_Attack] = []
        self._cooldowns: dict[tuple[int, Action], float] = {}
        self._last_input = [0.0, 0.0]
        self._make_fighters(names)

    def _make_fighters(self, names):
        wins = [fighter.wins for fighter in self.state.fighters] or [0, 0]
        self.state.fighters = [
            FighterState(
                index,
                name,
                x,
                self.rules.max_hp,
                min(self.rules.max_energy, self.rules.start_energy),
                facing=facing,
                wins=wins[index],
            )
            for index, (name, x, facing) in enumerate(
                zip(names, (540.0, 720.0), (1, -1), strict=True)
            )
        ]

    def start(self) -> None:
        self.state.status = MatchStatus.ACTIVE
        self.state.round_started_ms = self.state.time_ms
        self.state.winner, self.state.reason = None, ""

    def restart(self) -> None:
        names = tuple(fighter.name for fighter in self.state.fighters)
        self.state.round_number += 1
        self._make_fighters(names)
        self._attacks.clear()
        self._cooldowns.clear()
        self._last_input = [self.state.time_ms] * 2
        self.start()

    def neutralize(self) -> None:
        self._attacks.clear()
        for fighter in self.state.fighters:
            fighter.move = 0
            fighter.block_until_ms = fighter.dodge_until_ms = 0
            fighter.action_until_ms = self.state.time_ms
            fighter.action = Action.IDLE

    def pause(self) -> None:
        if self.state.status == MatchStatus.ACTIVE:
            self.neutralize()
            self.state.status = MatchStatus.PAUSED

    def submit(self, slot: int, action: Action, *, move: int = 0) -> tuple[bool, str]:
        if slot not in (0, 1) or move not in (-1, 0, 1) or not isinstance(action, Action):
            return False, "Invalid input"
        if self.state.status != MatchStatus.ACTIVE:
            return False, "Match is not active"
        fighter = self.state.fighters[slot]
        now = self.state.time_ms
        fighter.move = move
        self._last_input[slot] = now
        if action in (Action.IDLE, Action.BLOCK):
            fighter.block_until_ms = (
                (now + self.rules.input_timeout_ms) if action == Action.BLOCK else 0
            )
            if now >= fighter.action_until_ms:
                fighter.action = action
            return True, ""
        if action not in PULSE_ACTIONS:
            return False, "Unknown action"
        if now < fighter.action_until_ms:
            return False, "Fighter is recovering"
        if now < self._cooldowns.get((slot, action), 0):
            return False, "Action is on cooldown"
        spec = self.specs[action]
        if fighter.energy < spec.cost:
            return False, "Not enough energy"
        fighter.energy -= spec.cost
        fighter.block_until_ms = 0
        fighter.action, fighter.action_started_ms = action, now
        fighter.action_until_ms = now + spec.recovery_ms
        self._cooldowns[slot, action] = now + spec.cooldown_ms
        if action == Action.DODGE:
            fighter.dodge_until_ms = now + spec.recovery_ms
        else:
            self._attacks.append(_Attack(slot, action, now + spec.windup_ms, fighter.facing))
        return True, ""

    def hurtbox(self, fighter: FighterState) -> Rect:
        return Rect(
            fighter.x - self.rules.fighter_width / 2,
            self.rules.floor_y - self.rules.fighter_height,
            self.rules.fighter_width,
            self.rules.fighter_height,
        )

    def hitbox(self, fighter: FighterState, action: Action, facing: int) -> Rect:
        reach = self.specs[action].reach
        x = (
            fighter.x + self.rules.fighter_width / 2
            if facing > 0
            else (fighter.x - self.rules.fighter_width / 2 - reach)
        )
        top = self.rules.floor_y - (155 if action == Action.UPPERCUT else 120)
        return Rect(x, top, reach, 100 if action == Action.SPECIAL else 65)

    def _separate(self) -> None:
        left, right = sorted(self.state.fighters, key=lambda fighter: fighter.x)
        gap = self.rules.fighter_width
        if right.x - left.x < gap:
            middle = (left.x + right.x) / 2
            left.x, right.x = middle - gap / 2, middle + gap / 2
        for fighter in self.state.fighters:
            fighter.x = max(70, min(self.rules.world_width - 70, fighter.x))
        # Preserve ordering at the walls as well.
        if right.x - left.x < gap:
            if left.x <= 70:
                right.x = left.x + gap
            else:
                left.x = right.x - gap

    def advance(self, elapsed_ms: float) -> None:
        if not isfinite(elapsed_ms) or elapsed_ms < 0 or elapsed_ms > 10000:
            raise ValueError("Advance duration must be finite and between 0 and 10000 ms")
        while elapsed_ms > 1e-6 and self.state.status == MatchStatus.ACTIVE:
            step = min(1000 / 60, elapsed_ms)
            self._step(step)
            elapsed_ms -= step

    def _step(self, elapsed_ms):
        self.state.time_ms += elapsed_ms
        self.state.tick += 1
        now = self.state.time_ms
        for fighter in self.state.fighters:
            fighter.energy = min(
                self.rules.max_energy, fighter.energy + self.rules.energy_regen * elapsed_ms / 1000
            )
            if now - self._last_input[fighter.slot] > self.rules.input_timeout_ms:
                fighter.move, fighter.block_until_ms = 0, 0
            busy = now < fighter.action_until_ms
            if not busy:
                fighter.action = Action.BLOCK if fighter.block_until_ms > now else Action.IDLE
                opponent = self.state.fighters[1 - fighter.slot]
                fighter.facing = 1 if opponent.x > fighter.x else -1
            if now < fighter.dodge_until_ms:
                fighter.x -= fighter.facing * 360 * elapsed_ms / 1000
            elif not busy and fighter.action != Action.BLOCK:
                fighter.x += fighter.move * self.rules.walk_speed * elapsed_ms / 1000
        self._separate()
        due = [attack for attack in self._attacks if attack.impact_ms <= now + 1e-6]
        self._attacks = [attack for attack in self._attacks if attack.impact_ms > now + 1e-6]
        hits = []
        for attack in due:
            attacker, defender = (
                self.state.fighters[attack.slot],
                self.state.fighters[1 - attack.slot],
            )
            if defender.dodge_until_ms > now or not self.hitbox(
                attacker, attack.action, attack.facing
            ).intersects(self.hurtbox(defender)):
                continue
            blocking = defender.action == Action.BLOCK and defender.block_until_ms > now
            damage = self.specs[attack.action].damage
            if blocking:
                damage = ceil(damage * self.rules.block_multiplier)
            hits.append((attacker, defender, damage, attack.facing, blocking))
        # Resolve both fighters' impacts together so input ordering cannot decide a double KO.
        for attacker, defender, damage, facing, blocking in hits:
            defender.hp = max(0, defender.hp - damage)
            defender.hit_until_ms = now + 140
            defender.x += facing * (6 if blocking else 22)
            attacker.energy = min(self.rules.max_energy, attacker.energy + (6 if damage else 0))
        self._separate()
        living = [fighter.slot for fighter in self.state.fighters if fighter.hp > 0]
        if len(living) < 2:
            self.finish(living[0] if living else None, "Knockout" if living else "Double knockout")
        elif now - self.state.round_started_ms >= self.rules.round_seconds * 1000:
            hp = [fighter.hp for fighter in self.state.fighters]
            self.finish(None if hp[0] == hp[1] else int(hp[1] > hp[0]), "Time limit")

    def finish(self, winner: int | None, reason: str) -> None:
        if self.state.status == MatchStatus.ENDED:
            return
        self.state.status = MatchStatus.ENDED
        self.state.winner, self.state.reason = winner, reason
        if winner is not None:
            self.state.fighters[winner].wins += 1
        self.neutralize()

    def snapshot(self) -> dict:
        data = asdict(self.state)
        data["remaining_ms"] = max(
            0,
            round(
                self.rules.round_seconds * 1000 - (self.state.time_ms - self.state.round_started_ms)
            ),
        )
        data["rules"] = {
            key: getattr(self.rules, key)
            for key in (
                "max_hp",
                "max_energy",
                "world_width",
                "floor_y",
                "fighter_width",
                "fighter_height",
            )
        }
        return data
