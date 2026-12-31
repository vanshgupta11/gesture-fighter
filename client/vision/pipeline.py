"""One background owner for capture/inference and a bounded latest-frame mailbox."""

import threading
from collections import deque
from dataclasses import dataclass, field
from time import monotonic
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

from client.vision.camera import Camera, CameraError
from client.vision.gesture_detector import GestureDetector, HandGesture
from client.vision.gesture_smoother import ActionEvent, GestureSmoother, GestureState
from client.vision.hand_tracker import HandTracker, TrackedHand
from shared.config import Settings


@dataclass(frozen=True, slots=True)
class VisionSnapshot:
    status: Literal["starting", "live", "recovering", "error", "stopped"] = "starting"
    message: str = "Starting camera and hand tracker..."
    rgb: NDArray[np.uint8] | None = None
    hands: tuple[TrackedHand, ...] = ()
    captured_at: float = 0.0
    timestamp_ms: int = 0
    processing_ms: float = 0.0
    fps: float = 0.0
    gesture: GestureState = field(default_factory=GestureState)
    hand_gestures: tuple[HandGesture, ...] = ()

    def is_fresh(self, now: float | None = None) -> bool:
        return (
            self.status == "live"
            and self.rgb is not None
            and 0 <= (monotonic() if now is None else now) - self.captured_at <= 1.0
        )


class VisionWorker:
    """Publishes only the newest completed frame, never an unbounded frame queue.

    A worker is single-use. Retry creates a new one after the previous thread exits.
    Native drivers may block on read; shutdown waits at most the supplied timeout.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        camera_factory=Camera,
        tracker_factory=HandTracker,
        gestures_enabled=True,
    ):
        self.settings = settings
        self._camera_factory = camera_factory
        self._tracker_factory = tracker_factory
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._snapshot = VisionSnapshot()
        self._thread: threading.Thread | None = None
        self._detector = GestureDetector(settings) if gestures_enabled else None
        self._smoother = GestureSmoother(settings) if gestures_enabled else None
        self._events: deque[ActionEvent] = deque(maxlen=32)

    @property
    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> VisionSnapshot:
        with self._lock:
            return self._snapshot

    def _publish(self, snapshot: VisionSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot
            if snapshot.gesture.event is not None:
                self._events.append(snapshot.gesture.event)

    def drain_actions(self, *, now_ms: int | None = None) -> tuple[ActionEvent, ...]:
        """Consume fresh pulses once; never replay input older than half a second.

        This separate bounded mailbox prevents rendering snapshots from dropping
        action pulses. If a consumer stalls for more than 32 events, oldest input
        is discarded; future combat should never replay a backlog of old attacks.
        """
        now = int(monotonic() * 1000) if now_ms is None else now_ms
        with self._lock:
            events = tuple(event for event in self._events if 0 <= now - event.timestamp_ms <= 500)
            self._events.clear()
            return events

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("Vision workers cannot be restarted; create a new worker.")
        self._thread = threading.Thread(target=self._run, name="local-hand-tracking", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        return not self.alive

    def _run(self) -> None:
        try:
            # Check the model before requesting the webcam.
            with self._tracker_factory(self.settings) as tracker:
                if self._stop.is_set():
                    return
                with self._camera_factory(self.settings) as camera:
                    last_timestamp = -1
                    previous_completion = None
                    smoothed_fps = 0.0
                    failures = 0
                    while not self._stop.is_set():
                        started = monotonic()
                        try:
                            frame = camera.read()
                        except CameraError:
                            if self._detector is not None:
                                self._detector.reset_motion()
                                self._smoother.interrupt()
                            failures += 1
                            if failures >= 5:
                                raise
                            self._publish(
                                VisionSnapshot(
                                    status="recovering", message="Waiting for camera frames..."
                                )
                            )
                            self._stop.wait(0.1)
                            continue
                        failures = 0
                        timestamp = max(last_timestamp + 1, int(frame.captured_at * 1000))
                        tracking = tracker.process(frame.bgr, timestamp)
                        last_timestamp = timestamp
                        gesture, hand_gestures = GestureState(), ()
                        if self._detector is not None:
                            height, width = frame.bgr.shape[:2]
                            observation = self._detector.detect(
                                tracking.hands, timestamp, image_size=(width, height)
                            )
                            gesture = self._smoother.update(observation)
                            hand_gestures = observation.hands
                        rgb = cv2.cvtColor(frame.bgr, cv2.COLOR_BGR2RGB)
                        rgb.flags.writeable = False
                        completed = monotonic()
                        if previous_completion is not None:
                            instantaneous = 1.0 / max(completed - previous_completion, 0.001)
                            smoothed_fps = (
                                instantaneous
                                if smoothed_fps == 0
                                else 0.8 * smoothed_fps + 0.2 * instantaneous
                            )
                        previous_completion = completed
                        self._publish(
                            VisionSnapshot(
                                status="live",
                                message="Tracking hands" if tracking.hands else "No hands detected",
                                rgb=rgb,
                                hands=tracking.hands,
                                captured_at=frame.captured_at,
                                timestamp_ms=timestamp,
                                processing_ms=(completed - started) * 1000,
                                fps=smoothed_fps,
                                gesture=gesture,
                                hand_gestures=hand_gestures,
                            )
                        )
                        self._stop.wait(
                            max(0.0, 1 / self.settings.camera_fps - (monotonic() - started))
                        )
        except Exception as exc:
            self._publish(VisionSnapshot(status="error", message=str(exc)))
        finally:
            if self.snapshot().status != "error":
                self._publish(VisionSnapshot(status="stopped", message="Camera stopped."))
