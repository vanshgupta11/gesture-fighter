# Phase 3: gesture recognition and debugging

Phase 3 adds seven action candidates, temporal confirmation, accepted action
events, local input cooldowns and a live debugging panel. The client still does
not simulate a fight or connect to a multiplayer server. Those phases remain
separate so gesture recognition can be checked independently.

## Architecture and communication

```text
Camera -> HandTracker -> GestureDetector -> GestureObservation
                                         |
                                  GestureSmoother
                                         |
                           GestureState + optional ActionEvent
                                         |
             VisionSnapshot for UI + bounded action-event mailbox
```

`shared.actions.Action` defines the action names without importing any client
dependency. The detector accepts the immutable `TrackedHand` objects introduced
in Phase 2 and an increasing millisecond timestamp. The smoother accepts its
observation and returns a recognized action, debugging state and at most one
new accepted event. Neither module opens the camera, renders a window, or sends
network messages.

The existing vision worker runs detection and smoothing after each model result.
Its snapshot adds `gesture` and `hand_gestures` fields with defaults, preserving
Phase 2 consumers. Rendering reads snapshots without performing inference.
The Phase 1 startup screen and Phase 2 tracking-only mode remain available.

## Geometry and motion decisions

| Gesture | Candidate | Interpretation |
| --- | --- | --- |
| Closed fist | `PUNCH` | Four fingers curled; thumb placement is tolerated |
| Open palm | `BLOCK` | Four fingers extended; thumb placement is tolerated |
| Fast forward fist | `HEAVY_PUNCH` | Apparent palm size grows quickly toward the camera |
| Upward fist | `UPPERCUT` | Palm center moves upward quickly, with vertical dominance |
| Backward hand | `DODGE` | Apparent palm size shrinks quickly away from the camera |
| Both hands raised | `SPECIAL` | Two distinct hands, wrists and palm centers in the upper image region |
| No confident match | `IDLE` | No accepted gesture |

“Forward/backward” is ambiguous in a webcam game. This implementation chooses
toward/away from the webcam instead of left/right on the screen, so controls do
not depend on the fighter's side. It estimates that motion from the slope of
logarithmic apparent palm size. Wrist-relative landmark z is not an absolute
hand-to-camera distance. Rotating a hand can also change apparent palm size;
this remains a limitation that needs testing and threshold tuning on the player's
webcam. Keep the palm orientation reasonably steady during depth gestures.

Both hands raised is defined relative to image height, because this project
tracks hands rather than the player's shoulders or head. The default upper
region ends at 35% of image height and is configurable. This can mean different
physical heights for different camera framing.

Finger recognition normalizes the wrist-relative geometry by palm size and
measures PIP/DIP joint angles in the model's 3D world landmarks. These angles
are invariant to translation, uniform scale and rigid rotation of the estimated
hand. If world landmarks are unavailable, image landmarks with aspect-corrected
x/z coordinates provide a fallback. Collapsed, non-finite or very small hands
are rejected. Four fingers must support a pose; intermediate hands can remain
unknown rather than being forced into a fist or palm class.

Scores are heuristic geometry/motion confidence, **not calibrated probabilities
or model detection scores**. Open fingers permit mild natural bending. At the
default confidence threshold, the limiting finger's joint angle must be roughly
141 degrees or greater for open palm, or 114 degrees or less for a closed fist.
Thumb placement is intentionally ignored for these two coarse poses.

Motion uses an aspect-corrected palm center and apparent palm size. A bounded
history fits a linear velocity to position and log size, requiring at least
three samples over 60 ms. Upward speed is normalized by median apparent palm
size. A single fast frame cannot become a motion gesture. Small positional
jitter and slow size changes remain static poses.

Detected hands receive local track IDs through spatial association with a small
handedness hint. Array-order changes do not create a velocity spike. Ambiguous
crossings, large jumps, missing detections and implausible one-frame size jumps
reset the relevant motion history. Tracking retains at most four association
records and 32 samples per record; expired tracks are removed. These IDs are
temporary associations, not biometric identities. Very fast crossings can
still lose association and require a fresh motion warmup.

Candidate priority is **special, uppercut, heavy punch, dodge, normal punch,
block, idle**. It prevents simultaneous gesture candidates from producing
several actions on the same frame. A static fist remains an active underlying
pose even when its motion wins priority, which helps prevent trailing punches.

## Temporal filtering, repeats and cooldowns

Static candidates require at least three matching frames and 90 ms of dwell.
Special uses a longer 180 ms dwell. Motion candidates require two matching
candidate frames and 30 ms of dwell in addition to their earlier motion history.
Actual latency depends on camera/processing frame rate and gesture trajectory.
Low-confidence or changed candidates restart confirmation.

`BLOCK` is a held state. Attacks and dodge emit discrete `ActionEvent` values
with a worker-local increasing sequence, timestamp, action and heuristic score.
A held fist emits once, even after its cooldown expires. A visible release
must last 140 ms before that action rearms. Moving attacks have separate latches,
so their movement must cease before repetition. Accepted or rejected motion and
special attacks also consume an underlying fist's normal punch: ending the
movement while still holding that fist does not issue a trailing normal punch.

Cooldowns are 450 ms for punch, 900 ms for heavy punch, 750 ms for uppercut,
800 ms for dodge and 2500 ms for special. A 180 ms shared cooldown also separates
accepted events. An activation rejected during cooldown is consumed and must
be released; it is never queued to fire later merely because time has passed.
Opening hands is the clearest way to rearm. Multiple fists still control one
fighter: punch rearms when no confident closed fist remains visible.

Tracking loss immediately returns the actionable state to idle, clears pending
confirmation and velocity history, and prevents invisible blocking. It preserves
consumed latches and cooldowns. A fist disappearing and reappearing is not a new
punch; show a neutral/open hand to rearm. Camera read failures also interrupt
confirmation. Retry starts an entirely new diagnostic worker, resetting its
local input history and event sequence.

`GestureState.action` describes a confirmed/held gesture. **Only a new
`ActionEvent` is an attack trigger.** The `event` field is populated on its
acceptance frame; `last_event` persists for diagnostics. The UI displays recent
accepted events for 1.5 seconds.

For future Phase 5 consumers, `VisionWorker.drain_actions()` consumes accepted
pulses once from a separate mailbox. This prevents a rendering snapshot update
from hiding an event. The mailbox holds at most 32 events, discards the oldest
on overflow, and drains only events at most 500 ms old. It cannot become a
backlog of stale attacks. Future networking will own its own transport sequence
and server validation. These local cooldowns do not replace authoritative
combat cooldowns or modify health, energy or damage.

## Exact files

| File | Created/modified behavior |
| --- | --- |
| `shared/actions.py` | Action enum and action groups |
| `shared/config.py`, `.env.example` | Validated gesture thresholds and cooldowns |
| `client/vision/gesture_detector.py` | Pose geometry, temporal motion, association and candidates |
| `client/vision/gesture_smoother.py` | Confirmation, release latches, cooldowns and action events |
| `client/vision/pipeline.py` | Recognition integration and bounded pulse mailbox |
| `client/vision/__init__.py` | Updated package description |
| `client/ui/camera_setup.py` | Responsive gesture debug panel and completion screen |
| `client/main.py` | Gesture debug default; `--camera-only` preserves Phase 2 |
| `scripts/check_vision.py` | Optional real-model photograph-to-gesture check |
| `tests/__init__.py`, `tests/gesture_fixtures.py` | Synthetic landmark fixtures |
| `tests/test_gestures.py` | Geometry, motion, smoothing, cooldown and repeat tests |
| `tests/test_camera_ui.py` | Gesture debug layouts and stale-input display |
| `tests/test_vision.py` | Once-only pulse queue, age limit and overflow behavior |
| `README.md`, `docs/phase-3.md` | Current commands, design and limitations |

No new package dependency or model asset is required. The existing lockfile
remains compatible. Full executable code is in these files; no camera or combat
substitute is needed to run the gesture modules.

## Install and run

The current workspace already has the dependencies and verified model. For a
fresh checkout, run the existing setup first:

```powershell
Set-Location 'E:\3d folder\python game'
.\scripts\bootstrap.ps1
```

Start gesture debugging:

```powershell
.\.venv\Scripts\python.exe -m client.main
```

The preview shows overlays and handedness labels. The side panel shows:

- **Action/score:** the confirmed gesture and its heuristic score.
- **Raw:** the current candidate before temporal confirmation.
- **Dwell:** progress toward the required hold time; minimum frame counts also apply.
- **Status/cooldown:** confirmation, acceptance, held/release state, or rejection.
- **Event:** a recent accepted pulse and its worker-local sequence number.
- **Each hand:** track ID, static pose/score, upward velocity and size-change rate.

Upward velocity uses apparent palm sizes per second. Size rate uses logarithmic
change per second. “Motion: warming up” means there is not enough continuous
history yet. Footer FPS is completed vision work; capture + vision time includes
camera wait, model inference and gesture processing.

**R** retries the camera; **Enter/Continue** stops capture and shows completion;
**B** returns from completion; **Escape** exits. The completion screen does not
start a fight. Preserved modes:

```powershell
.\.venv\Scripts\python.exe -m client.main --camera-only
.\.venv\Scripts\python.exe -m client.main --setup-only
```

## Configuration

Add fields to `.env` as needed; existing files are not overwritten. Restart the
client after edits. The complete set is listed in `.env.example`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `GF_GESTURE_CONFIDENCE` | `0.78` | Minimum candidate score |
| `GF_GESTURE_STABLE_MS` | `90` | Static dwell |
| `GF_GESTURE_MOTION_STABLE_MS` | `30` | Motion candidate dwell |
| `GF_GESTURE_SPECIAL_STABLE_MS` | `180` | Special dwell |
| `GF_GESTURE_RELEASE_MS` | `140` | Visible release to rearm |
| `GF_GESTURE_HISTORY_MS` | `180` | Motion regression window |
| `GF_GESTURE_TRACK_TIMEOUT_MS` | `250` | Maximum association age / confirmation gap |
| `GF_GESTURE_RAISED_Y` | `0.35` | Upper-image wrist/palm threshold |
| `GF_GESTURE_FORWARD_SPEED` | `1.5` | Positive log-size rate for heavy punch |
| `GF_GESTURE_BACKWARD_SPEED` | `1.3` | Negative log-size rate magnitude for dodge |
| `GF_GESTURE_UPWARD_SPEED` | `4.0` | Upward palm-size-normalized velocity |
| `GF_GESTURE_GLOBAL_COOLDOWN_MS` | `180` | Shared interval between accepted pulses |
| `GF_GESTURE_PUNCH_COOLDOWN_MS` | `450` | Punch cooldown |
| `GF_GESTURE_HEAVY_COOLDOWN_MS` | `900` | Heavy punch cooldown |
| `GF_GESTURE_UPPERCUT_COOLDOWN_MS` | `750` | Uppercut cooldown |
| `GF_GESTURE_DODGE_COOLDOWN_MS` | `800` | Dodge cooldown |
| `GF_GESTURE_SPECIAL_COOLDOWN_MS` | `2500` | Special cooldown |

The default motion window needs roughly 15 FPS or more to obtain three samples;
very low capture/inference rates can leave motion unavailable. Check the actual
FPS before changing thresholds. Model confidence settings from Phase 2 remain
separate from these heuristic thresholds. Preview mirroring does not change
canonical coordinates or the camera-relative controls.

## Verification and physical camera check

Verified on Windows with Python 3.12.13: all **73 tests passed**, lint and
formatting passed, all three startup modes passed headless checks, the dependency
lock remained current and installed dependencies were compatible. The real CPU
model and temporal classifier passed the photograph checks below, including
zero attack pulses for the palm and one punch pulse for the held fist.

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m client.main --smoke-test
.\.venv\Scripts\python.exe -m client.main --camera-only --smoke-test
.\.venv\Scripts\python.exe -m client.main --setup-only --smoke-test
```

The suite includes 45 focused gesture cases using constructed hands and motion
trajectories, plus setup, vision and UI tests. These test algorithm behavior,
not recognition accuracy on a representative population. Real CPU model output
has also been checked against public MediaPipe palm and fist photographs:

```powershell
curl.exe --fail --location --output .cache/right_hands.jpg https://storage.googleapis.com/mediapipe-assets/right_hands.jpg
curl.exe --fail --location --output .cache/fist.jpg https://storage.googleapis.com/mediapipe-assets/fist.jpg
.\.venv\Scripts\python.exe -m scripts.check_vision --image .cache/right_hands.jpg --expect-gesture BLOCK
.\.venv\Scripts\python.exe -m scripts.check_vision --image .cache/fist.jpg --expect-gesture PUNCH
```

These checks run repeated photograph frames through the real model and temporal
classifier. The images are downloaded only to ignored `.cache/`; test execution
does not depend on downloading them. See the source assets for provenance:
[palm fixture](https://storage.googleapis.com/mediapipe-assets/right_hands.jpg),
[fist fixture](https://storage.googleapis.com/mediapipe-assets/fist.jpg).

No physical webcam was opened during automated verification. Run the default
client and check the following before using gestures in a fight:

1. Open one palm below the raised-hand region; confirm `BLOCK` after a brief hold.
2. Close a fist; confirm one `PUNCH` event. Hold for several seconds; event count
   must not increase. Open for a moment, then close again to repeat.
3. From an open hand, close and thrust toward the camera in one movement for
   `HEAVY PUNCH`. Starting with a long-held fist may first emit a normal punch
   and put the follow-up motion inside the shared cooldown.
4. Close and lift a fist briskly for `UPPERCUT`, keeping the hand fully in frame.
5. Move a visible hand away from the camera for `DODGE`. Keep its orientation steady.
6. Raise both hands until both wrists are in the upper 35% of the image; hold
   briefly for `SPECIAL`. Lower them to rearm and wait for its longer cooldown.
7. Remove/reintroduce a held fist: it must not become another punch until a
   visible neutral/open release. Drop both hands: confirmed action returns to idle.
8. Try both hands, different distances, orientations and lighting. Note false
   positives and misses; tune conservatively with the raw scores and velocities.

This phase supplies a testable geometric baseline. Live motion accuracy, apparent
depth ambiguity, occlusion and individual camera setup still need real-world
validation. Wait for confirmation before Phase 4: the local fighting simulation.
