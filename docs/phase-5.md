# Phase 5: gesture-controlled combat

Phase 5 connects Phase 3's accepted input to Phase 4's combat engine. The local
gesture mode fights the practice CPU and keeps keyboard versus available.

## Design and communication

```text
VisionWorker -> latest snapshot + accepted pulse mailbox
                        |
               GestureInputAdapter
                        |
          held block / movement / attack pulses
                        |
                   CombatEngine
                        |
                  ArenaRenderer
```

The adapter has no camera ownership and performs no inference. It consumes each
accepted event sequence once; a recognized held fist is never treated as another
attack. A confirmed open palm supplies the held blocking state. Missing/stale
frames immediately supply idle and drain/discard pending pulses.

The original gesture table has no walking gesture. To keep gesture-only fights
playable after knockback or dodge, the adapter automatically walks toward the
opponent when farther than 155 reference pixels. It stops approaching while
blocking. This produces ordinary bounded movement input; combat recovery and
collision rules still control movement, and online movement is checked/applied
by the server. Keyboard play keeps manual A/D movement.

Local gesture practice waits for a fresh visible hand before starting. A stale
camera/error pauses local practice; a brief disappearance from an otherwise
fresh video stream supplies idle. C releases the old vision worker before
starting a new one. R restarts the local round. Escape/menu exit stops capture.
Local focus loss pauses combat and prevents gesture pulses from taking effect.

Online matches use the same adapter in Phase 6. Camera problems there release
the player's input while the authoritative match continues; camera availability
does not let one player pause an opponent's game.

## Files

- `client/game/gesture_input.py`: recognized state/pulse-to-input translation.
- `client/game/engine.py`: worker lifecycle, practice gating and retry.
- `client/main.py`, `client/ui/menu.py`: gesture practice entry points.
- `tests/test_gesture_input.py`: pulse-once, damage, approach, block and stale input.

The vision and gesture detector/smoother interfaces remain compatible. No new
dependency, model or gesture is required. Full detector behavior and tuning
remain documented in [Phase 3](phase-3.md).

## Install and run

The dependencies/model from the previous phases are sufficient. For a fresh
environment, run `.\scripts\bootstrap.ps1` first.

```powershell
.\.venv\Scripts\python.exe -m client.main --gestures
```

Show a hand to begin. Use fist/palm/thrust/up/back/both-raised gestures for
punch/block/heavy/uppercut/dodge/special. Open hands briefly to rearm attacks.
The status banner displays the gesture filter's state. C retries capture, R
restarts locally, and Escape returns to the menu.

To inspect geometry and motion without a fight:

```powershell
.\.venv\Scripts\python.exe -m client.main --gesture-debug
```

## Verification and limits

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_combat.py tests/test_gesture_input.py
.\.venv\Scripts\python.exe -m client.main --gestures --smoke-test
```

All nine combat/adapter tests passed before Phase 6 work began. Accepted synthetic
gesture input caused exactly one combat hit; held block stopped automatic
approach, and stale/missing input released control. The headless mode never
starts a vision worker or requests webcam access.

A real webcam still needs a play test. Check each attack, energy consumption,
blocking, camera retry, automatic approach after dodge, focus loss and exit.
Forward/backward motion estimates apparent palm size and remains sensitive to
hand rotation and framing. The Phase 3 limitations still apply; these integration
tests do not measure live recognition accuracy.
