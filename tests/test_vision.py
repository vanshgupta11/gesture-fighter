"""Camera/tracker lifecycle and latest-frame behavior without physical hardware."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from client.vision import camera as camera_module
from client.vision.camera import Camera, CameraError, CameraFrame
from client.vision.hand_tracker import HandTracker, HandTrackingError, Landmark, TrackedHand
from client.vision.pipeline import VisionSnapshot, VisionWorker
from shared.config import Settings


@pytest.fixture
def settings():
    return Settings(_env_file=None, camera_index=0, camera_backend="auto", camera_fps=30)


class FakeCapture:
    def __init__(self, opened=True, result=None):
        self.opened = opened
        self.result = result if result is not None else (True, np.zeros((8, 10, 3), np.uint8))
        self.released = False
        self.properties = {}

    def open(self, index, backend):
        self.index, self.backend = index, backend
        return self.opened

    def isOpened(self):
        return self.opened

    def set(self, key, value):
        self.properties[key] = value
        return True

    def read(self):
        return self.result

    def release(self):
        self.released = True


def test_windows_camera_backend_fallback_releases_failed_device(monkeypatch, settings):
    failed, successful = FakeCapture(False), FakeCapture()
    captures = iter([failed, successful])
    monkeypatch.setattr(camera_module.sys, "platform", "win32")
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda: next(captures))
    with Camera(settings) as camera:
        frame = camera.read()
        assert frame.bgr.shape == (8, 10, 3)
        assert frame.captured_at > 0
        assert failed.released
        assert failed.backend == cv2.CAP_DSHOW
        assert successful.backend == cv2.CAP_MSMF
        assert successful.properties[cv2.CAP_PROP_FRAME_WIDTH] == settings.camera_width
    assert successful.released


def test_unavailable_camera_releases_all_attempts(monkeypatch, settings):
    captures = [FakeCapture(False), FakeCapture(False)]
    iterator = iter(captures)
    monkeypatch.setattr(camera_module.sys, "platform", "win32")
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda: next(iterator))
    with pytest.raises(CameraError, match="Cannot open camera"):
        Camera(settings).open()
    assert all(item.released for item in captures)


@pytest.mark.parametrize("result", [(False, None), (True, np.zeros((5, 5), np.uint8))])
def test_invalid_frame_cleans_up_capture(monkeypatch, settings, result):
    capture = FakeCapture(result=result)
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", lambda: capture)
    with pytest.raises(CameraError, match="did not return an image"), Camera(settings) as camera:
        camera.read()
    assert capture.released
    camera.close()
    with pytest.raises(CameraError, match="not open"):
        camera.read()


def make_hand(label="Left"):
    points = tuple(Landmark(0.2 + index * 0.02, 0.3, 0.0) for index in range(21))
    return TrackedHand(label, 0.98, points, points)


def test_tracker_converts_bgr_and_preserves_two_hand_geometry(settings):
    tracker = HandTracker(settings)
    left, right = make_hand("Left"), make_hand("Right")
    native_result = SimpleNamespace(
        hand_landmarks=[left.landmarks, right.landmarks],
        hand_world_landmarks=[left.world_landmarks, right.world_landmarks],
        handedness=[
            [SimpleNamespace(category_name=h.handedness, score=h.handedness_score)]
            for h in (left, right)
        ],
    )
    images = []
    calls = []

    def image_factory(**kwargs):
        images.append(kwargs["data"])
        return kwargs["data"]

    def detect(image, timestamp):
        calls.append(timestamp)
        return native_result

    tracker._mp = SimpleNamespace(Image=image_factory, ImageFormat=SimpleNamespace(SRGB="RGB"))
    tracker._landmarker = SimpleNamespace(detect_for_video=detect, close=lambda: None)
    bgr = np.array([[[10, 20, 30]]], dtype=np.uint8)
    result = tracker.process(bgr, 15)
    assert images[0].tolist() == [[[30, 20, 10]]]
    assert calls == [15]
    assert result.hands == (left, right)
    assert result.timestamp_ms == 15
    with pytest.raises(ValueError, match="strictly increasing"):
        tracker.process(bgr, 15)
    with pytest.raises(ValueError, match="strictly increasing"):
        tracker.process(bgr, 14)
    tracker.close()
    tracker.close()
    with pytest.raises(HandTrackingError, match="not open"):
        tracker.process(bgr, 16)


def test_missing_model_gives_install_command(settings, tmp_path):
    config = settings.model_copy(update={"hand_model_path": tmp_path / "absent.task"})
    with pytest.raises(HandTrackingError, match="scripts.download_hand_model"):
        HandTracker(config).open()


def test_invalid_model_reports_initialization_error(settings, tmp_path):
    model = tmp_path / "invalid.task"
    model.write_bytes(b"invalid model")
    with pytest.raises(HandTrackingError, match="initialization failed"):
        HandTracker(settings.model_copy(update={"hand_model_path": model})).open()


def test_worker_drops_disappeared_hands_and_releases_resources(settings):
    lifecycle = []
    samples = []
    timestamps = []
    hand = make_hand()

    class FakeCamera:
        def __init__(self, config):
            pass

        def __enter__(self):
            lifecycle.append("camera open")
            return self

        def read(self):
            # Repeated capture time still requires strictly increasing inference timestamps.
            return CameraFrame(np.zeros((8, 10, 3), np.uint8), 100.0)

        def __exit__(self, *_):
            lifecycle.append("camera close")

    class FakeTracker:
        def __init__(self, config):
            pass

        def __enter__(self):
            lifecycle.append("tracker open")
            return self

        def process(self, frame, timestamp):
            timestamps.append(timestamp)
            if len(timestamps) == 2:
                worker._stop.set()
            return SimpleNamespace(hands=(hand,) if len(timestamps) == 1 else ())

        def __exit__(self, *_):
            lifecycle.append("tracker close")

    worker = VisionWorker(settings, camera_factory=FakeCamera, tracker_factory=FakeTracker)
    publish = worker._publish

    def record(snapshot):
        samples.append(snapshot)
        publish(snapshot)

    worker._publish = record
    worker._run()
    live = [sample for sample in samples if sample.status == "live"]
    assert [len(sample.hands) for sample in live] == [1, 0]
    assert not live[0].rgb.flags.writeable
    assert timestamps == [100000, 100001]
    assert lifecycle == ["tracker open", "camera open", "camera close", "tracker close"]
    assert worker.snapshot().status == "stopped"


def test_worker_camera_failure_clears_state(settings):
    class FailingCamera:
        closed = False

        def __init__(self, config):
            pass

        def __enter__(self):
            return self

        def read(self):
            raise CameraError("device unplugged")

        def __exit__(self, *_):
            FailingCamera.closed = True

    class FakeTracker:
        closed = False

        def __init__(self, config):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            FakeTracker.closed = True

    worker = VisionWorker(settings, camera_factory=FailingCamera, tracker_factory=FakeTracker)
    worker.start()
    worker._thread.join(timeout=3)
    assert not worker.alive
    assert worker.snapshot().status == "error"
    assert worker.snapshot().message == "device unplugged"
    assert worker.snapshot().rgb is None
    assert worker.snapshot().hands == ()
    assert FailingCamera.closed and FakeTracker.closed
    assert worker.stop()
    with pytest.raises(RuntimeError, match="cannot be restarted"):
        worker.start()


def test_snapshot_freshness_rejects_stalled_or_future_frames():
    snapshot = VisionSnapshot(status="live", rgb=np.zeros((8, 10, 3), np.uint8), captured_at=10.0)
    assert snapshot.is_fresh(now=10.5)
    assert not snapshot.is_fresh(now=11.01)
    assert not snapshot.is_fresh(now=9.0)


def test_action_mailbox_is_once_only_bounded_and_discards_stale_input(settings):
    from client.vision.gesture_smoother import ActionEvent, GestureState
    from shared.actions import Action

    worker = VisionWorker(settings)
    for sequence in range(1, 36):
        event = ActionEvent(sequence, Action.PUNCH, 1000 + sequence, 1.0)
        worker._publish(VisionSnapshot(gesture=GestureState(event=event)))
    events = worker.drain_actions(now_ms=1100)
    assert len(events) == 32
    assert events[0].sequence == 4
    assert events[-1].sequence == 35
    assert worker.drain_actions(now_ms=1100) == ()
    event = ActionEvent(36, Action.PUNCH, 1100, 1.0)
    worker._publish(VisionSnapshot(gesture=GestureState(event=event)))
    assert worker.drain_actions(now_ms=1700) == ()


def test_worker_connects_landmarks_to_one_confirmed_action(settings):
    from contextlib import contextmanager

    from shared.actions import Action
    from tests.gesture_fixtures import hand

    frame_number = 0

    def read():
        nonlocal frame_number
        frame_number += 1
        return CameraFrame(np.zeros((480, 640, 3), np.uint8), 100 + frame_number * 0.04)

    def process(frame, timestamp):
        if frame_number == 6:
            worker._stop.set()
        return SimpleNamespace(hands=(hand(),))

    @contextmanager
    def camera_factory(config):
        yield SimpleNamespace(read=read)

    @contextmanager
    def tracker_factory(config):
        yield SimpleNamespace(process=process)

    worker = VisionWorker(settings, camera_factory=camera_factory, tracker_factory=tracker_factory)
    worker._run()
    events = worker.drain_actions(now_ms=100300)
    assert [(event.sequence, event.action) for event in events] == [(1, Action.PUNCH)]
