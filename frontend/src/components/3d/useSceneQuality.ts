'use client';

// Device / preference gate for the WebGL hero.
//
// We only mount three.js when the device can comfortably run it and the user
// has not asked for reduced motion. The check runs on the client after
// hydration; the server (and the first hydration pass) renders the static
// fallback, so there is no hydration mismatch and no WebGL work for users who
// would fall back anyway.
//
// Tweak the thresholds below if you want more/fewer devices to get the scene:
//   • LOW_CORE_COUNT / LOW_MEMORY_GB
//   • connection.saveData (Chrome's Data Saver)

import { useReducedMotion } from 'framer-motion';
import { useSyncExternalStore } from 'react';

const LOW_CORE_COUNT = 4;
const LOW_MEMORY_GB = 4;

type NetworkInformation = { saveData?: boolean };
type QualityNavigator = Navigator & {
  deviceMemory?: number;
  connection?: NetworkInformation;
};

function subscribe(onChange: () => void) {
  window.addEventListener('resize', onChange);
  return () => window.removeEventListener('resize', onChange);
}

function isLowPower() {
  const nav = navigator as QualityNavigator;
  const cores = nav.hardwareConcurrency ?? 8;
  const memory = nav.deviceMemory ?? 8;
  const saveData = nav.connection?.saveData === true;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  return (
    reducedMotion ||
    saveData ||
    cores <= LOW_CORE_COUNT ||
    memory <= LOW_MEMORY_GB
  );
}

// The server has no device information, so assume the cheap path.
const serverSnapshot = () => true;

/**
 * `useSyncExternalStore` is used instead of an effect + setState so the
 * server snapshot (always true = static) and the client snapshot can differ
 * without a hydration warning.
 */
export function useSceneQuality() {
  const reduceMotion = useReducedMotion();
  const lowPower = useSyncExternalStore(subscribe, isLowPower, serverSnapshot);

  return {
    // null on the very first render; treated as "don't animate".
    reduceMotion: reduceMotion !== false,
    lowPower,
    // True once either the OS preference or the device check says fall back.
    staticOnly: lowPower || reduceMotion !== false,
  };
}
