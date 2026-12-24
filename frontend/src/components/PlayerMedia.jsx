import { useEffect, useRef } from 'react';
import { initials } from './utils/player.js';

export function CameraPreview({ stream }) {
  const videoRef = useRef(null);
  useEffect(() => { if (videoRef.current && stream) { videoRef.current.srcObject = stream; videoRef.current.play().catch(() => {}); } }, [stream]);
  return <div className="relative h-14 w-20 overflow-hidden rounded-lg border border-[#c4f76b]/50 bg-[#211a2e]"><video ref={videoRef} autoPlay muted playsInline className="size-full object-cover"/><span className="absolute bottom-1 left-1 rounded bg-black/60 px-1 font-mono text-[7px] tracking-wider text-white">LIVE</span></div>;
}

export function PlayerAvatar({ player, stream }) {
  const videoRef = useRef(null);
  useEffect(() => { if (videoRef.current && stream) { videoRef.current.srcObject = stream; videoRef.current.play().catch(() => {}); } }, [stream]);
  return <span className="grid size-9 shrink-0 place-items-center overflow-hidden rounded-full bg-[#db9cf2] text-xs font-extrabold text-[#26192f]">{stream ? <video ref={videoRef} autoPlay muted playsInline className="size-full object-cover"/> : initials(player?.username)}</span>;
}
