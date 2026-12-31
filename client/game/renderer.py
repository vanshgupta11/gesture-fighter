"""Arena rendering consumes snapshots; it never changes simulation state."""

import math

import pygame

from client.game.animations import SpriteAnimator


class ArenaRenderer:
    def __init__(self, screen):
        self.screen = screen
        self.canvas = pygame.Surface((1280, 720))
        self.animator = SpriteAnimator()
        self.large = pygame.font.Font(None, 64)
        self.font = pygame.font.Font(None, 28)
        self.small = pygame.font.Font(None, 22)

    def text(self, label, position, color=(224, 235, 249), font=None):
        self.canvas.blit((font or self.font).render(str(label), True, color), position)

    def draw(self, state: dict, *, banner="", hint="", diagnostic=""):
        canvas = self.canvas
        canvas.fill((12, 18, 32))
        for index in range(9):
            x = index * 175 - 60
            pygame.draw.polygon(
                canvas,
                (22, 32, 50),
                [(x, 185), (x + 75, 120), (x + 150, 185), (x + 150, 585), (x, 585)],
            )
            for y in range(205, 550, 55):
                pygame.draw.rect(canvas, (33, 56, 75), (x + 30, y, 24, 12))
        pygame.draw.rect(canvas, (25, 40, 56), (0, 585, 1280, 135))
        pygame.draw.line(canvas, (63, 213, 192), (0, 586), (1280, 586), 3)
        for x in range(-600, 1800, 140):
            pygame.draw.line(canvas, (37, 59, 77), (640, 585), (x, 720), 1)
        for y in (620, 670, 719):
            pygame.draw.line(canvas, (37, 59, 77), (0, y), (1280, y), 1)
        rules = state["rules"]
        for fighter in state["fighters"]:
            slot = fighter["slot"]
            color = (58, 214, 190) if slot == 0 else (251, 145, 90)
            bar_x = 32 if slot == 0 else 790
            self.text(f"{fighter['name']}   /   wins {fighter['wins']}", (bar_x, 24), color)
            pygame.draw.rect(canvas, (43, 51, 65), (bar_x, 58, 458, 28), border_radius=5)
            pygame.draw.rect(
                canvas,
                color,
                (bar_x, 58, round(458 * fighter["hp"] / rules["max_hp"]), 28),
                border_radius=5,
            )
            self.text(f"{fighter['hp']} HP", (bar_x + 9, 60), (12, 20, 30), self.small)
            pygame.draw.rect(canvas, (43, 51, 65), (bar_x, 94, 458, 10), border_radius=4)
            pygame.draw.rect(
                canvas,
                (149, 123, 245),
                (bar_x, 94, round(458 * fighter["energy"] / rules["max_energy"]), 10),
                border_radius=4,
            )
            self.text(f"Energy {fighter['energy']:.0f}", (bar_x, 112), font=self.small)
            action = fighter["action"]
            phase = (state["time_ms"] - fighter["action_started_ms"]) / max(
                1, fighter["action_until_ms"] - fighter["action_started_ms"]
            )
            if action in ("IDLE", "BLOCK"):
                phase = state["time_ms"] / 900
            sprite = self.animator.frame(
                "teal" if slot == 0 else "orange",
                action,
                phase,
                facing=fighter["facing"],
                hit=fighter["hit_until_ms"] > state["time_ms"],
            )
            canvas.blit(sprite, (round(fighter["x"]) - 130, rules["floor_y"] - 210))
            self.text(action.replace("_", " "), (round(fighter["x"]) - 70, 603), color, self.small)
        timer = math.ceil(state["remaining_ms"] / 1000)
        self.text(f"{timer:02d}", (607, 40), font=self.large)
        self.text(f"ROUND {state['round_number']}", (587, 105), font=self.small)
        if banner:
            panel = pygame.Surface((1040, 54), pygame.SRCALPHA)
            panel.fill((7, 11, 22, 220))
            canvas.blit(panel, (120, 168))
            self.text(banner, (140, 183))
        self.text(hint, (26, 650), font=self.small)
        self.text(diagnostic, (26, 681), (157, 180, 203), self.small)
        if state["status"] == "ENDED":
            veil = pygame.Surface((900, 205), pygame.SRCALPHA)
            veil.fill((6, 11, 22, 235))
            canvas.blit(veil, (190, 250))
            winner = state["winner"]
            label = "DRAW" if winner is None else f"{state['fighters'][winner]['name']} WINS"
            self.text(label, (250, 278), font=self.large)
            self.text(state["reason"], (250, 350))
            self.text("R: play again    /    Escape: menu", (250, 402))
        self.screen.blit(pygame.transform.smoothscale(canvas, self.screen.get_size()), (0, 0))
