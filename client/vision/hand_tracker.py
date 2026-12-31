"""MediaPipe Tasks adapter with plain, immutable results for future gestures."""

import os
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from shared.config import Settings
from shared.paths import CACHE_ROOT


class HandTrackingError(RuntimeError):
    """Model initialization or inference failed."""


@dataclass(frozen=True, slots=True)
class Landmark:
    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class TrackedHand:
    handedness: str
    handedness_score: float
    landmarks: tuple[Landmark, ...]
    world_landmarks: tuple[Landmark, ...]


@dataclass(frozen=True, slots=True)
class TrackingResult:
    timestamp_ms: int
    hands: tuple[TrackedHand, ...]


class HandTracker:
    """Synchronous VIDEO inference; the pipeline supplies the background thread."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._landmarker = None
        self._last_timestamp = -1
        self._mp = None

    def open(self) -> "HandTracker":
        if self._landmarker is not None:
            raise HandTrackingError("Hand tracker is already open.")
        if not self.settings.hand_model_path.is_file():
            raise HandTrackingError(
                "Hand model missing. From the project folder run: "
                r".\.venv\Scripts\python.exe -m scripts.download_hand_model"
            )
        # Certain supported wheels import Matplotlib during MediaPipe initialization.
        os.environ.setdefault("MPLCONFIGDIR", str(CACHE_ROOT / "matplotlib"))
        try:
            import mediapipe as mp

            options = mp.tasks.vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(
                    model_asset_path=str(self.settings.hand_model_path),
                    delegate=mp.tasks.BaseOptions.Delegate.CPU,
                ),
                running_mode=mp.tasks.vision.RunningMode.VIDEO,
                num_hands=2,
                min_hand_detection_confidence=self.settings.detection_confidence,
                min_hand_presence_confidence=self.settings.presence_confidence,
                min_tracking_confidence=self.settings.tracking_confidence,
            )
            self._landmarker = mp.tasks.vision.HandLandmarker.create_from_options(options)
            self._mp = mp
            self._last_timestamp = -1
        except Exception as exc:
            raise HandTrackingError(
                "Hand tracker initialization failed. Check the model, client dependencies "
                f"and native runtime. Details: {exc}"
            ) from exc
        return self

    def process(self, bgr: NDArray[np.uint8], timestamp_ms: int) -> TrackingResult:
        if self._landmarker is None:
            raise HandTrackingError("Hand tracker is not open.")
        if timestamp_ms < 0 or timestamp_ms <= self._last_timestamp:
            raise ValueError("Frame timestamps must be nonnegative and strictly increasing.")
        if bgr.dtype != np.uint8 or bgr.ndim != 3 or bgr.shape[2] != 3 or bgr.size == 0:
            raise ValueError("Expected a nonempty uint8 BGR image with three channels.")
        try:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            self._last_timestamp = timestamp_ms
            result = self._landmarker.detect_for_video(image, timestamp_ms)
            hands = []
            for points, world, categories in zip(
                result.hand_landmarks,
                result.hand_world_landmarks,
                result.handedness,
                strict=True,
            ):
                if len(points) != 21 or len(world) != 21 or not categories:
                    raise ValueError("Hand model returned an incomplete landmark result.")
                category = max(categories, key=lambda item: item.score)
                hands.append(
                    TrackedHand(
                        handedness=category.category_name or "Unknown",
                        handedness_score=float(category.score),
                        landmarks=tuple(Landmark(p.x, p.y, p.z) for p in points),
                        world_landmarks=tuple(Landmark(p.x, p.y, p.z) for p in world),
                    )
                )
            return TrackingResult(timestamp_ms, tuple(hands))
        except Exception as exc:
            raise HandTrackingError(f"Hand tracking failed: {exc}") from exc

    def close(self) -> None:
        if self._landmarker is not None:
            landmarker, self._landmarker = self._landmarker, None
            landmarker.close()

    def __enter__(self) -> "HandTracker":
        return self.open()

    def __exit__(self, *_exc) -> None:
        self.close()
