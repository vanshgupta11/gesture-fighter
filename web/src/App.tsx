import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { APP_CONFIG } from './config';
import { StateInterpolator } from './network/interpolator';
import { GestureFighterWsClient } from './network/wsClient';
import { ArenaPage } from './pages/ArenaPage';
import { CameraSetupPage } from './pages/CameraSetupPage';
import { HomePage } from './pages/HomePage';
import { LobbyPage } from './pages/LobbyPage';
import { ResultPage } from './pages/ResultPage';
import type {
  Action,
  ConnectionState,
  InputMode,
  MatchSnapshot,
  PageRoute,
  SessionInfo,
} from './types/game';
import { GestureRecognizer } from './vision/gestureRecognizer';

export default function App() {
  const [route, setRoute] = useState<PageRoute>('home');
  const [username, setUsername] = useState('Fighter');
  const [wsUrl, setWsUrl] = useState(APP_CONFIG.wsUrl);
  const [inputMode, setInputMode] = useState<InputMode>('GESTURE');
  const [connectionState, setConnectionState] = useState<ConnectionState>('disconnected');
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [snapshot, setSnapshot] = useState<MatchSnapshot | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchMessage, setSearchMessage] = useState('');
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [errorBanner, setErrorBanner] = useState('');

  const recognizer = useMemo(() => new GestureRecognizer(), []);
  const interpolatorRef = useRef(new StateInterpolator());
  const clientRef = useRef<GestureFighterWsClient | null>(null);

  useEffect(() => {
    const client = new GestureFighterWsClient(
      {
        onConnectionChange: (state) => setConnectionState(state),
        onSessionChange: (next) => {
          setSession(next);
          if (next) {
            setErrorBanner('');
          }
        },
        onSearching: (isSearching, msg) => {
          setSearching(isSearching);
          setSearchMessage(msg ?? '');
        },
        onLatency: (rtt) => setLatencyMs(rtt),
        onError: (_code, msg) => {
          setErrorBanner(msg);
        },
        onSnapshot: (snap) => {
          interpolatorRef.current.push(snap);
          setSnapshot(snap);
          if (snap.status === 'ACTIVE' || snap.status === 'PAUSED') {
            setRoute('arena');
          } else if (snap.status === 'ENDED') {
            setRoute('result');
          } else if (snap.status === 'LOBBY' || snap.status === 'COUNTDOWN') {
            setRoute('lobby');
          }
        },
      },
      wsUrl,
    );
    clientRef.current = client;

    return () => {
      client.disconnect();
      clientRef.current = null;
    };
  }, []);

  useEffect(() => {
    clientRef.current?.setUrl(wsUrl);
  }, [wsUrl]);

  const handleQuickMatch = useCallback(() => {
    setErrorBanner('');
    interpolatorRef.current.clear();
    setRoute('lobby');
    clientRef.current?.findMatch(username);
  }, [username]);

  const handleCreateRoom = useCallback(() => {
    setErrorBanner('');
    interpolatorRef.current.clear();
    setRoute('lobby');
    clientRef.current?.createRoom(username);
  }, [username]);

  const handleJoinRoom = useCallback(
    (roomId: string) => {
      setErrorBanner('');
      interpolatorRef.current.clear();
      setRoute('lobby');
      clientRef.current?.joinRoom(username, roomId);
    },
    [username],
  );

  const handleLeave = useCallback(() => {
    interpolatorRef.current.clear();
    setSnapshot(null);
    setErrorBanner('');
    clientRef.current?.leaveRoom();
    setRoute('home');
  }, []);

  const handleCancelSearch = useCallback(() => {
    clientRef.current?.cancelMatch();
    setRoute('home');
  }, []);

  const handleToggleReady = useCallback(() => {
    const slot = session?.slot ?? 0;
    const currentlyReady = snapshot?.fighters[slot]?.ready ?? false;
    clientRef.current?.setReady(!currentlyReady);
  }, [session?.slot, snapshot]);

  const handleSendAction = useCallback((action: Action, move: -1 | 0 | 1) => {
    clientRef.current?.sendAction(action, move);
  }, []);

  const handleRematch = useCallback(() => {
    const slot = session?.slot ?? 0;
    const currentlyReady = snapshot?.fighters[slot]?.ready ?? false;
    clientRef.current?.setReady(!currentlyReady);
  }, [session?.slot, snapshot]);

  const handleFindNew = useCallback(() => {
    interpolatorRef.current.clear();
    setSnapshot(null);
    clientRef.current?.leaveRoom();
    setRoute('lobby');
    window.setTimeout(() => {
      clientRef.current?.findMatch(username);
    }, 120);
  }, [username]);

  if (route === 'camera') {
    return (
      <CameraSetupPage
        recognizer={recognizer}
        onContinue={(mode) => {
          setInputMode(mode);
          setRoute('home');
        }}
        onBack={() => setRoute('home')}
      />
    );
  }

  if (route === 'lobby') {
    return (
      <LobbyPage
        session={session}
        snapshot={snapshot}
        connectionState={connectionState}
        searching={searching}
        searchMessage={searchMessage}
        latencyMs={latencyMs}
        inputMode={inputMode}
        errorBanner={errorBanner}
        onToggleInputMode={() =>
          setInputMode((m) => (m === 'GESTURE' ? 'KEYBOARD' : 'GESTURE'))
        }
        onToggleReady={handleToggleReady}
        onCancelSearch={handleCancelSearch}
        onLeave={handleLeave}
      />
    );
  }

  if (route === 'arena') {
    return (
      <ArenaPage
        interpolator={interpolatorRef.current}
        snapshot={snapshot}
        session={session}
        connectionState={connectionState}
        latencyMs={latencyMs}
        inputMode={inputMode}
        recognizer={recognizer}
        onSendAction={handleSendAction}
        onLeave={handleLeave}
      />
    );
  }

  if (route === 'result') {
    return (
      <ResultPage
        snapshot={snapshot}
        session={session}
        onRematch={handleRematch}
        onFindNew={handleFindNew}
        onReturnHome={handleLeave}
      />
    );
  }

  return (
    <HomePage
      username={username}
      onUsernameChange={setUsername}
      wsUrl={wsUrl}
      onWsUrlChange={setWsUrl}
      onQuickMatch={handleQuickMatch}
      onCreateRoom={handleCreateRoom}
      onJoinRoom={handleJoinRoom}
      onOpenCameraSetup={() => setRoute('camera')}
    />
  );
}
