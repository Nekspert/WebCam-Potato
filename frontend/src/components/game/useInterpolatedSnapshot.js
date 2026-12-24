import { useEffect, useRef, useState } from 'react';

export function useInterpolatedSnapshot(snapshot) {
  const [rendered, setRendered] = useState(snapshot);
  const queue = useRef([]);
  useEffect(() => {
    if (!snapshot) return;
    queue.current.push({ at: performance.now(), data: snapshot });
    if (queue.current.length > 3) queue.current.shift();
  }, [snapshot]);
  useEffect(() => {
    let frame;
    const draw = now => {
      const samples = queue.current;
      if (samples.length) {
        const target = now - 50;
        let a = samples[0], b = samples[1] || samples[0];
        for (let i = 0; i < samples.length - 1; i++) if (samples[i].at <= target && samples[i + 1].at >= target) { a = samples[i]; b = samples[i + 1]; break; }
        const alpha = a === b ? 1 : Math.max(0, Math.min(1, (target - a.at) / Math.max(1, b.at - a.at)));
        const mix = (left, right) => left + (right - left) * alpha;
        const ids = new Set([...(a.data.players || []).map(p => p.player_id), ...(b.data.players || []).map(p => p.player_id)]);
        const players = [...ids].map(id => {
          const from = a.data.players.find(p => p.player_id === id), to = b.data.players.find(p => p.player_id === id) || from;
          return to && from ? { ...to, x: mix(from.x, to.x), y: mix(from.y, to.y) } : to || from;
        });
        const potato = a.data.potato && b.data.potato ? { ...b.data.potato, x: mix(a.data.potato.x, b.data.potato.x), y: mix(a.data.potato.y, b.data.potato.y) } : b.data.potato;
        setRendered({ ...b.data, players, potato });
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, []);
  return rendered || snapshot;
}
