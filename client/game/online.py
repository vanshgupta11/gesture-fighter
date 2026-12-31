"""Online screen flow and input-only combat with server-owned room lifecycles."""

from time import monotonic

import pygame

from client.game.player import ATTACK_KEYS, held_input
from client.game.renderer import ArenaRenderer
from client.network.websocket_client import WebSocketClient
from client.ui.lobby import OnlineLobbyScreen
from client.ui.online_widgets import copy_room_code
from shared.actions import Action
from shared.combat import CombatEngine


def _vision(settings):
    from client.game.gesture_input import GestureInputAdapter
    from client.vision.pipeline import VisionWorker

    worker = VisionWorker(settings)
    worker.start()
    return worker, GestureInputAdapter()


def run_online(
    screen,
    settings,
    *,
    room_id=None,
    name="Player",
    gestures=False,
    matchmaking=False,
    smoke_test=False,
):
    network = WebSocketClient(
        settings.server_url, room_id=room_id, name=name, matchmaking=matchmaking
    )
    worker, adapter = _vision(settings) if gestures and not smoke_test else (None, None)
    renderer, lobby, clock = ArenaRenderer(screen), OnlineLobbyScreen(screen), pygame.time.Clock()
    placeholder = CombatEngine(names=(name, "Waiting for opponent")).snapshot()
    if not smoke_test:
        network.start()
    frames, vision_pending, search_after_leave = 0, None, False
    notice, notice_until, last_unready = "", 0.0, 0.0
    try:
        while True:
            clock.tick(settings.render_fps)
            now = monotonic()
            if worker is not None and vision_pending and not worker.alive:
                if vision_pending == "disable":
                    worker, adapter, gestures = None, None, False
                else:
                    worker, adapter = _vision(settings)
                vision_pending = None
            status = network.snapshot()
            real_state = status["state"]
            state = real_state or placeholder
            slot = status["slot"]
            gesture_input = adapter.sample(worker, state, slot=slot or 0) if worker else None
            vision_ready = bool(gesture_input and gesture_input.ready and not vision_pending)
            interactive = not (
                real_state
                and state["status"] == "ACTIVE"
                and status["connected"]
                and status["state_age"] <= 0.75
            )
            focused = pygame.key.get_focused()
            if (
                search_after_leave
                and not status["room_id"]
                and not status["pending"]
                and status["connected"]
            ):
                if network.find_match():
                    search_after_leave = False
            if (
                gestures
                and not vision_ready
                and real_state
                and slot is not None
                and state["status"] in {"LOBBY", "COUNTDOWN", "ENDED"}
                and state["fighters"][slot]["ready"]
                and now - last_unready > 0.5
            ):
                network.ready(False)
                last_unready = now
            if interactive:
                lobby.draw(
                    status,
                    gestures=gestures,
                    vision_ready=vision_ready,
                    vision_status=gesture_input.status if gesture_input else "Camera starting...",
                    notice=notice if now < notice_until else "",
                )
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    return "menu"
                action = lobby.handle_event(event) if interactive else None
                if not interactive and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_c and worker:
                        action = "camera"
                    elif not gestures and focused and event.key in ATTACK_KEYS:
                        player, attack = ATTACK_KEYS[event.key]
                        if player == 0:
                            network.send_action(attack)
                if action in {"menu", "setup"}:
                    return "menu" if action == "menu" else "online_setup"
                if action == "ready" and real_state and slot is not None:
                    network.ready(not state["fighters"][slot]["ready"])
                elif action == "copy" and status["room_id"]:
                    notice, notice_until = copy_room_code(status["room_id"]), now + 3
                elif action == "cancel":
                    network.cancel_match()
                elif action == "retry":
                    network.retry()
                elif action == "find":
                    network.find_match()
                elif action == "create":
                    network.create_room()
                elif action == "new_match":
                    search_after_leave = network.leave_room()
                elif action == "input" and not smoke_test:
                    if real_state and slot is not None and state["fighters"][slot]["ready"]:
                        network.ready(False)
                    if worker is None:
                        worker, adapter = _vision(settings)
                        gestures = True
                    else:
                        worker.stop(timeout=0)
                        vision_pending = "disable"
                elif action == "camera" and worker is not None:
                    worker.stop(timeout=0)
                    vision_pending = "restart"
            if not interactive and focused:
                if gestures:
                    network.set_held(
                        gesture_input.held_action if vision_ready else Action.IDLE,
                        gesture_input.move if vision_ready else 0,
                    )
                    if vision_ready:
                        for attack in gesture_input.pulses:
                            network.send_action(attack)
                else:
                    action, move = held_input(pygame.key.get_pressed(), 0)
                    network.set_held(action, move)
            else:
                network.set_held(Action.IDLE)
            if not interactive:
                renderer.draw(
                    state,
                    banner=f"Room {status['room_id']} / RTT {status['latency_ms']:.0f} ms",
                    hint=(
                        "Gesture control / C retry camera / Escape leave match"
                        if gestures
                        else "A/D move  S block  F/G/H attacks  J dodge  K special / Escape leave"
                    ),
                    diagnostic=(
                        status["error"]
                        or (gesture_input.status if gesture_input else "Server-authoritative match")
                    )[:110],
                )
            pygame.display.flip()
            frames += 1
            if smoke_test and frames >= 3:
                return "menu"
    finally:
        network.stop(graceful=True)
        if worker is not None:
            worker.stop()
