import { Button, Eyebrow } from '../common.jsx';
import { initials } from '../utils/player.js';

export function ResultScreen({ result, self, players, onAgain }) {
  const own = result?.players?.find(p => p.player_id === self?.player_id);
  const standings = result?.players || [];
  const draw = result?.draw;
  const winner = result?.winner_id === self?.player_id;
  return <main className="mx-auto flex min-h-[calc(100vh-76px)] w-[min(680px,90vw)] flex-col items-center py-16 text-center"><div className="mb-6 grid size-16 place-items-center rounded-full bg-[#c4f76b] text-2xl text-[#171221]">✦</div><Eyebrow>{draw ? 'НИЧЬЯ' : 'МАТЧ ОКОНЧЕН'}</Eyebrow><h1 className="mb-3 text-4xl font-extrabold md:text-5xl">{draw ? 'Равный матч!' : winner ? 'Победа за тобой!' : 'В этот раз соперник быстрее'}</h1><p className="mb-8 text-sm text-white/55">{own?.username || self?.username}, спасибо за игру.</p><div className="grid w-full gap-3">{standings.map((player, index) => <div key={player.player_id} className="flex items-center justify-between rounded-2xl border border-white/10 bg-[#211a2e] p-4"><div className="flex items-center gap-3"><span className="font-mono text-white/40">{index + 1}</span><ResultPlayer player={player} label={player.player_id === self?.player_id ? 'ТЫ' : player.player_id === result?.winner_id ? 'ПОБЕДИТЕЛЬ' : 'ИГРОК'} /></div><div className="font-mono text-xl font-bold">{player.score}<small className="ml-2 font-sans text-[9px] tracking-widest text-white/45">ПРОМАХИ</small></div></div>)}</div><Button onClick={onAgain} className="mt-6">В главное меню <span>↗</span></Button></main>;
}
function ResultPlayer({ player, label }) { return <div className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1 text-left"><span className="row-span-2 grid size-10 place-items-center rounded-full bg-[#db9cf2] font-bold text-[#26192f]">{initials(player?.username)}</span><b className="text-xs">{player?.username || 'Игрок'}</b><small className="font-mono text-[8px] tracking-widest text-white/40">{label}</small></div>; }
