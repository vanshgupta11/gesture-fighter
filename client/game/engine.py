"""Local match loop; combat, rendering and input recognition remain separate."""

import pygame

from client.game.bot import PracticeBot
from client.game.player import ATTACK_KEYS, held_input
from client.game.renderer import ArenaRenderer
from shared.actions import Action
from shared.combat import CombatEngine, CombatRules
from shared.models import MatchStatus


def run_local(screen, settings, *, practice=False, gestures=False, smoke_test=False):
    engine = CombatEngine(
        CombatRules.from_settings(settings),
        names=("Player 1", "Practice CPU" if practice else "Player 2"),
    )
    engine.start()
    bot, renderer = PracticeBot(), ArenaRenderer(screen)
    worker, adapter = None, None
    restarting, started = False, not gestures
    if gestures:
        from client.game.gesture_input import GestureInputAdapter
        from client.vision.pipeline import VisionWorker

        adapter = GestureInputAdapter()
        if not smoke_test:
            worker = VisionWorker(settings)
            worker.start()
        engine.pause()
    clock, accumulator, frames = pygame.time.Clock(), 0.0, 0
    running = True
    try:
        while running:
            accumulator += min(clock.tick(settings.render_fps), 100)
            focused = pygame.key.get_focused() or smoke_test
            if not focused:
                engine.pause()
            elif not gestures and engine.state.status == MatchStatus.PAUSED:
                engine.state.status = MatchStatus.ACTIVE
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_r:
                        engine.restart()
                        bot = PracticeBot(
                            seed=engine.state.round_number, start_ms=engine.state.time_ms
                        )
                    elif event.key == pygame.K_c and gestures and worker is not None:
                        worker.stop(timeout=0)
                        restarting = True
                        engine.pause()
                    elif event.key in ATTACK_KEYS:
                        slot, action = ATTACK_KEYS[event.key]
                        if not ((practice and slot == 1) or (gestures and slot == 0)):
                            engine.submit(slot, action)
            gesture_input = None
            if gestures and worker is not None:
                if restarting and not worker.alive:
                    worker = VisionWorker(settings)
                    adapter = GestureInputAdapter()
                    worker.start()
                    restarting = False
                gesture_input = adapter.sample(worker, engine.snapshot())
                snapshot = worker.snapshot()
                if restarting or not snapshot.is_fresh():
                    engine.pause()
                elif gesture_input.ready and focused and engine.state.status == MatchStatus.PAUSED:
                    engine.state.status = MatchStatus.ACTIVE
                    started = True
                if not started:
                    engine.pause()
                for action in gesture_input.pulses:
                    engine.submit(0, action, move=gesture_input.move)
            keys = pygame.key.get_pressed()
            while accumulator >= 1000 / 60:
                for slot in range(1 if practice else 2):
                    if gestures and slot == 0:
                        action, move = (
                            (gesture_input.held_action, gesture_input.move)
                            if gesture_input
                            else (Action.IDLE, 0)
                        )
                    else:
                        action, move = held_input(keys, slot)
                    engine.submit(slot, action, move=move)
                if practice and engine.state.status == MatchStatus.ACTIVE:
                    bot.update(engine)
                engine.advance(1000 / 60)
                accumulator -= 1000 / 60
            renderer.draw(
                engine.snapshot(),
                banner=(gesture_input.status[:95] if gesture_input else "Show a hand to start")
                if gestures
                else "",
                hint=(
                    "Gesture control: fist/palm/thrust/up/back/both raised  |  C retry camera"
                    if gestures
                    else "P1: A/D move  S block  F/G/H punch/heavy/uppercut  J dodge  K special"
                ),
                diagnostic=(
                    "P2: arrows move  Right Shift block  U/I/O attacks  P dodge  L special"
                    if not practice
                    else "Practice CPU obeys the same combat rules."
                )
                + "   |   R restart / Escape menu",
            )
            pygame.display.flip()
            frames += 1
            if smoke_test and frames >= 3:
                break
    finally:
        if worker is not None:
            worker.stop()
    return "menu"
