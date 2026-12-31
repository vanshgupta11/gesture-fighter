"""Editable desktop settings; save only the selected client fields."""

import pygame

from client.ui.online_widgets import ACCENT, MUTED, WARNING, OnlineCanvas
from shared.config import Settings
from shared.preferences import save_client_settings


class SettingsScreen(OnlineCanvas):
    SIZES = [(640, 360), (960, 540), (1280, 720), (1600, 900), (1920, 1080)]

    def __init__(self, screen, settings):
        super().__init__(screen)
        self.original = settings
        self.values = settings.model_dump()
        self.error = ""

    def change(self, action):
        name, direction = action.rsplit(":", 1)
        delta = 1 if direction == "+" else -1
        if name == "camera":
            self.values["camera_index"] = max(0, min(99, self.values["camera_index"] + delta))
        elif name == "mirror":
            self.values["preview_mirror"] = not self.values["preview_mirror"]
        elif name == "confidence":
            self.values["gesture_confidence"] = round(
                max(0.5, min(1.0, self.values["gesture_confidence"] + 0.02 * delta)), 2
            )
        elif name == "capture":
            self.values["camera_fps"] = max(5, min(60, self.values["camera_fps"] + 5 * delta))
        elif name == "size":
            current = (self.values["window_width"], self.values["window_height"])
            index = self.SIZES.index(current) if current in self.SIZES else 2
            width, height = self.SIZES[max(0, min(len(self.SIZES) - 1, index + delta))]
            self.values.update(window_width=width, window_height=height)
        elif name == "render":
            self.values["render_fps"] = max(15, min(240, self.values["render_fps"] + 15 * delta))

    def save(self, path=None):
        try:
            settings = Settings(**self.values)
            save_client_settings(settings, path)
            return settings
        except (ValueError, OSError) as exc:
            self.error = f"Could not save settings: {exc}"
            return None

    def draw(self):
        self.begin(
            "SETTINGS",
            "Changes apply to new game/camera sessions. Server settings are managed separately.",
        )
        rows = [
            ("camera", "Camera device", str(self.values["camera_index"])),
            ("mirror", "Mirror webcam preview", "On" if self.values["preview_mirror"] else "Off"),
            ("confidence", "Gesture confidence", f"{self.values['gesture_confidence']:.2f}"),
            ("capture", "Camera target FPS", str(self.values["camera_fps"])),
            (
                "size",
                "Window size",
                f"{self.values['window_width']} x {self.values['window_height']}",
            ),
            ("render", "Render FPS limit", str(self.values["render_fps"])),
        ]
        for index, (key, label, value) in enumerate(rows):
            y = 155 + index * 60
            self.label(label, (100, y + 9))
            self.label(value, (660, y + 9), ACCENT)
            self.button(f"{key}:-", "-", (970, y, 80, 44))
            self.button(f"{key}:+", "+", (1080, y, 80, 44))
        self.label(
            self.error
            or "Lower gesture confidence accepts more poses; test changes in Gesture Debugger.",
            (100, 545),
            WARNING if self.error else MUTED,
            self.small,
            1080,
        )
        self.button("save", "Save and return", (100, 610, 380, 52), accent=True)
        self.button("cancel", "Cancel", (780, 610, 380, 52))
        self.present()


def run_settings(screen, settings, *, smoke_test=False):
    view, clock = SettingsScreen(screen, settings), pygame.time.Clock()
    while True:
        view.draw()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return settings, "quit"
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return settings, "menu"
            action = view.click(event)
            if action == "cancel":
                return settings, "menu"
            if action == "save":
                saved = view.save()
                if saved is not None:
                    return saved, "menu"
            elif action and ":" in action:
                view.change(action)
        pygame.display.flip()
        clock.tick(settings.render_fps)
        if smoke_test:
            return settings, "menu"
