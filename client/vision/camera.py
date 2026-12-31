"""OpenCV capture with explicit ownership and recoverable device errors."""

import sys
from dataclasses import dataclass
from time import monotonic

import cv2
import numpy as np
from numpy.typing import NDArray

from shared.config import Settings


class CameraError(RuntimeError):
    """A camera could not be opened or did not supply a valid frame."""


@dataclass(frozen=True, slots=True)
class CameraFrame:
    bgr: NDArray[np.uint8]
    captured_at: float


class Camera:
    """Create, use and close on one worker thread, never on the rendering thread."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._capture = None

    def open(self) -> "Camera":
        if self._capture is not None:
            raise CameraError("Camera is already open.")
        backends = {
            "dshow": [cv2.CAP_DSHOW],
            "msmf": [cv2.CAP_MSMF],
            "auto": [cv2.CAP_DSHOW, cv2.CAP_MSMF] if sys.platform == "win32" else [cv2.CAP_ANY],
        }[self.settings.camera_backend]
        for backend in backends:
            capture = cv2.VideoCapture()
            try:
                opened = capture.open(self.settings.camera_index, backend)
                if opened and capture.isOpened():
                    capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.settings.camera_width)
                    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.settings.camera_height)
                    capture.set(cv2.CAP_PROP_FPS, self.settings.camera_fps)
                    # A backend may ignore these requests; actual dimensions come from frames.
                    capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    self._capture = capture
                    return self
            except cv2.error:
                pass
            capture.release()
        raise CameraError(
            f"Cannot open camera {self.settings.camera_index}. Close other camera apps, "
            "enable Windows camera access for desktop apps, or change GF_CAMERA_INDEX."
        )

    def read(self) -> CameraFrame:
        if self._capture is None:
            raise CameraError("Camera is not open.")
        try:
            ok, frame = self._capture.read()
        except cv2.error as exc:
            raise CameraError(f"Camera read failed: {exc}") from exc
        if (
            not ok
            or frame is None
            or frame.dtype != np.uint8
            or frame.ndim != 3
            or frame.shape[2] != 3
            or frame.size == 0
        ):
            raise CameraError("Camera did not return an image. Check the cable and camera access.")
        return CameraFrame(frame, monotonic())

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def __enter__(self) -> "Camera":
        return self.open()

    def __exit__(self, *_exc) -> None:
        self.close()
