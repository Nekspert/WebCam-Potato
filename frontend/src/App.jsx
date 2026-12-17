import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api/index.js';
import { Header } from './components/common.jsx';
import { NicknameScreen } from './components/screens/NicknameScreen.jsx';
import { HomeScreen } from './components/screens/HomeScreen.jsx';
import { RoomScreen } from './components/screens/RoomScreen.jsx';
import { LobbyScreen } from './components/screens/LobbyScreen.jsx';
import { GameScreen } from './components/game/GameScreen.jsx';
import { ResultScreen } from './components/screens/ResultScreen.jsx';
import { LeaderboardScreen } from './components/screens/LeaderboardScreen.jsx';

export default function App() {
  const inviteCode = window.location.pathname.match(/^\/join\/([A-Z0-9]{4})\/?$/i)?.[1]?.toUpperCase() || '';
  const [screen, setScreen] = useState('nickname');
  const [auth, setAuth] = useState(null);
  const [profile, setProfile] = useState(null);
  const [room, setRoom] = useState(null);
  const [players, setPlayers] = useState([]);
  const [self, setSelf] = useState(null);
  const [connection, setConnection] = useState(null);
  const [ready, setReadyUi] = useState(false);
  const [geometry, setGeometry] = useState(null);
  const [gameState, setGameState] = useState(null);
  const [goalFlash, setGoalFlash] = useState(null);
  const goalFlashSequence = useRef(0);
  const [result, setResult] = useState(null);
  const [cameraStream, setCameraStream] = useState(null);
  const [remoteStreams, setRemoteStreams] = useState({});
  const [leaderboard, setLeaderboard] = useState([]);
  const [nickname, setNickname] = useState('');
  const [roomCode, setRoomCode] = useState(inviteCode);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const setError = useCallback((message, { autoDismiss = false } = {}) => {
    setNotice(message ? { message, autoDismiss } : null);
  }, []);

  useEffect(() => {
    if (!notice?.autoDismiss) return;
    const timer = window.setTimeout(() => {
      setNotice(current => current === notice ? null : current);
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [notice]);
  const connectionRef = useRef(null);
  const authRef = useRef(null);
  const streamRef = useRef(null);
  const peersRef = useRef(new Map());
  const playersRef = useRef(players);
  const selfRef = useRef(self);
  const eventHandlerRef = useRef(null);
  authRef.current = auth;
  streamRef.current = cameraStream;
  playersRef.current = players;
  selfRef.current = self;

  const stopMedia = useCallback(() => {
    streamRef.current?.getTracks().forEach(track => track.stop());
    streamRef.current = null;
    setCameraStream(null);
    for (const peer of peersRef.current.values()) peer.close();
    peersRef.current.clear();
  }, []);

  const peerFor = useCallback(async remoteId => {
    if (api.isMock) return null;
    if (peersRef.current.has(remoteId)) return peersRef.current.get(remoteId);
    const token = authRef.current?.token;
    if (!token) return null;
    const rtc = await api.getRtcConfig(token);
    const peer = new RTCPeerConnection({ iceServers: rtc.ice_servers || [] });
    if (streamRef.current) streamRef.current.getTracks().forEach(track => peer.addTrack(track, streamRef.current));
    else peer.addTransceiver('video', { direction: 'recvonly' });
    peer.onicecandidate = event => {
      if (event.candidate) connectionRef.current?.send('ice_candidate', { to: remoteId, candidate: event.candidate.toJSON() });
    };
    peer.ontrack = event => {
      const stream = event.streams[0] || new MediaStream([event.track]);
      setRemoteStreams(current => ({ ...current, [remoteId]: stream }));
    };
    peer.onconnectionstatechange = () => {
      if (['failed', 'closed'].includes(peer.connectionState)) {
        setRemoteStreams(current => { const next = { ...current }; delete next[remoteId]; return next; });
      }
    };
    peersRef.current.set(remoteId, peer);
    return peer;
  }, []);

  const negotiatePeer = useCallback(async remoteId => {
    if (!self?.player_id || !remoteId || self.player_id.localeCompare(remoteId) >= 0) return;
    try {
      const peer = await peerFor(remoteId);
      if (!peer || peer.signalingState !== 'stable') return;
      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      connectionRef.current?.send('webrtc_offer', { to: remoteId, sdp: peer.localDescription.sdp });
    } catch (cause) {
      setError(`Не удалось подготовить видео: ${cause.message}`);
    }
  }, [peerFor, self]);

  const handleEvent = useCallback(async (type, data) => {
    switch (type) {
      case 'room_joined':
        setRoom(current => ({ ...current, ...data }));
        setSelf(data.self);
        setPlayers(data.players || []);
        setReadyUi(Boolean(data.players?.find(p => p.player_id === data.self?.player_id)?.ready));
        setScreen('lobby');
        break;
      case 'player_joined':
        setPlayers(current => current.some(p => p.player_id === data.player_id) ? current : [...current, { ...data, ready: false }]);
        break;
      case 'player_left':
        setPlayers(current => current.filter(p => p.player_id !== data.player_id));
        break;
      case 'ready_changed':
        setPlayers(current => current.map(p => p.player_id === data.player_id ? { ...p, ready: data.ready } : p));
        if (data.player_id === selfRef.current?.player_id) setReadyUi(data.ready);
        break;
      case 'game_started':
        setGeometry(data.geometry);
        setGameState(null);
        setGoalFlash(null);
        setScreen('game');
        break;
      case 'game_state':
        setGameState(data);
        break;
      case 'goal_scored':
        setGameState(current => current ? { ...current, score: data.score } : current);
        setGoalFlash({ playerId: data.conceded_by, sequence: ++goalFlashSequence.current });
        break;
      case 'match_finished':
        setResult(data);
        setScreen('result');
        break;
      case 'player_disconnected':
        setError(`${playersRef.current.find(p => p.player_id === data.player_id)?.username || 'Соперник'} отключился. Ждём переподключения (${data.grace_sec} с).`);
        break;
      case 'match_resumed':
        setError('Соперник вернулся в матч.');
        break;
      case 'room_closed':
        setError('Комната закрыта.');
        setScreen('home');
        break;
      case 'webrtc_offer': {
        try {
          const peer = await peerFor(data.from);
          if (!peer) break;
          await peer.setRemoteDescription({ type: 'offer', sdp: data.sdp });
          const answer = await peer.createAnswer();
          await peer.setLocalDescription(answer);
          connectionRef.current?.send('webrtc_answer', { to: data.from, sdp: peer.localDescription.sdp });
        } catch { setError('Не удалось установить видеосвязь. Можно продолжить с аватарами.'); }
        break;
      }
      case 'webrtc_answer': {
        const peer = peersRef.current.get(data.from);
        if (peer) await peer.setRemoteDescription({ type: 'answer', sdp: data.sdp }).catch(() => {});
        break;
      }
      case 'ice_candidate': {
        const peer = peersRef.current.get(data.from);
        if (peer && data.candidate) await peer.addIceCandidate(data.candidate).catch(() => {});
        break;
      }
      case 'error':
        setError(data.message || data.code || 'Ошибка соединения.');
        break;
      default:
        break;
    }
  }, [peerFor, players, self]);
  eventHandlerRef.current = handleEvent;

  useEffect(() => {
    if (!self?.player_id || api.isMock) return;
    for (const peer of players) {
      if (peer.player_id !== self.player_id && (cameraStream || peer.avatar_mode === 'webcam')) negotiatePeer(peer.player_id);
    }
  }, [cameraStream, negotiatePeer, players, self]);

  useEffect(() => () => {
    connectionRef.current?.close();
    streamRef.current?.getTracks().forEach(track => track.stop());
    for (const peer of peersRef.current.values()) peer.close();
  }, []);

  async function doLogin(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const player = await api.createGuest(nickname);
      setAuth(player); setProfile(player); setScreen(inviteCode ? 'rooms' : 'home');
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  async function toggleCamera() {
    setError('');
    if (cameraStream) { stopMedia(); return; }
    if (!window.isSecureContext) {
      setError('Для веб-камеры открой игру по HTTPS и разреши доступ к камере.', { autoDismiss: true });
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
      setCameraStream(stream); streamRef.current = stream;
    } catch (cause) {
      const message = cause.name === 'NotAllowedError'
        ? 'Разреши доступ к камере в браузере или выбери режим с аватаром.'
        : 'Камера недоступна. Проверь подключение и разрешения браузера.';
      setError(message, { autoDismiss: true });
    }
  }

  function attachRoomSocket(info) {
    setRoom(info); setError(''); setScreen('lobby');
    const client = api.openRoomSocket({
      roomCode: info.room_code, token: auth.token, avatarMode: cameraStream ? 'webcam' : 'avatar',
      onEvent: (type, data) => eventHandlerRef.current?.(type, data),
      onClose: close => { if (close.code !== 1000 && close.code !== 4001) setError('Соединение с комнатой прервалось. Попробуй переподключиться.'); },
    });
    connectionRef.current = client; setConnection(client);
  }

  async function createRoom() {
    setBusy(true); setError('');
    try { attachRoomSocket(await api.createRoom(auth.token)); }
    catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  async function joinRoom(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const found = await api.getRoom(roomCode.trim().toUpperCase(), auth.token);
      if (found.status !== 'waiting') throw Object.assign(new Error('Матч уже начался или комната закрыта.'), { code: 'INVALID_ROOM_STATE' });
      attachRoomSocket(found);
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  function handleReady(next) {
    connectionRef.current?.send(next ? 'ready' : 'unready', {});
    setReadyUi(next);
  }

  async function loadLeaderboard() {
    setError('');
    try { setLeaderboard((await api.getLeaderboard()).items); setScreen('leaderboard'); }
    catch (cause) { setError(cause.message); }
  }

  function leaveRoom() {
    connectionRef.current?.close(true);
    connectionRef.current = null; setConnection(null); setPlayers([]); setSelf(null); setRoom(null);
    setGeometry(null); setGameState(null); setScreen('home');
  }

  const opponent = players.find(p => p.player_id !== self?.player_id);
  const host = room?.host_player_id === self?.player_id;

  return (
    <div className="min-h-screen bg-[#171221] text-[#f7f2ff] selection:bg-fuchsia-300/30">
      {screen !== 'nickname' && <Header username={profile?.username} />}
      {notice && <div className="fixed bottom-5 left-1/2 z-50 flex w-[min(92vw,560px)] -translate-x-1/2 items-center justify-between gap-4 rounded-xl border border-rose-300/20 bg-[#2a1d32] px-4 py-3 text-sm text-rose-100 shadow-2xl"><span role="alert">{notice.message}</span><button onClick={() => setError('')} aria-label="Закрыть сообщение" className="text-rose-200">×</button></div>}
      {screen === 'nickname' && <NicknameScreen nickname={nickname} setNickname={setNickname} onSubmit={doLogin} busy={busy} />}
      {screen === 'home' && <HomeScreen username={profile?.username} cameraStream={cameraStream} onCamera={toggleCamera} onCreate={createRoom} onPlay={() => setScreen('rooms')} onLeaderboard={loadLeaderboard} busy={busy} />}
      {screen === 'rooms' && <RoomScreen roomCode={roomCode} setRoomCode={setRoomCode} cameraStream={cameraStream} onCamera={toggleCamera} onCreate={createRoom} onJoin={joinRoom} onBack={() => setScreen('home')} busy={busy} />}
      {screen === 'lobby' && <LobbyScreen room={room} players={players} self={self} host={host} ready={ready} mock={api.isMock} onReady={handleReady} onLeave={leaveRoom} onAddOpponent={() => api.addDemoOpponent?.(room?.room_code, connection)} onReadyOpponent={() => api.readyDemoOpponent?.(room?.room_code, connection)} />}
      {screen === 'game' && <GameScreen room={room} geometry={geometry} players={players} self={self} gameState={gameState} goalFlash={goalFlash} cameraStream={cameraStream} remoteStreams={remoteStreams} connection={connection} onCamera={toggleCamera} onLeave={leaveRoom} onFinishDemo={() => api.finishDemo?.(connection)} mock={api.isMock} />}
      {screen === 'result' && <ResultScreen result={result} self={self} players={players} onAgain={leaveRoom} />}
      {screen === 'leaderboard' && <LeaderboardScreen rows={leaderboard} onBack={() => setScreen('home')} />}
    </div>
  );
}
