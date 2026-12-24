import { Eyebrow } from '../common.jsx';

export function LeaderboardScreen({ rows, onBack }) {
  return <main className="mx-auto w-[min(700px,88vw)] py-14"><button onClick={onBack} className="mb-10 text-xs text-white/60 hover:text-[#f0a5ff]">← На главную</button><Eyebrow>ЛИДЕРЫ</Eyebrow><h1 className="mb-7 text-4xl font-extrabold">Таблица лидеров</h1><div className="overflow-hidden rounded-2xl border border-white/10 bg-[#211a2e]">{rows.length ? rows.map(row => <div key={row.player_id} className="flex items-center gap-4 border-b border-white/5 px-5 py-4 last:border-0"><span className="w-8 font-mono text-[#f0a5ff]">#{row.rank}</span><strong className="flex-1 text-sm">{row.username}</strong><span className="text-xs text-white/55">{row.wins} побед</span><span className="text-xs text-white/35">{row.losses} поражений</span></div>) : <p className="p-6 text-sm text-white/50">Пока нет сыгранных матчей.</p>}</div></main>;
}
