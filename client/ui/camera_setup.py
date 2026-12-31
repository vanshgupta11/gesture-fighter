"""Pygame camera setup presentation; owns no device and performs no inference."""

import pygame

from client.vision.pipeline import VisionSnapshot
from shared.actions import Action

HAND_CONNECTIONS = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 4),
    (0, 5),
    (5, 6),
    (6, 7),
    (7, 8),
    (5, 9),
    (9, 10),
    (10, 11),
    (11, 12),
    (9, 13),
    (13, 14),
    (14, 15),
    (15, 16),
    (13, 17),
    (0, 17),
    (17, 18),
    (18, 19),
    (19, 20),
)
BACKGROUND = (15, 20, 34)
TEXT = (230, 237, 247)
MUTED = (162, 178, 201)
ACCENT = (75, 220, 195)
WARNING = (255, 187, 100)


def _text(screen, font, text, position, color=TEXT):
    screen.blit(font.render(text, True, color), position)


def _wrapped(screen, font, text, bounds, color=TEXT):
    """Wrap status/error text inside the preview instead of overflowing the window."""
    words = text.split()
    line = ""
    y = bounds.y
    for word in words:
        candidate = f"{line} {word}".strip()
        if font.size(candidate)[0] > bounds.width and line:
            _text(screen, font, line, (bounds.x, y), color)
            y += font.get_linesize()
            line = word
        else:
            line = candidate
        if y + font.get_linesize() > bounds.bottom:
            return
    if line:
        _text(screen, font, line, (bounds.x, y), color)


class CameraSetupScreen:
    def __init__(self, screen: pygame.Surface, *, mirror: bool, gesture_debug=False):
        self.screen = screen
        self.mirror = mirror
        self.gesture_debug = gesture_debug
        width, height = screen.get_size()
        self.title_font = pygame.font.Font(None, 38 if width >= 900 else 29)
        self.font = pygame.font.Font(None, 25 if width >= 900 else 20)
        self.small_font = pygame.font.Font(None, 21 if width >= 900 else 17)
        self.preview = pygame.Rect(24, 76, width - 48, height - 250)
        if gesture_debug:
            self.preview = pygame.Rect(24, 76, width - 348, height - 194)
        self.retry_button = pygame.Rect(24, height - 60, 150, 38)
        self.continue_button = pygame.Rect(width - 232, height - 60, 208, 38)

    @staticmethod
    def can_continue(snapshot: VisionSnapshot, now: float | None = None) -> bool:
        return snapshot.is_fresh(now) and bool(snapshot.hands)

    def handle_event(self, event, snapshot: VisionSnapshot) -> str | None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r:
                return "retry"
            if event.key == pygame.K_RETURN and self.can_continue(snapshot):
                return "continue"
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.retry_button.collidepoint(event.pos):
                return "retry"
            if self.continue_button.collidepoint(event.pos) and self.can_continue(snapshot):
                return "continue"
        return None

    def _button(self, rect, label, enabled=True):
        pygame.draw.rect(
            self.screen, (28, 95, 90) if enabled else (37, 44, 59), rect, border_radius=8
        )
        surface = self.font.render(label, True, TEXT if enabled else MUTED)
        self.screen.blit(surface, surface.get_rect(center=rect.center))

    def draw(self, snapshot: VisionSnapshot, *, restarting=False, now: float | None = None):
        self.screen.fill(BACKGROUND)
        title = (
            "GESTURE FIGHTER / Gesture debug"
            if self.gesture_debug
            else "GESTURE FIGHTER / Camera setup"
        )
        _text(self.screen, self.title_font, title, (24, 22), ACCENT)
        _text(self.screen, self.small_font, "ESC: exit", (self.screen.get_width() - 90, 31), MUTED)
        pygame.draw.rect(self.screen, (6, 10, 18), self.preview, border_radius=8)
        fresh = snapshot.is_fresh(now) and not restarting
        if fresh:
            self._draw_frame(snapshot)
        else:
            if restarting:
                message = "Releasing the camera before restarting..."
            elif snapshot.status == "live":
                message = "Camera frames have paused. Press R to retry."
            else:
                message = snapshot.message
            _wrapped(self.screen, self.font, message, self.preview.inflate(-30, -24), WARNING)

        if self.gesture_debug:
            self._draw_gestures(snapshot, fresh=fresh, now=now)
            self._button(self.retry_button, "Retry [R]", not restarting)
            self._button(self.continue_button, "Continue [Enter]", fresh and bool(snapshot.hands))
            return

        y = self.preview.bottom + 12
        status = snapshot.message if fresh else "Tracking unavailable"
        _text(
            self.screen,
            self.font,
            f"Hands: {len(snapshot.hands) if fresh else 0}/2  |  {status}",
            (24, y),
        )
        labels = (
            "; ".join(f"{hand.handedness}: {hand.handedness_score:.0%}" for hand in snapshot.hands)
            if fresh
            else ""
        )
        _text(
            self.screen,
            self.small_font,
            f"Handedness confidence: {labels}" if labels else "Show one or both hands to continue.",
            (24, y + 27),
            MUTED,
        )
        _text(
            self.screen,
            self.small_font,
            (
                f"Tracking: {snapshot.fps:.1f} FPS  |  "
                f"Capture + inference: {snapshot.processing_ms:.0f} ms"
            )
            if fresh
            else "Check Windows camera access, camera index, and the model installation.",
            (24, y + 51),
            MUTED,
        )
        _text(
            self.screen,
            self.small_font,
            "Tracking only  |  Run without --camera-only for gesture debugging.",
            (24, y + 76),
            MUTED,
        )
        self._button(self.retry_button, "Retry [R]", not restarting)
        self._button(self.continue_button, "Continue [Enter]", fresh and bool(snapshot.hands))

    def _draw_gestures(self, snapshot, *, fresh, now=None):
        from time import monotonic

        x = self.preview.right + 20
        compact = self.screen.get_height() < 500
        font = self.small_font if compact else self.font
        line_height = 16 if compact else 27
        y = self.preview.y
        state = snapshot.gesture
        recognized = state.action if fresh else Action.IDLE
        rows = [
            f"Action: {recognized.value.replace('_', ' ')}",
            f"Score: {state.confidence:.0%}" if fresh else "Score: --",
            (
                f"Raw: {state.raw_action.value.replace('_', ' ')} {state.raw_confidence:.0%}"
                if fresh
                else "Raw: --"
            ),
            f"Dwell: {state.progress:.0%}" if fresh else "Dwell: --",
            state.status.replace("Blocking while palm stays open", "Hold palm to block").replace(
                "_", " "
            )
            if fresh
            else "Tracking unavailable",
            f"Cooldown: {state.cooldown_remaining_ms / 1000:.2f}s" if fresh else "Cooldown: --",
        ]
        event = state.last_event if fresh else None
        timestamp = (monotonic() if now is None else now) * 1000
        recent = event is not None and 0 <= timestamp - event.timestamp_ms <= 1500
        rows.append(
            f"Event #{event.sequence}: {event.action.value.replace('_', ' ')}"
            if recent
            else "Last event: --"
        )
        for hand in snapshot.hand_gestures if fresh else ():
            rows.extend(
                [
                    f"{hand.handedness} #{hand.track_id}: {hand.pose} {hand.confidence:.0%}",
                    (
                        f"Up: {-hand.velocity_y:+.1f}  Size: {hand.expansion:+.1f}/s"
                        if hand.motion_ready
                        else "Motion: warming up"
                    ),
                ]
            )
        for index, label in enumerate(rows):
            _text(
                self.screen,
                font,
                label,
                (x, y + index * line_height),
                ACCENT if index == 0 or (index == 6 and recent) else MUTED,
            )
        footer = self.screen.get_height() - 110
        _text(
            self.screen,
            self.small_font,
            f"Hands: {len(snapshot.hands) if fresh else 0}/2  |  "
            f"Tracking: {snapshot.fps if fresh else 0:.1f} FPS  |  "
            f"Capture + vision: {snapshot.processing_ms if fresh else 0:.0f} ms",
            (24, footer),
            MUTED,
        )
        _text(
            self.screen,
            self.small_font,
            "Scores are heuristic. Open hands to rearm attacks. Frames stay local.",
            (24, footer + 22),
            MUTED,
        )

    def _draw_frame(self, snapshot):
        rgb = snapshot.rgb
        height, width = rgb.shape[:2]
        # The worker publishes read-only RGB; Pygame receives its own surface.
        surface = pygame.image.frombuffer(rgb.tobytes(), (width, height), "RGB")
        if self.mirror:
            surface = pygame.transform.flip(surface, True, False)
        target = surface.get_rect().fit(self.preview)
        target.center = self.preview.center
        surface = pygame.transform.smoothscale(surface, target.size)
        self.screen.blit(surface, target)
        for hand in snapshot.hands:
            color = ACCENT if hand.handedness == "Left" else (255, 170, 113)
            points = [
                (
                    target.x
                    + round(min(1, max(0, 1 - p.x if self.mirror else p.x)) * (target.width - 1)),
                    target.y + round(min(1, max(0, p.y)) * (target.height - 1)),
                )
                for p in hand.landmarks
            ]
            for start, end in HAND_CONNECTIONS:
                pygame.draw.line(self.screen, color, points[start], points[end], 2)
            for point in points:
                pygame.draw.circle(self.screen, TEXT, point, 3)
            anchor = (
                max(target.x, min(points[0][0], target.right - 120)),
                max(target.y, points[0][1] - 24),
            )
            _text(self.screen, self.small_font, hand.handedness, anchor, color)

    def draw_ready(self, *, stopping: bool):
        self.screen.fill(BACKGROUND)
        _text(
            self.screen,
            self.title_font,
            "Gesture debug complete" if self.gesture_debug else "Camera setup complete",
            (24, 40),
            ACCENT,
        )
        lines = [
            "Releasing the camera..." if stopping else "Camera released. Hand tracking is ready.",
            "Local fighting mechanics will be added in Phase 4.",
            "Press B to return to the camera preview, or Escape to exit.",
        ]
        for index, line in enumerate(lines):
            _wrapped(
                self.screen,
                self.font,
                line,
                pygame.Rect(24, 115 + index * 55, self.screen.get_width() - 48, 52),
            )
