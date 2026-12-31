"""Run real CPU model inference on blank frames without opening a camera."""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

from client.vision.gesture_detector import GestureDetector
from client.vision.gesture_smoother import GestureSmoother
from client.vision.hand_tracker import HandTracker
from shared.actions import PULSE_ACTIONS, Action
from shared.config import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--image", type=Path, help="Also verify detection on a local hand photograph"
    )
    parser.add_argument(
        "--expect-gesture",
        choices=[action.value for action in Action],
        help="Also require this confirmed gesture on repeated photograph frames",
    )
    args = parser.parse_args()
    if args.expect_gesture and not args.image:
        parser.error("--expect-gesture requires --image")
    try:
        settings = Settings()
        with HandTracker(settings) as tracker:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            for timestamp in (0, 33, 66):
                result = tracker.process(frame, timestamp)
                if result.hands:
                    raise RuntimeError("Blank-frame model check unexpectedly detected a hand.")
            if args.image:
                photograph = cv2.imread(str(args.image))
                if photograph is None:
                    raise ValueError(f"Cannot read image: {args.image}")
                result = tracker.process(photograph, 99)
                if not result.hands:
                    raise RuntimeError("No hands found in the supplied hand photograph.")
                labels = ", ".join(
                    f"{hand.handedness} ({hand.handedness_score:.1%}, 21 landmarks)"
                    for hand in result.hands
                )
                print(f"OK: hand photograph: {labels}")
                if args.expect_gesture:
                    detector, smoother = GestureDetector(settings), GestureSmoother(settings)
                    observed, events = [], []
                    for timestamp in range(132, 463, 33):
                        result = tracker.process(photograph, timestamp)
                        raw = detector.detect(
                            result.hands,
                            timestamp,
                            image_size=(photograph.shape[1], photograph.shape[0]),
                        )
                        state = smoother.update(raw)
                        observed.append(state.action)
                        if state.event:
                            events.append(state.event.action)
                    expected = Action(args.expect_gesture)
                    if observed[-3:] != [expected] * 3:
                        raise RuntimeError(f"Expected {args.expect_gesture}, observed: {observed}")
                    expected_events = [expected] if expected in PULSE_ACTIONS else []
                    if events != expected_events:
                        raise RuntimeError(f"Unexpected static-photograph action events: {events}")
                    print(f"OK: real model + temporal classifier confirmed {args.expect_gesture}.")
        print("OK: real Hand Landmarker initialized, processed 3 blank frames, and closed.")
        return 0
    except Exception as exc:
        print(f"Vision check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
