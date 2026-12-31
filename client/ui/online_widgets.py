"""Shared logical canvas and hit testing for the online setup/lobby screens."""

import pygame

BG = (12, 18, 32)
PANEL = (23, 35, 53)
ACCENT = (63, 218, 190)
TEXT = (229, 238, 249)
MUTED = (157, 179, 202)
WARNING = (255, 181, 112)


class OnlineCanvas:
    def __init__(self, screen):
        self.screen = screen
        self.canvas = pygame.Surface((1280, 720))
        self.font = pygame.font.Font(None, 30)
        self.small = pygame.font.Font(None, 25)
        self.title = pygame.font.Font(None, 54)
        self.big = pygame.font.Font(None, 84)
        self.buttons = {}

    def begin(self, title, subtitle=""):
        self.canvas.fill(BG)
        self.buttons.clear()
        self.label(title, (80, 38), ACCENT, self.title)
        self.label(subtitle, (82, 105), MUTED, self.small, 1110)

    def label(self, text, position, color=TEXT, font=None, max_width=None):
        font = font or self.font
        previous = self.canvas.get_clip()
        if max_width is not None:
            self.canvas.set_clip(pygame.Rect(*position, max_width, font.get_linesize()))
        self.canvas.blit(font.render(str(text), True, color), position)
        self.canvas.set_clip(previous)

    def button(self, action, text, bounds, *, enabled=True, accent=False):
        rect = pygame.Rect(bounds)
        color = (32, 104, 96) if accent else (34, 61, 81)
        pygame.draw.rect(self.canvas, color if enabled else (30, 37, 50), rect, border_radius=9)
        font = self.small if self.font.size(text)[0] > rect.width - 24 else self.font
        rendered = font.render(text, True, TEXT if enabled else MUTED)
        self.canvas.blit(rendered, rendered.get_rect(center=rect.center))
        self.buttons[action] = (rect, enabled)

    def point(self, position):
        width, height = self.screen.get_size()
        return position[0] * 1280 / width, position[1] * 720 / height

    def click(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.point(event.pos)
            return next(
                (
                    action
                    for action, (rect, enabled) in self.buttons.items()
                    if enabled and rect.collidepoint(point)
                ),
                None,
            )
        return None

    def enabled(self, action):
        return action in self.buttons and self.buttons[action][1]

    def present(self):
        self.screen.blit(pygame.transform.smoothscale(self.canvas, self.screen.get_size()), (0, 0))


def copy_room_code(code):
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, code.encode("utf-8") + b"\0")
        return "Room code copied"
    except pygame.error:
        return f"Clipboard unavailable; room code: {code}"
