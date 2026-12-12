"use client";

import dynamic from "next/dynamic";

// WebGL only on the client; a static gold glow shows while the scene loads.
const GirihScene = dynamic(() => import("@/components/three/girih-scene"), {
  ssr: false,
  loading: () => <div className="h-full w-full bg-[radial-gradient(closest-side,rgba(217,180,90,0.18),transparent)]" />,
});

export function Hero3D() {
  return <GirihScene />;
}
