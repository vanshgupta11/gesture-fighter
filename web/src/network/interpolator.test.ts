import { describe, expect, it } from 'vitest';
import type { MatchSnapshot } from '../types/game';
import { StateInterpolator } from './interpolator';

function snap(tick: number, x0: number, x1: number, round = 1): MatchSnapshot {
  return {
    match_id: 'ABC234',
    status: 'ACTIVE',
    round_number: round,
    tick,
    time_ms: tick * 50,
    round_started_ms: 0,
    winner: null,
    reason: '',
    remaining_ms: 89000,
    rules: {
      max_hp: 100,
      max_energy: 100,
      world_width: 1280,
      floor_y: 585,
      fighter_width: 76,
      fighter_height: 164,
    },
    fighters: [
      {
        slot: 0,
        name: 'Alice',
        x: x0,
        hp: 100,
        energy: 50,
        facing: 1,
        action: 'IDLE',
        action_started_ms: 0,
        action_until_ms: 0,
        dodge_until_ms: 0,
        block_until_ms: 0,
        hit_until_ms: 0,
        move: 0,
        connected: true,
        ready: false,
        wins: 0,
      },
      {
        slot: 1,
        name: 'Bob',
        x: x1,
        hp: 90,
        energy: 50,
        facing: -1,
        action: 'IDLE',
        action_started_ms: 0,
        action_until_ms: 0,
        dodge_until_ms: 0,
        block_until_ms: 0,
        hit_until_ms: 0,
        move: 0,
        connected: true,
        ready: false,
        wins: 0,
      },
    ],
  };
}

describe('StateInterpolator', () => {
  it('interpolates fighter X positions smoothly between snapshots', () => {
    const interp = new StateInterpolator(50);
    interp.push(snap(1, 400, 800), 100);
    interp.push(snap(2, 500, 700), 200);

    const mid = interp.sample(200); // targetTime = 150ms (midpoint)
    expect(mid?.fighters[0].x).toBeCloseTo(450, 1);
    expect(mid?.fighters[1].x).toBeCloseTo(750, 1);
    // Authoritative HP stays exact from latest snapshot
    expect(mid?.fighters[1].hp).toBe(90);
  });

  it('drops out-of-order stale snapshots', () => {
    const interp = new StateInterpolator(50);
    interp.push(snap(5, 500, 700), 200);
    interp.push(snap(3, 100, 900), 250);
    expect(interp.getLatest()?.tick).toBe(5);
    expect(interp.getLatest()?.fighters[0].x).toBe(500);
  });
});
