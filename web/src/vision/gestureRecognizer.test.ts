import { describe, expect, it } from 'vitest';
import type { NormalizedLandmark, TrackedHand } from '../types/game';
import {
  GestureRecognizer,
  isClosedFist,
  isOpenPalm,
} from './gestureRecognizer';

function makeHand(
  handedness: 'Left' | 'Right',
  options: { fist?: boolean; cx?: number; cy?: number; z?: number; scale?: number } = {},
): TrackedHand {
  const { fist = false, cx = 0.5, cy = 0.55, z = 0, scale = 1 } = options;
  const lm: NormalizedLandmark[] = Array.from({ length: 21 }, () => ({ x: cx, y: cy, z }));

  // Wrist & MCP knuckles
  lm[0] = { x: cx, y: cy + 0.12 * scale, z };
  lm[5] = { x: cx - 0.05 * scale, y: cy - 0.02 * scale, z };
  lm[9] = { x: cx, y: cy - 0.03 * scale, z };
  lm[13] = { x: cx + 0.04 * scale, y: cy - 0.02 * scale, z };
  lm[17] = { x: cx + 0.08 * scale, y: cy, z };

  // Thumb
  lm[4] = fist
    ? { x: cx - 0.04 * scale, y: cy, z }
    : { x: cx - 0.16 * scale, y: cy - 0.02 * scale, z };

  // Finger PIP & TIP pairs
  const fingerX = [-0.05, 0, 0.04, 0.08];
  const pips = [6, 10, 14, 18];
  const tips = [8, 12, 16, 20];
  for (let i = 0; i < 4; i++) {
    const fx = cx + fingerX[i] * scale;
    lm[pips[i]] = { x: fx, y: cy - 0.07 * scale, z };
    lm[tips[i]] = fist
      ? { x: fx, y: cy + 0.02 * scale, z } // curled close to wrist
      : { x: fx, y: cy - 0.17 * scale, z }; // extended far from wrist
  }

  return { handedness, score: 0.95, landmarks: lm };
}

describe('GestureRecognizer', () => {
  it('classifies closed fist vs open palm correctly', () => {
    const fist = makeHand('Right', { fist: true });
    const palm = makeHand('Left', { fist: false });
    expect(isClosedFist(fist.landmarks)).toBe(true);
    expect(isOpenPalm(fist.landmarks)).toBe(false);
    expect(isOpenPalm(palm.landmarks)).toBe(true);
    expect(isClosedFist(palm.landmarks)).toBe(false);
  });

  it('emits PUNCH once and enforces cooldown / rearm', () => {
    const rec = new GestureRecognizer();
    const fist = [makeHand('Right', { fist: true })];

    // Before dwell stabilizes
    expect(rec.process(fist, 0).emitted).toBe(false);
    // Stabilized -> emitted
    const hit = rec.process(fist, 120);
    expect(hit.action).toBe('PUNCH');
    expect(hit.emitted).toBe(true);

    // Held fist must NOT spam another punch
    const held = rec.process(fist, 220);
    expect(held.emitted).toBe(false);

    // Still inside 450ms punch cooldown even after release
    rec.process([], 380);
    const tooSoon = rec.process(fist, 480);
    expect(tooSoon.emitted).toBe(false);

    // After release + cooldown expires -> can punch again
    rec.process([], 520);
    rec.process([], 700);
    rec.process(fist, 750);
    const second = rec.process(fist, 860);
    expect(second.action).toBe('PUNCH');
    expect(second.emitted).toBe(true);
  });

  it('detects BLOCK continuously while open palm is held', () => {
    const rec = new GestureRecognizer();
    const palm = [makeHand('Left', { fist: false })];
    rec.process(palm, 0);
    const out = rec.process(palm, 120);
    expect(out.action).toBe('BLOCK');
    expect(out.emitted).toBe(true);
    const held = rec.process(palm, 250);
    expect(held.action).toBe('BLOCK');
    expect(held.emitted).toBe(true);
  });

  it('detects SPECIAL when both hands are raised', () => {
    const rec = new GestureRecognizer();
    const bothRaised = [
      makeHand('Left', { cx: 0.3, cy: 0.25 }),
      makeHand('Right', { cx: 0.7, cy: 0.25 }),
    ];
    rec.process(bothRaised, 0);
    const out = rec.process(bothRaised, 200);
    expect(out.action).toBe('SPECIAL');
    expect(out.emitted).toBe(true);
  });

  it('detects HEAVY_PUNCH on rapid calibrated forward motion with fist', () => {
    const rec = new GestureRecognizer();
    rec.calibrate([makeHand('Right', { fist: true, scale: 1.0, z: 0 })], 0);
    rec.process([makeHand('Right', { fist: true, scale: 1.0, z: 0 })], 10);
    rec.process([makeHand('Right', { fist: true, scale: 1.25, z: -0.09 })], 70);
    const out = rec.process([makeHand('Right', { fist: true, scale: 1.4, z: -0.14 })], 130);
    expect(out.action).toBe('HEAVY_PUNCH');
    expect(out.emitted).toBe(true);
  });

  it('detects UPPERCUT on rapid upward fist swing', () => {
    const rec = new GestureRecognizer();
    rec.process([makeHand('Right', { fist: true, cy: 0.75 })], 0);
    rec.process([makeHand('Right', { fist: true, cy: 0.52 })], 60);
    const out = rec.process([makeHand('Right', { fist: true, cy: 0.36 })], 120);
    expect(out.action).toBe('UPPERCUT');
    expect(out.emitted).toBe(true);
  });

  it('detects DODGE on rapid sideways hand sweep', () => {
    const rec = new GestureRecognizer();
    rec.process([makeHand('Left', { fist: false, cx: 0.25 })], 0);
    rec.process([makeHand('Left', { fist: false, cx: 0.45 })], 60);
    const out = rec.process([makeHand('Left', { fist: false, cx: 0.65 })], 120);
    expect(out.action).toBe('DODGE');
    expect(out.emitted).toBe(true);
  });
});
