import { ArrowLeft, Camera, CheckCircle2, Keyboard, RefreshCw, Sliders } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { GestureOutput, InputMode, TrackedHand } from '../types/game';
import {
  BrowserHandTracker,
  drawHandSkeleton,
  startWebcamStream,
} from '../vision/handTracker';
import {
  DEFAULT_THRESHOLDS,
  type GestureRecognizer,
} from '../vision/gestureRecognizer';

interface CameraSetupPageProps {
  recognizer: GestureRecognizer;
  onContinue: (mode: InputMode) => void;
  onBack: () => void;
}

export function CameraSetupPage({ recognizer, onContinue, onBack }: CameraSetupPageProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const trackerRef = useRef<BrowserHandTracker | null>(null);
  const latestHandsRef = useRef<TrackedHand[]>([]);

  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [errorMsg, setErrorMsg] = useState('');
  const [confidenceThreshold, setConfidenceThreshold] = useState(
    recognizer.getThresholds().confidence ?? DEFAULT_THRESHOLDS.confidence,
  );
  const [calibrated, setCalibrated] = useState(Boolean(recognizer.getCalibration()));
  const [output, setOutput] = useState<GestureOutput>({
    action: 'IDLE',
    confidence: 0,
    emitted: false,
    reason: 'Initializing camera...',
    handsDetected: 0,
    leftDetected: false,
    rightDetected: false,
    palmSize: 0,
    velocityX: 0,
    velocityY: 0,
    velocityForward: 0,
    cooldownRemainingMs: 0,
  });

  useEffect(() => {
    let cancelled = false;
    let rafId = 0;

    const boot = async () => {
      try {
        setStatus('loading');
        setErrorMsg('');
        const stream = await startWebcamStream();
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        const tracker = new BrowserHandTracker();
        await tracker.init();
        if (cancelled) {
          tracker.dispose();
          return;
        }
        trackerRef.current = tracker;
        setStatus('ready');

        const loop = (now: number) => {
          if (cancelled) return;
          const video = videoRef.current;
          const canvas = overlayRef.current;
          if (video && canvas && trackerRef.current) {
            const hands = trackerRef.current.detect(video, now);
            if (hands !== null) {
              latestHandsRef.current = hands;
              const ctx = canvas.getContext('2d');
              if (ctx) {
                drawHandSkeleton(ctx, hands, canvas.width, canvas.height, true);
              }
              setOutput(recognizer.process(hands, now));
            }
          }
          rafId = requestAnimationFrame(loop);
        };
        rafId = requestAnimationFrame(loop);
      } catch (err) {
        if (!cancelled) {
          setStatus('error');
          setErrorMsg(
            err instanceof Error
              ? err.message
              : 'Could not access webcam or load MediaPipe model.',
          );
        }
      }
    };

    void boot();

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      trackerRef.current?.dispose();
      trackerRef.current = null;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    };
  }, [recognizer]);

  const handleCalibrate = () => {
    const profile = recognizer.calibrate(latestHandsRef.current, performance.now());
    if (profile) {
      setCalibrated(true);
    }
  };

  const handleThresholdChange = (val: number) => {
    setConfidenceThreshold(val);
    recognizer.updateThresholds({ confidence: val });
  };

  return (
    <div className="min-h-screen arcade-grid p-6 flex flex-col max-w-6xl mx-auto gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <button
          onClick={onBack}
          className="flex items-center gap-2 text-slate-300 hover:text-cyan-300 text-sm font-semibold cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" /> Back Home
        </button>
        <h1 className="font-display text-2xl font-bold tracking-wider">
          CAMERA <span className="text-cyan-400 neon-cyan">CALIBRATION</span>
        </h1>
        <div className="text-xs text-slate-400 uppercase tracking-wider">
          Frames processed 100% locally
        </div>
      </div>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Live Preview + Landmark Overlay */}
        <div className="lg:col-span-8 relative rounded-2xl overflow-hidden bg-slate-950 border border-cyan-400/30 aspect-video flex items-center justify-center neon-box-cyan">
          <video
            ref={videoRef}
            playsInline
            muted
            className="w-full h-full object-cover scale-x-[-1]"
          />
          <canvas
            ref={overlayRef}
            width={640}
            height={360}
            className="absolute inset-0 w-full h-full pointer-events-none"
          />

          {status === 'loading' && (
            <div className="absolute inset-0 bg-slate-950/85 flex flex-col items-center justify-center gap-3">
              <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin" />
              <p className="text-sm text-cyan-200 font-semibold">
                Starting webcam &amp; loading MediaPipe Hand Landmarker…
              </p>
            </div>
          )}

          {status === 'error' && (
            <div className="absolute inset-0 bg-slate-950/90 flex flex-col items-center justify-center gap-4 p-6 text-center">
              <Camera className="w-10 h-10 text-rose-400" />
              <p className="text-rose-300 font-semibold max-w-md">{errorMsg}</p>
              <button
                onClick={() => onContinue('KEYBOARD')}
                className="px-5 py-2.5 rounded-xl bg-amber-400 text-slate-950 font-bold cursor-pointer flex items-center gap-2"
              >
                <Keyboard className="w-4 h-4" /> Continue with Keyboard
              </button>
            </div>
          )}

          {status === 'ready' && (
            <div className="absolute top-3 left-3 flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-950/80 border border-slate-700 text-xs font-semibold">
              <span
                className={`w-2.5 h-2.5 rounded-full ${
                  output.handsDetected > 0 ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'
                }`}
              />
              {output.handsDetected > 0
                ? `${output.handsDetected} Hand${output.handsDetected > 1 ? 's' : ''} Tracked`
                : 'Show your hands to the camera'}
            </div>
          )}
        </div>

        {/* Status & Calibration Controls */}
        <div className="lg:col-span-4 rounded-2xl bg-slate-900/85 border border-slate-700/70 p-5 flex flex-col gap-5">
          <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-4 flex flex-col gap-1">
            <span className="text-xs uppercase tracking-widest text-slate-400">
              Recognized Action
            </span>
            <span className="font-display text-3xl font-black text-cyan-300">
              {output.action}
            </span>
            <span className="text-xs text-slate-400">{output.reason}</span>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
              <div className="text-slate-400">Left Hand</div>
              <div className={`font-bold mt-0.5 ${output.leftDetected ? 'text-cyan-400' : 'text-slate-600'}`}>
                {output.leftDetected ? 'DETECTED' : 'NOT SEEN'}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
              <div className="text-slate-400">Right Hand</div>
              <div className={`font-bold mt-0.5 ${output.rightDetected ? 'text-fuchsia-400' : 'text-slate-600'}`}>
                {output.rightDetected ? 'DETECTED' : 'NOT SEEN'}
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <label className="flex items-center justify-between text-xs text-slate-300 font-semibold">
              <span className="flex items-center gap-1.5">
                <Sliders className="w-3.5 h-3.5 text-cyan-400" /> Confidence Threshold
              </span>
              <span className="font-mono text-cyan-300">{confidenceThreshold.toFixed(2)}</span>
            </label>
            <input
              type="range"
              min={0.5}
              max={0.95}
              step={0.02}
              value={confidenceThreshold}
              onChange={(e) => handleThresholdChange(parseFloat(e.target.value))}
              className="accent-cyan-400"
            />
          </div>

          <button
            onClick={handleCalibrate}
            disabled={output.handsDetected === 0}
            className="w-full py-2.5 rounded-xl border border-amber-400/40 bg-amber-500/10 hover:bg-amber-500/20 disabled:opacity-40 text-amber-200 font-semibold text-sm transition cursor-pointer flex items-center justify-center gap-2"
          >
            <CheckCircle2 className="w-4 h-4" />
            {calibrated ? 'Recalibrate Neutral Palm' : 'Calibrate Neutral Palm'}
          </button>

          <div className="flex flex-col gap-2 pt-2 border-t border-slate-800">
            <button
              onClick={() => onContinue('GESTURE')}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-fuchsia-500 text-slate-950 font-display font-bold tracking-wider uppercase cursor-pointer hover:brightness-110 transition"
            >
              Continue (Gestures)
            </button>
            <button
              onClick={() => onContinue('KEYBOARD')}
              className="w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-sm cursor-pointer flex items-center justify-center gap-2"
            >
              <Keyboard className="w-4 h-4" /> Use Keyboard Instead
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
