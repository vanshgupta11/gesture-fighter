"""Practice opponent that submits ordinary inputs and obeys all combat rules."""

import random

from shared.actions import Action
from shared.combat import CombatEngine


class PracticeBot:
    def __init__(self, *, seed=7, start_ms=0.0):
        self.random = random.Random(seed)
        self.next_attack = start_ms + 800.0
        self.block_until = 0.0

    def update(self, engine: CombatEngine, slot=1):
        now = engine.state.time_ms
        me, opponent = engine.state.fighters[slot], engine.state.fighters[1 - slot]
        move = (1 if opponent.x > me.x else -1) if abs(opponent.x - me.x) > 170 else 0
        engine.submit(slot, Action.BLOCK if now < self.block_until else Action.IDLE, move=move)
        if now >= self.next_attack:
            self.next_attack = now + self.random.uniform(800, 1400)
            action = self.random.choice(
                [
                    Action.PUNCH,
                    Action.PUNCH,
                    Action.HEAVY_PUNCH,
                    Action.UPPERCUT,
                    Action.DODGE,
                    Action.SPECIAL,
                ]
            )
            engine.submit(slot, action, move=move)
            if self.random.random() < 0.3:
                self.block_until = now + 500
