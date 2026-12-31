"""Desktop menu and independently runnable game and vision modes."""

import argparse
import os
import sys

from shared.config import Settings
from shared.constants import GAME_TITLE


def main() -> int:
    parser = argparse.ArgumentParser(description=GAME_TITLE)
    parser.add_argument("--smoke-test", action="store_true", help="Render one frame and exit")
    parser.add_argument("--setup-only", action="store_true", help="Show the Phase 1 startup screen")
    parser.add_argument("--local", action="store_true", help="Start local keyboard versus")
    parser.add_argument(
        "--practice", action="store_true", help="Start keyboard practice against CPU"
    )
    parser.add_argument(
        "--gesture-debug", action="store_true", help="Show the Phase 3 gesture debugger"
    )
    parser.add_argument(
        "--camera-only", action="store_true", help="Show Phase 2 tracking without gestures"
    )
    parser.add_argument(
        "--gestures", action="store_true", help="Use gestures in CPU practice or online"
    )
    parser.add_argument(
        "--online", action="store_true", help="Create or join an authoritative online match"
    )
    parser.add_argument("--room", help="Six-character online room code")
    parser.add_argument(
        "--name", default="Player", help="Player name, up to 20 letters/digits/spaces"
    )
    parser.add_argument("--server", help="WebSocket URL, for example ws://192.168.1.10:8000/ws")
    parser.add_argument(
        "--matchmake", action="store_true", help="Find another waiting online player"
    )
    parser.add_argument("--online-setup", action="store_true", help="Open the online setup form")
    parser.add_argument("--settings", action="store_true", help="Open editable desktop settings")
    parser.add_argument(
        "--check-vision", action="store_true", help="Verify model inference without a camera"
    )
    args = parser.parse_args()
    if args.matchmake and args.room:
        parser.error("--matchmake and --room select different online modes")
    if args.check_vision:
        import numpy as np

        from client.vision.hand_tracker import HandTracker

        try:
            with HandTracker(Settings()) as tracker:
                for timestamp in (0, 33, 66):
                    result = tracker.process(np.zeros((480, 640, 3), np.uint8), timestamp)
                    if result.hands:
                        raise RuntimeError("Unexpected hand on a blank frame")
            print("Hand Landmarker native inference verified.")
            return 0
        except Exception as exc:
            print(f"Native vision verification failed: {exc}", file=sys.stderr)
            return 1
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    if args.smoke_test:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    try:
        import pygame
    except ImportError:
        print('Client dependencies missing. Install with: python -m pip install -e ".[client]"')
        return 1

    try:
        settings = Settings(server_url=args.server) if args.server else Settings()
        pygame.display.init()
        pygame.font.init()
        screen = pygame.display.set_mode((settings.window_width, settings.window_height))
        pygame.display.set_caption(GAME_TITLE)
        if not (args.setup_only or args.camera_only or args.gesture_debug):
            from client.game.engine import run_local
            from client.ui.menu import run_menu

            mode = (
                "gestures"
                if args.gestures
                else "local"
                if args.local
                else "practice"
                if args.practice
                else "menu"
            )
            if args.online or args.room or args.matchmake:
                mode = "online"
            if args.online_setup:
                mode = "online_setup"
            if args.settings:
                mode = "settings"
            online_options = {
                "mode": "matchmaking" if args.matchmake else "join" if args.room else "create",
                "room_id": args.room.upper() if args.room else None,
                "name": args.name,
                "server_url": settings.server_url,
                "gestures": args.gestures,
            }
            while True:
                if mode == "menu":
                    mode = run_menu(screen, settings, smoke_test=args.smoke_test)
                if mode == "quit":
                    break
                if mode in ("local", "practice", "gestures"):
                    mode = run_local(
                        screen,
                        settings,
                        practice=mode in ("practice", "gestures"),
                        gestures=mode == "gestures",
                        smoke_test=args.smoke_test,
                    )
                elif mode in ("debug", "camera"):
                    outcome = _run_camera_setup(
                        screen, settings, smoke_test=args.smoke_test, gesture_debug=mode == "debug"
                    )
                    mode = "quit" if outcome == "quit" else "menu"
                elif mode == "online_setup":
                    from client.ui.lobby import run_online_setup

                    result = run_online_setup(
                        screen,
                        settings,
                        smoke_test=args.smoke_test,
                        **{key: value for key, value in online_options.items() if key != "mode"},
                    )
                    if isinstance(result, dict):
                        online_options = result
                        mode = "online"
                    else:
                        mode = result
                elif mode == "settings":
                    from client.ui.settings import run_settings

                    settings, mode = run_settings(screen, settings, smoke_test=args.smoke_test)
                    screen = pygame.display.set_mode(
                        (settings.window_width, settings.window_height)
                    )
                elif mode == "online":
                    from client.game.online import run_online

                    mode = run_online(
                        screen,
                        Settings(
                            **{**settings.model_dump(), "server_url": online_options["server_url"]}
                        ),
                        room_id=online_options["room_id"],
                        name=online_options["name"],
                        gestures=online_options["gestures"],
                        matchmaking=online_options["mode"] == "matchmaking",
                        smoke_test=args.smoke_test,
                    )
                if args.smoke_test:
                    break
            return 0
        if not args.setup_only:
            _run_camera_setup(
                screen, settings, smoke_test=args.smoke_test, gesture_debug=not args.camera_only
            )
            return 0
        title_font = pygame.font.Font(None, 76)
        body_font = pygame.font.Font(None, 30)
        clock = pygame.time.Clock()
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (
                    event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                ):
                    running = False
            screen.fill((15, 20, 34))
            lines = [
                (title_font, GAME_TITLE, (75, 220, 195)),
                (body_font, "Phase 1 | Project setup", (235, 240, 250)),
                (body_font, "Client rendering and configuration are ready.", (180, 190, 210)),
                (
                    body_font,
                    "Open Gesture Debugger from the main menu for tracking.",
                    (180, 190, 210),
                ),
                (body_font, "Press Escape or close the window to exit.", (180, 190, 210)),
            ]
            for index, (font, label, color) in enumerate(lines):
                surface = font.render(label, True, color)
                screen.blit(
                    surface, surface.get_rect(center=(settings.window_width // 2, 190 + index * 66))
                )
            pygame.display.flip()
            clock.tick(settings.render_fps)
            if args.smoke_test:
                running = False
    except Exception as exc:
        print(f"Client startup failed: {exc}", file=sys.stderr)
        return 1
    finally:
        pygame.quit()
    return 0


def _run_camera_setup(screen, settings, *, smoke_test=False, gesture_debug=True) -> str:
    import pygame

    from client.ui.camera_setup import CameraSetupScreen
    from client.vision.pipeline import VisionSnapshot, VisionWorker

    view = CameraSetupScreen(screen, mirror=settings.preview_mirror, gesture_debug=gesture_debug)
    worker = None
    ready = False
    restarting = False
    clock = pygame.time.Clock()
    try:
        if not smoke_test:
            worker = VisionWorker(settings, gestures_enabled=gesture_debug)
            worker.start()
        running = True
        while running:
            if restarting and not worker.alive:
                worker = VisionWorker(settings, gestures_enabled=gesture_debug)
                worker.start()
                restarting = False
            snapshot = worker.snapshot() if worker else VisionSnapshot()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
                elif ready:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_b:
                        ready = False
                        restarting = True
                elif not restarting and worker is not None:
                    action = view.handle_event(event, snapshot)
                    if action == "continue":
                        worker.stop(timeout=0)
                        ready = True
                    elif action == "retry":
                        worker.stop(timeout=0)
                        restarting = True
            if ready:
                view.draw_ready(stopping=worker.alive)
            else:
                view.draw(snapshot, restarting=restarting)
            pygame.display.flip()
            clock.tick(settings.render_fps)
            if smoke_test:
                running = False
    finally:
        if worker is not None and not worker.stop():
            print(
                "Camera driver is still stopping; the operating system will release it on exit.",
                file=sys.stderr,
            )
    return "menu"


if __name__ == "__main__":
    raise SystemExit(main())
