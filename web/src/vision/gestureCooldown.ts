import type { Action } from '../types/game';

export interface CooldownConfig {
  globalMs: number;
  byAction: Record<Exclude<Action, 'IDLE' | 'BLOCK'>, number>;
}

export const DEFAULT_COOLDOWNS: CooldownConfig = {
  globalMs: 180,
  byAction: {
    PUNCH: 450,
    HEAVY_PUNCH: 900,
    UPPERCUT: 750,
    DODGE: 800,
    SPECIAL: 2500,
  },
};

/**
 * Enforces per-action and global cooldowns so a single sustained gesture
 * cannot spam repeated attacks over the network.
 */
export class GestureCooldownGate {
  private lastGlobalMs = -Infinity;
  private lastByAction = new Map<Action, number>();
  private readonly config: CooldownConfig;

  constructor(config: CooldownConfig = DEFAULT_COOLDOWNS) {
    this.config = config;
  }

  canTrigger(action: Action, nowMs: number): boolean {
    if (action === 'IDLE' || action === 'BLOCK') return true;
    if (nowMs - this.lastGlobalMs < this.config.globalMs) return false;
    const prev = this.lastByAction.get(action) ?? -Infinity;
    const needed = this.config.byAction[action];
    return nowMs - prev >= needed;
  }

  record(action: Action, nowMs: number): void {
    if (action === 'IDLE' || action === 'BLOCK') return;
    this.lastGlobalMs = nowMs;
    this.lastByAction.set(action, nowMs);
  }

  remainingMs(action: Action, nowMs: number): number {
    if (action === 'IDLE' || action === 'BLOCK') return 0;
    const globalRem = Math.max(0, this.config.globalMs - (nowMs - this.lastGlobalMs));
    const prev = this.lastByAction.get(action) ?? -Infinity;
    const actionRem = Math.max(0, this.config.byAction[action] - (nowMs - prev));
    return Math.ceil(Math.max(globalRem, actionRem));
  }

  reset(): void {
    this.lastGlobalMs = -Infinity;
    this.lastByAction.clear();
  }
}
