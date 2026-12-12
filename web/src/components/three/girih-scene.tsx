"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Float, Lightformer, Sparkles } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useMemo, useRef } from "react";
import * as THREE from "three";

/** 8-fold star (khatam) outline: the motif at the heart of Islamic geometric art. */
function starShape(points: number, outer: number, inner: number) {
  const s = new THREE.Shape();
  for (let i = 0; i <= points * 2; i++) {
    const r = i % 2 === 0 ? outer : inner;
    const a = (i / (points * 2)) * Math.PI * 2 + Math.PI / points / 2;
    const [x, y] = [Math.cos(a) * r, Math.sin(a) * r];
    if (i === 0) s.moveTo(x, y);
    else s.lineTo(x, y);
  }
  const hole = new THREE.Path();
  hole.absarc(0, 0, inner * 0.55, 0, Math.PI * 2, true);
  s.holes.push(hole);
  return s;
}

/** 0 at the top of the page, 1 after scrolling one screen height. */
const scrollProgress = () =>
  typeof window === "undefined" ? 0 : Math.min(window.scrollY / Math.max(window.innerHeight, 1), 1);

function StarRing({ radius, depth, speed, color, points = 8, z = 0, layer = 0 }: {
  radius: number; depth: number; speed: number; color: string; points?: number; z?: number; layer?: number;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const geometry = useMemo(
    () => new THREE.ExtrudeGeometry(starShape(points, radius, radius * 0.72), {
      depth, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 3,
    }).center(),
    [radius, depth, points],
  );
  useFrame((_, dt) => {
    if (!ref.current) return;
    const p = scrollProgress();
    // scrolling "explodes" the rosette into layers and spins it faster
    ref.current.rotation.z += dt * speed * (1 + p * 4);
    ref.current.position.z = THREE.MathUtils.damp(ref.current.position.z, z + p * layer * 1.4, 4, dt);
    ref.current.rotation.x = THREE.MathUtils.damp(ref.current.rotation.x, -p * (0.35 + layer * 0.25), 4, dt);
  });
  return (
    <mesh ref={ref} geometry={geometry} position-z={z}>
      <meshStandardMaterial color={color} metalness={0.95} roughness={0.22} envMapIntensity={1.4} />
    </mesh>
  );
}

/** Thin glowing orbit with a travelling bead: the "chain" circling the text. */
function OrbitRing({ radius, speed, tilt }: { radius: number; speed: number; tilt: number }) {
  const bead = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    const a = clock.elapsedTime * speed;
    bead.current?.position.set(Math.cos(a) * radius, Math.sin(a) * radius, 0);
  });
  return (
    <group rotation={[tilt, tilt * 0.4, 0]}>
      <mesh>
        <torusGeometry args={[radius, 0.006, 8, 200]} />
        <meshBasicMaterial color="#d9b45a" transparent opacity={0.35} />
      </mesh>
      <mesh ref={bead}>
        <sphereGeometry args={[0.06, 16, 16]} />
        <meshStandardMaterial color="#f6d98a" emissive="#f0c25a" emissiveIntensity={4} toneMapped={false} />
      </mesh>
    </group>
  );
}

function Rig({ children }: { children: React.ReactNode }) {
  const group = useRef<THREE.Group>(null);
  const { viewport } = useThree();
  // wide screens: sit to the right of the headline; narrow screens: centred behind it
  const x = viewport.aspect > 1.2 ? viewport.width * 0.24 : 0;
  useFrame(({ pointer }, dt) => {
    if (!group.current) return;
    // parallax towards the pointer, critically damped
    group.current.rotation.y = THREE.MathUtils.damp(group.current.rotation.y, pointer.x * 0.45, 3, dt);
    group.current.rotation.x = THREE.MathUtils.damp(group.current.rotation.x, -pointer.y * 0.3, 3, dt);
    const p = scrollProgress();
    group.current.position.y = THREE.MathUtils.damp(group.current.position.y, p * 1.6, 4, dt);
  });
  return <group ref={group} position-x={x}>{children}</group>;
}

export default function GirihScene() {
  return (
    <Canvas camera={{ position: [0, 0, 7.5], fov: 42 }} dpr={[1, 1.75]} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.25} />
      <directionalLight position={[4, 6, 5]} intensity={2.2} color="#fff1cf" />
      <pointLight position={[-5, -3, 3]} intensity={30} color="#34d399" />
      {/* Local studio environment (no HDR download; renders even offline) */}
      <Environment resolution={256}>
        <Lightformer form="rect" intensity={3} color="#fff1cf" position={[0, 4, -6]} scale={[10, 3, 1]} />
        <Lightformer form="rect" intensity={1.5} color="#34d399" position={[-6, 0, 2]} rotation-y={Math.PI / 2} scale={[8, 4, 1]} />
        <Lightformer form="ring" intensity={2} color="#d9b45a" position={[5, 2, 3]} scale={3} />
      </Environment>
      <Rig>
        <Float speed={1.4} rotationIntensity={0.25} floatIntensity={0.6} scale={0.82}>
          <StarRing radius={2.5} depth={0.18} speed={0.06} color="#d9b45a" />
          <StarRing radius={1.75} depth={0.22} speed={-0.11} color="#f0d99a" z={0.25} layer={1} />
          <StarRing radius={1.05} depth={0.26} speed={0.18} color="#b8913f" points={12} z={0.5} layer={2} />
          <OrbitRing radius={3.1} speed={0.35} tilt={1.1} />
          <OrbitRing radius={3.5} speed={-0.22} tilt={-0.7} />
          <mesh position-z={0.6}>
            <sphereGeometry args={[0.32, 48, 48]} />
            <meshStandardMaterial color="#f6d98a" emissive="#e8b84a" emissiveIntensity={3.2} toneMapped={false} />
          </mesh>
        </Float>
        <Sparkles count={140} scale={[11, 7, 4]} size={2.2} speed={0.25} color="#f0d99a" opacity={0.7} />
      </Rig>
      <EffectComposer>
        <Bloom intensity={0.9} luminanceThreshold={0.55} luminanceSmoothing={0.3} mipmapBlur />
        <Vignette darkness={0.55} offset={0.25} />
      </EffectComposer>
    </Canvas>
  );
}
