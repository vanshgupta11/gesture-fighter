import type { MatchSnapshot } from '../types/game';

interface TimedSnapshot {
  receivedMs: number;
  snapshot: MatchSnapshot;
}

/**
 * Smoothly interpolates fighter X positions between authoritative 20 Hz server
 * snapshots without blocking or delaying discrete combat actions or HP updates.
 */
export class StateInterpolator {
  private buffer: TimedSnapshot[] = [];
  private readonly maxBuffer = 6;
  private readonly interpDelayMs: number;

  constructor(interpDelayMs = 65) {
    this.interpDelayMs = interpDelayMs;
  }

  push(snapshot: MatchSnapshot, receivedMs = performance.now()): void {
    const last = this.buffer[this.buffer.length - 1];
    if (last) {
      if (last.snapshot.match_id !== snapshot.match_id) {
        this.buffer = [];
      } else if (
        snapshot.round_number < last.snapshot.round_number ||
        (snapshot.round_number === last.snapshot.round_number && snapshot.tick < last.snapshot.tick)
      ) {
        return; // Drop out-of-order stale snapshot
      }
    }
    this.buffer.push({ receivedMs, snapshot });
    if (this.buffer.length > this.maxBuffer) {
      this.buffer.shift();
    }
  }

  getLatest(): MatchSnapshot | null {
    return this.buffer.length > 0 ? this.buffer[this.buffer.length - 1].snapshot : null;
  }

  sample(nowMs = performance.now()): MatchSnapshot | null {
    if (this.buffer.length === 0) return null;
    if (this.buffer.length === 1) return this.buffer[0].snapshot;

    const targetTime = nowMs - this.interpDelayMs;
    const latest = this.buffer[this.buffer.length - 1];

    // If behind buffer or at the tip, return latest discrete state
    if (targetTime >= latest.receivedMs) return latest.snapshot;

    let before = this.buffer[0];
    let after = latest;
    for (let i = 0; i < this.buffer.length - 1; i++) {
      if (this.buffer[i].receivedMs <= targetTime && this.buffer[i + 1].receivedMs >= targetTime) {
        before = this.buffer[i];
        after = this.buffer[i + 1];
        break;
      }
    }

    const span = Math.max(1, after.receivedMs - before.receivedMs);
    const alpha = Math.max(0, Math.min(1, (targetTime - before.receivedMs) / span));

    // Only interpolate positions inside the same round; keep HP/energy/actions authoritative.
    if (before.snapshot.round_number !== after.snapshot.round_number) {
      return after.snapshot;
    }

    const f0 = after.snapshot.fighters[0];
    const f1 = after.snapshot.fighters[1];
    return {
      ...after.snapshot,
      fighters: [
        { ...f0, x: before.snapshot.fighters[0].x + (f0.x - before.snapshot.fighters[0].x) * alpha },
        { ...f1, x: before.snapshot.fighters[1].x + (f1.x - before.snapshot.fighters[1].x) * alpha },
      ],
    };
  }

  clear(): void {
    this.buffer = [];
  }
}
