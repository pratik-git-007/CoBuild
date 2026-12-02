'use client';

// Client-only entry point for the hero scene.
//
// - The WebGL bundle is loaded with next/dynamic + ssr:false, so three.js never
//   runs on the server and never delays first paint.
// - Low-end devices and `prefers-reduced-motion` get a static CSS backdrop
//   instead (no WebGL download at all).
// - While the chunk is loading, the same backdrop is shown as a fallback.

import dynamic from 'next/dynamic';
import { useSceneQuality } from './useSceneQuality';

const HeroScene = dynamic(
  () => import('./HeroScene').then((mod) => mod.HeroScene),
  { ssr: false, loading: () => <SceneBackdrop /> },
);

export function HeroSceneLazy() {
  const { staticOnly } = useSceneQuality();

  if (staticOnly) return <SceneBackdrop />;

  return <HeroScene />;
}

/**
 * Static substitute for the 3D ring: two faint orbit rings and soft colour
 * orbs. No animation, so it is safe for reduced motion and cheap devices.
 * Tweak the orb colours/opacities to match a different palette.
 */
export function SceneBackdrop() {
  return (
    <div aria-hidden className="absolute inset-0 overflow-hidden">
      <div className="absolute left-1/2 top-1/2 size-[min(88vw,44rem)] -translate-x-1/2 -translate-y-1/2 rounded-full border border-indigo-400/10" />
      <div className="absolute left-1/2 top-1/2 size-[min(62vw,31rem)] -translate-x-1/2 -translate-y-1/2 rounded-full border border-violet-400/10" />

      <div className="absolute left-[6%] top-[14%] size-40 rounded-full bg-indigo-500/20 blur-3xl" />
      <div className="absolute right-[8%] top-[18%] size-36 rounded-full bg-cyan-400/15 blur-3xl" />
      <div className="absolute bottom-[16%] left-[12%] size-44 rounded-full bg-emerald-400/15 blur-3xl" />
      <div className="absolute bottom-[20%] right-[6%] size-40 rounded-full bg-fuchsia-500/15 blur-3xl" />
      <div className="absolute left-1/2 top-1/2 size-56 -translate-x-1/2 -translate-y-1/2 rounded-full bg-violet-500/10 blur-3xl" />
    </div>
  );
}
