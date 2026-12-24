import { initials } from './utils/player.js';

export function Header({ username }) {
  return <header className="flex h-[76px] items-center justify-between border-b border-white/10 px-6 md:px-[7vw]"><div className="flex items-center gap-3 font-extrabold leading-none"><span className="text-2xl">🥔</span><span>горячая<br />картошка</span></div>{username && <div className="flex items-center gap-2 text-sm text-violet-100/80"><span className="grid size-8 place-items-center rounded-full bg-[#db9cf2] font-bold text-[#26192f]">{initials(username)}</span>{username}</div>}</header>;
}

export function Eyebrow({ children }) { return <div className="mb-4 flex items-center gap-2 font-mono text-[10px] tracking-[.18em] text-[#f0a5ff]"><span className="size-1.5 rounded-full bg-[#c4f76b] shadow-[0_0_12px_#c4f76b88]" />{children}</div>; }
export const Button = ({ children, secondary = false, className = '', ...props }) => <button {...props} className={`inline-flex min-h-12 items-center justify-center gap-3 rounded-xl px-5 text-sm font-extrabold transition hover:-translate-y-0.5 disabled:cursor-wait disabled:opacity-55 ${secondary ? 'border border-white/20 bg-transparent text-white hover:border-[#f0a5ff]' : 'bg-[#c4f76b] text-[#171221] hover:brightness-105'} ${className}`}>{children}</button>;
