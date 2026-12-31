import { Keyboard, LogOut, Wifi } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { ArenaRenderer } from '../game/renderer';
import type { StateInterpolator } from '../network/interpolator';
import type {
  Action,
  ConnectionState,
  GestureOutput,
  InputMode,
  MatchSnapshot,
  SessionInfo,
} from '../types/game';
import {
  BrowserHandTracker,
  drawHandSkeleton,
  startWebcamStream,
} from '../vision/handTracker';
import type { GestureRecognizer } from '../vision/gestureRecognizer';

interface ArenaPageProps {
  interpolator: StateInterpolator;
  snapshot: MatchSnapshot | null;
  session: SessionInfo | null;
  connectionState: ConnectionState;
  latencyMs: number | null;
  inputMode: InputMode;
  recognizer: GestureRecognizer;
  onSendAction: (action: Action, move: -1 | 0 | 1) => void;
  onLeave: () => void;
}

export function ArenaPage({
  interpolator,
  snapshot,
  session,
  connectionState,
  latencyMs,
  inputMode,
  recognizer,
  onSendAction,
  onLeave,
}: ArenaPageProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef(new ArenaRenderer());
  const keysRef = useRef<Set<string>>(new Set());
  const pendingActionRef = useRef<Action | null>(null);

  const [gestureHud, setGestureHud] = useState<GestureOutput | null>(null);

  // Keyboard listener (always available as fallback + movement control).
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      keysRef.current.add(k);
      if (k === 'f') pendingActionRef.current = 'PUNCH';
      else if (k === 'g') pendingActionRef.current = 'HEAVY_PUNCH';
      else if (k === 'h') pendingActionRef.current = 'UPPERCUT';
      else if (k === 'j') pendingActionRef.current = 'DODGE';
      else if (k === 'k') pendingActionRef.current = 'SPECIAL';
    };
    const up = (e: KeyboardEvent) => {
      keysRef.current.delete(e.key.toLowerCase());
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
    };
  }, []);

  // Optional local webcam MediaPipe loop running independently of rendering/network.
  useEffect(() => {
    if (inputMode !== 'GESTURE') return;
    let cancelled = false;
    let stream: MediaStream | null = null;
    let tracker: BrowserHandTracker | null = null;
    let timer = 0;

    const startVision = async () => {
      try {
        stream = await startWebcamStream();
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        tracker = new BrowserHandTracker();
        await tracker.init();
        if (cancelled) {
          tracker.dispose();
          return;
        }
        recognizer.reset();

        // Throttle vision inference (~20 Hz) so it never stalls the 60 fps canvas loop.
        const tick = () => {
          if (cancelled || !videoRef.current || !tracker) return;
          const now = performance.now();
          const hands = tracker.detect(videoRef.current, now);
          if (hands !== null) {
            const canvas = overlayRef.current;
            if (canvas) {
              const ctx = canvas.getContext('2d');
              if (ctx) drawHandSkeleton(ctx, hands, canvas.width, canvas.height, true);
            }
            const res = recognizer.process(hands, now);
            setGestureHud(res);
            if (res.emitted && res.action !== 'IDLE') {
              pendingActionRef.current = res.action;
            }
          }
          timer = window.setTimeout(tick, 45);
        };
        tick();
      } catch {
        // Silently degrade to keyboard input if webcam fails during match.
      }
    };

    void startVision();

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      tracker?.dispose();
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [inputMode, recognizer]);

  // Fixed-cadence input transmitter (~20 Hz) independent from render loop.
  useEffect(() => {
    const interval = window.setInterval(() => {
      const keys = keysRef.current;
      const move: -1 | 0 | 1 =
        (keys.has('d') || keys.has('arrowright') ? 1 : 0) -
        (keys.has('a') || keys.has('arrowleft') ? 1 : 0) as -1 | 0 | 1;
      const queued = pendingActionRef.current;
      pendingActionRef.current = null;
      const blockHeld = keys.has('s') || keys.has('arrowdown');
      const action: Action = queued ?? (blockHeld ? 'BLOCK' : 'IDLE');
      onSendAction(action, move);
    }, 55);
    return () => window.clearInterval(interval);
  }, [onSendAction]);

  // 60 fps Canvas render loop driven by requestAnimationFrame.
  useEffect(() => {
    let rafId = 0;
    const renderFrame = (nowMs: number) => {
      const canvas = canvasRef.current;
      const state = interpolator.sample(nowMs);
      if (canvas && state) {
        const rect = canvas.getBoundingClientRect();
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = Math.max(1, Math.floor(rect.width * dpr));
        const h = Math.max(1, Math.floor(rect.height * dpr));
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
        }
        const ctx = canvas.getContext('2d');
        if (ctx) {
          rendererRef.current.render(ctx, w, h, state, session?.slot ?? null, nowMs);
        }
      }
      rafId = requestAnimationFrame(renderFrame);
    };
    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, [interpolator, session?.slot]);

  const f0 = snapshot?.fighters[0];
  const f1 = snapshot?.fighters[1];
  const maxHp = snapshot?.rules.max_hp ?? 100;
  const maxEnergy = snapshot?.rules.max_energy ?? 100;
  const remainingSec = snapshot ? Math.ceil(snapshot.remaining_ms / 1000) : 90;

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#060812] select-none">
      {/* Full-screen HTML5 Canvas */}
      <canvas ref={canvasRef} className="w-full h-full block" />

      {/* Top HUD Overlay */}
      <div className="absolute top-0 inset-x-0 p-4 sm:p-6 pointer-events-none flex items-start justify-between gap-4">
        {/* Player 1 Bar */}
        <div className="flex-1 max-w-md flex flex-col gap-1.5">
          <div className="flex items-center justify-between text-xs sm:text-sm font-bold">
            <span className="font-display tracking-wide text-cyan-300 truncate">
              {f0?.name ?? 'Player 1'} {session?.slot === 0 ? '(YOU)' : ''}
            </span>
            <span className="font-mono text-slate-200">{f0?.hp ?? 100} HP</span>
          </div>
          <div className="h-4 sm:h-5 w-full rounded-full bg-slate-900/90 border border-cyan-400/40 overflow-hidden p-0.5">
            <div
              className="h-full rounded-full bg-gradient-to-r from-cyan-500 to-sky-300 transition-all duration-100"
              style={{ width: `${Math.max(0, Math.min(100, ((f0?.hp ?? 100) / maxHp) * 100))}%` }}
            />
          </div>
          <div className="h-2 w-4/5 rounded-full bg-slate-900/80 overflow-hidden">
            <div
              className="h-full bg-amber-400 transition-all duration-100"
              style={{
                width: `${Math.max(0, Math.min(100, ((f0?.energy ?? 0) / maxEnergy) * 100))}%`,
              }}
            />
          </div>
        </div>

        {/* Center Timer */}
        <div className="flex flex-col items-center px-4 py-2 rounded-2xl bg-slate-950/85 border border-slate-700/80 min-w-[78px]">
          <span className="text-[10px] uppercase tracking-widest text-slate-400 font-semibold">
            R{snapshot?.round_number ?? 1}
          </span>
          <span className="font-display text-2xl sm:text-3xl font-black text-white">
            {remainingSec}
          </span>
        </div>

        {/* Player 2 Bar */}
        <div className="flex-1 max-w-md flex flex-col gap-1.5 items-end">
          <div className="flex items-center justify-between w-full text-xs sm:text-sm font-bold">
            <span className="font-mono text-slate-200">{f1?.hp ?? 100} HP</span>
            <span className="font-display tracking-wide text-fuchsia-300 truncate">
              {session?.slot === 1 ? '(YOU) ' : ''}
              {f1?.name ?? 'Player 2'}
            </span>
          </div>
          <div className="h-4 sm:h-5 w-full rounded-full bg-slate-900/90 border border-fuchsia-400/40 overflow-hidden p-0.5 flex justify-end">
            <div
              className="h-full rounded-full bg-gradient-to-l from-fuchsia-500 to-pink-300 transition-all duration-100"
              style={{ width: `${Math.max(0, Math.min(100, ((f1?.hp ?? 100) / maxHp) * 100))}%` }}
            />
          </div>
          <div className="h-2 w-4/5 rounded-full bg-slate-900/80 overflow-hidden flex justify-end">
            <div
              className="h-full bg-amber-400 transition-all duration-100"
              style={{
                width: `${Math.max(0, Math.min(100, ((f1?.energy ?? 0) / maxEnergy) * 100))}%`,
              }}
            />
          </div>
        </div>
      </div>

      {/* Paused / Reconnect Overlay */}
      {snapshot?.status === 'PAUSED' && (
        <div className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm flex flex-col items-center justify-center gap-2 pointer-events-none">
          <div className="font-display text-3xl font-black text-amber-300">MATCH PAUSED</div>
          <p className="text-slate-300 text-sm">Waiting for opponent to reconnect…</p>
        </div>
      )}

      {/* Corner Mini-Cam Preview (Gesture mode) */}
      {inputMode === 'GESTURE' && (
        <div className="absolute bottom-4 left-4 w-40 sm:w-48 rounded-xl overflow-hidden border border-cyan-400/40 bg-slate-950/80 shadow-lg">
          <div className="relative aspect-video">
            <video ref={videoRef} playsInline muted className="w-full h-full object-cover scale-x-[-1]" />
            <canvas ref={overlayRef} width={240} height={135} className="absolute inset-0 w-full h-full" />
          </div>
          <div className="px-2 py-1 text-[11px] font-bold flex items-center justify-between text-cyan-300">
            <span>{gestureHud?.action ?? 'IDLE'}</span>
            <span className="text-slate-400">
              {gestureHud?.handsDetected ? `${gestureHud.handsDetected}H` : 'NO HAND'}
            </span>
          </div>
        </div>
      )}

      {/* Bottom Right Status & Exit */}
      <div className="absolute bottom-4 right-4 flex items-center gap-2">
        <div className="px-3 py-1.5 rounded-lg bg-slate-950/80 border border-slate-700 text-xs text-slate-300 flex items-center gap-2">
          <Wifi
            className={`w-3.5 h-3.5 ${
              connectionState === 'connected' ? 'text-emerald-400' : 'text-amber-400'
            }`}
          />
          {latencyMs !== null ? `${latencyMs} ms` : connectionState}
        </div>
        <div className="hidden sm:flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-950/80 border border-slate-700 text-[11px] text-slate-400">
          <Keyboard className="w-3.5 h-3.5" /> A/D S F/G/H/J/K
        </div>
        <button
          onClick={onLeave}
          className="px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/40 text-rose-200 text-xs font-bold flex items-center gap-1.5 cursor-pointer"
        >
          <LogOut className="w-3.5 h-3.5" /> Leave
        </button>
      </div>
    </div>
  );
}
