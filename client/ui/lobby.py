"""Online setup, matchmaking, lobby, countdown, reconnect and result screens."""

import math

import pygame

from client.ui.online_widgets import ACCENT, MUTED, PANEL, TEXT, WARNING, OnlineCanvas
from shared.config import Settings
from shared.messages import CreateRoom, FindMatch, JoinRoom


class OnlineSetupScreen(OnlineCanvas):
    def __init__(
        self, screen, settings, *, name="Player", server_url=None, room_id="", gestures=False
    ):
        super().__init__(screen)
        self.settings = settings
        self.values = {
            "name": name,
            "server": server_url or settings.server_url,
            "room": room_id or "",
        }
        self.gestures, self.active, self.selected, self.error = gestures, "name", False, ""
        self.fields = {
            "name": pygame.Rect(100, 185, 1080, 52),
            "server": pygame.Rect(100, 285, 1080, 52),
            "room": pygame.Rect(100, 385, 470, 52),
        }

    def submit(self, mode):
        try:
            validated = Settings(
                **{**self.settings.model_dump(), "server_url": self.values["server"].strip()}
            )
            fields = {"name": self.values["name"]}
            model = (
                JoinRoom(type="JOIN_ROOM", room_id=self.values["room"].strip().upper(), **fields)
                if mode == "join"
                else FindMatch(type="FIND_MATCH", **fields)
                if mode == "matchmaking"
                else CreateRoom(type="CREATE_ROOM", **fields)
            )
            self.error = ""
            return {
                "mode": mode,
                "name": model.name,
                "server_url": validated.server_url,
                "room_id": model.room_id if mode == "join" else None,
                "gestures": self.gestures,
            }
        except ValueError as exc:
            if hasattr(exc, "errors"):
                issue = exc.errors()[0]
                self.error = f"{issue['loc'][0]}: {issue['msg']}"
            else:
                self.error = str(exc)
            return None

    def _type(self, text):
        field = self.active
        if field == "room":
            text = "".join(
                char for char in text.upper() if char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ23456789"
            )
        elif field == "name":
            text = "".join(char for char in text if char.isalnum() or char in " _-")
        else:
            text = "".join(
                char for char in text if char.isascii() and char.isprintable() and char != " "
            )
        if not text:
            return
        if self.selected and text:
            self.values[field] = ""
        self.selected = False
        limit = {"name": 20, "room": 6, "server": 200}[field]
        self.values[field] = (self.values[field] + text)[:limit]
        self.error = ""

    def handle_event(self, event):
        action = self.click(event)
        if action == "input":
            self.gestures = not self.gestures
        elif action in {"matchmaking", "create", "join"}:
            return self.submit(action)
        elif action == "back":
            return "menu"
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for key, rect in self.fields.items():
                if rect.collidepoint(self.point(event.pos)):
                    self.active, self.selected = key, True
        if event.type == pygame.KEYDOWN:
            modifiers = getattr(event, "mod", 0)
            if event.key == pygame.K_ESCAPE:
                return "menu"
            if event.key == pygame.K_RETURN:
                return self.submit("join" if self.values["room"] else "matchmaking")
            if event.key == pygame.K_TAB:
                keys = tuple(self.fields)
                self.active, self.selected = keys[(keys.index(self.active) + 1) % 3], True
            elif event.key == pygame.K_BACKSPACE:
                self.values[self.active] = "" if self.selected else self.values[self.active][:-1]
                self.selected = False
            elif event.key == pygame.K_a and modifiers & pygame.KMOD_CTRL:
                self.selected = True
            elif event.key == pygame.K_v and modifiers & pygame.KMOD_CTRL:
                try:
                    if not pygame.scrap.get_init():
                        pygame.scrap.init()
                    data = pygame.scrap.get(pygame.SCRAP_TEXT) or b""
                    self._type(data.decode("utf-8", errors="replace").split("\0")[0])
                except pygame.error:
                    self.error = "Clipboard unavailable; type the value instead"
            elif not modifiers & pygame.KMOD_CTRL:
                self._type(getattr(event, "unicode", ""))
        return None

    def draw(self):
        self.begin(
            "PLAY ONLINE",
            "Find an opponent automatically, or invite someone with a private room code.",
        )
        for key, title in (
            ("name", "Player name"),
            ("server", "Server WebSocket address"),
            ("room", "Room code (join only)"),
        ):
            rect = self.fields[key]
            self.label(title, (rect.x, rect.y - 32), MUTED, self.small)
            pygame.draw.rect(self.canvas, PANEL, rect, border_radius=8)
            pygame.draw.rect(
                self.canvas,
                ACCENT if self.active == key else (43, 60, 79),
                rect,
                2,
                border_radius=8,
            )
            value = self.values[key]
            while self.font.size(value)[0] > rect.width - 30:
                value = value[1:]
            self.label(
                value + (" |" if self.active == key else ""),
                (rect.x + 14, rect.y + 13),
                max_width=rect.width - 20,
            )
        self.button(
            "input",
            "Control: gestures" if self.gestures else "Control: keyboard",
            (650, 385, 530, 52),
        )
        self.button("matchmaking", "Quick match", (100, 490, 330, 56), accent=True)
        self.button("create", "Create private room", (475, 490, 330, 56))
        self.button("join", "Join room", (850, 490, 330, 56))
        self.label(
            self.error or "Tab: next field. Ctrl+A: select value. Enter: join code or quick match.",
            (100, 575),
            WARNING if self.error else MUTED,
            self.small,
            1080,
        )
        self.button("back", "Back", (100, 630, 180, 46))
        self.label(
            "Gesture processing stays on each player's computer.", (650, 647), MUTED, self.small
        )
        self.present()


def run_online_setup(screen, settings, *, smoke_test=False, **defaults):
    view, clock = OnlineSetupScreen(screen, settings, **defaults), pygame.time.Clock()
    while True:
        view.draw()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            result = view.handle_event(event)
            if result is not None:
                return result
        pygame.display.flip()
        clock.tick(settings.render_fps)
        if smoke_test:
            return "menu"


class OnlineLobbyScreen(OnlineCanvas):
    def draw(self, status, *, gestures=False, vision_ready=False, vision_status="", notice=""):
        state, connected = status.get("state"), status.get("connected", False)
        phase = state["status"] if state else "CONNECTING"
        room = status.get("room_id")
        searching, pending = status.get("searching", False), status.get("pending", False)
        title = "FINDING AN OPPONENT" if searching else "ONLINE LOBBY"
        if phase == "ENDED":
            title = "ROUND COMPLETE"
        elif phase == "PAUSED" or (room and not connected):
            title = "RECONNECTING"
        elif phase == "ACTIVE":
            title = "CONNECTION DELAY"
        self.begin(title, f"Room {room}" if room else status.get("status", "Connecting..."))
        if room:
            self.button("copy", "Copy room code", (950, 45, 250, 46))
        if state:
            self._players(state, status)
            if phase == "COUNTDOWN":
                seconds = max(1, math.ceil(state.get("lobby", {}).get("countdown_ms", 0) / 1000))
                self.label(f"STARTING IN {seconds}", (455, 390), ACCENT, self.title)
            elif phase == "ENDED":
                winner = state["winner"]
                label = "Draw" if winner is None else f"{state['fighters'][winner]['name']} wins"
                self.label(label, (100, 395), ACCENT, self.title, 1060)
                self.label(state["reason"], (100, 455), MUTED)
            else:
                detail = (
                    "Waiting for the other player to reconnect; the round clock is paused."
                    if phase == "PAUSED"
                    else "Both players must be ready to start the round."
                )
                if phase == "ACTIVE":
                    detail = "Waiting for current server state; input is temporarily disabled."
                self.label(detail, (100, 410), MUTED, self.font, 1080)
            slot = status.get("slot")
            mine = state["fighters"][slot] if slot is not None else None
            ready = bool(mine and mine["ready"])
            present = state.get("lobby", {}).get("present", [True, True])
            can_vote = connected and not pending and phase in {"LOBBY", "COUNTDOWN", "ENDED"}
            can_vote = can_vote and (ready or not gestures or vision_ready)
            if phase == "ENDED" and not all(present):
                can_vote = False
            self.button(
                "ready",
                "Not ready" if ready else "Rematch" if phase == "ENDED" else "Ready",
                (100, 520, 300, 54),
                enabled=can_vote,
                accent=True,
            )
            self.button(
                "input",
                "Use keyboard" if gestures else "Use gestures",
                (440, 520, 300, 54),
                enabled=phase in {"LOBBY", "ENDED"} and not pending,
            )
            if phase == "ENDED":
                self.button(
                    "new_match",
                    "Find new opponent",
                    (780, 520, 400, 54),
                    enabled=connected and not pending,
                )
            else:
                self.button("camera", "Retry camera", (780, 520, 400, 54), enabled=gestures)
        elif searching:
            self.label("Looking for another player", (100, 240), ACCENT, self.title)
            self.label(
                f"Waiting {status.get('search_seconds', 0):.0f} seconds. You can cancel any time.",
                (100, 320),
                MUTED,
            )
            self.button(
                "cancel", "Cancel search", (100, 490, 330, 56), enabled=connected and not pending
            )
        else:
            detail = status.get("error") or status.get("status", "Connecting...")
            self.label(
                detail, (100, 225), WARNING if status.get("error") else TEXT, self.font, 1080
            )
            if not connected:
                self.label(
                    f"Retry in {status.get('retry_in', 0):.1f}s"
                    f" / attempt {status.get('attempt', 0)}",
                    (100, 285),
                    MUTED,
                )
            self.button(
                "retry",
                "Retry now",
                (100, 400, 300, 56),
                enabled=(connected and not pending) or status.get("retry_in", 0) > 0,
            )
            self.button(
                "find",
                "Quick match",
                (440, 400, 300, 56),
                enabled=connected and not pending,
                accent=True,
            )
            self.button(
                "create",
                "Create private room",
                (780, 400, 400, 56),
                enabled=connected and not pending,
            )
            self.button("setup", "Change setup", (100, 490, 300, 54))
        if gestures:
            footer = (
                "Camera ready" if vision_ready else vision_status or "Show a hand before readying"
            )
        elif searching:
            footer = "Search is active. Cancel to leave the queue."
        elif state:
            footer = "Keyboard control / R: ready or unready / G: gesture control"
        else:
            footer = "Choose quick match, create a private room, or change the setup."
        footer = notice or status.get("error") or footer
        self.label(footer, (100, 595), WARNING if status.get("error") else MUTED, self.small, 1080)
        self.button("menu", "Leave / menu", (100, 645, 230, 44))
        self.label(
            f"{status.get('status', '')} / RTT {status.get('latency_ms', 0):.0f} ms",
            (650, 659),
            MUTED,
            self.small,
            530,
        )
        self.present()

    def _players(self, state, status):
        lobby = state.get("lobby", {})
        for index, fighter in enumerate(state["fighters"]):
            x = 80 + index * 590
            rect = pygame.Rect(x, 180, 530, 180)
            pygame.draw.rect(self.canvas, PANEL, rect, border_radius=14)
            present = lobby.get("present", [True, True])[index]
            local_lost = status.get("slot") == index and not status.get("connected")
            connection = fighter["connected"] and not local_lost
            label = "Waiting for player" if not present else fighter["name"]
            self.label(label, (x + 25, 205), ACCENT if index == 0 else WARNING, self.font, 480)
            if status.get("slot") == index:
                self.label("YOU", (x + 25, 245), MUTED, self.small)
            remaining = lobby.get("reconnect_ms", [0, 0])[index]
            detail = (
                ("Ready" if fighter["ready"] else "Not ready")
                if connection
                else (
                    f"Reconnecting / {math.ceil(remaining / 1000)}s remaining"
                    if remaining
                    else "Reconnecting..."
                    if present
                    else "Share the room code to invite someone"
                )
            )
            self.label(
                detail,
                (x + 25, 280),
                ACCENT if connection and fighter["ready"] else MUTED,
                self.small,
                480,
            )
            self.label(
                f"Wins {fighter['wins']} / HP {fighter['hp']}", (x + 25, 320), MUTED, self.small
            )

    def handle_event(self, event):
        action = self.click(event)
        if action:
            return action
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "menu"
            key_actions = {
                pygame.K_r: "ready" if self.enabled("ready") else "retry",
                pygame.K_RETURN: "ready",
                pygame.K_g: "input",
                pygame.K_c: "camera",
            }
            action = key_actions.get(event.key)
            if event.key == pygame.K_c and getattr(event, "mod", 0) & pygame.KMOD_CTRL:
                action = "copy"
            if action and self.enabled(action):
                return action
        return None
