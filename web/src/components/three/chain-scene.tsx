"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Sparkles } from "@react-three/drei";
import { Bloom, EffectComposer } from "@react-three/postprocessing";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";

/** The real chain of Sahih al-Bukhari #1, from the Prophet ﷺ to al-Bukhari's teacher. */
const CHAIN = [
  { ar: "النبي ﷺ", en: "The Prophet ﷺ" },
  { ar: "عمر بن الخطاب", en: "Umar ibn al-Khattab" },
  { ar: "علقمة بن وقاص", en: "Alqama ibn Waqqas" },
  { ar: "محمد بن إبراهيم التيمي", en: "Muhammad al-Taymi" },
  { ar: "يحيى بن سعيد", en: "Yahya ibn Sa'id" },
  { ar: "سفيان", en: "Sufyan ibn Uyayna" },
  { ar: "الحميدي", en: "al-Humaydi" },
];

/** A gently rising helix: each narrator one turn-step further from the source. */
function useCurve() {
  return useMemo(() => {
    const pts = CHAIN.map((_, i) => {
      const t = i / (CHAIN.length - 1);
      const a = t * Math.PI * 1.6 - 0.8;
      return new THREE.Vector3(
        Math.sin(a) * 2.2,
        (t - 0.5) * 4.4,
        Math.cos(a) * 1.4,
      );
    });
    return {
      pts,
      curve: new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.4),
    };
  }, []);
}

function Pulse({
  curve,
  offset,
}: {
  curve: THREE.CatmullRomCurve3;
  offset: number;
}) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    const t = (clock.elapsedTime * 0.12 + offset) % 1;
    ref.current?.position.copy(curve.getPointAt(t));
  });
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.07, 16, 16]} />
      <meshBasicMaterial color="#fff3c4" toneMapped={false} />
    </mesh>
  );
}

type Labels = React.RefObject<(HTMLDivElement | null)[]>;
const _v = new THREE.Vector3();

/** Imperative DOM write, kept outside render so labels track the 3D nodes at 60 fps without re-rendering. */
function placeLabel(el: HTMLDivElement, x: number, y: number, active: boolean) {
  el.style.transform = `translate(-50%, 0) translate(${x}px, ${y}px)`;
  el.style.opacity = active ? "1" : "0.8";
}

function Node({
  pos,
  i,
  active,
  onHover,
  labels,
}: {
  pos: THREE.Vector3;
  i: number;
  active: boolean;
  onHover: (i: number | null) => void;
  labels: Labels;
}) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame(({ clock, camera, size }, dt) => {
    if (!ref.current) return;
    // Project the node to screen space and move its DOM label there (no React re-render).
    const el = labels.current?.[i];
    if (el) {
      ref.current.getWorldPosition(_v).project(camera);
      const x = (_v.x * 0.5 + 0.5) * size.width;
      const y = (-_v.y * 0.5 + 0.5) * size.height + 26;
      placeLabel(el, x, y, active);
    }
    const s = (active ? 1.6 : 1) + Math.sin(clock.elapsedTime * 2 + i) * 0.06;
    ref.current.scale.setScalar(
      THREE.MathUtils.damp(ref.current.scale.x, s, 6, dt),
    );
  });
  const source = i === 0;
  return (
    <group position={pos}>
      <mesh
        ref={ref}
        onPointerOver={() => onHover(i)}
        onPointerOut={() => onHover(null)}
      >
        <icosahedronGeometry args={[source ? 0.3 : 0.2, 2]} />
        <meshStandardMaterial
          color={source ? "#f6d98a" : "#d9b45a"}
          emissive={source ? "#f0c25a" : "#8a6a24"}
          emissiveIntensity={source ? 3 : active ? 2.4 : 0.9}
          metalness={0.6}
          roughness={0.25}
          toneMapped={!source}
        />
      </mesh>
    </group>
  );
}

function Chain({ labels }: { labels: Labels }) {
  const { pts, curve } = useCurve();
  const [hover, setHover] = useState<number | null>(null);
  const group = useRef<THREE.Group>(null);
  const tube = useMemo(
    () => new THREE.TubeGeometry(curve, 200, 0.025, 8, false),
    [curve],
  );
  useFrame((_, dt) => {
    if (group.current && hover === null) group.current.rotation.y += dt * 0.12;
  });
  return (
    <group ref={group}>
      <mesh geometry={tube}>
        <meshStandardMaterial
          color="#d9b45a"
          emissive="#b8913f"
          emissiveIntensity={0.8}
          metalness={0.8}
          roughness={0.3}
        />
      </mesh>
      {[0, 0.33, 0.66].map((o) => (
        <Pulse key={o} curve={curve} offset={o} />
      ))}
      {pts.map((p, i) => (
        <Node
          key={i}
          pos={p}
          i={i}
          active={hover === i}
          onHover={setHover}
          labels={labels}
        />
      ))}
    </group>
  );
}

export default function ChainScene() {
  const labels = useRef<(HTMLDivElement | null)[]>([]);
  return (
    <div className="relative h-full w-full">
      <Canvas
        camera={{ position: [0, 0, 10], fov: 45 }}
        dpr={[1, 1.75]}
        gl={{ antialias: true, alpha: true }}
      >
        <ambientLight intensity={0.4} />
        <directionalLight position={[3, 5, 4]} intensity={2} color="#fff1cf" />
        <pointLight position={[-4, -2, 2]} intensity={20} color="#34d399" />
        <Chain labels={labels} />
        <Sparkles
          count={80}
          scale={[8, 7, 4]}
          size={1.8}
          speed={0.2}
          color="#f0d99a"
          opacity={0.6}
        />
        <OrbitControls
          enableZoom={false}
          enablePan={false}
          minPolarAngle={Math.PI / 3}
          maxPolarAngle={(2 * Math.PI) / 3}
        />
        <EffectComposer>
          <Bloom intensity={0.8} luminanceThreshold={0.6} mipmapBlur />
        </EffectComposer>
      </Canvas>
      {/* Narrator labels: plain DOM overlay positioned each frame by <Node>. */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        {CHAIN.map((n, i) => (
          <div
            key={n.en}
            ref={(el) => {
              labels.current[i] = el;
            }}
            className="absolute top-0 left-0 whitespace-nowrap text-center transition-opacity"
            style={{ opacity: 0 }}
          >
            <div
              className="arabic text-lg leading-tight text-gold-soft"
              lang="ar"
            >
              {n.ar}
            </div>
            <div className="text-[11px] tracking-wide text-ivory/70">
              {n.en}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
