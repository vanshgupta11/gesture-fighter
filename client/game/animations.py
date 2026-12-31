"""Cached placeholder sprite frames with optional drop-in PNG animation strips.

Custom files: assets/fighters/<teal|orange>/<action lower case>/0.png, 1.png, ...
Each frame may have transparency and any size; it is fitted to the sprite canvas.
"""

from math import sin, tau

import pygame

from shared.actions import Action
from shared.config import PROJECT_ROOT


class SpriteAnimator:
    def __init__(self):
        self._cache = {}
        self._files = {}

    def frame(self, palette: str, action: str, phase: float, *, facing=1, hit=False):
        index = int(max(0, phase) * 8) % 8
        key = (palette, action, index)
        if key not in self._cache:
            self._cache[key] = self._build(palette, action, index)
        sprite = self._cache[key]
        if facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        if hit:
            sprite = sprite.copy()
            sprite.fill((85, 70, 70, 0), special_flags=pygame.BLEND_RGBA_ADD)
        return sprite

    def _build(self, palette, action, index):
        directory = PROJECT_ROOT / "assets" / "fighters" / palette / action.lower()
        key = (palette, action)
        if key not in self._files:
            self._files[key] = sorted(
                directory.glob("*.png"), key=lambda path: (len(path.stem), path.stem)
            )
        custom = self._files[key]
        if custom:
            image = pygame.image.load(str(custom[index % len(custom)])).convert_alpha()
            canvas = pygame.Surface((260, 210), pygame.SRCALPHA)
            fitted = image.get_rect().fit(canvas.get_rect())
            fitted.midbottom = (130, 210)
            canvas.blit(pygame.transform.smoothscale(image, fitted.size), fitted)
            return canvas
        canvas = pygame.Surface((260, 210), pygame.SRCALPHA)
        color = (58, 214, 190) if palette == "teal" else (251, 145, 90)
        dark, glove = (26, 42, 59), (236, 241, 248)
        bob = round(sin(index / 8 * tau) * 2) if action == Action.IDLE else 0
        crouch = 33 if action == Action.DODGE else 0
        body = pygame.Rect(101, 70 + bob + crouch, 60, 85 - crouch)
        pygame.draw.ellipse(canvas, (0, 0, 0, 75), (80, 190, 100, 16))
        pygame.draw.line(canvas, dark, (119, 140), (103, 196), 22)
        pygame.draw.line(canvas, dark, (145, 140), (163, 196), 22)
        pygame.draw.rect(canvas, color, body, border_radius=18)
        pygame.draw.circle(canvas, color, (132, 48 + crouch + bob), 25)
        pygame.draw.rect(canvas, dark, (132, 43 + crouch + bob, 23, 9), border_radius=3)
        extension = round(sin(min(index / 7, 1) * 3.14159) * 68)
        front = (171, 100 + crouch)
        if action in (Action.PUNCH, Action.HEAVY_PUNCH, Action.SPECIAL):
            front = (171 + extension, 95 + crouch)
        elif action == Action.UPPERCUT:
            front = (174, 100 - extension)
        elif action == Action.BLOCK:
            front = (165, 56)
            pygame.draw.arc(canvas, (130, 222, 250), (145, 25, 55, 130), -1.4, 1.4, 5)
        pygame.draw.line(canvas, color, (150, 87 + crouch), front, 18)
        pygame.draw.circle(canvas, glove, front, 13)
        pygame.draw.line(canvas, color, (110, 88 + crouch), (96, 117 + crouch), 17)
        pygame.draw.circle(canvas, glove, (96, 117 + crouch), 12)
        if action == Action.SPECIAL:
            pygame.draw.circle(canvas, (167, 126, 255), front, 25 + index, 4)
        return canvas
