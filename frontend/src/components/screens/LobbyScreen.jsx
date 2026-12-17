import { useState } from 'react';
import { Button, Eyebrow } from '../common.jsx';
import { initials } from '../utils/player.js';

export function LobbyScreen({ room, players, self, host, ready, mock, onReady, onLeave, onAddOpponent, onReadyOpponent }) {
  const [copied, setCopied] = useState(null);
  const capacity = room?.max_players || 3;
  const others = players.filter(p => p.player_id !== self?.player_id);
  const allPresent = players.length >= capacity;
  const shareUrl = room?.room_code ? `${window.location.origin}/join/${room.room_code}` : (room?.share_url || '');

  async function copy(value, label) {
    if (!value || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
      window.setTimeout(() => setCopied(current => current === label ? null : current), 1800);
    } catch {
      setCopied(null);
    }
  }

  return <main className="mx-auto w-[min(720px,88vw)] py-12 md:py-16"><button onClick={onLeave} className="mb-9 text-xs text-violet-100/60 hover:text-[#f0a5ff]">← Выйти из комнаты</button><div className="mb-7 flex items-end justify-between gap-4"><div><Eyebrow>КОМНАТА · {room?.room_code}</Eyebrow><h1 className="text-4xl font-extrabold tracking-[-.05em]">Ждём игроков</h1><p className="mt-2 text-sm text-white/55">Поделись кодом: в матче участвуют {capacity} игрока.</p></div><button onClick={() => copy(room?.room_code, 'code')} aria-label="Скопировать код комнаты" className="flex gap-4 rounded-xl border border-white/15 bg-[#211a2e] px-4 py-3 font-mono tracking-widest">{copied === 'code' ? 'СКОПИРОВАНО' : room?.room_code}<span className="text-[#c4f76b]">▢</span></button></div>{shareUrl && <section className="mb-6 rounded-2xl border border-[#c4f76b]/25 bg-[#211a2e] p-4"><div className="flex flex-col gap-3 sm:flex-row sm:items-center"><div className="min-w-0 flex-1"><p className="text-xs text-white/50">Ссылка-приглашение для соперника</p><p className="mt-1 break-all font-mono text-[11px] text-[#f7f2ff]/80">{shareUrl}</p></div><Button onClick={() => copy(shareUrl, 'link')} className="shrink-0" aria-label="Скопировать ссылку-приглашение">{copied === 'link' ? 'Ссылка скопирована ✓' : 'Скопировать ссылку'}</Button></div></section>}<section className="rounded-2xl border border-white/10 bg-[#211a2e] px-6">{Array.from({ length: capacity }, (_, index) => { const player = players[index]; return <LobbyPlayer key={player?.player_id || `slot-${index}`} player={player} label={player?.player_id === self?.player_id ? 'ЭТО ТЫ' : undefined} host={player?.player_id === room?.host_player_id} ready={player?.player_id === self?.player_id ? ready : player?.ready}/>; })}</section><div className="mt-5 flex flex-wrap gap-3"><Button onClick={() => onReady(!ready)}>{ready ? 'Я не готов' : 'Я готов'} <span>{ready ? '↺' : '✓'}</span></Button>{mock && players.length < capacity && <Button secondary onClick={onAddOpponent}>Добавить демо-игрока</Button>}{mock && others.some(p => !p.ready) && <Button secondary onClick={onReadyOpponent}>Готовность демо-игроков</Button>}</div><p className="mt-6 text-center text-xs text-white/45">{allPresent ? 'Когда все игроки будут готовы, сервер начнёт матч.' : 'Поделись ссылкой или кодом комнаты и дождись остальных игроков.'}</p></main>;
}

function LobbyPlayer({ player, label, host, ready }) {
  return <div className="flex min-h-20 items-center gap-4"><span className={`grid size-11 shrink-0 place-items-center rounded-full font-bold ${player ? 'bg-[#db9cf2] text-[#26192f]' : 'border border-dashed border-white/20 text-white/40'}`}>{initials(player?.username)}</span><div className="min-w-0 flex-1"><strong className="text-sm">{player?.username || 'Свободное место'} {label && <small className="ml-2 font-mono text-[9px] text-[#f0a5ff]">{label}</small>}</strong><p className="mt-1 text-xs text-white/45">{host ? 'Хозяин комнаты' : player ? 'Игрок' : 'Ожидание игрока'}</p></div><span className={`rounded-full px-3 py-1.5 text-[10px] ${ready ? 'bg-lime-300/10 text-lime-200' : 'bg-white/5 text-white/45'}`}>{ready ? 'Готов' : 'Ожидает'}</span></div>;
}
