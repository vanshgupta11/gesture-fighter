import type { FighterSnapshot, MatchSnapshot } from '../types/game';
import { computeFighterPose } from './animationState';

interface HitSpark {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  color: string;
}

/**
 * Modular HTML5 Canvas 2D fighting game renderer.
 * Draws the neon arcade arena, fighters, attack effects, particles, and hit sparks.
 * World coordinates always follow the server snapshot's 1280x720 coordinate system.
 */
export class ArenaRenderer {
  private sparks: HitSpark[] = [];
  private prevHp: [number, number] = [100, 100];
  private shakeStrength = 0;

  render(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    snapshot: MatchSnapshot,
    localSlot: number | null,
    nowMs: number,
  ): void {
    const worldW = snapshot.rules.world_width || 1280;
    const worldH = 720;
    const floorY = snapshot.rules.floor_y || 585;

    // Detect fresh damage to spawn hit sparks + brief screen shake.
    for (let i = 0; i < 2; i++) {
      const f = snapshot.fighters[i];
      if (f.hp < this.prevHp[i]) {
        const lost = this.prevHp[i] - f.hp;
        this.spawnSparks(f.x, floorY - 95, i === 0 ? '#22d3ee' : '#e879f9', lost >= 20 ? 22 : 12);
        this.shakeStrength = Math.min(14, this.shakeStrength + (lost >= 20 ? 10 : 5));
      }
      this.prevHp[i] = f.hp;
    }

    ctx.save();
    ctx.clearRect(0, 0, width, height);

    // Compute uniform scale to fit entire 1280x720 stage cleanly.
    const scale = Math.min(width / worldW, height / worldH);
    const offsetX = (width - worldW * scale) * 0.5;
    const offsetY = (height - worldH * scale) * 0.5;

    // Fill outer letterbox space.
    ctx.fillStyle = '#060812';
    ctx.fillRect(0, 0, width, height);

    // Apply micro screen shake on hit.
    const shakeX = this.shakeStrength > 0.2 ? (Math.random() - 0.5) * this.shakeStrength : 0;
    const shakeY = this.shakeStrength > 0.2 ? (Math.random() - 0.5) * this.shakeStrength : 0;
    this.shakeStrength *= 0.86;

    ctx.translate(offsetX + shakeX * scale, offsetY + shakeY * scale);
    ctx.scale(scale, scale);

    this.drawBackdrop(ctx, worldW, worldH, floorY, nowMs);

    // Draw fighters (opponent first if overlapping so local fighter stays legible).
    const order = localSlot === 1 ? [0, 1] : [1, 0];
    for (const slot of order) {
      const fighter = snapshot.fighters[slot];
      this.drawFighter(ctx, fighter, snapshot.time_ms, floorY, slot === localSlot);
    }

    this.updateAndDrawSparks(ctx);
    ctx.restore();
  }

  private drawBackdrop(
    ctx: CanvasRenderingContext2D,
    w: number,
    h: number,
    floorY: number,
    nowMs: number,
  ): void {
    // Deep arcade sky gradient
    const sky = ctx.createLinearGradient(0, 0, 0, floorY);
    sky.addColorStop(0, '#070a1b');
    sky.addColorStop(0.55, '#111638');
    sky.addColorStop(1, '#1e1038');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, floorY);

    // Synthwave neon sun / ring on horizon
    const pulse = 1 + Math.sin(nowMs * 0.002) * 0.025;
    const sunGrad = ctx.createRadialGradient(w * 0.5, floorY - 120, 15, w * 0.5, floorY - 120, 210 * pulse);
    sunGrad.addColorStop(0, 'rgba(232, 121, 249, 0.35)');
    sunGrad.addColorStop(0.5, 'rgba(34, 211, 238, 0.16)');
    sunGrad.addColorStop(1, 'rgba(7, 10, 27, 0)');
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.arc(w * 0.5, floorY - 120, 210 * pulse, 0, Math.PI * 2);
    ctx.fill();

    // Distant skyline silhouettes
    ctx.fillStyle = 'rgba(10, 14, 34, 0.9)';
    const towers = [
      [0, 120, 200], [110, 90, 260], [210, 130, 180], [360, 75, 220],
      [920, 85, 230], [1020, 115, 190], [1140, 140, 280],
    ];
    for (const [tx, tw, th] of towers) {
      ctx.fillRect(tx, floorY - th, tw, th);
    }

    // Perspective arena floor
    const floorGrad = ctx.createLinearGradient(0, floorY, 0, h);
    floorGrad.addColorStop(0, '#161b3d');
    floorGrad.addColorStop(1, '#090b18');
    ctx.fillStyle = floorGrad;
    ctx.fillRect(0, floorY, w, h - floorY);

    // Horizon neon rail
    ctx.strokeStyle = '#22d3ee';
    ctx.lineWidth = 3;
    ctx.shadowColor = '#22d3ee';
    ctx.shadowBlur = 14;
    ctx.beginPath();
    ctx.moveTo(0, floorY);
    ctx.lineTo(w, floorY);
    ctx.stroke();
    ctx.shadowBlur = 0;

    // Perspective grid lines on floor
    ctx.strokeStyle = 'rgba(34, 211, 238, 0.16)';
    ctx.lineWidth = 1.5;
    for (let i = -6; i <= 6; i++) {
      ctx.beginPath();
      ctx.moveTo(w * 0.5 + i * 95, floorY);
      ctx.lineTo(w * 0.5 + i * 210, h);
      ctx.stroke();
    }
    for (let r = 1; r <= 4; r++) {
      const y = floorY + (r * r) * 8.5;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
  }

  private drawFighter(
    ctx: CanvasRenderingContext2D,
    fighter: FighterSnapshot,
    matchTimeMs: number,
    floorY: number,
    isLocal: boolean,
  ): void {
    const pose = computeFighterPose(fighter, matchTimeMs);
    const primary = fighter.slot === 0 ? '#22d3ee' : '#e879f9';
    const secondary = fighter.slot === 0 ? '#0ea5e9' : '#c026d3';
    const accent = pose.hitFlash ? '#ffffff' : primary;

    ctx.save();
    ctx.translate(fighter.x, floorY);

    // Ground shadow
    ctx.fillStyle = 'rgba(0,0,0,0.45)';
    ctx.beginPath();
    ctx.ellipse(0, 4, 46, 12, 0, 0, Math.PI * 2);
    ctx.fill();

    // Subtle local-player ring indicator
    if (isLocal) {
      ctx.strokeStyle = 'rgba(250, 204, 21, 0.65)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(0, 4, 52, 15, 0, 0, Math.PI * 2);
      ctx.stroke();
    }

    ctx.scale(fighter.facing, 1);

    // Dodge afterimage
    if (pose.dodging) {
      ctx.globalAlpha = 0.28;
      ctx.fillStyle = primary;
      ctx.fillRect(-44, -146, 36, 120);
      ctx.globalAlpha = 0.82;
    }

    // Special attack energy aura
    if (pose.specialAura > 0.05) {
      const aura = ctx.createRadialGradient(20, -90, 12, 20, -90, 115);
      aura.addColorStop(0, `rgba(250, 204, 21, ${0.45 * pose.specialAura})`);
      aura.addColorStop(0.6, `rgba(232, 121, 249, ${0.28 * pose.specialAura})`);
      aura.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = aura;
      ctx.beginPath();
      ctx.arc(20, -90, 115, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.translate(0, -82);
    ctx.rotate(pose.lean);
    ctx.translate(0, 82);

    // Idle bounce
    const idleBob = fighter.action === 'IDLE' ? Math.sin(matchTimeMs * 0.008 + fighter.slot) * 3.5 : 0;

    // Legs
    ctx.strokeStyle = pose.hitFlash ? '#ffffff' : '#e2e8f0';
    ctx.lineWidth = 14;
    ctx.lineCap = 'round';
    const walkSwing = fighter.move !== 0 && fighter.action === 'IDLE' ? Math.sin(matchTimeMs * 0.018) * 18 : 0;
    ctx.beginPath();
    ctx.moveTo(-10, -58 + idleBob);
    ctx.lineTo(-22 - walkSwing, -6);
    ctx.moveTo(10, -58 + idleBob);
    ctx.lineTo(22 + walkSwing, -6);
    ctx.stroke();

    // Torso (stylized cyber-fighter armor)
    ctx.fillStyle = pose.hitFlash ? '#ffffff' : '#0f172a';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.roundRect(-24, -124 + idleBob, 48, 70, 12);
    ctx.fill();
    ctx.stroke();

    // Chest core glow
    ctx.fillStyle = secondary;
    ctx.shadowColor = primary;
    ctx.shadowBlur = 12;
    ctx.beginPath();
    ctx.arc(4, -95 + idleBob, 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;

    // Head & visor
    ctx.fillStyle = pose.hitFlash ? '#ffffff' : '#1e293b';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(0, -148 + idleBob, 21, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Glowing visor eye
    ctx.fillStyle = primary;
    ctx.fillRect(4, -154 + idleBob, 16, 7);

    // Fighting arm + attack arc
    const fistX = 28 + pose.armExtend * 78;
    const fistY = -98 + idleBob - pose.uppercutLift * 72;
    ctx.strokeStyle = accent;
    ctx.lineWidth = 11;
    ctx.beginPath();
    ctx.moveTo(14, -108 + idleBob);
    ctx.lineTo(fistX, fistY);
    ctx.stroke();

    // Glove
    ctx.fillStyle = fighter.action === 'HEAVY_PUNCH' || fighter.action === 'SPECIAL' ? '#facc15' : primary;
    ctx.shadowColor = ctx.fillStyle;
    ctx.shadowBlur = pose.armExtend > 0.2 ? 18 : 6;
    ctx.beginPath();
    ctx.arc(fistX, fistY, pose.armExtend > 0.9 ? 16 : 12, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;

    // Special beam wave
    if (fighter.action === 'SPECIAL' && pose.progress > 0.25) {
      const beamLen = 220 * Math.min(1, (pose.progress - 0.2) * 1.8);
      const beamGrad = ctx.createLinearGradient(fistX, fistY, fistX + beamLen, fistY);
      beamGrad.addColorStop(0, '#ffffff');
      beamGrad.addColorStop(0.35, '#facc15');
      beamGrad.addColorStop(1, 'rgba(232, 121, 249, 0)');
      ctx.fillStyle = beamGrad;
      ctx.fillRect(fistX, fistY - 22, beamLen, 44);
    }

    // Block energy shield
    if (pose.blocking) {
      ctx.strokeStyle = '#38bdf8';
      ctx.fillStyle = 'rgba(56, 189, 248, 0.22)';
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.roundRect(30, -144 + idleBob, 16, 108, 8);
      ctx.fill();
      ctx.stroke();
    }

    ctx.restore();
  }

  private spawnSparks(x: number, y: number, color: string, count: number): void {
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 2.5 + Math.random() * 8.5;
      this.sparks.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 2,
        life: 1,
        color: i % 3 === 0 ? '#ffffff' : color,
      });
    }
  }

  private updateAndDrawSparks(ctx: CanvasRenderingContext2D): void {
    const alive: HitSpark[] = [];
    for (const s of this.sparks) {
      s.x += s.vx;
      s.y += s.vy;
      s.vy += 0.35;
      s.life -= 0.06;
      if (s.life > 0) {
        ctx.globalAlpha = s.life;
        ctx.fillStyle = s.color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, 4 * s.life + 1, 0, Math.PI * 2);
        ctx.fill();
        alive.push(s);
      }
    }
    ctx.globalAlpha = 1;
    this.sparks = alive;
  }
}
