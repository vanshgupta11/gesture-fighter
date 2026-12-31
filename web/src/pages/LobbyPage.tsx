import { Check, Copy, Keyboard, Loader2, LogOut, ShieldCheck, Webcam, Wifi } from 'lucide-react';
import { useState } from 'react';
import type { ConnectionState, InputMode, MatchSnapshot, SessionInfo } from '../types/game';

interface LobbyPageProps {
  session: SessionInfo | null;
  snapshot: MatchSnapshot | null;
  connectionState: ConnectionState;
  searching: boolean;
  searchMessage: string;
  latencyMs: number | null;
  inputMode: InputMode;
  errorBanner: string;
  onToggleInputMode: () => void;
  onToggleReady: () => void;
  onCancelSearch: () => void;
  onLeave: () => void;
}

export function LobbyPage({
  session,
  snapshot,
  connectionState,
  searching,
  searchMessage,
  latencyMs,
  inputMode,
  errorBanner,
  onToggleInputMode,
  onToggleReady,
  onCancelSearch,
  onLeave,
}: LobbyPageProps) {
  const [copied, setCopied] = useState(false);

  const localSlot = session?.slot ?? 0;
  const localFighter = snapshot?.fighters[localSlot];
  const countdownSec = snapshot?.lobby?.countdown_ms
    ? Math.ceil(snapshot.lobby.countdown_ms / 1000)
    : 0;

  const copyCode = async () => {
    if (!session?.roomId) return;
    try {
      await navigator.clipboard.writeText(session.roomId);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard blocked; user can still copy visually.
    }
  };

  return (
    <div className="min-h-screen arcade-grid p-6 flex flex-col items-center justify-center">
      <div className="w-full max-w-4xl rounded-3xl bg-slate-900/85 border border-slate-700/70 backdrop-blur-md p-6 sm:p-8 flex flex-col gap-6 neon-box-cyan">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h1 className="font-display text-2xl font-black tracking-wider">
              {searching ? 'MATCHMAKING' : 'FIGHT LOBBY'}
            </h1>
            <div className="flex items-center gap-3 text-xs text-slate-400 mt-1">
              <span className="flex items-center gap-1">
                <Wifi
                  className={`w-3.5 h-3.5 ${
                    connectionState === 'connected' ? 'text-emerald-400' : 'text-amber-400'
                  }`}
                />
                {connectionState.toUpperCase()}
              </span>
              {latencyMs !== null && <span className="font-mono">{latencyMs} ms</span>}
            </div>
          </div>

          {session?.roomId && (
            <button
              onClick={copyCode}
              className="flex items-center gap-3 px-4 py-2 rounded-xl bg-slate-950 border border-cyan-400/40 hover:border-cyan-400 transition cursor-pointer"
            >
              <span className="text-xs text-slate-400 uppercase tracking-widest">Room Code</span>
              <span className="font-display font-black tracking-[0.2em] text-cyan-300 text-lg">
                {session.roomId}
              </span>
              {copied ? (
                <Check className="w-4 h-4 text-emerald-400" />
              ) : (
                <Copy className="w-4 h-4 text-slate-400" />
              )}
            </button>
          )}
        </div>

        {errorBanner && (
          <div className="rounded-xl bg-rose-500/15 border border-rose-400/40 px-4 py-3 text-sm text-rose-200 font-semibold">
            {errorBanner}
          </div>
        )}

        {/* Searching View */}
        {searching && !session && (
          <div className="py-12 flex flex-col items-center gap-4 text-center">
            <Loader2 className="w-12 h-12 text-cyan-400 animate-spin" />
            <p className="font-display text-xl tracking-wide text-slate-100">
              {searchMessage || 'Waiting for another fighter…'}
            </p>
            <button
              onClick={onCancelSearch}
              className="mt-2 px-6 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold cursor-pointer"
            >
              Cancel Search
            </button>
          </div>
        )}

        {/* Two Player Cards */}
        {session && (
          <>
            <div className="grid sm:grid-cols-2 gap-4">
              {[0, 1].map((slot) => {
                const fighter = snapshot?.fighters[slot];
                const present = snapshot?.lobby?.present?.[slot] ?? false;
                const isYou = slot === localSlot;
                const accent = slot === 0 ? 'border-cyan-400/40' : 'border-fuchsia-400/40';
                return (
                  <div
                    key={slot}
                    className={`rounded-2xl bg-slate-950/75 border ${accent} p-5 flex flex-col gap-3`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs uppercase tracking-widest font-bold text-slate-400">
                        Player {slot + 1} {isYou ? '(You)' : ''}
                      </span>
                      <span
                        className={`text-xs font-bold px-2 py-0.5 rounded-full ${
                          present
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {present ? 'CONNECTED' : 'WAITING'}
                      </span>
                    </div>
                    <div className="font-display text-2xl font-bold truncate">
                      {fighter?.name ?? 'Waiting…'}
                    </div>
                    <div className="flex items-center justify-between text-sm pt-2 border-t border-slate-800">
                      <span className="text-slate-400">Wins: {fighter?.wins ?? 0}</span>
                      <span
                        className={`font-bold flex items-center gap-1 ${
                          fighter?.ready ? 'text-emerald-400' : 'text-amber-300'
                        }`}
                      >
                        {fighter?.ready ? (
                          <>
                            <ShieldCheck className="w-4 h-4" /> READY
                          </>
                        ) : (
                          'NOT READY'
                        )}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {snapshot?.status === 'COUNTDOWN' && (
              <div className="rounded-2xl bg-amber-500/15 border border-amber-400/40 py-4 text-center">
                <div className="text-xs uppercase tracking-widest text-amber-300 font-semibold">
                  Match Starting In
                </div>
                <div className="font-display text-5xl font-black text-amber-300">
                  {countdownSec}
                </div>
              </div>
            )}

            {/* Controls */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <button
                onClick={onToggleInputMode}
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-sm font-semibold flex items-center gap-2 cursor-pointer"
              >
                {inputMode === 'GESTURE' ? (
                  <>
                    <Webcam className="w-4 h-4 text-cyan-400" /> Mode: Gestures
                  </>
                ) : (
                  <>
                    <Keyboard className="w-4 h-4 text-amber-400" /> Mode: Keyboard
                  </>
                )}
              </button>

              <div className="flex items-center gap-3">
                <button
                  onClick={onLeave}
                  className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-200 font-semibold text-sm flex items-center gap-2 cursor-pointer"
                >
                  <LogOut className="w-4 h-4" /> Leave
                </button>
                <button
                  onClick={onToggleReady}
                  className={`px-7 py-3 rounded-xl font-display font-bold uppercase tracking-wider cursor-pointer transition ${
                    localFighter?.ready
                      ? 'bg-amber-400 text-slate-950 hover:bg-amber-300'
                      : 'bg-gradient-to-r from-cyan-400 to-fuchsia-500 text-slate-950 hover:brightness-110'
                  }`}
                >
                  {localFighter?.ready ? 'Cancel Ready' : 'Ready to Fight'}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
