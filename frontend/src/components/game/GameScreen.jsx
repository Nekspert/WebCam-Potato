import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { Eyebrow } from '../common.jsx';
import { CameraPreview, PlayerAvatar } from '../PlayerMedia.jsx';
import { initials } from '../utils/player.js';
import { constrainCursor, palette, sectorPath } from './geometry.js';
import { useInterpolatedSnapshot } from './useInterpolatedSnapshot.js';

export function GameScreen({ room, geometry, players, self, gameState, goalFlash, cameraStream, remoteStreams, connection, onCamera, onLeave, onFinishDemo, mock }) {
  const arenaRef = useRef(null);
  const lastSent = useRef(0);
  const cursorPositionRef = useRef(null);
  const desiredCursorRef = useRef(null);
  const [localCursor, setLocalCursor] = useState(null);
  const smooth = useInterpolatedSnapshot(gameState);
  const sectors = geometry?.sectors || [];
  const arena = geometry?.arena || { center: { x: .5, y: .5 }, radius: .5 };
  const ownSector = sectors.find(s => s.player_id === self?.player_id) || sectors[0];
  // Rotate each player's view so their goal is always at the bottom.
  const basketAngle = ownSector ? Math.atan2(ownSector.basket.center.y - arena.center.y, ownSector.basket.center.x - arena.center.x) * 180 / Math.PI : 90;
  const viewRotation = 90 - basketAngle;
  const rotatePoint = (point, degrees) => {
    const radians = degrees * Math.PI / 180;
    const dx = point.x - arena.center.x, dy = point.y - arena.center.y;
    return { x: arena.center.x + dx * Math.cos(radians) - dy * Math.sin(radians), y: arena.center.y + dx * Math.sin(radians) + dy * Math.cos(radians) };
  };
  const orientPoint = point => rotatePoint(point, viewRotation);
  const worldPoint = point => rotatePoint(point, -viewRotation);
  const displaySectors = viewRotation ? sectors.map(sector => ({
    ...sector,
    start_angle_deg: (sector.start_angle_deg + viewRotation + 360) % 360,
    end_angle_deg: (sector.end_angle_deg + viewRotation + 360) % 360,
    basket: { ...sector.basket, center: orientPoint(sector.basket.center) },
  })) : sectors;
  const initialCursor = useMemo(() => {
    if (!ownSector) return arena.center;
    const angle = (ownSector.start_angle_deg + ownSector.end_angle_deg) / 2 * Math.PI / 180;
    const reach = arena.radius * .55;
    return { x: arena.center.x + reach * Math.cos(angle), y: arena.center.y + reach * Math.sin(angle) };
  }, [ownSector, arena]);

  useEffect(() => {
    cursorPositionRef.current = initialCursor;
    desiredCursorRef.current = initialCursor;
    setLocalCursor(initialCursor);
  }, [initialCursor]);

  useEffect(() => {
    if (!ownSector || !arenaRef.current) return;
    const onMove = event => {
      const rect = arenaRef.current?.getBoundingClientRect();
      if (!rect) return;
      const desired = worldPoint({ x: (event.clientX - rect.left) / rect.width, y: (event.clientY - rect.top) / rect.height });
      desiredCursorRef.current = constrainCursor(desired, ownSector, arena, geometry?.cursor_radius || .055);
    };
    window.addEventListener('pointermove', onMove);
    let frame;
    let previousFrame = performance.now();
    const animateCursor = now => {
      const dt = Math.min(.05, Math.max(0, (now - previousFrame) / 1000));
      previousFrame = now;
      const current = cursorPositionRef.current;
      const target = desiredCursorRef.current;
      if (current && target) {
        const dx = target.x - current.x, dy = target.y - current.y;
        const distance = Math.hypot(dx, dy);
        const maxStep = 2.5 * dt; // Stay below the server's 3 units/s anti-teleport limit.
        if (distance > .0001 && dt > 0) {
          const ratio = distance > maxStep ? maxStep / distance : 1;
          const next = { x: current.x + dx * ratio, y: current.y + dy * ratio };
          cursorPositionRef.current = next;
          setLocalCursor(next);
          if (now - lastSent.current >= 18) { // Keep under the contract's 60 samples/s client target.
            connection?.send('cursor_move', next);
            lastSent.current = now;
          }
        }
      }
      frame = requestAnimationFrame(animateCursor);
    };
    frame = requestAnimationFrame(animateCursor);
    return () => { window.removeEventListener('pointermove', onMove); cancelAnimationFrame(frame); };
  }, [arena, connection, geometry?.cursor_radius, ownSector]);

  const score = smooth?.score || gameState?.score || {};
  const timeLeft = Math.ceil(smooth?.remaining_sec ?? 90);
  const displayPlayers = (smooth?.players || gameState?.players || players).map(player => {
    const sector = sectors.find(item => item.player_id === player.player_id);
    const angle = sector ? (sector.start_angle_deg + sector.end_angle_deg) / 2 * Math.PI / 180 : 0;
    const fallback = sector ? { x: arena.center.x + arena.radius * .55 * Math.cos(angle), y: arena.center.y + arena.radius * .55 * Math.sin(angle) } : arena.center;
    const lobbyPlayer = players.find(item => item.player_id === player.player_id);
    const position = player.player_id === self?.player_id && localCursor ? localCursor : (player.x == null ? fallback : player);
    return { ...lobbyPlayer, ...player, ...orientPoint(position) };
  });
  const displayPotato = smooth?.potato ? orientPoint(smooth.potato) : null;

  return <main className="game-screen mx-auto w-[min(1000px,92vw)] py-8"><div className="game-potato-backdrop" aria-hidden="true">{Array.from({ length: 12 }, (_, index) => <span key={index} className={`background-potato background-potato-${index + 1}`}>🥔</span>)}</div><div className="flex items-center justify-between"><div><Eyebrow>МАТЧ · КОМНАТА {room?.room_code || ''}</Eyebrow><h1 className="text-2xl font-extrabold md:text-3xl">Горячая картошка</h1></div><div className="text-right"><small className="font-mono text-[9px] tracking-widest text-white/45">ОСТАЛОСЬ</small><b className="mt-1 block font-mono text-xl">{String(Math.floor(timeLeft / 60)).padStart(2, '0')}:{String(timeLeft % 60).padStart(2, '0')}</b></div></div><div className="mx-auto my-6 flex w-full max-w-[760px] items-center justify-center gap-3">{players.map(player => <div key={player.player_id} className="flex min-w-0 items-center gap-2 rounded-full border border-white/10 bg-[#211a2e] px-3 py-2 text-xs"><PlayerAvatar player={player} stream={player.player_id === self?.player_id ? cameraStream : remoteStreams[player.player_id]}/><span className="max-w-24 truncate">{player.username}</span><b className="font-mono text-[#c4f76b]">{score[player.player_id] ?? 0}</b></div>)}</div><section className="grid place-items-center"><div ref={arenaRef} className="arena">{displaySectors.map((sector, index) => <svg key={sector.player_id} className="sector-svg" viewBox="0 0 100 100" preserveAspectRatio="none"><path d={sectorPath(sector)} fill={palette[index % palette.length]} />{goalFlash?.playerId === sector.player_id && <path key={goalFlash.sequence} d={sectorPath(sector)} className="goal-flash" />}</svg>)}<div className="absolute inset-0 rounded-full border border-[#f4d8ff] pointer-events-none" />{displaySectors.map((sector, index) => {
  const dx = sector.basket.center.x - arena.center.x;
  const dy = sector.basket.center.y - arena.center.y;
  const distance = Math.hypot(dx, dy) || 1;
  const inset = sector.basket.radius * 1.65;
  const labelPosition = { x: sector.basket.center.x - dx / distance * inset, y: sector.basket.center.y - dy / distance * inset };
  const ownBasket = sector.player_id === self?.player_id;
  return <Fragment key={`basket-${sector.player_id}`}>
    <div className="basket-mark" style={{ left: `${sector.basket.center.x * 100}%`, top: `${sector.basket.center.y * 100}%`, width: `${sector.basket.radius * 320}%`, height: `${sector.basket.radius * 200}%` }} />
    {!ownBasket && <div className="basket-label" style={{ left: `${labelPosition.x * 100}%`, top: `${labelPosition.y * 100}%` }}>ЗАБИТЬ СЮДА</div>}
  </Fragment>;
})}{displayPlayers.map(player => { const sectorIndex = Math.max(0, sectors.findIndex(s => s.player_id === player.player_id)); const stream = player.player_id === self?.player_id ? cameraStream : remoteStreams[player.player_id]; return <CursorToken key={player.player_id} player={player} stream={stream} style={{ left: `${player.x * 100}%`, top: `${player.y * 100}%`, borderColor: '#4a2859', background: palette[sectorIndex % palette.length] }} />; })}{displayPotato && <div className="potato" style={{ left: `${displayPotato.x * 100}%`, top: `${displayPotato.y * 100}%` }}>🥔</div>}<div className="game-hint">КРУГ СЛЕДУЕТ ЗА КУРСОРОМ В ТВОЁМ СЕКТОРЕ</div></div></section><div className="mx-auto mt-4 flex max-w-[660px] flex-wrap items-center justify-between gap-3 text-[11px] text-white/50"><div className="flex items-center gap-3"><span><i className="mr-2 inline-block size-1.5 rounded-full bg-[#c4f76b]"/>Матч идёт</span><button onClick={onCamera} className="rounded-lg border border-white/15 px-3 py-2 text-xs text-white/75 hover:border-[#f0a5ff]">{cameraStream ? 'Выключить веб-камеру' : 'Включить веб-камеру'}</button>{cameraStream && <CameraPreview stream={cameraStream}/>}</div>{mock ? <button onClick={onFinishDemo} className="text-[#f0a5ff] hover:text-white">Завершить демо →</button> : <button onClick={onLeave} className="hover:text-[#f0a5ff]">Покинуть матч →</button>}</div></main>;
}

function CursorToken({ player, stream, style }) {
  const videoRef = useRef(null);
  useEffect(() => { if (videoRef.current && stream) { videoRef.current.srcObject = stream; videoRef.current.play().catch(() => {}); } }, [stream]);
  return <div className="player-cursor" style={style}>{stream ? <video ref={videoRef} autoPlay muted playsInline/> : <span>{initials(player.username)}</span>}</div>;
}
