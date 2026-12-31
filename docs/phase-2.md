# Phase 2: webcam capture and hand tracking

Phase 2 implements local two-hand landmark tracking and the camera setup screen.
The Phase 1 startup screen and backend health endpoint remain available. Gesture
classification, temporal smoothing and combat controls are Phase 3 and later.

## Architecture and module communication

```text
VisionWorker thread
  Camera.read() -> BGR image + monotonic capture time
  HandTracker.process() -> up to two hands with 21 landmarks each
  Convert BGR to read-only RGB
  Publish latest VisionSnapshot under a short lock
                |
Pygame main thread
  Read snapshot -> CameraSetupScreen.draw()
  Process Retry / Continue / Escape without waiting for inference
```

`Camera` owns an OpenCV `VideoCapture`. On Windows, the default backend setting
tries DirectShow then Media Foundation when opening a camera. Read failures are
reported with actionable messages. The worker tolerates four consecutive failed
reads and stops on the fifth. A successful read resets that counter. Retry closes
the previous worker's resources before creating another worker.

`HandTracker` wraps MediaPipe **Tasks Hand Landmarker**, explicitly uses CPU
inference, requests two hands, and uses VIDEO mode. This mode reuses tracking
between frames. A dedicated worker is simpler here than asynchronous callbacks:
capture and inference stay ordered, and neither blocks the UI. The pipeline
enforces strictly increasing millisecond timestamps from a monotonic clock,
including when two captures have the same rounded timestamp.

`TrackingResult` contains immutable `TrackedHand` values: model-reported
handedness, handedness confidence, 21 normalized image landmarks and 21 world
landmarks. Image x/y coordinates are relative to the input dimensions; z is
model depth. World landmarks retain the model's meter coordinate space. These
plain Python dataclasses let Phase 3 consume geometry without importing a
MediaPipe result class. They describe detections rather than persistent hand
identities: array order may change between frames.

The camera image is passed to inference without mirroring. Preview mirroring
flips only the rendered image and x coordinates of overlays; it never changes
the canonical landmark values or model-reported handedness labels. The displayed
confidence is **handedness confidence**, not a per-frame detection score or
gesture confidence. Detection/presence/tracking thresholds are separately
configured because the Tasks result does not expose those as matching scores.

`VisionWorker` retains one completed snapshot rather than queuing frames for the
renderer. The UI cannot mutate its RGB image. Each result replaces the previous
hand list, so a disappeared hand is not drawn indefinitely. Recovering/error
snapshots have no hands; the UI hides a snapshot older than one second and
disables Continue. Native drivers can still buffer camera frames internally;
buffer depth is requested as one frame, but backend support varies.

The worker owns cleanup through context managers. Continue requests shutdown and
shows completion while cleanup finishes. Returning to preview waits for that
worker to exit. Application exit waits up to two seconds; if a native device
call remains blocked, a message explains that the OS releases it when the
process exits. A blocked driver is never accessed concurrently by another worker.

The vision pipeline makes no calls to the multiplayer server. The model is
downloaded by an explicit setup command and reused offline. Webcam frames and
landmarks stay in memory and are not saved or sent to the game server.

## Files created or modified

| File | Change |
| --- | --- |
| `client/vision/camera.py` | Capture ownership, backend fallback, frame validation, cleanup |
| `client/vision/hand_tracker.py` | CPU VIDEO-mode tracker and immutable landmark results |
| `client/vision/pipeline.py` | Background worker, bounded mailbox, failure handling |
| `client/vision/__init__.py` | Updated package description |
| `client/ui/camera_setup.py` | Preview, overlays, status, Retry/Continue and completion screen |
| `client/main.py` | Camera setup default; retained `--setup-only`; hardware-free smoke mode |
| `shared/config.py`, `.env.example` | Camera and presence-threshold settings |
| `scripts/download_hand_model.py` | Versioned, integrity-checked, atomic model installation |
| `scripts/check_vision.py` | Real native inference without a camera; optional photograph test |
| `scripts/check_setup.py` | Updated missing-model instructions |
| `scripts/bootstrap.ps1` | Model installation and native inference check |
| `assets/models/README.md` | Model provenance, version and digest |
| `tests/test_vision.py` | Capture/tracker/pipeline behavior and cleanup checks |
| `tests/test_camera_ui.py` | Headless rendering and readiness at two resolutions |
| `tests/test_model_download.py` | Integrity failure, reuse and preservation tests |
| `README.md`, `docs/phase-2.md` | Current run commands and design documentation |

No additional dependency was required. The Phase 1 dependency lock remains valid.
The downloaded `assets/models/hand_landmarker.task` is intentionally ignored by
Git; its installer records a versioned upstream URL and SHA-256 digest. Existing
files with unexpected contents are rejected rather than replaced. Custom models
can be selected through the configured path, but should be validated separately.

## Install and run (Windows PowerShell)

The existing workspace already has its environment and model installed. To
reproduce setup with the installed uv:

```powershell
Set-Location 'E:\3d folder\python game'
.\scripts\bootstrap.ps1
```

If Phase 1 dependencies are already installed, only the model command is needed:

```powershell
.\.venv\Scripts\python.exe -m scripts.download_hand_model
.\.venv\Scripts\python.exe -m scripts.check_vision
.\.venv\Scripts\python.exe -m client.main
```

The model download is about 7.5 MiB and requires internet access once. A verified
existing model does not require a network connection. The server is not needed
for this phase. For a fresh installation without uv, use the Python/pip workflow
in the main README, which includes the model command.

Controls:

- **Retry / R:** release the old camera/tracker, then start a fresh worker.
- **Continue / Enter:** enabled with a currently detected hand and fresh frame;
  release the camera and display the Phase 2 completion screen.
- **B on completion:** return to camera setup after resource cleanup.
- **Escape / window close:** exit.

Preserved Phase 1 entry point:

```powershell
.\.venv\Scripts\python.exe -m client.main --setup-only
```

## Configure the camera

Add or edit these values in `.env`. Existing `.env` files are preserved by setup;
new fields use their defaults until explicitly added.

| Setting | Default | Meaning |
| --- | --- | --- |
| `GF_CAMERA_INDEX` | `0` | OpenCV camera device index; try `1` for another camera |
| `GF_CAMERA_WIDTH` | `640` | Requested capture width |
| `GF_CAMERA_HEIGHT` | `480` | Requested capture height |
| `GF_CAMERA_FPS` | `30` | Requested capture FPS and worker iteration ceiling |
| `GF_CAMERA_BACKEND` | `auto` | `auto`, `dshow`, or `msmf` |
| `GF_PREVIEW_MIRROR` | `true` | Self-view mirroring of the display only |
| `GF_DETECTION_CONFIDENCE` | `0.6` | Minimum palm detection confidence |
| `GF_PRESENCE_CONFIDENCE` | `0.6` | Minimum landmark-model hand presence confidence |
| `GF_TRACKING_CONFIDENCE` | `0.6` | Minimum tracking overlap confidence |
| `GF_HAND_MODEL_PATH` | `assets/models/hand_landmarker.task` | Model location |

Resolution/FPS requests are best effort: actual image dimensions come from the
device, and displayed tracking FPS measures worker completions. The displayed
processing time includes capture wait and inference. It is not network latency.
After editing `.env`, restart the client to load the new settings.

If the camera cannot open, close Teams, Zoom or other camera apps. In Windows
Settings, find **Privacy & security > Camera**, enable camera access and access
for desktop apps. OpenCV may report both denied access and a missing device as
the same open failure, so the UI lists both possibilities. Verify your camera
in the Windows Camera app, close that app, then retry. If automatic selection
opens a backend but cannot read images, select `GF_CAMERA_BACKEND=msmf` or
`dshow` explicitly. Try a different camera index for an external webcam.

For poor tracking, use even lighting, keep hands fully in frame, and avoid a
busy background. Thresholds are configurable; measure actual performance before
lowering them. A startup/inference error is displayed in the preview area. A
missing-model error includes the model installation command. A corrupt model
produces an initialization error; move it aside and rerun the pinned installer.

## Automated and manual verification

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m scripts.check_setup
.\.venv\Scripts\python.exe -m scripts.check_vision
.\.venv\Scripts\python.exe -m client.main --smoke-test
.\.venv\Scripts\python.exe -m client.main --setup-only --smoke-test
```

The smoke modes never open the webcam. UI tests use synthetic frames and fake
device tests do not depend on hardware. Native inference was also checked with
the real downloaded model: three blank frames returned zero hands, and the
[public MediaPipe two-hand fixture](https://storage.googleapis.com/mediapipe-assets/right_hands.jpg)
returned two hands with 21 landmarks each. To repeat the positive check:

```powershell
curl.exe --fail --location --output .cache/right_hands.jpg https://storage.googleapis.com/mediapipe-assets/right_hands.jpg
.\.venv\Scripts\python.exe -m scripts.check_vision --image .cache/right_hands.jpg
```

MediaPipe/TensorFlow Lite may print native initialization and feedback/projection
warnings while these successful checks run. A failed script exits nonzero and
prints the actual error separately.

The physical webcam was not opened during automated verification. Before Phase 3,
run the client and check:

1. Preview starts and exits cleanly; Windows shows the camera in use only during
   capture, and the camera indicator turns off after completion or exit.
2. Show each hand and then both hands; verify overlays align and labels make sense.
3. Rotate hands and move them around the image; note failures for later tuning.
4. Remove a hand; its overlay disappears. Remove both; count returns to zero and
   Continue is disabled. Return a hand; detection resumes.
5. Click Continue, return with B, then Retry; capture should reopen without a
   second worker using the device at the same time.
6. Disconnect an external camera or deny access; confirm an actionable error and
   successful recovery after restoring access and pressing Retry.

Live tracking accuracy, device FPS, driver shutdown behavior and camera permissions
need this hardware check. Phase 3 starts after user confirmation.

API reference: [MediaPipe Hand Landmarker Python guide](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python).
