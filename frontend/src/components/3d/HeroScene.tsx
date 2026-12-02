'use client';

// Landing-page hero scene.
//
// Six rounded "profile card" shapes orbit slowly around the hero copy, joined
// by thin glowing network lines. Everything is built from three.js primitives
// (no .glb assets), uses two lights, no shadows and no post-processing, so it
// stays cheap on mid-range phones.
//
// Tuning:
//   • CARDS            – count / colours / icon shape of the orbiting cards.
//   • RING_X / RING_Y  – ring size (world units).
//   • SPIN_SPEED       – orbit speed (radians per second).
//   • pointer/scroll   – amounts in ParallaxRig's useFrame.
//   • dpr / lights     – Canvas props and SceneLights.
//
// Rendering automatically pauses when the hero scrolls off-screen or the tab
// is hidden. On low-end devices / reduced motion the lazy wrapper never
// imports this file and shows a CSS backdrop instead.

import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Float, Line, RoundedBox } from '@react-three/drei';
import { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';

type IconKind = 'icosa' | 'torus' | 'sphere' | 'box' | 'octa' | 'cone';

const CARDS: { color: string; icon: IconKind }[] = [
  { color: '#6366f1', icon: 'icosa' },
  { color: '#8b5cf6', icon: 'torus' },
  { color: '#22d3ee', icon: 'sphere' },
  { color: '#10b981', icon: 'box' },
  { color: '#f59e0b', icon: 'octa' },
  { color: '#ec4899', icon: 'cone' },
];

const RING_X = 3.6;
const RING_Y = 2.45;
const SPIN_SPEED = 0.085; // radians / second (≈74s per orbit)

// Which cards are joined by a network line. Keep this sparse — a few chords
// look more deliberate than a fully connected graph.
const EDGES: [number, number][] = [
  [0, 1],
  [1, 2],
  [2, 3],
  [3, 4],
  [4, 5],
  [5, 0],
  [0, 3],
  [1, 4],
];

export function HeroScene() {
  const hostRef = useRef<HTMLDivElement>(null);
  const inView = useRef(true);
  const [running, setRunning] = useState(true);

  // Pause the render loop when the canvas is off-screen or the tab is hidden.
  useEffect(() => {
    const el = hostRef.current;
    if (!el) return;

    const sync = () => setRunning(inView.current && !document.hidden);

    const observer = new IntersectionObserver(
      ([entry]) => {
        inView.current = entry.isIntersecting;
        sync();
      },
      { threshold: 0.05 },
    );
    observer.observe(el);

    document.addEventListener('visibilitychange', sync);
    return () => {
      observer.disconnect();
      document.removeEventListener('visibilitychange', sync);
    };
  }, []);

  return (
    <div ref={hostRef} className="absolute inset-0">
      <Canvas
        frameloop={running ? 'always' : 'never'}
        dpr={[1, 1.5]}
        camera={{ position: [0, 0, 8], fov: 45 }}
        gl={{ alpha: true, antialias: true, powerPreference: 'high-performance' }}
        style={{ pointerEvents: 'none' }}
        onCreated={({ gl }) => gl.setClearAlpha(0)}
        aria-hidden
      >
        <SceneLights />
        <ParallaxRig>
          <Float
            speed={0.9}
            rotationIntensity={0.12}
            floatIntensity={0.35}
            floatingRange={[-0.06, 0.06]}
          >
            <OrbitRing />
          </Float>
        </ParallaxRig>
      </Canvas>
    </div>
  );
}

// Two lights only: soft ambient fill + one cool key light. Emissive card
// materials do most of the "glow" work, so no bloom pass is needed.
function SceneLights() {
  return (
    <>
      <ambientLight intensity={0.75} />
      <directionalLight position={[4, 6, 8]} intensity={1.15} color="#c7d2fe" />
    </>
  );
}

// Mouse parallax + scroll drift for the whole scene.
function ParallaxRig({ children }: { children: React.ReactNode }) {
  const rig = useRef<THREE.Group>(null);
  const pointer = useRef({ x: 0, y: 0 });
  const scroll = useRef(0);

  useEffect(() => {
    const onPointerMove = (event: PointerEvent) => {
      pointer.current.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.current.y = (event.clientY / window.innerHeight) * 2 - 1;
    };
    const onScroll = () => {
      scroll.current = Math.min(1, window.scrollY / Math.max(1, window.innerHeight));
    };

    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    return () => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('scroll', onScroll);
    };
  }, []);

  useFrame(() => {
    const group = rig.current;
    if (!group) return;

    // Subtle tilt towards the pointer.
    group.rotation.x = THREE.MathUtils.lerp(
      group.rotation.x,
      pointer.current.y * 0.14,
      0.045,
    );
    group.rotation.y = THREE.MathUtils.lerp(
      group.rotation.y,
      pointer.current.x * 0.2,
      0.045,
    );

    // Drift down / back as the hero scrolls away.
    group.position.y = THREE.MathUtils.lerp(
      group.position.y,
      -scroll.current * 1.15,
      0.08,
    );
    group.position.z = THREE.MathUtils.lerp(
      group.position.z,
      -scroll.current * 0.9,
      0.08,
    );
  });

  return <group ref={rig}>{children}</group>;
}

function OrbitRing() {
  const { viewport } = useThree();
  const ring = useRef<THREE.Group>(null);
  const cardRefs = useRef<(THREE.Group | null)[]>([]);
  const glow = useGlowTexture();

  // Narrow screens use a two-row layout (three cards above the copy, three
  // below) so the cards never sit behind the headline/body text.
  const compact = viewport.width < 5.5;

  // Fit the ring to narrow screens without letting it grow huge on desktop.
  const scale = compact
    ? 1
    : THREE.MathUtils.clamp(viewport.width / 10.5, 0.5, 1.05);

  const nodes = useMemo(() => {
    if (compact) {
      const columns = [-1.2, 0, 1.2];
      const rows = [-3, 3];
      return CARDS.map((card, index) => {
        const row = index < 3 ? 0 : 1;
        const column = index % 3;
        return {
          ...card,
          angle: 0,
          position: new THREE.Vector3(
            columns[column],
            rows[row],
            row === 0 ? 0.15 : -0.15,
          ),
          baseZ: column === 1 ? 0 : (column - 1) * 0.07,
        };
      });
    }

    return CARDS.map((card, index) => {
      // Offset by 30° so no card sits dead-centre behind the logo/headline.
      const angle = (index / CARDS.length) * Math.PI * 2 - Math.PI / 2 + Math.PI / 6;
      return {
        ...card,
        angle,
        position: new THREE.Vector3(
          Math.cos(angle) * RING_X,
          Math.sin(angle) * RING_Y,
          Math.sin(angle * 3) * 0.22,
        ),
        // Slight bank so the cards don't look stamped on.
        baseZ: Math.sin(angle) * 0.08,
      };
    });
  }, [compact]);

  const edges = compact
    ? ([[0, 1], [1, 2], [3, 4], [4, 5], [0, 4], [2, 4]] as [number, number][])
    : EDGES;

  useFrame((state, delta) => {
    const group = ring.current;
    if (!group) return;

    if (compact) {
      // Keep the two rows in place; just breathe a little.
      group.rotation.z = Math.sin(state.clock.elapsedTime * 0.22) * 0.03;
    } else {
      group.rotation.z += delta * SPIN_SPEED;
    }

    // Counter-rotate each card so it orbits but stays upright.
    for (let i = 0; i < cardRefs.current.length; i++) {
      const card = cardRefs.current[i];
      if (card) card.rotation.z = nodes[i].baseZ - group.rotation.z;
    }
  });

  return (
    <group ref={ring} scale={scale}>
      {edges.map(([from, to]) => (
        <Line
          key={`${from}-${to}`}
          points={[nodes[from].position, nodes[to].position]}
          color="#818cf8"
          lineWidth={1}
          transparent
          opacity={0.28}
        />
      ))}

      {nodes.map((node, index) => (
        <group
          key={node.color}
          ref={(el) => {
            cardRefs.current[index] = el;
          }}
          position={node.position}
          rotation={[
            Math.sin(node.angle) * 0.16,
            Math.cos(node.angle) * -0.2,
            node.baseZ,
          ]}
          scale={compact ? 0.6 : 1}
        >
          <ProfileCard color={node.color} icon={node.icon} glow={glow} />
        </group>
      ))}
    </group>
  );
}

function ProfileCard({
  color,
  icon,
  glow,
}: {
  color: string;
  icon: IconKind;
  glow: THREE.Texture | null;
}) {
  return (
    <group>
      {/* Soft additive halo (cheaper than bloom) */}
      <sprite position={[0, 0, -0.5]} scale={[2.7, 2.7, 1]}>
        <spriteMaterial
          map={glow}
          color={color}
          transparent
          opacity={0.24}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </sprite>

      <RoundedBox args={[1.5, 1.05, 0.14]} radius={0.13} smoothness={4}>
        <meshStandardMaterial
          color={color}
          roughness={0.32}
          metalness={0.16}
          emissive={color}
          emissiveIntensity={0.15}
        />
      </RoundedBox>

      {/* Skill glyph */}
      <mesh position={[0, 0.09, 0.14]}>
        <CardIcon kind={icon} />
        <meshStandardMaterial
          color="#f8fafc"
          emissive="#c7d2fe"
          emissiveIntensity={0.4}
          roughness={0.25}
          metalness={0.1}
        />
      </mesh>

      {/* Two little "name" bars on the card face */}
      <mesh position={[0, -0.29, 0.075]}>
        <boxGeometry args={[0.72, 0.06, 0.02]} />
        <meshStandardMaterial
          color="#eef2ff"
          emissive="#e0e7ff"
          emissiveIntensity={0.2}
          transparent
          opacity={0.8}
        />
      </mesh>
      <mesh position={[-0.13, -0.41, 0.075]}>
        <boxGeometry args={[0.46, 0.045, 0.02]} />
        <meshStandardMaterial color="#c7d2fe" transparent opacity={0.55} />
      </mesh>
    </group>
  );
}

function CardIcon({ kind }: { kind: IconKind }) {
  switch (kind) {
    case 'icosa':
      return <icosahedronGeometry args={[0.25, 0]} />;
    case 'torus':
      return <torusGeometry args={[0.2, 0.07, 16, 32]} />;
    case 'sphere':
      return <sphereGeometry args={[0.23, 24, 24]} />;
    case 'box':
      return <boxGeometry args={[0.32, 0.32, 0.32]} />;
    case 'octa':
      return <octahedronGeometry args={[0.27, 0]} />;
    case 'cone':
    default:
      return <coneGeometry args={[0.23, 0.4, 24]} />;
  }
}

// One radial-gradient canvas texture shared by every card halo.
function useGlowTexture() {
  const texture = useMemo(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    gradient.addColorStop(0, 'rgba(255,255,255,0.9)');
    gradient.addColorStop(0.35, 'rgba(255,255,255,0.35)');
    gradient.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 128, 128);

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }, []);

  useEffect(() => {
    return () => {
      texture?.dispose();
    };
  }, [texture]);

  return texture;
}
