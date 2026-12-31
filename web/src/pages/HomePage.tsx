import { Camera, Gamepad2, Shield, Sparkles, Swords, Users, Zap } from 'lucide-react';
import { useState } from 'react';
import { COMBAT_PREVIEW } from '../config';

interface HomePageProps {
  username: string;
  onUsernameChange: (name: string) => void;
  wsUrl: string;
  onWsUrlChange: (url: string) => void;
  onQuickMatch: () => void;
  onCreateRoom: () => void;
  onJoinRoom: (roomId: string) => void;
  onOpenCameraSetup: () => void;
}

export function HomePage({
  username,
  onUsernameChange,
  wsUrl,
  onWsUrlChange,
  onQuickMatch,
  onCreateRoom,
  onJoinRoom,
  onOpenCameraSetup,
}: HomePageProps) {
  const [joinCode, setJoinCode] = useState('');
  const [showJoin, setShowJoin] = useState(false);
  const [showServer, setShowServer] = useState(false);
  const [formError, setFormError] = useState('');

  const handleJoinSubmit = () => {
    const cleaned = joinCode.trim().toUpperCase();
    if (!/^[A-Z2-9]{6}$/.test(cleaned)) {
      setFormError('Enter a valid 6-character room code (letters A-Z, digits 2-9).');
      return;
    }
    setFormError('');
    onJoinRoom(cleaned);
  };

  return (
    <div className="min-h-screen arcade-grid flex flex-col">
      <header className="w-full max-w-6xl mx-auto px-6 py-5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-cyan-400 to-fuchsia-500 flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Swords className="w-6 h-6 text-slate-950" />
          </div>
          <span className="font-display font-black tracking-wider text-xl">
            GESTURE <span className="text-cyan-400 neon-cyan">FIGHTER</span>
          </span>
        </div>
        <button
          onClick={onOpenCameraSetup}
          className="flex items-center gap-2 px-4 py-2 rounded-lg border border-cyan-400/40 bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-200 text-sm font-semibold transition cursor-pointer"
        >
          <Camera className="w-4 h-4" />
          Camera Setup
        </button>
      </header>

      <main className="flex-1 w-full max-w-6xl mx-auto px-6 py-10 flex flex-col gap-16">
        {/* Hero Section */}
        <section className="grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 flex flex-col gap-6">
            <div className="inline-flex items-center gap-2 w-fit px-3 py-1 rounded-full bg-fuchsia-500/15 border border-fuchsia-400/30 text-fuchsia-300 text-xs font-semibold tracking-widest uppercase">
              <Sparkles className="w-3.5 h-3.5" />
              Browser-Only • Zero Install • Real-Time 1v1
            </div>
            <h1 className="font-display text-4xl sm:text-6xl font-black leading-tight tracking-tight">
              FIGHT WITH YOUR{' '}
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-sky-300 to-fuchsia-400">
                BARE HANDS
              </span>
            </h1>
            <p className="text-slate-300 text-lg max-w-xl leading-relaxed">
              Challenge players worldwide in real-time 1v1 combat controlled directly by your webcam
              using local MediaPipe hand tracking. No downloads, no Python install, frames never
              leave your device.
            </p>
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400 uppercase tracking-wider font-semibold">
              <span className="flex items-center gap-1.5">
                <Shield className="w-4 h-4 text-cyan-400" /> Server-Authoritative Combat
              </span>
              <span className="flex items-center gap-1.5">
                <Zap className="w-4 h-4 text-amber-400" /> Local MediaPipe JS
              </span>
              <span className="flex items-center gap-1.5">
                <Gamepad2 className="w-4 h-4 text-fuchsia-400" /> Keyboard Fallback Ready
              </span>
            </div>
          </div>

          {/* Entry Card */}
          <div className="lg:col-span-5 rounded-2xl bg-slate-900/80 border border-slate-700/70 backdrop-blur-md p-6 flex flex-col gap-5 neon-box-cyan">
            <div>
              <label className="block text-xs uppercase tracking-widest text-slate-400 font-semibold mb-2">
                Fighter Name
              </label>
              <input
                type="text"
                maxLength={20}
                value={username}
                onChange={(e) => onUsernameChange(e.target.value)}
                placeholder="Enter guest name"
                className="w-full rounded-xl bg-slate-950/80 border border-slate-700 focus:border-cyan-400 focus:outline-none px-4 py-3 text-slate-100 font-semibold"
              />
            </div>

            <button
              onClick={onQuickMatch}
              className="w-full py-3.5 rounded-xl bg-gradient-to-r from-cyan-400 to-fuchsia-500 text-slate-950 font-display font-bold tracking-wider uppercase hover:brightness-110 transition cursor-pointer flex items-center justify-center gap-2"
            >
              <Swords className="w-5 h-5" />
              Play Online
            </button>

            <div className="grid grid-cols-2 gap-3">
              <button
                onClick={onCreateRoom}
                className="py-3 rounded-xl bg-slate-800 hover:bg-slate-700 border border-cyan-400/30 text-cyan-200 font-semibold transition cursor-pointer"
              >
                Create Room
              </button>
              <button
                onClick={() => setShowJoin((v) => !v)}
                className="py-3 rounded-xl bg-slate-800 hover:bg-slate-700 border border-fuchsia-400/30 text-fuchsia-200 font-semibold transition cursor-pointer flex items-center justify-center gap-1.5"
              >
                <Users className="w-4 h-4" />
                Join Room
              </button>
            </div>

            {showJoin && (
              <div className="flex flex-col gap-2 pt-2 border-t border-slate-800">
                <div className="flex gap-2">
                  <input
                    type="text"
                    maxLength={6}
                    value={joinCode}
                    onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                    placeholder="ROOM ID"
                    className="flex-1 rounded-xl bg-slate-950/80 border border-slate-700 focus:border-fuchsia-400 focus:outline-none px-3 py-2.5 text-center font-display tracking-widest uppercase"
                  />
                  <button
                    onClick={handleJoinSubmit}
                    className="px-5 py-2.5 rounded-xl bg-fuchsia-500 hover:bg-fuchsia-400 text-slate-950 font-bold cursor-pointer"
                  >
                    Join
                  </button>
                </div>
                {formError && <p className="text-xs text-rose-400">{formError}</p>}
              </div>
            )}

            <button
              type="button"
              onClick={() => setShowServer((v) => !v)}
              className="text-left text-xs text-slate-500 hover:text-slate-300 transition cursor-pointer"
            >
              {showServer ? 'Hide' : 'Advanced:'} Server WebSocket URL
            </button>
            {showServer && (
              <input
                type="text"
                value={wsUrl}
                onChange={(e) => onWsUrlChange(e.target.value)}
                placeholder="wss://your-backend.onrender.com/ws"
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-300 font-mono"
              />
            )}
          </div>
        </section>

        {/* How to Play & Controls */}
        <section className="flex flex-col gap-6 pb-8">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="font-display text-2xl font-bold tracking-wide">
              GESTURE <span className="text-fuchsia-400 neon-magenta">CONTROLS</span>
            </h2>
            <span className="text-xs uppercase tracking-widest text-slate-400">
              100 HP • 50 Start Energy • 90s Round
            </span>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {Object.entries(COMBAT_PREVIEW).map(([code, meta]) => (
              <div
                key={code}
                className="rounded-xl bg-slate-900/70 border border-slate-800 hover:border-cyan-500/40 p-4 flex flex-col gap-2 transition"
              >
                <div className="flex items-center justify-between">
                  <span className="font-display font-bold text-sm text-cyan-300">{meta.label}</span>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-slate-800 text-amber-300">
                    {meta.damage > 0 ? `${meta.damage} DMG` : 'DEFENSE'}
                  </span>
                </div>
                <p className="text-sm text-slate-300">{meta.gesture}</p>
                <p className="text-xs text-slate-500">
                  Keyboard fallback: <kbd className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-200">{meta.key}</kbd>
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
