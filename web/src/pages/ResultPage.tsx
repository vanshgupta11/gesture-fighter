import { Home, RotateCcw, Trophy, Users } from 'lucide-react';
import type { MatchSnapshot, SessionInfo } from '../types/game';

interface ResultPageProps {
  snapshot: MatchSnapshot | null;
  session: SessionInfo | null;
  onRematch: () => void;
  onFindNew: () => void;
  onReturnHome: () => void;
}

export function ResultPage({
  snapshot,
  session,
  onRematch,
  onFindNew,
  onReturnHome,
}: ResultPageProps) {
  const localSlot = session?.slot ?? 0;
  const winner = snapshot?.winner;
  const isDraw = winner === null || winner === undefined;
  const didWin = !isDraw && winner === localSlot;
  const f0 = snapshot?.fighters[0];
  const f1 = snapshot?.fighters[1];
  const localReady = snapshot?.fighters[localSlot]?.ready ?? false;

  return (
    <div className="min-h-screen arcade-grid p-6 flex items-center justify-center">
      <div className="w-full max-w-2xl rounded-3xl bg-slate-900/90 border border-slate-700/70 p-8 flex flex-col items-center gap-6 text-center neon-box-magenta">
        <div
          className={`h-16 w-16 rounded-2xl flex items-center justify-center ${
            didWin
              ? 'bg-amber-400/20 border border-amber-400/50 text-amber-300'
              : isDraw
                ? 'bg-cyan-400/20 border border-cyan-400/50 text-cyan-300'
                : 'bg-rose-400/20 border border-rose-400/50 text-rose-300'
          }`}
        >
          <Trophy className="w-9 h-9" />
        </div>

        <div>
          <h1 className="font-display text-4xl font-black tracking-wider">
            {isDraw ? 'DRAW' : didWin ? 'VICTORY!' : 'DEFEAT'}
          </h1>
          <p className="text-slate-400 mt-1 text-sm uppercase tracking-widest">
            {snapshot?.reason || 'Match completed'} • Round {snapshot?.round_number ?? 1}
          </p>
        </div>

        <div className="w-full grid grid-cols-2 gap-4">
          {[f0, f1].map((fighter, idx) => (
            <div
              key={idx}
              className={`rounded-2xl bg-slate-950/80 border p-4 flex flex-col gap-1 ${
                idx === 0 ? 'border-cyan-400/40' : 'border-fuchsia-400/40'
              }`}
            >
              <span className="text-xs uppercase tracking-widest text-slate-400">
                Player {idx + 1} {idx === localSlot ? '(You)' : ''}
              </span>
              <span className="font-display font-bold text-lg truncate">
                {fighter?.name ?? `Player ${idx + 1}`}
              </span>
              <span className="text-2xl font-black text-white mt-1">{fighter?.hp ?? 0} HP</span>
              <span className="text-xs text-amber-300 font-semibold">
                Wins: {fighter?.wins ?? 0}
              </span>
            </div>
          ))}
        </div>

        <div className="w-full flex flex-wrap items-center justify-center gap-3 pt-2">
          <button
            onClick={onRematch}
            className="px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-fuchsia-500 text-slate-950 font-display font-bold uppercase tracking-wider flex items-center gap-2 cursor-pointer hover:brightness-110 transition"
          >
            <RotateCcw className="w-4 h-4" />
            {localReady ? 'Waiting for Opponent…' : 'Rematch'}
          </button>
          <button
            onClick={onFindNew}
            className="px-5 py-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold flex items-center gap-2 cursor-pointer"
          >
            <Users className="w-4 h-4" /> New Opponent
          </button>
          <button
            onClick={onReturnHome}
            className="px-5 py-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold flex items-center gap-2 cursor-pointer"
          >
            <Home className="w-4 h-4" /> Home
          </button>
        </div>
      </div>
    </div>
  );
}
