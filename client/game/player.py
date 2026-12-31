"""Keyboard bindings, independent of combat calculations."""

import pygame

from shared.actions import Action

ATTACK_KEYS = {
    pygame.K_f: (0, Action.PUNCH),
    pygame.K_g: (0, Action.HEAVY_PUNCH),
    pygame.K_h: (0, Action.UPPERCUT),
    pygame.K_j: (0, Action.DODGE),
    pygame.K_k: (0, Action.SPECIAL),
    pygame.K_u: (1, Action.PUNCH),
    pygame.K_i: (1, Action.HEAVY_PUNCH),
    pygame.K_o: (1, Action.UPPERCUT),
    pygame.K_p: (1, Action.DODGE),
    pygame.K_l: (1, Action.SPECIAL),
}


def held_input(keys, slot: int) -> tuple[Action, int]:
    left, right, block = (
        (pygame.K_a, pygame.K_d, pygame.K_s)
        if slot == 0
        else (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_RSHIFT)
    )
    return (Action.BLOCK if keys[block] else Action.IDLE, int(keys[right]) - int(keys[left]))
