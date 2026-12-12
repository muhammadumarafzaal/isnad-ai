"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { OrbState } from "@/components/three/voice-orb";

const glow = () => <div className="h-full w-full bg-[radial-gradient(closest-side,rgba(217,180,90,0.15),transparent)]" />;
const ChainScene = dynamic(() => import("@/components/three/chain-scene"), { ssr: false, loading: glow });
const VoiceOrb = dynamic(() => import("@/components/three/voice-orb"), { ssr: false, loading: glow });

/** Mount a WebGL scene only once it scrolls near the viewport (keeps the first paint light). */
function WhenVisible({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [show, setShow] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setShow(true), { rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref} className={className}>{show ? children : glow()}</div>;
}

export function Chain3D() {
  return <WhenVisible className="h-full w-full"><ChainScene /></WhenVisible>;
}

/** The voice orb cycling through its states as a live demo. */
export function DemoOrb() {
  const [state, setState] = useState<OrbState>("listening");
  const level = useRef(0);
  useEffect(() => {
    const order: OrbState[] = ["listening", "thinking", "speaking"];
    let i = 0;
    const cycle = setInterval(() => setState(order[++i % order.length]), 3200);
    const wave = setInterval(() => { level.current = 0.25 + Math.random() * 0.5; }, 120);
    return () => { clearInterval(cycle); clearInterval(wave); };
  }, []);
  return (
    <WhenVisible className="relative h-full w-full">
      <VoiceOrb state={state} level={level} distance={6} />
      <span className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full border border-line bg-night/60 px-3 py-1 text-xs tracking-widest text-gold-soft uppercase backdrop-blur">
        {state}
      </span>
    </WhenVisible>
  );
}
