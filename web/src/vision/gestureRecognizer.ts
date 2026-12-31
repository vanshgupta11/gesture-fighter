import type { Action, GestureOutput, NormalizedLandmark, TrackedHand } from '../types/game';
import { DEFAULT_COOLDOWNS, GestureCooldownGate, type CooldownConfig } from './gestureCooldown';

export interface GestureThresholds {
  confidence: number;
  stableMs: number;
  motionStableMs: number;
  specialStableMs: number;
  releaseMs: number;
  historyMs: number;
  trackTimeoutMs: number;
  raisedY: number;
  forwardSpeed: number;
  sidewaysSpeed: number;
  upwardSpeed: number;
}

export const DEFAULT_THRESHOLDS: GestureThresholds = {
  confidence: 0.72,
  stableMs: 85,
  motionStableMs: 35,
  specialStableMs: 170,
  releaseMs: 130,
  historyMs: 200,
  trackTimeoutMs: 260,
  raisedY: 0.36,
  forwardSpeed: 0.32,
  sidewaysSpeed: 1.55,
  upwardSpeed: 1.35,
};

interface Sample {
  timeMs: number;
  x: number;
  y: number;
  z: number;
  palmSize: number;
}

export interface CalibrationProfile {
  neutralPalmSize: number;
  calibratedAtMs: number;
}

function dist2D(a: NormalizedLandmark, b: NormalizedLandmark): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** Measure palm span (wrist→middle MCP & index MCP→pinky MCP) to gauge apparent depth. */
export function measurePalmSize(lm: NormalizedLandmark[]): number {
  const wristToMiddle = dist2D(lm[0], lm[9]);
  const across = dist2D(lm[5], lm[17]);
  return (wristToMiddle + across) * 0.5;
}

/** Palm center averaged across wrist and MCP knuckles for stable velocity tracking. */
export function measurePalmCenter(lm: NormalizedLandmark[]): NormalizedLandmark {
  const indices = [0, 5, 9, 13, 17];
  let x = 0;
  let y = 0;
  let z = 0;
  for (const i of indices) {
    x += lm[i].x;
    y += lm[i].y;
    z += lm[i].z;
  }
  return { x: x / indices.length, y: y / indices.length, z: z / indices.length };
}

/** Count how many non-thumb fingers are extended relative to their PIP joints & wrist. */
export function countExtendedFingers(lm: NormalizedLandmark[]): number {
  const wrist = lm[0];
  const pairs: [number, number][] = [
    [8, 6],
    [12, 10],
    [16, 14],
    [20, 18],
  ];
  let count = 0;
  for (const [tip, pip] of pairs) {
    const tipDist = dist2D(lm[tip], wrist);
    const pipDist = dist2D(lm[pip], wrist);
    if (tipDist > pipDist * 1.12) count++;
  }
  return count;
}

/** Thumb extension measured from thumb tip (4) to index MCP (5) scaled by palm span. */
export function isThumbExtended(lm: NormalizedLandmark[]): boolean {
  const palm = Math.max(0.05, measurePalmSize(lm));
  return dist2D(lm[4], lm[5]) / palm > 0.72;
}

export function isClosedFist(lm: NormalizedLandmark[]): boolean {
  return countExtendedFingers(lm) === 0;
}

export function isOpenPalm(lm: NormalizedLandmark[]): boolean {
  return countExtendedFingers(lm) >= 4 && isThumbExtended(lm);
}

/**
 * Independent temporal gesture recognizer.
 * Consumes normalized MediaPipe 21-landmark hands and outputs standardized actions:
 * PUNCH | HEAVY_PUNCH | BLOCK | UPPERCUT | DODGE | SPECIAL | IDLE
 */
export class GestureRecognizer {
  private thresholds: GestureThresholds;
  private cooldowns: GestureCooldownGate;
  private histories: Record<'Left' | 'Right', Sample[]> = { Left: [], Right: [] };
  private lastSeenMs: Record<'Left' | 'Right', number> = { Left: -Infinity, Right: -Infinity };
  private calibration: CalibrationProfile | null = null;

  private candidate: Action = 'IDLE';
  private candidateSinceMs = 0;
  private heldAction: Action = 'IDLE';
  private lastIdleSinceMs = 0;
  private armed = true;

  constructor(
    thresholds: Partial<GestureThresholds> = {},
    cooldownConfig: CooldownConfig = DEFAULT_COOLDOWNS,
  ) {
    this.thresholds = { ...DEFAULT_THRESHOLDS, ...thresholds };
    this.cooldowns = new GestureCooldownGate(cooldownConfig);
  }

  updateThresholds(next: Partial<GestureThresholds>): void {
    this.thresholds = { ...this.thresholds, ...next };
  }

  getThresholds(): GestureThresholds {
    return { ...this.thresholds };
  }

  calibrate(hands: TrackedHand[], nowMs: number): CalibrationProfile | null {
    if (hands.length === 0) return null;
    const avg = hands.reduce((sum, h) => sum + measurePalmSize(h.landmarks), 0) / hands.length;
    this.calibration = { neutralPalmSize: Math.max(0.08, avg), calibratedAtMs: nowMs };
    return this.calibration;
  }

  getCalibration(): CalibrationProfile | null {
    return this.calibration;
  }

  reset(): void {
    this.histories = { Left: [], Right: [] };
    this.lastSeenMs = { Left: -Infinity, Right: -Infinity };
    this.candidate = 'IDLE';
    this.candidateSinceMs = 0;
    this.heldAction = 'IDLE';
    this.lastIdleSinceMs = 0;
    this.armed = true;
    this.cooldowns.reset();
  }

  process(hands: TrackedHand[], nowMs: number): GestureOutput {
    const valid = hands.filter(
      (h) => h.landmarks.length === 21 && h.score >= Math.min(0.45, this.thresholds.confidence - 0.2),
    );
    const leftHand = valid.find((h) => h.handedness === 'Left');
    const rightHand = valid.find((h) => h.handedness === 'Right');

    // Prune stale history when a hand temporarily disappears.
    for (const side of ['Left', 'Right'] as const) {
      if (nowMs - this.lastSeenMs[side] > this.thresholds.trackTimeoutMs) {
        this.histories[side] = [];
      }
    }

    let bestVelX = 0;
    let bestVelY = 0;
    let bestVelFwd = 0;
    let bestPalm = 0;

    for (const hand of valid) {
      const center = measurePalmCenter(hand.landmarks);
      const palmSize = measurePalmSize(hand.landmarks);
      bestPalm = Math.max(bestPalm, palmSize);
      const history = this.histories[hand.handedness];
      history.push({ timeMs: nowMs, x: center.x, y: center.y, z: center.z, palmSize });
      this.lastSeenMs[hand.handedness] = nowMs;
      const cutoff = nowMs - this.thresholds.historyMs;
      while (history.length > 1 && history[0].timeMs < cutoff) {
        history.shift();
      }
    }

    const baseOutput = (
      action: Action,
      confidence: number,
      emitted: boolean,
      reason: string,
    ): GestureOutput => ({
      action,
      confidence,
      emitted,
      reason,
      handsDetected: valid.length,
      leftDetected: Boolean(leftHand),
      rightDetected: Boolean(rightHand),
      palmSize: bestPalm,
      velocityX: bestVelX,
      velocityY: bestVelY,
      velocityForward: bestVelFwd,
      cooldownRemainingMs: this.cooldowns.remainingMs(action, nowMs),
    });

    if (valid.length === 0) {
      this.candidate = 'IDLE';
      this.candidateSinceMs = nowMs;
      if (nowMs - this.lastIdleSinceMs > this.thresholds.releaseMs) {
        this.armed = true;
        this.heldAction = 'IDLE';
      }
      return baseOutput('IDLE', 0, false, 'No hands detected');
    }

    // 1. Evaluate raw gesture candidate & velocities.
    let raw: Action = 'IDLE';
    let confidence = 0.8;
    let reason = 'Neutral pose';

    // Special attack: both hands raised above raisedY threshold.
    if (leftHand && rightHand) {
      const ly = measurePalmCenter(leftHand.landmarks).y;
      const ry = measurePalmCenter(rightHand.landmarks).y;
      if (ly <= this.thresholds.raisedY && ry <= this.thresholds.raisedY) {
        raw = 'SPECIAL';
        confidence = Math.min(leftHand.score, rightHand.score, 0.98);
        reason = 'Both hands raised';
      }
    }

    // Motion-based gestures evaluated across tracked hands when not SPECIAL.
    if (raw === 'IDLE') {
      const neutralSize = this.calibration?.neutralPalmSize ?? 0.17;
      for (const hand of valid) {
        const hist = this.histories[hand.handedness];
        if (hist.length >= 2) {
          const first = hist[0];
          const last = hist[hist.length - 1];
          const dtSec = Math.max(0.03, (last.timeMs - first.timeMs) / 1000);
          const vx = (last.x - first.x) / dtSec;
          const vy = (first.y - last.y) / dtSec; // positive = upward
          // Calibrated forward velocity combines palm-size expansion rate and relative z delta.
          const sizeGrowthRate = ((last.palmSize - first.palmSize) / neutralSize) / dtSec;
          const zDeltaRate = (first.z - last.z) / dtSec; // positive = moving toward camera
          const vFwd = sizeGrowthRate * 0.65 + zDeltaRate * 0.35;

          if (Math.abs(vx) > Math.abs(bestVelX)) bestVelX = vx;
          if (Math.abs(vy) > Math.abs(bestVelY)) bestVelY = vy;
          if (Math.abs(vFwd) > Math.abs(bestVelFwd)) bestVelFwd = vFwd;

          if (vFwd >= this.thresholds.forwardSpeed && isClosedFist(hand.landmarks)) {
            raw = 'HEAVY_PUNCH';
            confidence = Math.min(0.98, Math.max(hand.score, 0.85));
            reason = `Forward thrust (${vFwd.toFixed(2)})`;
            break;
          }
          if (vy >= this.thresholds.upwardSpeed && isClosedFist(hand.landmarks)) {
            raw = 'UPPERCUT';
            confidence = Math.min(0.98, Math.max(hand.score, 0.84));
            reason = `Upward swing (${vy.toFixed(2)})`;
            break;
          }
          if (Math.abs(vx) >= this.thresholds.sidewaysSpeed) {
            raw = 'DODGE';
            confidence = Math.min(0.96, Math.max(hand.score, 0.82));
            reason = `Sideways sweep (${vx.toFixed(2)})`;
            break;
          }
        }
      }
    }

    // Static poses when no motion gesture dominates.
    if (raw === 'IDLE') {
      const anyFist = valid.find((h) => isClosedFist(h.landmarks));
      const anyPalm = valid.find((h) => isOpenPalm(h.landmarks));
      if (anyFist) {
        raw = 'PUNCH';
        confidence = Math.max(anyFist.score, 0.82);
        reason = `${anyFist.handedness} closed fist`;
      } else if (anyPalm) {
        raw = 'BLOCK';
        confidence = Math.max(anyPalm.score, 0.82);
        reason = `${anyPalm.handedness} open palm`;
      }
    }

    // Confidence gate
    if (raw !== 'IDLE' && confidence < this.thresholds.confidence) {
      raw = 'IDLE';
      reason = 'Below confidence threshold';
    }

    // 2. Temporal smoothing (dwell time before confirming candidate).
    if (raw !== this.candidate) {
      this.candidate = raw;
      this.candidateSinceMs = nowMs;
    }

    const requiredStableMs =
      raw === 'SPECIAL'
        ? this.thresholds.specialStableMs
        : raw === 'HEAVY_PUNCH' || raw === 'UPPERCUT' || raw === 'DODGE'
          ? this.thresholds.motionStableMs
          : this.thresholds.stableMs;

    const stableEnough = nowMs - this.candidateSinceMs >= requiredStableMs;

    if (raw === 'IDLE') {
      if (this.lastIdleSinceMs === 0) this.lastIdleSinceMs = nowMs;
      if (nowMs - this.lastIdleSinceMs >= this.thresholds.releaseMs) {
        this.armed = true;
        this.heldAction = 'IDLE';
      }
      return baseOutput('IDLE', confidence, false, reason);
    }

    // Non-IDLE pose resets idle timer
    this.lastIdleSinceMs = 0;

    if (!stableEnough) {
      return baseOutput(this.heldAction === 'BLOCK' ? 'BLOCK' : 'IDLE', confidence, false, `Stabilizing ${raw}`);
    }

    // Continuous hold gesture: BLOCK
    if (raw === 'BLOCK') {
      this.heldAction = 'BLOCK';
      this.armed = true;
      return baseOutput('BLOCK', confidence, true, reason);
    }

    // Pulse attack gestures: emit once per armed gesture + cooldown gate
    if (!this.armed && raw === this.heldAction) {
      return baseOutput(raw, confidence, false, `${raw} held (open hand to rearm)`);
    }

    if (!this.cooldowns.canTrigger(raw, nowMs)) {
      return baseOutput(raw, confidence, false, `${raw} cooling down`);
    }

    this.cooldowns.record(raw, nowMs);
    this.heldAction = raw;
    this.armed = false;
    return baseOutput(raw, confidence, true, reason);
  }
}
