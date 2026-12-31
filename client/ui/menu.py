"""Simple keyboard and mouse menu for the implemented game modes."""

import pygame


def run_menu(screen, settings, *, smoke_test=False):
    clock = pygame.time.Clock()
    font = pygame.font.Font(None, 28)
    title = pygame.font.Font(None, 58)
    options = [
        ("Local versus", "local"),
        ("Practice CPU", "practice"),
        ("Gesture practice", "gestures"),
        ("Play online", "online_setup"),
        ("Gesture debugger", "debug"),
        ("Camera setup", "camera"),
        ("Settings", "settings"),
        ("Exit", "quit"),
    ]
    while True:
        width, height = screen.get_size()
        button_height = min(48, (height - 145) // len(options))
        buttons = [
            pygame.Rect(width // 2 - 190, 120 + index * button_height, 380, button_height - 6)
            for index in range(len(options))
        ]
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                return "quit"
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for index, button in enumerate(buttons):
                    if button.collidepoint(event.pos):
                        return options[index][1]
            if event.type == pygame.KEYDOWN and event.unicode.isdigit():
                index = int(event.unicode) - 1
                if 0 <= index < len(options):
                    return options[index][1]
        screen.fill((12, 18, 32))
        surface = title.render("GESTURE FIGHTER", True, (65, 220, 193))
        screen.blit(surface, surface.get_rect(center=(width // 2, 55)))
        for index, (button, (label, _)) in enumerate(zip(buttons, options, strict=True)):
            pygame.draw.rect(screen, (29, 61, 74), button, border_radius=8)
            surface = font.render(f"{index + 1}. {label}", True, (232, 240, 250))
            screen.blit(surface, surface.get_rect(center=button.center))
        pygame.display.flip()
        clock.tick(settings.render_fps)
        if smoke_test:
            return "quit"
