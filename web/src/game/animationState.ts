import type { Action, FighterSnapshot } from '../types/game';

export interface FighterPose {
  action: Action;
  progress: number; // 0..1 within current action
  armExtend: number; // 0..1 forward reach
  uppercutLift: number; // 0..1 upward lift
  lean: number; // radians
  hitFlash: boolean;
  blocking: boolean;
  dodging: boolean;
  specialAura: number; // 0..1
}

/**
 * Pure pose computation decoupled from Canvas rendering so custom sprite sheets
 * or skeletal rigs can consume the exact same animation parameters later.
 */
export function computeFighterPose(fighter: FighterSnapshot, matchTimeMs: number): FighterPose {
  const duration = Math.max(1, fighter.action_until_ms - fighter.action_started_ms);
  const rawProgress = Math.max(0, Math.min(1, (matchTimeMs - fighter.action_started_ms) / duration));
  const strikeCurve = Math.sin(rawProgress * Math.PI);

  let armExtend = 0;
  let uppercutLift = 0;
  let lean = 0;
  let specialAura = 0;

  switch (fighter.action) {
    case 'PUNCH':
      armExtend = strikeCurve * 0.9;
      lean = strikeCurve * 0.14;
      break;
    case 'HEAVY_PUNCH':
      armExtend = strikeCurve * 1.25;
      lean = strikeCurve * 0.28;
      break;
    case 'UPPERCUT':
      armExtend = strikeCurve * 0.7;
      uppercutLift = strikeCurve * 1.2;
      lean = -strikeCurve * 0.18;
      break;
    case 'DODGE':
      lean = -0.35;
      break;
    case 'BLOCK':
      lean = -0.1;
      break;
    case 'SPECIAL':
      armExtend = Math.min(1, rawProgress * 1.6);
      specialAura = strikeCurve;
      lean = strikeCurve * 0.22;
      break;
    default:
      break;
  }

  return {
    action: fighter.action,
    progress: rawProgress,
    armExtend,
    uppercutLift,
    lean,
    hitFlash: matchTimeMs < fighter.hit_until_ms,
    blocking: fighter.action === 'BLOCK' || matchTimeMs < fighter.block_until_ms,
    dodging: fighter.action === 'DODGE' || matchTimeMs < fighter.dodge_until_ms,
    specialAura,
  };
}
